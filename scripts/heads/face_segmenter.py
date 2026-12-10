#!/usr/bin/env python3
"""The face-region segmenter (decision 167): a small U-Net, trained from scratch on views of the heads, that labels
every pixel of a view with a face region. scripts/heads/head_views.py builds its data and runs it; this file (and
segmenter_data.py beside it) needs only numpy, Pillow and torch, and runs with an interpreter that has them (PETPOP_TORCH_PYTHON; by default the Mac
GenAI host's shape venv, which mac/setup.sh installs). No pretrained weights: everything it knows it learns here.

    python face_segmenter.py train --data DIR --config JSON --out DIR [--epochs 40] [--max-minutes 60] [--heads a,b]
    python face_segmenter.py predict --data DIR --model DIR --masks DIR [--breed a ...]

Data: DIR/<breed>.npz from head_views.py dataset, x uint8 (views, 7, S, S): the textured render's RGB on grey, the
shown face's normal in the camera's frame ((n + 1) * 127.5) and its distance (255 nearest, 1 furthest, 0 off the
head); y uint8 (views, S, S): the region index of every pixel (head_face_regions.REGIONS), 255 off the head.
train   learns from every head but the config's exclude and holdout lists, measures on the holdout after every
        epoch (each region's pixel IoU) and keeps the best: DIR/model.pt and DIR/meta.json (regions, channels, size,
        colour, the epochs' metrics). A head labelled by hand (the sample's edited) is trusted (decision 169): it
        teaches even if excluded, edited_weight (config, 4) times as often as the others; the holdout's
        hand-labelled heads are measured apart too, and once there are any, they choose the best epoch. --folds K
        --fold i: cross-validation (decision 173): fold i of the hand-labelled heads measures, every other head
        teaches, the holdout plays no part, and the last epoch is kept (none is chosen on the heads it measures). Views are mirrored at random (a region has no side). --colour texture (the
        default) shows it the texture, left out of 30 % of the views so the shape alone has to tell; --colour none
        never shows it: the shape only, as a textureless render would, whatever the head is painted.
predict writes, for every view of every head, one grey PNG per region at the view's full size (255 = surely that
        region): MASKS/<breed>/view_NN__<region>.png, what head_views.py project reads.
One line "[segmenter] {json}" per epoch or head on stdout.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

from segmenter_data import by_hand, draws, load, split, split_fold

REGIONS = ("eyes", "nose", "brows", "muzzle", "ears", "crest", "face")
CHANNELS = 7
IGNORE = 255


def say(**kw) -> None:
    print("[segmenter]", json.dumps(kw), flush=True)


class Block(nn.Sequential):
    def __init__(self, i: int, o: int):
        super().__init__(nn.Conv2d(i, o, 3, padding=1, bias=False), nn.BatchNorm2d(o), nn.ReLU(inplace=True),
                         nn.Conv2d(o, o, 3, padding=1, bias=False), nn.BatchNorm2d(o), nn.ReLU(inplace=True))


class UNet(nn.Module):
    """Four scales down and back up, each up step joined to the down step of its size."""

    def __init__(self, channels: int = CHANNELS, classes: int = len(REGIONS), width: int = 32):
        super().__init__()
        w = [width * 2 ** k for k in range(5)]
        self.down = nn.ModuleList([Block(channels, w[0])] + [Block(w[k], w[k + 1]) for k in range(4)])
        self.up = nn.ModuleList([nn.ConvTranspose2d(w[k + 1], w[k], 2, stride=2) for k in reversed(range(4))])
        self.join = nn.ModuleList([Block(2 * w[k], w[k]) for k in reversed(range(4))])
        self.head = nn.Conv2d(w[0], classes, 1)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        skips = []
        for k, block in enumerate(self.down):
            x = block(x if k == 0 else F.max_pool2d(x, 2))
            skips.append(x)
        x = skips.pop()
        for up, join in zip(self.up, self.join):
            x = join(torch.cat([skips.pop(), up(x)], 1))
        return self.head(x)


def device(mem_gb: float) -> torch.device:
    if torch.backends.mps.is_available():
        torch.mps.set_per_process_memory_fraction(min(1.0, mem_gb * 2 ** 30 / torch.mps.recommended_max_memory()))
        return torch.device("mps")
    return torch.device("cpu")


def inputs(x: np.ndarray, colour: str, dev: torch.device) -> torch.Tensor:
    """uint8 views as the net takes them: 0..1, the colour grey throughout when it is not to be seen."""
    t = torch.from_numpy(x).to(dev).float() / 255
    if colour == "none":
        t[:, :3] = 0.5
    return t


def augment(x: torch.Tensor, y: torch.Tensor, colour: str) -> tuple[torch.Tensor, torch.Tensor]:
    """Mirror (the normal's x turns over), jitter the colour's brightness, and drop the colour from some views."""
    flip = torch.rand(x.shape[0], device=x.device) < 0.5
    x = torch.where(flip[:, None, None, None], x.flip(-1), x)
    y = torch.where(flip[:, None, None], y.flip(-1), y)
    on = x[:, 6:7] > 0
    x[:, 3:4] = torch.where(flip[:, None, None, None] & on, 1 - x[:, 3:4], x[:, 3:4])
    if colour == "none":
        return x, y
    gain = 0.8 + 0.4 * torch.rand(x.shape[0], 1, 1, 1, device=x.device)
    keep = (torch.rand(x.shape[0], 1, 1, 1, device=x.device) > 0.3).float()
    x[:, :3] = (x[:, :3] * gain).clamp(0, 1) * keep + 0.5 * (1 - keep)
    return x, y


def iou(pred: np.ndarray, truth: np.ndarray) -> dict[str, float]:
    on = truth != IGNORE
    out = {}
    for k, name in enumerate(REGIONS):
        p, t = (pred == k) & on, truth == k
        u = (p | t).sum()
        out[name] = round(float((p & t).sum() / u), 4) if u else float("nan")
    return out


def predict_views(model: nn.Module, x: np.ndarray, dev: torch.device, colour: str, batch: int = 8) -> np.ndarray:
    """Softmax probabilities (views, regions, S, S) for uint8 views x."""
    model.eval()
    out = []
    with torch.no_grad():
        for i in range(0, len(x), batch):
            t = inputs(x[i:i + batch], colour, dev)
            logits = model(t) + model(_mirror(t)).flip(-1)   # the view and its mirror image agree
            out.append(torch.softmax(logits, 1).cpu().numpy())
    return np.concatenate(out)


def _mirror(t: torch.Tensor) -> torch.Tensor:
    m = t.flip(-1).clone()
    m[:, 3:4] = torch.where(m[:, 6:7] > 0, 1 - m[:, 3:4], m[:, 3:4])
    return m


def train(args) -> int:
    torch.manual_seed(0)
    random.seed(0)
    config = json.loads(args.config.read_text())
    every = sorted(p.stem for p in args.data.glob("*.npz"))
    if args.heads:
        every = [b for b in every if b in args.heads.split(",")]
    hand = {b for b in every if by_hand(args.data, b)}
    if args.folds:
        learn, holdout = split_fold(every, config, hand, args.folds, args.fold)
    else:
        learn, holdout = split(every, config, hand)
    if not learn or not holdout:
        raise SystemExit(f"nothing to {'learn from' if not learn else 'measure on'} in {args.data}")
    dev = device(args.mem_gb)
    x, y, of = load(args.data, learn)
    hx, hy, hof = load(args.data, holdout)
    pool = draws(of, learn, hand, int(config.get("edited_weight", 4)))
    tested = np.isin(np.array(holdout)[hof], sorted(hand))   # the holdout's views a person labelled
    counts = np.bincount(y[y != IGNORE].ravel(), minlength=len(REGIONS)).astype(float)
    weight = torch.tensor((counts.sum() / np.maximum(counts, 1)) ** 0.5, dtype=torch.float32)
    weight = (weight / weight.mean()).to(dev)   # the small regions (eyes, nose) count for more than their pixels
    model = UNet(width=args.width).to(dev)
    opt = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=1e-4)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=args.lr, total_steps=args.epochs * (len(pool) // args.batch + 1))
    args.out.mkdir(parents=True, exist_ok=True)
    meta = {"regions": REGIONS, "channels": CHANNELS, "size": int(x.shape[-1]), "width": args.width,
            "colour": args.colour,
            "learn": learn, "holdout": holdout, "by_hand": sorted(hand & set(learn + holdout)), "epochs": [],
            **({"folds": args.folds, "fold": args.fold} if args.folds else {})}
    best, started = -1.0, time.monotonic()
    say(event="start", learn=len(learn), holdout=len(holdout), views=len(x), draws=len(pool),
        by_hand=len(hand & set(learn)), holdout_by_hand=int(len(set(np.array(holdout)[hof[tested]]))),
        device=str(dev), colour=args.colour,
        parameters=sum(p.numel() for p in model.parameters()))
    for epoch in range(args.epochs):
        model.train()
        order = np.random.default_rng(epoch).permutation(pool)
        total, n = 0.0, 0
        for i in range(0, len(order), args.batch):
            idx = np.sort(order[i:i + args.batch])
            xb = inputs(x[idx], args.colour, dev)
            yb = torch.from_numpy(y[idx]).to(dev).long()
            xb, yb = augment(xb, yb, args.colour)
            loss = F.cross_entropy(model(xb), yb, weight=weight, ignore_index=IGNORE)
            opt.zero_grad()
            loss.backward()
            opt.step()
            sched.step()
            total, n = total + float(loss.detach()) * len(idx), n + len(idx)
        pred = predict_views(model, hx, dev, args.colour).argmax(1)
        scores = iou(pred, hy)
        mean = float(np.nanmean(list(scores.values())))
        row = {"epoch": epoch + 1, "loss": round(total / n, 4), "holdout_iou": scores, "mean_iou": round(mean, 4)}
        if tested.any():   # the truth, where a person drew it: it, not the agreement with the rules, picks the best
            row["hand_iou"] = iou(pred[tested], hy[tested])
            row["hand_mean_iou"] = round(float(np.nanmean(list(row["hand_iou"].values()))), 4)
            mean = row["hand_mean_iou"]
        meta["epochs"].append(row)
        if args.folds:   # cross-validation: the last epoch, not the best on the heads it is measured on
            mean = float(epoch)
        if mean > best:
            best = mean
            torch.save(model.state_dict(), args.out / "model.pt")
            meta["best"] = meta["epochs"][-1]
        (args.out / "meta.json").write_text(json.dumps(meta, indent=1) + "\n")
        minutes = (time.monotonic() - started) / 60
        say(event="epoch", **meta["epochs"][-1], minutes=round(minutes, 1))
        if minutes > args.max_minutes:
            say(event="stopped", reason=f"past {args.max_minutes} minutes")
            break
    return 0


def predict(args) -> int:
    from PIL import Image
    meta = json.loads((args.model / "meta.json").read_text())
    dev = device(args.mem_gb)
    model = UNet(width=meta["width"]).to(dev)
    model.load_state_dict(torch.load(args.model / "model.pt", map_location=dev))
    breeds = args.breed or sorted(p.stem for p in args.data.glob("*.npz"))
    for b in breeds:
        with np.load(args.data / f"{b}.npz") as z:
            x, full = z["x"], int(z["full"])
        prob = predict_views(model, x, dev, meta.get("colour", "texture"))
        prob = F.interpolate(torch.from_numpy(prob), size=(full, full), mode="bilinear", align_corners=False).numpy()
        folder = args.masks / b
        folder.mkdir(parents=True, exist_ok=True)
        for v in range(len(prob)):
            for k, name in enumerate(REGIONS):
                Image.fromarray((prob[v, k] * 255).round().astype(np.uint8)).save(folder / f"view_{v:02d}__{name}.png")
        say(event="predicted", breed=b, views=len(prob))
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    t = sub.add_parser("train")
    t.add_argument("--data", type=Path, required=True)
    t.add_argument("--config", type=Path, required=True)
    t.add_argument("--out", type=Path, required=True)
    t.add_argument("--epochs", type=int, default=40)
    t.add_argument("--batch", type=int, default=16)
    t.add_argument("--lr", type=float, default=3e-3)
    t.add_argument("--width", type=int, default=32)
    t.add_argument("--colour", choices=("texture", "none"), default="texture")
    t.add_argument("--max-minutes", type=float, default=60)
    t.add_argument("--heads", help="comma-separated: train and measure on these heads only (a smoke test)")
    t.add_argument("--folds", type=int, default=0, help="cross-validation: the hand-labelled heads in this many folds")
    t.add_argument("--fold", type=int, default=0, help="with --folds: the fold measured (the others teach)")
    p = sub.add_parser("predict")
    p.add_argument("--data", type=Path, required=True)
    p.add_argument("--model", type=Path, required=True)
    p.add_argument("--masks", type=Path, required=True)
    p.add_argument("--breed", action="append", default=[])
    for q in (t, p):
        q.add_argument("--mem-gb", type=float, default=6.0, help="the most GPU memory torch may take")
    args = ap.parse_args(argv)
    return train(args) if args.command == "train" else predict(args)


if __name__ == "__main__":
    sys.exit(main())
