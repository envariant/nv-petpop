#!/usr/bin/env python3
"""Derive each generated dog head's colour regions and make them its masks and default texture (decision 151).

    python scripts/derive_head_regions.py                       # detect, write masks, report and review page
    python scripts/derive_head_regions.py --breed beagle        # one or more breeds
    python scripts/derive_head_regions.py --apply               # also upload the masks and set the kits' textures

Reads the supplied ZIPs (never changed) with the same safety checks as the head import, turns each head into the kit
frame with its orientation override, detects its regions (petpop_library.head_regions) and writes, under
var/imports/dog-heads/regions/: <uv_layout>__<name>.png per mask, regions.json and review.html (the texture, the masks
and the head painted with its default colours, front view). --apply uploads the masks through Studio's part library,
removes region masks a breed no longer has, and sets the kit's default texture; a committed kit is left alone.
"""
from __future__ import annotations

import argparse
import html
import io
import json
import re
import sys
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "heads"))
import import_dog_heads as I  # noqa: E402  (puts the packages on sys.path)

from petpop_library import head_regions as H  # noqa: E402
from petpop_library import parts as P  # noqa: E402

OUT = I.WORK / "regions"
REGION_MASKS = (H.PATTERN, f"{H.PATTERN}_c", H.EYE, H.NOSE)
MAP_KD = re.compile(r"^\s*map_Kd\s+(.+?)\s*$", re.I | re.M)


def palette_names() -> dict[str, str]:
    vocab = json.loads((ROOT / "data" / "schema" / "vocab.json").read_text())
    return {k: v["hex"] for k, v in vocab["palette"].items()}


def load_head(path: Path, breed: str) -> H.Head:
    """The head in the kit frame (its orientation override applied) with its base-colour texture."""
    with zipfile.ZipFile(path) as z:
        files = I._safe_files(z)
    by_base = {PurePosixPath(n).name.casefold(): d for n, d in files.items()}
    objs = [n for n in files if n.lower().endswith(".obj")]
    if len(objs) != 1:
        raise I.ArchiveError(f"{path.name}: expected one OBJ, found {len(objs)}")
    mtls = [d.decode("utf-8", "replace") for n, d in files.items() if n.lower().endswith(".mtl")]
    refs = [m.group(1).split()[-1] for text in mtls for m in MAP_KD.finditer(text)]
    tex = next((by_base[PurePosixPath(r.replace("\\", "/")).name.casefold()] for r in refs
                if PurePosixPath(r.replace("\\", "/")).name.casefold() in by_base), None)
    if tex is None:  # an unresolved Tripo alias: the importer's normalised archive names it by role
        canonical = dict(I.normalise_archive(path)["files"])
        tex = next((d for n, d in canonical.items() if n.startswith(f"{breed}__head_basecolor.")), None)
        if tex is None:
            raise I.ArchiveError(f"{path.name}: no base-colour texture")
    v, vt, faces = H.parse_obj(files[objs[0]].decode("utf-8", "replace"))
    pre, _ = I.orientation_pre(breed)
    if pre is not None:
        v = v @ pre[:3, :3].T
    texture = np.asarray(Image.open(io.BytesIO(tex)).convert("RGB"))
    return H.Head(v=v, vt=vt, faces=faces, texture=texture)


def _painted(texture: dict[str, Any], masks: dict[str, np.ndarray], size: int) -> np.ndarray:
    """The head's UV image painted as the kit painter would with its default colours (eyes brown, nose black)."""
    def rgb(h: str) -> np.ndarray:
        return np.array([int(h[i:i + 2], 16) for i in (1, 3, 5)], float)

    img = np.empty((size, size, 3))
    img[:] = rgb(texture["base"]["hex"])
    b = texture.get("secondary") or texture["base"]
    c = texture.get("tertiary") or b
    for name, colour in ((H.PATTERN, b["hex"]), (f"{H.PATTERN}_c", c["hex"]), (H.EYE, "#3B2412"), (H.NOSE, "#1E1B1A")):
        if name in masks:
            a = np.asarray(Image.fromarray(masks[name]).resize((size, size), Image.BILINEAR), float)[..., None] / 255
            img = img * (1 - a) + rgb(colour) * a
    return img.astype(np.uint8)


def front_view(head: H.Head, uv_image: np.ndarray, px: int = 320) -> Image.Image:
    """Faces drawn back to front from the front (+Z), each in the colour under its UV centre."""
    v = head.v - (head.v.min(0) + head.v.max(0)) / 2
    v = v / max(float(np.ptp(v, 0).max()), 1e-9)
    tri = v[head.faces[:, :, 0]]
    uv = head.vt[head.faces[:, :, 1]].mean(1)
    h, w = uv_image.shape[:2]
    col = uv_image[np.clip(((1 - uv[:, 1]) * h).astype(int), 0, h - 1), np.clip((uv[:, 0] * w).astype(int), 0, w - 1)]
    nz = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])[:, 2]
    shade = 0.55 + 0.45 * np.clip(nz / (np.abs(nz).max() + 1e-12) * 4, 0, 1)
    canvas = Image.new("RGB", (px, px), "white")
    draw = ImageDraw.Draw(canvas)
    for f in np.argsort(tri[:, :, 2].mean(1)):
        pts = [(px / 2 - x * px * 0.92, px / 2 - y * px * 0.92) for x, y in tri[f][:, :2]]  # +X is the pet's left
        draw.polygon(pts, fill=tuple(int(x) for x in col[f] * shade[f]))
    return canvas


def derive(source: Path, out: Path, selected: set[str]) -> dict[str, Any]:
    breeds = sorted(I.expected_breeds())
    unknown = sorted(selected - set(breeds))
    if unknown:
        raise I.ArchiveError(f"not dog breeds with a head: {unknown}")
    names = palette_names()
    (out / "masks").mkdir(parents=True, exist_ok=True)
    (out / "review").mkdir(parents=True, exist_ok=True)
    rows = []
    for i, breed in enumerate(b for b in breeds if not selected or b in selected):
        path = source / f"{breed}__head.zip"
        row: dict[str, Any] = {"breed_id": breed, "uv_layout": P.uv_layout("dog", breed, "head")}
        try:
            head = load_head(path, breed)
            regions = H.detect(head)
            made = H.masks(head, regions)
            tex = H.texture(regions, names)
        except (I.ArchiveError, ValueError, OSError) as exc:
            row["error"] = str(exc)
            rows.append(row)
            print(f"[{i + 1}] {breed}: ERROR {exc}", flush=True)
            continue
        for stale in (out / "masks").glob(f"{row['uv_layout']}__*.png"):
            stale.unlink()
        files = {}
        for name, mask in made.items():
            target = out / "masks" / f"{row['uv_layout']}__{name}.png"
            Image.fromarray(mask, "L").save(target, optimize=True)
            files[name] = target.name
        uv_image = _painted(tex, made, 512)
        thumb = Image.fromarray(head.texture).resize((256, 256), Image.BOX)
        thumb.save(out / "review" / f"{breed}__texture.png")
        Image.fromarray(uv_image).resize((256, 256), Image.BOX).save(out / "review" / f"{breed}__painted_uv.png")
        front_view(head, uv_image).save(out / "review" / f"{breed}__front.png")
        row.update({"colours": regions.colours, "fractions": regions.fractions, "masks": files, "texture": tex,
                    "eyes": bool(len(regions.eye_faces)), "nose": bool(len(regions.nose_faces)), "notes": regions.notes})
        rows.append(row)
        print(f"[{i + 1}] {breed}: {len(regions.colours)} colours {regions.colours}, eyes {row['eyes']}, nose {row['nose']}",
              flush=True)
    previous = out / "regions.json"
    if selected and previous.exists():  # a partial run updates its breeds in the full report
        kept = {r["breed_id"]: r for r in json.loads(previous.read_text())["rows"]}
        kept.update({r["breed_id"]: r for r in rows})
        rows = [kept[b] for b in sorted(kept)]
    ok = [r for r in rows if "error" not in r]
    summary = {"heads": len(rows), "errors": len(rows) - len(ok),
               "colours": {str(k): sum(len(r["colours"]) == k for r in ok) for k in (1, 2, 3)},
               "with_eyes": sum(r["eyes"] for r in ok), "with_nose": sum(r["nose"] for r in ok)}
    report = {"summary": summary, "rows": rows}
    (out / "regions.json").write_text(json.dumps(report, indent=2) + "\n")
    write_review(out, rows)
    return report


def write_review(out: Path, rows: list[dict[str, Any]]) -> None:
    cells = []
    for r in rows:
        name = html.escape(r["breed_id"])
        if "error" in r:
            cells.append(f"<section><h2>{name}</h2><p class=err>{html.escape(r['error'])}</p></section>")
            continue
        swatches = "".join(f"<span class=sw style='background:{c}'></span>{html.escape(c)} ({f:.0%}) "
                           for c, f in zip(r["colours"], r["fractions"]))
        flags = f"eyes {'yes' if r['eyes'] else '<b>no</b>'}, nose {'yes' if r['nose'] else '<b>no</b>'}"
        imgs = "".join(f"<img src='review/{name}__{k}.png' alt='{name} {k}'>" for k in ("front", "texture", "painted_uv"))
        cells.append(f"<section><h2>{name}</h2><div>{imgs}</div><p>{swatches}</p><p>{flags}</p></section>")
    page = ("<!doctype html><meta charset=utf-8><title>Head colour regions</title><style>body{font:14px system-ui;"
            "margin:24px}section{display:inline-block;vertical-align:top;margin:0 16px 24px 0}img{height:160px;"
            "margin-right:4px;border:1px solid #ddd}.sw{display:inline-block;width:14px;height:14px;vertical-align:"
            "middle;margin:0 4px;border:1px solid #999}.err{color:#b00}</style><h1>Head colour regions (decision 151)"
            "</h1><p>Front view painted with the default colours (eyes brown, nose black), the generated texture, and "
            "the painted UV image. A head without eyes or nose offers no colour for them until a mask is added.</p>"
            + "".join(cells))
    (out / "review.html").write_text(page)


def apply(out: Path, report: dict[str, Any]) -> dict[str, Any]:
    from backend.api import models as m
    from backend.api.db import KitRow, MaskRow
    from sqlalchemy import select

    _, lib = I._library()
    done, skipped = [], []
    for r in report["rows"]:
        if "error" in r:
            continue
        breed, layout = r["breed_id"], r["uv_layout"]
        with lib.db() as db:
            kit = db.get(KitRow, ("dog", breed))
            if kit is not None and kit.committed_key:
                skipped.append({"breed_id": breed, "reason": f"kit version {kit.version} is committed"})
                continue
            stale = [row for row in db.scalars(select(MaskRow).where(MaskRow.species == "dog", MaskRow.uv_layout == layout))
                     if row.name in REGION_MASKS and row.name not in r["masks"]]
            for row in stale:
                db.delete(row)
            db.commit()
        files = [(name, (out / "masks" / name).read_bytes()) for name in r["masks"].values()]
        result = lib.upload("dog", files, "derive_head_regions", breed_id=breed)
        if result.skipped:
            raise RuntimeError(f"{breed}: masks refused: {result.skipped}")
        lib.setup("dog", breed, m.PartKitSetup(texture=m.BreedTexture.model_validate(r["texture"])))
        done.append(breed)
    return {"applied": len(done), "skipped": skipped}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source", type=Path, default=I.SOURCE)
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--breed", action="append", default=[])
    ap.add_argument("--apply", action="store_true", help="upload the masks and set the kits' default textures")
    args = ap.parse_args()
    report = derive(args.source, args.out, set(args.breed))
    print(json.dumps(report["summary"], indent=2))
    if args.apply:
        print(json.dumps(apply(args.out, report), indent=2))
    print(f"review: {args.out / 'review.html'}")


if __name__ == "__main__":
    main()
