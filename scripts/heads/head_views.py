#!/usr/bin/env python3
"""Render each conditioned head from a ring of views and take labels drawn on those images back onto its faces: the
plumbing for labelling face regions with an image segmenter (decision 166). A prototype, not yet a step.

    python scripts/heads/head_views.py render [--breed havanese ...] [--size 512]
    python scripts/heads/head_views.py project --masks DIR [--breed havanese ...]
    python scripts/heads/head_views.py check [--breed havanese ...]
    python scripts/heads/head_views.py dataset [--breed havanese ...] [--size 256]
    python scripts/heads/head_views.py train [--epochs 40] [--max-minutes 60] [--colour texture|none] [--heads a,b]
    python scripts/heads/head_views.py predict [--breed havanese ...]
    python scripts/heads/head_views.py compare [--breed havanese ...]

render   Blender (pipelines/blender/render_head_views.py) renders every head in 04-conditioned/passed/ (or the --breed ones)
         from sixteen views and records the face each pixel shows: OUT/<breed>/view_NN.png, view_NN__faces.npy,
         views.json. A head whose shape was fixed by hand in step 05 (decision 171) is rendered as fixed, in the
         conditioned head's face order; train names the heads fixed since their views were rendered.
project  reads a segmenter's masks, DIR/<breed>/view_NN__<region>.png (one 8-bit grey image per view and region, the
         view's size, 255 = surely that region; any of the region names in head_face_regions.REGIONS, as many as the
         segmenter gives), and writes OUT/<breed>/votes.npz: regions (names), share (faces x regions: the mean mask
         value over every pixel, in every view, that shows the face; NaN where no view shows it) and pixels (how
         many pixels show each face). Faces are in the conditioned OBJ's order.
check    the round trip with no segmenter: masks drawn from step 05's own labels through the face maps, projected
         back. Every face a view shows must get its own label back, and the faces' silhouette must be the render's
         alpha; writes OUT/<breed>/check.png (each view beside step 05's labels as that view sees them) and prints
         the share of the surface no view shows.

The segmenter (scripts/heads/face_segmenter.py, decision 167), trained from scratch on these views:
dataset  OUT/dataset/<breed>.npz: every view at --size (256), its colour, the shown face's normal and distance, and
         step 05's label of every pixel: what the segmenter learns from; and whether a person drew those labels
         (group_head_regions.py --take-edit; a head whose edit changed its shape is left out).
train    remakes the samples of heads whose labels changed since, then runs face_segmenter.py train with the torch
         interpreter (PETPOP_TORCH_PYTHON, by default the GenAI host's shape venv): every head but
         data/breeds/face_region_training.json's exclude and holdout teaches it (a head labelled by hand teaches
         even if excluded, and more often), the holdout measures it (its hand-labelled heads apart, decision 169);
         into var/imports/dog-heads/segmenter/.
predict  the segmenter's masks for every view, OUT/masks/<breed>/, then project: OUT/<breed>/votes.npz.
score    against the hand labels of every head painted or edited by hand (the truth; decision 173): the segmenter's
         labels from its votes and, with --shadow DIR (a step 05 run made with --votes --ignore-edits --out DIR), the
         vote-based labels; OUT/eval/score.jsonl and summary.json. train and predict --folds K cross-validate: K
         models, each learning from every fold but one, and every head predicted by the model that did not see it.
compare  every face takes the region its votes favour (a face no view shows, its neighbours'), against step 05 by
         area: OUT/<breed>/segmenter_labels.npy and compare.png (each view; step 05's labels; the segmenter's).

OUT is var/imports/dog-heads/views/ (--out to change it).
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "pipelines" / "blender"))

import steps  # noqa: E402
import head_face_regions as G  # noqa: E402

DRIVER = ROOT / "pipelines" / "blender" / "render_head_views.py"
SEGMENTER = HERE / "face_segmenter.py"
OUT = steps.WORK / "views"
MODEL = steps.WORK / "segmenter"
SOURCE = steps.CONDITIONED / "passed"
TRAINING = ROOT / "data" / "breeds" / "face_region_training.json"
GREY = 128   # the background the segmenter sees behind a head


def back_project(face_maps: list[np.ndarray], masks: list[dict[str, np.ndarray]], nf: int,
                 regions: list[str]) -> tuple[np.ndarray, np.ndarray]:
    """Per face, the mean of each region's mask over every pixel that shows it (NaN where none does), and the
    pixel count. face_maps[v] holds a face index or -1 per pixel; masks[v] maps region names to values in 0..1 of
    the same shape (a region a view has no mask for counts as 0 there)."""
    pixels = np.zeros(nf)
    votes = np.zeros((nf, len(regions)))
    for faces, mask in zip(face_maps, masks):
        hit = faces >= 0
        f = faces[hit]
        pixels += np.bincount(f, minlength=nf)
        for r, name in enumerate(regions):
            if name in mask:
                votes[:, r] += np.bincount(f, weights=np.asarray(mask[name], float)[hit], minlength=nf)
    with np.errstate(invalid="ignore", divide="ignore"):
        share = votes / pixels[:, None]
    share[pixels == 0] = np.nan
    return share, pixels.astype(int)


def label_masks(faces: np.ndarray, labels: np.ndarray, regions=G.REGIONS) -> dict[str, np.ndarray]:
    """One view's masks (0..1) drawn from per-face labels: what a perfect segmenter would return."""
    hit = faces >= 0
    out = {}
    for k, name in enumerate(regions):
        m = np.zeros(faces.shape)
        m[hit] = labels[faces[hit]] == k
        out[name] = m
    return out


def step05_labels(breed: str, folder: Path = steps.FACE_REGIONS) -> np.ndarray:
    """Step 05's label of every face, in the conditioned OBJ's order (regions.json holds them in the grouped order).
    A head whose hand edit changed its shape has no such order: ValueError."""
    r = json.loads((folder / breed / "regions.json").read_text())
    if r.get("source_face") is None:
        raise ValueError(f"{breed}: its hand edit changed the shape, so its faces are no longer the conditioned head's")
    lab = np.full(len(r["face_region"]), -1)
    lab[np.asarray(r["source_face"], int)] = r["face_region"]
    return lab


def read_views(folder: Path) -> tuple[dict, list[np.ndarray]]:
    meta = json.loads((folder / "views.json").read_text())
    return meta, [np.load(folder / v["faces"]) for v in meta["views"]]


def read_png(path: Path) -> np.ndarray:
    from PIL import Image
    return np.asarray(Image.open(path))


def head_obj(breed: str, out: Path = OUT, folder: Path = steps.FACE_REGIONS) -> Path:
    """The head as the views show it: the conditioned OBJ (whose face order the face maps and labels use) or, for a
    head whose shape was fixed by hand without changing its vertices or faces (decision 171), the conditioned OBJ with
    step 05's positions and normals: OUT/<breed>/source/, beside links to the conditioned head's MTL and textures."""
    source = SOURCE / breed / f"{breed}__head.obj"
    if edited_by_hand(breed, folder) != "vertices":
        return source
    import group_head_regions as B
    fixed = B.read_obj((folder / breed / f"{breed}__head.obj").read_text())
    target = out / breed / "source" / source.name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(B.with_positions(source.read_text(), fixed["v"], fixed["vn"]))
    for p in source.parent.iterdir():
        link = target.parent / p.name
        if p.is_file() and p != source and p.suffix.lower() in (".mtl", ".png", ".jpg", ".jpeg") and not link.exists():
            link.symlink_to(p.resolve())
    return target


def unseen_fixes(breeds: list[str], out: Path, folder: Path = steps.FACE_REGIONS) -> list[str]:
    """Heads whose shape was fixed by hand after their views were rendered: the views show the old shape."""
    return [b for b in breeds if (folder / b / "regions.json").is_file() and edited_by_hand(b, folder) == "vertices"
            and (not (out / b / "views.json").is_file()
                 or (out / b / "views.json").stat().st_mtime < (folder / b / "regions.json").stat().st_mtime)]


def render(breeds: list[str], out: Path, size: int) -> int:
    from condition_dog_heads import blender
    executable, env = blender()
    command = [str(executable), "--background", "--factory-startup", "--python-exit-code", "1", "--python",
               str(DRIVER), "--", "--out", str(out), "--size", str(size)]
    for b in breeds:
        command += ["--head", f"{b}={head_obj(b, out)}"]
    failed = 0
    with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env, text=True) as proc:
        for ln in proc.stdout:
            if ln.startswith("[views] {"):
                r = json.loads(ln[len("[views] "):])
                failed += r["status"] != "rendered"
                print(f"{'OK' if r['status'] == 'rendered' else 'FAILED'} {r['breed_id']}: "
                      + (f"{r['views']} views, {r['seconds']} s" if r["status"] == "rendered" else r["error"]),
                      flush=True)
    return 1 if failed or proc.returncode else 0


def project(breeds: list[str], out: Path, masks_dir: Path) -> int:
    for b in breeds:
        meta, maps = read_views(out / b)
        masks = []
        for v in meta["views"]:
            masks.append({name: read_png(p) / 255.0 for name in G.REGIONS
                          if (p := masks_dir / b / f"{v['name']}__{name}.png").exists()})
        regions = [name for name in G.REGIONS if any(name in m for m in masks)]
        share, pixels = back_project(maps, masks, meta["faces"], regions)
        np.savez_compressed(out / b / "votes.npz", regions=np.array(regions), share=share, pixels=pixels)
        print(f"OK {b}: {', '.join(regions) or 'no masks'}; {(pixels == 0).mean():.1%} of faces in no view", flush=True)
    return 0


def check(breeds: list[str], out: Path) -> int:
    from PIL import Image
    bad = 0
    colours = (np.array([G.COLOURS[k] for k in range(len(G.REGIONS))]) * 255).astype(np.uint8)
    for b in breeds:
        meta, maps = read_views(out / b)
        lab = step05_labels(b)
        if len(lab) != meta["faces"]:
            print(f"FAILED {b}: step 05 labels {len(lab)} faces, the views {meta['faces']}")
            bad += 1
            continue
        share, pixels = back_project(maps, [label_masks(f, lab) for f in maps], meta["faces"], list(G.REGIONS))
        seen = pixels > 0
        wrong = int((np.argmax(np.nan_to_num(share[seen], nan=-1), 1) != lab[seen]).sum())
        images = [read_png(out / b / v["image"]) for v in meta["views"]]
        iou = [((im[..., 3] > 127) & (f >= 0)).sum() / max(((im[..., 3] > 127) | (f >= 0)).sum(), 1)
               for im, f in zip(images, maps)]
        area = face_areas(head_obj(b, out))
        hidden = float(area[~seen].sum() / area.sum())
        ok = wrong == 0 and min(iou) > 0.98
        bad += not ok
        print(f"{'OK' if ok else 'FAILED'} {b}: {wrong} faces off their label; silhouette IoU {min(iou):.3f} at "
              f"worst; {hidden:.1%} of the surface in no view", flush=True)
        tiles = []
        for im, f in zip(images, maps):
            rgb = np.full(f.shape + (3,), 255, np.uint8)
            rgb[f >= 0] = colours[lab[f[f >= 0]]]
            shaded = im[..., :3].copy()
            shaded[im[..., 3] < 128] = 255
            tiles.append(np.concatenate([shaded, rgb], 0))
        Image.fromarray(np.concatenate(tiles, 1)).resize((len(tiles) * 160, 320)).save(out / b / "check.png")
    return 1 if bad else 0


def torch_python() -> str:
    """The interpreter with torch: PETPOP_TORCH_PYTHON, else the GenAI host's shape venv (mac/setup.sh)."""
    genai = Path(os.environ.get("PETPOP_GENAI", Path.home() / "petpop-genai"))
    python = Path(os.environ.get("PETPOP_TORCH_PYTHON") or genai / "venvs" / "shape" / "bin" / "python")
    if not python.exists():
        raise SystemExit(f"no Python with torch at {python}: set PETPOP_TORCH_PYTHON (decision 167)")
    return str(python)


def view_sample(meta: dict, folder: Path, v: dict, labels: np.ndarray, size: int) -> tuple[np.ndarray, np.ndarray]:
    """One view as the segmenter sees it at size x size: x (7, size, size) uint8, y (size, size) uint8."""
    step = meta["size"] // size
    faces = np.load(folder / v["faces"])[step // 2::step, step // 2::step]
    geom = np.load(folder / v["geom"]).astype(np.float32)[step // 2::step, step // 2::step]
    im = read_png(folder / v["image"]).astype(np.float32)
    rgb, alpha = im[..., :3], im[..., 3:4] / 255
    rgb = rgb * alpha + GREY * (1 - alpha)
    rgb = rgb.reshape(size, step, size, step, 3).mean((1, 3))
    on = faces >= 0
    x = np.zeros((7, size, size), np.uint8)
    x[:3] = np.moveaxis(rgb.round(), -1, 0).astype(np.uint8)
    x[3:6] = np.where(on, np.moveaxis((geom[..., :3] + 1) * 127.5, -1, 0).round().clip(0, 255), 127).astype(np.uint8)
    d = geom[..., 3]
    if on.any():
        near, far = d[on].min(), d[on].max()
        x[6] = np.where(on, 1 + 254 * (far - d) / max(far - near, 1e-6), 0).round().astype(np.uint8)
    y = np.full((size, size), 255, np.uint8)
    y[on] = labels[faces[on]]
    return x, y


def edited_by_hand(breed: str, folder: Path = steps.FACE_REGIONS) -> str | None:
    """How step 05's labels of a head were corrected by hand (group_head_regions.py --take-edit): None (not at all),
    "regions" (the regions repainted on the head's own faces) or "shape" (the mesh changed too)."""
    edited = json.loads((folder / breed / "regions.json").read_text()).get("edited")
    return edited.get("changed", "regions") if edited else None


def dataset(breeds: list[str], out: Path, size: int, folder: Path = steps.FACE_REGIONS) -> int:
    """Each head's views and labels for the segmenter, with edited = whether a person drew them (decision 169). A head
    whose edit changed its shape is left out (the views show the conditioned head's faces, not the edit's) and its
    earlier sample removed, so its old labels do not teach either."""
    (out / "dataset").mkdir(parents=True, exist_ok=True)
    for b in breeds:
        target = out / "dataset" / f"{b}.npz"
        edited = edited_by_hand(b, folder)
        if edited == "shape":
            target.unlink(missing_ok=True)
            print(f"SKIP {b}: its hand edit changed the shape, so the views no longer show its faces; it does not "
                  "teach the segmenter (edit the regions only, on the head's own faces)", flush=True)
            continue
        meta, _ = read_views(out / b)
        lab = step05_labels(b, folder)
        pairs = [view_sample(meta, out / b, v, lab, size) for v in meta["views"]]
        np.savez_compressed(target, x=np.stack([p[0] for p in pairs]), y=np.stack([p[1] for p in pairs]),
                            full=meta["size"], edited=edited is not None)
        print(f"OK {b}: {len(pairs)} views at {size} px{', labelled by hand' if edited else ''}", flush=True)
    return 0


def stale(breeds: list[str], out: Path, folder: Path = steps.FACE_REGIONS) -> list[str]:
    """The heads whose sample is missing or older than their labels (step 05 ran again, or an edit was taken in)."""
    def mtime(path: Path) -> float:
        return path.stat().st_mtime if path.exists() else -1.0
    return [b for b in breeds if mtime(out / "dataset" / f"{b}.npz") < mtime(folder / b / "regions.json")]


def run_segmenter(args: list[str]) -> int:
    command = [torch_python(), str(SEGMENTER), *args]
    with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) as proc:
        for ln in proc.stdout:
            if ln.startswith("[segmenter] {"):
                r = json.loads(ln[len("[segmenter] "):])
                if r["event"] == "epoch":
                    worst = min(r["holdout_iou"], key=lambda k: r["holdout_iou"][k])
                    print(f"epoch {r['epoch']}: loss {r['loss']}, holdout IoU {r['mean_iou']} "
                          f"(ears {r['holdout_iou']['ears']}, worst {worst} {r['holdout_iou'][worst]}), "
                          f"{r['minutes']} min", flush=True)
                    if "hand_iou" in r:
                        print("    against the hand-labelled holdout: " + "  ".join(
                            f"{k} {v}" for k, v in r["hand_iou"].items()) + f"  (mean {r['hand_mean_iou']})", flush=True)
                else:
                    print(" ".join(f"{k} {v}" for k, v in r.items()), flush=True)
            elif "Error" in ln or "Traceback" in ln or ln.startswith("  "):
                print(ln, end="", flush=True)
    return proc.returncode


def mesh(obj: Path) -> "G.Faces":
    co, polys = [], []
    for ln in obj.read_text().splitlines():
        if ln.startswith("v "):
            co.append([float(t) for t in ln.split()[1:4]])
        elif ln.startswith("f "):
            polys.append([int(t.split("/")[0]) - 1 for t in ln.split()[1:]])
    return G.Faces(np.array(co), polys)


def votes_to_labels(m: "G.Faces", share: np.ndarray, regions: list[str]) -> np.ndarray:
    """Every face the region its votes favour; a face no view shows takes its labelled neighbours' most common."""
    index = np.array([G.REGIONS.index(r) for r in regions])
    seen = ~np.isnan(share).all(1)
    lab = np.full(m.nf, -1)
    lab[seen] = index[np.nanargmax(share[seen], 1)]
    while (lab < 0).any():
        todo = np.flatnonzero(lab < 0)
        new = lab.copy()
        for f in todo:
            near = [lab[g] for g in m.fadj[f] if lab[g] >= 0]
            if near:
                new[f] = np.bincount(near).argmax()
        if (new == lab).all():
            new[new < 0] = G.FACE   # an island no view shows and nothing labelled touches
        lab = new
    return lab


def compare(breeds: list[str], out: Path) -> int:
    from PIL import Image
    colours = (np.array([G.COLOURS[k] for k in range(len(G.REGIONS))]) * 255).astype(np.uint8)
    rows = []
    for b in breeds:
        meta, maps = read_views(out / b)
        z = np.load(out / b / "votes.npz")
        m = mesh(head_obj(b, out))
        seg = votes_to_labels(m, z["share"], list(z["regions"]))
        np.save(out / b / "segmenter_labels.npy", seg)
        ref = step05_labels(b)
        scores = {}
        for k, name in enumerate(G.REGIONS):
            u = m.fa[(seg == k) | (ref == k)].sum()
            scores[name] = m.fa[(seg == k) & (ref == k)].sum() / u if u else float("nan")
        agree = m.fa[seg == ref].sum() / m.fa.sum()
        print(f"{b}: {agree:.1%} of the surface as step 05; IoU " + "  ".join(
            f"{n} {v:.2f}" for n, v in scores.items()), flush=True)
        rows.append({"breed_id": b, "agree": round(float(agree), 4),
                     "iou": {n: round(float(v), 4) for n, v in scores.items()}})
        tiles = []
        for v, f in zip(meta["views"], maps):
            im = read_png(out / b / v["image"])
            shaded = im[..., :3].copy()
            shaded[im[..., 3] < 128] = 255
            col = [shaded]
            for lab in (ref, seg):
                rgb = np.full(f.shape + (3,), 255, np.uint8)
                rgb[f >= 0] = colours[lab[f[f >= 0]]]
                col.append(rgb)
            tiles.append(np.concatenate(col, 0))
        Image.fromarray(np.concatenate(tiles, 1)).resize((len(tiles) * 160, 480)).save(out / b / "compare.png")
    if rows:
        (out / "compare.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    return 0


def fold_model(model: Path, k: int) -> Path:
    return model / "folds" / f"fold_{k}"


def fold_deal(data: Path, folds: int) -> dict[str, int]:
    """The fold of every hand-labelled head, dealt as face_segmenter.py train --folds deals them."""
    import segmenter_data as D
    return D.folds_of({p.stem for p in data.glob("*.npz") if D.by_hand(data, p.stem)}, folds)


def agreement(area: np.ndarray, lab: np.ndarray, truth: np.ndarray) -> dict:
    """How far lab agrees with truth, by area: the share of the surface given the same region, and each region's
    IoU (NaN where neither has it)."""
    iou = {}
    for k, name in enumerate(G.REGIONS):
        u = area[(lab == k) | (truth == k)].sum()
        iou[name] = round(float(area[(lab == k) & (truth == k)].sum() / u), 4) if u else float("nan")
    return {"agree": round(float(area[lab == truth].sum() / area.sum()), 4), "iou": iou}


def score(breeds: list[str], out: Path, shadow: Path | None, folder: Path = steps.FACE_REGIONS) -> int:
    """The segmenter's labels (its votes, OUT/<breed>/votes.npz) and, given a shadow step 05 run, the vote-based
    labels, each against the hand labels of every head painted or edited by hand (decision 173); never the other way
    round: the hand labels are the truth. OUT/eval/score.jsonl and summary.json."""
    rows = []
    for b in breeds:
        if not (folder / b / "regions.json").is_file() or edited_by_hand(b, folder) not in ("regions", "vertices"):
            continue
        truth = step05_labels(b, folder)
        m = mesh(head_obj(b, out, folder))
        row: dict = {"breed_id": b}
        if (out / b / "votes.npz").is_file():
            with np.load(out / b / "votes.npz") as z:
                row["segmenter"] = agreement(m.fa, votes_to_labels(m, z["share"], list(z["regions"])), truth)
        if shadow and (shadow / b / "regions.json").is_file():
            row["votes"] = agreement(m.fa, step05_labels(b, shadow), truth)
        rows.append(row)
    if not rows:
        print("no head painted or edited by hand to score against", flush=True)
        return 1
    summary = {"heads": len(rows)}
    for method in ("segmenter", "votes"):
        got = [r[method] for r in rows if method in r]
        if got:
            summary[method] = {
                "heads": len(got), "agree_median": round(float(np.median([g["agree"] for g in got])), 4),
                "iou_median": {k: round(float(np.nanmedian([g["iou"][k] for g in got])), 4)
                               if any(not np.isnan(g["iou"][k]) for g in got) else None for k in G.REGIONS},
                "worst": sorted(((g["agree"], r["breed_id"]) for r, g in zip([r for r in rows if method in r], got)))[:5]}
            s = summary[method]
            print(f"{method}: {s['heads']} heads, median {s['agree_median']:.1%} of the surface as painted; IoU median "
                  + "  ".join(f"{k} {v:.2f}" for k, v in s["iou_median"].items() if v is not None)
                  + "; furthest off: " + ", ".join(f"{b} {a:.0%}" for a, b in s["worst"]), flush=True)
    (out / "eval").mkdir(parents=True, exist_ok=True)
    (out / "eval" / "score.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    (out / "eval" / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    return 0


def face_areas(obj: Path) -> np.ndarray:
    """Every face's area, in the OBJ's order, read from the file."""
    return mesh(obj).fa


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=("render", "project", "check", "dataset", "train", "predict", "compare",
                                        "score"))
    ap.add_argument("--breed", action="append", default=[])
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--size", type=int, help="render: the views' size (512); dataset: the segmenter's (256)")
    ap.add_argument("--masks", type=Path)
    ap.add_argument("--model", type=Path, default=MODEL)
    ap.add_argument("--epochs", type=int, default=40)
    ap.add_argument("--max-minutes", type=float, default=60)
    ap.add_argument("--heads", help="train: comma-separated, these heads only (a smoke test)")
    ap.add_argument("--folds", type=int, default=0,
                    help="train, predict: cross-validation over the hand-labelled heads in this many folds (5)")
    ap.add_argument("--shadow", type=Path,
                    help="score: a step 05 run's folder made with --votes --ignore-edits, scored too")
    ap.add_argument("--colour", choices=("texture", "none"), default="texture",
                    help="train: show the segmenter the texture, or the shape only")
    args = ap.parse_args(argv)
    if args.command == "render":
        breeds = args.breed or sorted(p.name for p in SOURCE.iterdir() if (p / f"{p.name}__head.obj").exists())
        return render(breeds, args.out, args.size or 512)
    breeds = args.breed or sorted(p.parent.name for p in args.out.glob("*/views.json"))
    if args.command == "project":
        if not args.masks:
            ap.error("project needs --masks DIR")
        return project(breeds, args.out, args.masks)
    if args.command == "dataset":
        return dataset(breeds, args.out, args.size or 256)
    if args.command == "score":
        return score(breeds, args.out, args.shadow)
    if args.command == "train":
        unseen = unseen_fixes(breeds, args.out)
        if unseen:
            print(f"{len(unseen)} head(s) had their shape fixed after their views were rendered, so the views show the "
                  f"old shape: {', '.join(unseen)}; render them again (render --breed ...) for the segmenter to see "
                  "the fix", flush=True)
        old = stale(breeds, args.out)
        if old:
            print(f"the labels of {len(old)} head(s) changed since their samples were made: making them again", flush=True)
            dataset(old, args.out, args.size or 256)
        common = ["--data", str(args.out / "dataset"), "--config", str(TRAINING), "--epochs", str(args.epochs),
                  "--max-minutes", str(args.max_minutes), "--colour", args.colour,
                  *(["--heads", args.heads] if args.heads else [])]
        if not args.folds:
            return run_segmenter(["train", "--out", str(args.model), *common])
        for k in range(args.folds):
            print(f"fold {k + 1} of {args.folds}", flush=True)
            code = run_segmenter(["train", "--out", str(fold_model(args.model, k)), "--folds", str(args.folds),
                                  "--fold", str(k), *common])
            if code:
                return code
        return 0
    if args.command == "predict":
        masks = args.masks or args.out / "masks"
        if not args.folds:
            code = run_segmenter(["predict", "--data", str(args.out / "dataset"), "--model", str(args.model),
                                  "--masks", str(masks), *[a for b in breeds for a in ("--breed", b)]])
            return code or project(breeds, args.out, masks)
        deal = fold_deal(args.out / "dataset", args.folds)
        for k in range(args.folds):   # each head by the model that did not learn from it; one not by hand, fold 0's
            mine = [b for b in breeds if deal.get(b, 0) == k]
            if mine:
                code = run_segmenter(["predict", "--data", str(args.out / "dataset"), "--model",
                                      str(fold_model(args.model, k)), "--masks", str(masks),
                                      *[a for b in mine for a in ("--breed", b)]])
                if code:
                    return code
        return project(breeds, args.out, masks)
    if args.command == "compare":
        return compare(breeds, args.out)
    return check(breeds, args.out)


if __name__ == "__main__":
    raise SystemExit(main())
