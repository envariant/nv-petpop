#!/usr/bin/env python3
"""Render each conditioned head from a ring of views and take labels drawn on those images back onto its faces: the
plumbing for labelling face regions with an image segmenter (decision 166). A prototype, not yet a step.

    python scripts/heads/head_views.py render [--breed havanese ...] [--size 512]
    python scripts/heads/head_views.py project --masks DIR [--breed havanese ...]
    python scripts/heads/head_views.py check [--breed havanese ...]

render   Blender (pipelines/blender/render_head_views.py) renders every head in 04-conditioned/passed/ (or the --breed ones)
         from sixteen views and records the face each pixel shows: OUT/<breed>/view_NN.png, view_NN__faces.npy,
         views.json.
project  reads a segmenter's masks, DIR/<breed>/view_NN__<region>.png (one 8-bit grey image per view and region, the
         view's size, 255 = surely that region; any of the region names in head_face_regions.REGIONS, as many as the
         segmenter gives), and writes OUT/<breed>/votes.npz: regions (names), share (faces x regions: the mean mask
         value over every pixel, in every view, that shows the face; NaN where no view shows it) and pixels (how
         many pixels show each face). Faces are in the conditioned OBJ's order.
check    the round trip with no segmenter: masks drawn from step 05's own labels through the face maps, projected
         back. Every face a view shows must get its own label back, and the faces' silhouette must be the render's
         alpha; writes OUT/<breed>/check.png (each view beside step 05's labels as that view sees them) and prints
         the share of the surface no view shows.

OUT is var/imports/dog-heads/views/ (--out to change it).
"""
from __future__ import annotations

import argparse
import json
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
OUT = steps.WORK / "views"
SOURCE = steps.CONDITIONED / "passed"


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
    """Step 05's label of every face, in the conditioned OBJ's order (regions.json holds them in the grouped order)."""
    r = json.loads((folder / breed / "regions.json").read_text())
    lab = np.full(len(r["face_region"]), -1)
    lab[np.asarray(r["source_face"], int)] = r["face_region"]
    return lab


def read_views(folder: Path) -> tuple[dict, list[np.ndarray]]:
    meta = json.loads((folder / "views.json").read_text())
    return meta, [np.load(folder / v["faces"]) for v in meta["views"]]


def read_png(path: Path) -> np.ndarray:
    from PIL import Image
    return np.asarray(Image.open(path))


def render(breeds: list[str], out: Path, size: int) -> int:
    from condition_dog_heads import blender
    executable, env = blender()
    command = [str(executable), "--background", "--factory-startup", "--python-exit-code", "1", "--python",
               str(DRIVER), "--", "--out", str(out), "--size", str(size)]
    for b in breeds:
        command += ["--head", f"{b}={SOURCE / b / f'{b}__head.obj'}"]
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
        area = face_areas(SOURCE / b / f"{b}__head.obj")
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


def face_areas(obj: Path) -> np.ndarray:
    """Every face's area, in the OBJ's order, read from the file."""
    co, polys = [], []
    for ln in obj.read_text().splitlines():
        if ln.startswith("v "):
            co.append([float(t) for t in ln.split()[1:4]])
        elif ln.startswith("f "):
            polys.append([int(t.split("/")[0]) - 1 for t in ln.split()[1:]])
    co = np.array(co)
    out = np.empty(len(polys))
    for i, p in enumerate(polys):
        a, b = co[p], co[np.roll(p, -1)]
        out[i] = 0.5 * np.linalg.norm(np.cross(a, b).sum(0))
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=("render", "project", "check"))
    ap.add_argument("--breed", action="append", default=[])
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--size", type=int, default=512)
    ap.add_argument("--masks", type=Path)
    args = ap.parse_args(argv)
    if args.command == "render":
        breeds = args.breed or sorted(p.name for p in SOURCE.iterdir() if (p / f"{p.name}__head.obj").exists())
        return render(breeds, args.out, args.size)
    breeds = args.breed or sorted(p.parent.name for p in args.out.glob("*/views.json"))
    if args.command == "project":
        if not args.masks:
            ap.error("project needs --masks DIR")
        return project(breeds, args.out, args.masks)
    return check(breeds, args.out)


if __name__ == "__main__":
    raise SystemExit(main())
