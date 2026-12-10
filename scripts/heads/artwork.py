#!/usr/bin/env python3
"""Artwork drawn on the vector maps (decisions 190, 196): one description, every breed's mask.

An artwork is a JSON file (data/artwork/<name>.json) of features placed by the vector map's nodes, so that it lands
in the same place on every breed whatever its shape (node k of a region means the same place on every breed, node 0
an anatomical point, decision 189). Each artwork colours one of the map's regions, named in "colours" (or "face", the
face round them, for a blaze): the brows, the ears, the ear tips, patches round the eyes, the muzzle, the crest. It is
a colouring option for that region, not a mark of its own: nothing floats free of the region it belongs to
(decision 193). "default_colour" (#RRGGBB) is the colour a kit starts it in (decision 194), and the previews'.
    {"name": "blaze", "colours": "face", "default_colour": "#FAFAF5", "features": [
        {"kind": "band", "through": [["island", 0], ["muzzle", 0, 0.7], ["muzzle", 0], ["nose", 0]],
         "width": [0.05, 0.07, 0.08, 0.08]},
        {"kind": "region", "region": "muzzle", "grow": 0.01}]}
The eyes and nose are layers of their own over every marking (the kit painter), so an artwork never cuts them out.
An anchor is [region, node] or [region, node, out]: the region's spline at that node (a fractional node lies on the
spline between two), moved out from it (in, if negative) by `out` times the region's size (the square root of its
area), so an offset is the same share of a small region as of a large one. A paired region (ears, eyes, brows) is the
left one; "R" after the node ([region, node, "R", out]) takes the right one, its mirror (on a central region, the
mirror of a point on its left side). The island's own nodes are
"island" (64, node 0 at the top; size 1). A landmark stands for a node: ["ears", "tip"] is the ear's tip.
What node 0 is: muzzle, nose and crest: the top of the axis (node N / 2 the bottom), down the left first; eyes: the
inner corner; brows: the inner end; ears: the corner of the ear's base nearest the eye (an ear's outline in the
layout is its base, the tip in the middle); paired ones then run clockwise on the left (eyes: 2 below, 4 the outer
corner, 6 above). Landmarks on an outline stand for the node they fall on, which differs from breed to breed:
["muzzle", "nose_level"] (its side level with the nose), ["muzzle", "widest"], and with a node offset,
["muzzle", "nose_level+1", 0.2] (one node further down the side, then out by a fifth of the muzzle's size). Features, in order, each adding to the mask or cutting from it ("op": "cut"):
    region  a region's own shape, grown (or shrunk, negative) by "grow" (in the map's units); pairs both sides
    band    a stroke through its anchors (a spline through them), "width" one number or one per anchor (map units)
    shape   a closed shape through its anchors (a periodic spline)
    disc    a disc round "at", "radius" times the anchor region's size
"within": a region keeps a feature inside that region (both of a pair); "mirror": true adds a feature's mirror across
the axis (for a pair of patches). A feature anchored on a region a breed lacks (a crest) fails the breed, unless it
says "optional": true, when it is left out. Everything is kept inside the island.

Any of a feature's numbers (grow, width, radius, an anchor's out) may be {"min": a, "max": b}, a + size * (b - a): the
artwork's size slider, 0 to 1, its "size": {"default": ...} where a kit starts it (decision 196). The drawing itself
is packages/library/python/petpop_library/artwork.py, which the kiosk's packages/scene/src/artwork.ts follows bit for
bit, so the mask the customer sees is the mask that prints; this is the batch over the breeds and the previews.

    python scripts/heads/artwork.py data/artwork/blaze.json [--breed beagle ...] [--px 2048] [--size 0.5]

Reads step 07 (var/imports/dog-heads/07-vector-map/): each breed's vector_map.json and remapped texture. Writes
var/imports/dog-heads/artwork/<name>/: <breed>__<name>.png (the mask, white where the artwork is, on the breed's step
07 UVs), <breed>__preview.png (the texture with the artwork tinted over it), and contact sheets.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import steps  # noqa: E402
import vector_maps as V  # noqa: E402

sys.path.insert(0, str(steps.ROOT / "packages" / "library" / "python"))
from petpop_library import artwork as AW  # noqa: E402

COLOURABLE = (*V.ORDER, "face")   # what an artwork's "colours" may name
OUT = steps.WORK / "artwork"


def render(vm: dict[str, Any], art: dict[str, Any], px: int = 2048, size: float | None = None) -> np.ndarray:
    """The artwork's mask on the breed's step 07 UVs, 0 to 255 (row 0 at v = 1), at this size (its default if None)."""
    if art.get("colours", "face") not in COLOURABLE:
        raise ValueError(f"an artwork colours one of {', '.join(COLOURABLE)}, not {art['colours']!r}")
    return AW.mask(vm, art, px, size)


def preview(texture, mask: np.ndarray, colour=(255, 255, 255), strength: float = 0.85):
    from PIL import Image
    t = np.asarray(texture.convert("RGB").resize(mask.shape[::-1]), float)
    a = mask[..., None] / 255.0 * strength
    return Image.fromarray((t * (1 - a) + np.array(colour, float) * a).astype(np.uint8))


def main(argv: list[str] | None = None) -> int:
    from PIL import Image
    import sheets
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("artwork", type=Path)
    ap.add_argument("--breed", action="append", default=[])
    ap.add_argument("--source", type=Path, default=steps.VECTOR_MAPPED)
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--px", type=int, default=2048)
    ap.add_argument("--size", type=float, default=None, help="the size slider, 0 to 1 (default: the artwork's)")
    args = ap.parse_args(argv)
    art = json.loads(args.artwork.read_text())
    name = art.get("name") or args.artwork.stem
    breeds = args.breed or sorted(d.name for d in args.source.iterdir()
                                  if (d / "remap.json").is_file()
                                  and json.loads((d / "remap.json").read_text()).get("status") == "mapped")
    out = args.out / name
    results = []
    colour = tuple(int(art.get("default_colour", "#FFFFFF")[i:i + 2], 16) for i in (1, 3, 5))
    for b in breeds:
        vm = json.loads((args.source / b / "vector_map.json").read_text())
        r: dict[str, Any] = {"breed_id": b}
        try:
            mask = render(vm, art, args.px, args.size)
            (out / b).mkdir(parents=True, exist_ok=True)
            Image.fromarray(mask).save(out / b / f"{b}__{name}.png")
            tex = Image.open(args.source / b / f"{b}__head_basecolor.png")
            preview(tex, mask, colour).resize((600, 600)).save(out / b / f"{b}__preview.png")
            r.update(status="drawn", share=round(float(mask.mean()) / 255, 4))
        except (KeyError, ValueError) as exc:
            r.update(status="failed", error=str(exc))
        results.append(r)
        print(f"{b}: {r['status']}" + (f" ({r['share']:.1%} of the square)" if r["status"] == "drawn" else f": {r['error']}"))
    pages = sheets.write(out, results, ("preview",), name, lambda r: f"{r['share']:.1%} of the square", "drawn")
    print(f"{sum(r['status'] == 'drawn' for r in results)} of {len(results)} drawn; {len(pages)} contact sheets in {out / 'contact'}")
    return 0 if all(r["status"] == "drawn" for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
