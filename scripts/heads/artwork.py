#!/usr/bin/env python3
"""Artwork drawn on the vector maps (decision 190): one description, every breed's mask.

An artwork is a JSON file (data/artwork/<name>.json) of features placed by the vector map's nodes, so that it lands
in the same place on every breed whatever its shape (node k of a region means the same place on every breed, node 0
an anatomical point, decision 189). Each artwork colours one of the map's regions, named in "colours" (or "face", the
face round them, for a blaze): the brows, the ears, the ear tips, patches round the eyes, the muzzle, the crest. It is
a colouring option for that region, not a mark of its own: nothing floats free of the region it belongs to
(decision 193). "default_colour" (#RRGGBB) is the colour a kit starts it in (decision 194), and the previews'.
    {"name": "blaze", "colours": "face", "default_colour": "#FAFAF5", "features": [
        {"kind": "band", "through": [["island", 0], ["muzzle", 0, 0.7], ["muzzle", 0], ["nose", 0]],
         "width": [0.05, 0.07, 0.08, 0.08]},
        {"kind": "region", "region": "muzzle", "grow": 0.01},
        {"kind": "region", "region": "nose", "op": "cut"}]}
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

    python scripts/heads/artwork.py data/artwork/blaze.json [--breed beagle ...] [--size 2048]

Reads step 07 (var/imports/dog-heads/07-vector-map/): each breed's vector_map.json and remapped texture. Writes
var/imports/dog-heads/artwork/<name>/: <breed>__<name>.png (the mask, white where the artwork is, on the breed's step
07 UVs), <breed>__preview.png (the texture with the artwork tinted over it), and contact sheets.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

import numpy as np
from scipy import ndimage
from scipy.interpolate import CubicSpline

sys.path.insert(0, str(Path(__file__).resolve().parent))
import steps  # noqa: E402
import uv_remap as U  # noqa: E402
import vector_maps as V  # noqa: E402

KINDS = ("region", "band", "shape", "disc")
COLOURABLE = (*V.ORDER, "face")   # what an artwork's "colours" may name
LANDMARKS = {("ears", "tip"): "ears_tip"}   # points inside a region; those on an outline are the map's landmark_nodes
OUT = steps.WORK / "artwork"


def spline_at(nodes: np.ndarray, t: float) -> tuple[np.ndarray, np.ndarray]:
    """A closed spline through the nodes (periodic, by node index) at node t (fractional between nodes): the point,
    and the unit normal pointing out of the shape."""
    k = len(nodes)
    sp = CubicSpline(np.arange(k + 1), np.vstack([nodes, nodes[:1]]), bc_type="periodic")
    d = sp(t % k, 1)
    d = d / max(float(np.linalg.norm(d)), 1e-12)
    clockwise = V.signed_area(np.vstack([nodes, nodes[:1]])) < 0
    return sp(t % k), (np.array([-d[1], d[0]]) if clockwise else np.array([d[1], -d[0]]))


def nodes_of(vm: dict[str, Any], region: str) -> np.ndarray:
    if region == "island":
        return np.array(vm["island_nodes"])
    if region not in vm["regions"]:
        raise KeyError(f"no {region} in {vm['breed']}'s map")
    return np.array(vm["regions"][region])


def size_of(vm: dict[str, Any], region: str) -> float:
    """A region's size: the square root of its area (one side of a pair)."""
    n = nodes_of(vm, region)
    return float(np.sqrt(abs(V.signed_area(np.vstack([n, n[:1]])))))


def landmark_node(vm: dict[str, Any], region: str, name: str) -> float:
    """A landmark on a region's outline as its fractional node number: "nose_level", or with an offset in nodes,
    "nose_level+1.5" or "nose_level-1"."""
    m = re.fullmatch(r"\s*([a-z_]+)\s*(?:([+-])\s*([0-9.]+))?\s*", name)
    marks = vm["landmark_nodes"][region]
    if not m or m.group(1) not in marks:
        raise ValueError(f"no landmark {name!r} on {region}; there are {sorted(marks)}")
    k = marks[m.group(1)]
    if m.group(2):
        k += float(m.group(3)) * (1 if m.group(2) == "+" else -1)
    return k


def anchor(vm: dict[str, Any], a: list) -> np.ndarray:
    """An anchor's place in the map's frame."""
    if not isinstance(a, (list, tuple)) or len(a) < 2:
        raise ValueError(f"an anchor is [region, node] or [region, node, out], not {a!r}")
    region, node, rest = a[0], a[1], list(a[2:])
    side = 1.0
    if rest and rest[0] in ("L", "R"):
        side = -1.0 if rest.pop(0) == "R" else 1.0
    if len(rest) > 1:
        raise ValueError(f"an anchor is [region, node] or [region, node, out], not {a!r}")
    flip = np.array([side, 1.0])   # "R": the mirror (a pair's right one; on a central region, its right side)
    if isinstance(node, str) and region in vm.get("landmark_nodes", {}):
        node = landmark_node(vm, region, node)
    elif isinstance(node, str) and LANDMARKS.get((region, node)) is None and region not in vm["regions"]:
        raise KeyError(f"no {region} in {vm['breed']}'s map")
    if isinstance(node, str):
        key = LANDMARKS.get((region, node))
        if key is None:
            raise ValueError(f"no landmark {node!r} on {region}; there are {sorted(LANDMARKS)}")
        if rest:
            raise ValueError(f"a landmark has no outward direction: {a!r}")
        if key not in vm.get("landmarks", {}):
            raise KeyError(f"no {region} in {vm['breed']}'s map")
        return np.array(vm["landmarks"][key]) * flip
    p, nrm = spline_at(nodes_of(vm, region), float(node))
    out = float(rest[0]) if rest else 0.0
    return (p + out * size_of(vm, region) * nrm) * flip


def open_curve(points: np.ndarray, per: int = 24) -> np.ndarray:
    """A smooth open curve through the points (a spline by chord length)."""
    if len(points) == 2:
        return np.linspace(points[0], points[1], per)
    d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(points, axis=0), axis=1))]
    sp = CubicSpline(d, points, bc_type="natural")
    return sp(np.linspace(0, d[-1], per * (len(points) - 1) + 1))


def band(points: np.ndarray, width) -> np.ndarray:
    """A stroke round the open curve through the points, its width given at each point (or one for all)."""
    c = open_curve(points)
    w = np.full(len(points), float(width)) if np.ndim(width) == 0 else np.asarray(width, float)
    if len(w) != len(points):
        raise ValueError(f"a band's width is one number or one per anchor ({len(points)}), not {len(w)}")
    d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(points, axis=0), axis=1))]
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(c, axis=0), axis=1))]
    ww = np.interp(s / s[-1] * d[-1], d, w) / 2
    tan = np.gradient(c, axis=0)
    nrm = np.c_[-tan[:, 1], tan[:, 0]] / np.maximum(np.linalg.norm(tan, axis=1), 1e-12)[:, None]
    return np.vstack([c + nrm * ww[:, None], (c - nrm * ww[:, None])[::-1]])


class Canvas:
    """The breed's texture square: map coordinates to pixels, as step 07 lays them out."""

    def __init__(self, size: int):
        self.size = size

    def px(self, p: np.ndarray) -> list[tuple[float, float]]:
        uv = 0.5 + np.asarray(p) / (2 * U.EXT) * (1 - 2 * U.MARGIN)
        return [(u * self.size, (1 - v) * self.size) for u, v in uv]

    def fill(self, outline: np.ndarray) -> np.ndarray:
        from PIL import Image, ImageDraw
        img = Image.new("L", (self.size, self.size), 0)
        ImageDraw.Draw(img).polygon(self.px(outline), fill=255)
        return np.asarray(img) > 0

    def units(self, d: float) -> float:
        """A distance in the map's frame, in pixels."""
        return d / (2 * U.EXT) * (1 - 2 * U.MARGIN) * self.size


def grow(mask: np.ndarray, px: float) -> np.ndarray:
    if abs(px) < 0.5:
        return mask
    if px > 0:
        return ndimage.distance_transform_edt(~mask) <= px
    return ndimage.distance_transform_edt(mask) > -px


def region_mask(vm: dict[str, Any], r: str, cv: Canvas) -> np.ndarray:
    """A region's shape (both of a pair); nothing for a region the breed lacks."""
    if r not in vm["regions"]:
        return np.zeros((cv.size, cv.size), bool)
    dense = V.curve(np.array(vm["regions"][r]))
    m = cv.fill(dense)
    if r in V.PAIRED:
        m |= cv.fill(dense * [-1, 1])
    return m


def feature_mask(vm: dict[str, Any], f: dict[str, Any], cv: Canvas) -> np.ndarray:
    kind = f.get("kind")
    if kind not in KINDS:
        raise ValueError(f"a feature's kind is one of {', '.join(KINDS)}, not {kind!r}")
    if kind == "region":
        if f["region"] not in vm["regions"]:
            raise KeyError(f"no {f['region']} in {vm['breed']}'s map")
        m = grow(region_mask(vm, f["region"], cv), cv.units(float(f.get("grow", 0.0))))
    elif kind == "disc":
        c = anchor(vm, f["at"])
        r = float(f["radius"]) * size_of(vm, f["at"][0])
        t = np.linspace(0, 2 * np.pi, 96, endpoint=False)
        m = cv.fill(c + r * np.c_[np.cos(t), np.sin(t)])
    else:
        pts = np.array([anchor(vm, a) for a in f["through"]])
        if kind == "band":
            m = cv.fill(band(pts, f.get("width", 0.03)))
        else:
            m = cv.fill(V.curve(pts) if len(pts) >= 3 else pts)
    if f.get("mirror"):
        m |= np.fliplr(m)   # the texture's axis is its middle column (u = 0.5)
    if f.get("within"):
        m &= region_mask(vm, f["within"], cv)
    return m


def render(vm: dict[str, Any], art: dict[str, Any], size: int = 2048) -> np.ndarray:
    """The artwork's mask on the breed's step 07 UVs: True where it is."""
    if art.get("colours", "face") not in COLOURABLE:
        raise ValueError(f"an artwork colours one of {', '.join(COLOURABLE)}, not {art['colours']!r}")
    cv = Canvas(size)
    out = np.zeros((size, size), bool)
    for f in art["features"]:
        try:
            m = feature_mask(vm, f, cv)
        except KeyError:
            if not f.get("optional"):   # an anchor on a region the breed lacks
                raise
            continue
        out = (out & ~m) if f.get("op") == "cut" else (out | m)
    return out & cv.fill(V.superellipse(vm["island"], 400))


def preview(texture, mask: np.ndarray, colour=(255, 255, 255), strength: float = 0.85):
    from PIL import Image
    t = np.asarray(texture.convert("RGB").resize(mask.shape[::-1]), float)
    a = mask[..., None] * strength
    return Image.fromarray((t * (1 - a) + np.array(colour, float) * a).astype(np.uint8))


def main(argv: list[str] | None = None) -> int:
    from PIL import Image
    import sheets
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("artwork", type=Path)
    ap.add_argument("--breed", action="append", default=[])
    ap.add_argument("--source", type=Path, default=steps.VECTOR_MAPPED)
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--size", type=int, default=2048)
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
            mask = render(vm, art, args.size)
            (out / b).mkdir(parents=True, exist_ok=True)
            Image.fromarray(mask.astype(np.uint8) * 255).save(out / b / f"{b}__{name}.png")
            tex = Image.open(args.source / b / f"{b}__head_basecolor.png")
            preview(tex, mask, colour).resize((600, 600)).save(out / b / f"{b}__preview.png")
            r.update(status="drawn", share=round(float(mask.mean()), 4))
        except (KeyError, ValueError) as exc:
            r.update(status="failed", error=str(exc))
        results.append(r)
        print(f"{b}: {r['status']}" + (f" ({r['share']:.1%} of the square)" if r["status"] == "drawn" else f": {r['error']}"))
    pages = sheets.write(out, results, ("preview",), name, lambda r: f"{r['share']:.1%} of the square", "drawn")
    print(f"{sum(r['status'] == 'drawn' for r in results)} of {len(results)} drawn; {len(pages)} contact sheets in {out / 'contact'}")
    return 0 if all(r["status"] == "drawn" for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
