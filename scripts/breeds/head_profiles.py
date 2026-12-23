"""Each breed's own head mesh seen from the side, traced to vector outlines, into data/breeds/dog_head_profiles.json.

    .venv/bin/python scripts/breeds/head_profiles.py [breed ...]

Reads var/imports/dog-heads/07-vector-map/<breed>/<breed>__head.obj (x across, y up, z toward the nose) and its
regions.json. Every face is projected onto the (z, y) plane and filled into a mask, the mask's outer contour traced
and simplified (to a quarter of a mesh unit): the whole head, the ears, the nose. The nearer eye is its circle.
Measures, in mesh units: the head's length (nose tip to the back of the skull above the eyes), its width without the
ears, so the sheets can scale each outline to the researched length.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from skimage.measure import approximate_polygon, find_contours

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "data/breeds/dog_head_profiles.json"
ROOT = REPO / "var/imports/dog-heads/07-vector-map"
PPU = 10.0           # raster pixels per mesh unit
TOL = 0.25           # simplification tolerance, mesh units


def read_obj(path: Path):
    vs, fs = [], []
    with path.open() as f:
        for line in f:
            if line.startswith("v "):
                vs.append([float(t) for t in line.split()[1:4]])
            elif line.startswith("f "):
                fs.append([int(t.split("/")[0]) - 1 for t in line.split()[1:]])
    return np.asarray(vs), fs


def outlines(P, faces, keep, lo, n=1):
    """The outer contours of the faces in keep, projected to P (N x 2), as lists of (z, y), largest first."""
    w, h = (np.ceil((P.max(0) - lo) * PPU) + 6).astype(int)
    im = Image.new("L", (int(w), int(h)), 0)
    d = ImageDraw.Draw(im)
    for i in keep:
        q = (P[faces[i]] - lo) * PPU + 3
        d.polygon([tuple(p) for p in q], fill=255)
    mask = np.asarray(im) > 127
    cs = sorted(find_contours(np.pad(mask, 1).astype(float), 0.5), key=len, reverse=True)
    out = []
    for c in cs[:n]:
        if len(c) < 12:
            continue
        c = approximate_polygon(c, TOL * PPU)
        xy = (c[:, ::-1] - 1 - 3) / PPU + lo          # (row, col) -> (col, row) -> units
        out.append([[round(float(a), 3), round(float(b), 3)] for a, b in xy])
    return out


def one(bid: str) -> dict:
    obj = ROOT / bid / f"{bid}__head.obj"
    reg = json.loads((ROOT / bid / "regions.json").read_text())
    V, F = read_obj(obj)
    names = reg["regions"]
    fr = np.asarray(reg["face_region"])
    assert len(fr) == len(F), (bid, len(fr), len(F))
    P = V[:, [2, 1]]                                    # side view: z forward, y up
    lo = P.min(0)
    ear, nose = names.index("ears"), names.index("nose")
    all_f = range(len(F))
    head = [i for i in all_f if fr[i] != ear]
    ec = reg["eye_circle"]
    eye_y = ec["centre_R"][1]
    hv = np.unique(np.concatenate([F[i] for i in head]))
    above = hv[V[hv, 1] > eye_y]
    tip = reg["landmarks"]["nose_tip"]
    return {
        "outline": outlines(P, F, all_f, lo)[0],
        "ears": outlines(P, F, [i for i in all_f if fr[i] == ear], lo, n=4),
        "nose": outlines(P, F, [i for i in all_f if fr[i] == nose], lo, n=1),
        "eye": {"centre": [ec["centre_R"][2], ec["centre_R"][1]], "radius": ec["radius"]},
        "nose_tip": [tip[2], tip[1]],
        "length": round(float(tip[2] - V[above, 2].min()), 3),
        "width": round(float(np.ptp(V[hv, 0])), 3),
        "depth": round(float(np.ptp(V[hv, 1])), 3),
        "back": round(float(V[above, 2].min()), 3),
    }


ABOUT = ("Each head mesh (step 07) seen from the side, z forward and y up, in mesh units: outline (the whole head), "
         "ears, nose, the nearer eye's circle; length (nose tip to the back of the skull above the eyes), width "
         "(without the ears) and depth, so the sheets can scale an outline to the researched head length.")
ids = sys.argv[1:] or sorted(p.name for p in ROOT.iterdir() if (p / f"{p.name}__head.obj").exists())
doc = json.loads(OUT.read_text()) if OUT.exists() else {"version": "head-profiles-1", "about": ABOUT, "breeds": {}}
for b in ids:
    doc["breeds"][b] = one(b)
    print(b, doc["breeds"][b]["length"], doc["breeds"][b]["width"], len(doc["breeds"][b]["outline"]), "pts")
doc["breeds"] = dict(sorted(doc["breeds"].items()))
OUT.write_text(json.dumps(doc, separators=(",", ":")) + "\n")
