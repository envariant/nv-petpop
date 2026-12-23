"""Contact sheets of every breed to one scale, for judging the head scale against real dogs.

    .venv/bin/python scripts/breeds/profile_sheets.py [out_dir]     # default var/imports/breed-profiles/sheets

silhouettes-N.png: each breed's side-view silhouette (data/breeds/dog_side_profiles.json, traced from a photograph),
the ground at the bottom, in front of the shortest and the tallest breed in grey, and placed between them by its
size (the square root of its silhouette's area). Over its head, in orange, its own head mesh seen from the side
(data/breeds/dog_head_profiles.json) at the researched head length (data/breeds/dog_head_scale.json), its nose tip
on the silhouette's (the front-most point of its upper part): dark showing around the orange means the photographed
head is larger, orange past the silhouette that the scale's is.
heads-N.png: the head meshes alone, to one larger scale, the Labrador's (the scale's 1.00) in grey behind.
Both are numbered alphabetically by breed id, 36 to a sheet.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

REPO = Path(__file__).resolve().parents[2]
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else REPO / "var/imports/breed-profiles/sheets"
SS, COLS, ROWS = 3, 6, 6
BODY, HEAD, EAR, DARK, GHOST, GRID = "#3b4049", "#ff8a3d", "#c4621f", "#1d1f23", "#e4e6ea", "#eef0f3"

data = lambda name: json.loads((REPO / "data/breeds" / name).read_text())
breeds = {b["id"]: b for b in data("dog.json")["breeds"]}
scale = data("dog_head_scale.json")["breeds"]
heads = data("dog_head_profiles.json")["breeds"]
bodies = data("dog_side_profiles.json")["breeds"]
ids = sorted(scale)
font, small = ImageFont.load_default(size=13 * SS), ImageFont.load_default(size=11 * SS)


def name(bid: str) -> str:
    return breeds[bid].get("short_label") or breeds[bid]["label"]


def head_cm(bid: str) -> list[tuple[str, list]]:
    """The head mesh's outline, ears, nose and eye in cm: the back of the skull at x = 0, the eye at y = 0."""
    h, L = heads[bid], scale[bid]["head_cm"]["length"]
    k, ey = L / h["length"], h["eye"]["centre"][1]
    f = lambda poly: [((z - h["back"]) * k, (y - ey) * k) for z, y in poly]
    (cz, cy), r = h["eye"]["centre"], h["eye"]["radius"] * k
    ex, eyy = (cz - h["back"]) * k, (cy - ey) * k
    eye = [(ex + r * math.cos(t * math.pi / 12), eyy + r * math.sin(t * math.pi / 12)) for t in range(24)]
    return [(HEAD, f(h["outline"]))] + [(EAR, f(e)) for e in h["ears"]] + [(DARK, f(n)) for n in h["nose"]] + \
        [(DARK, eye)]


def bbox(polys) -> tuple[float, float, float, float]:
    xs = [x for _, p in polys for x, _ in p]
    ys = [y for _, p in polys for _, y in p]
    return min(xs), min(ys), max(xs), max(ys)


def area(poly) -> float:
    return abs(sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(poly, poly[1:] + poly[:1]))) / 2


def dog(bid: str) -> list[tuple[str, list]]:
    """The silhouette and, over its photographed head, the head mesh at the researched size."""
    b = bodies[bid]
    shapes = [(BODY, [tuple(p) for p in b["outline"]])]
    if bid in heads:
        # The mesh's nose tip on the silhouette's: the front-most point of its upper part (a dog seen side-on
        # holds its nose ahead of everything else).
        top = max(y for _, y in b["outline"])
        nx, ny = max((p for p in b["outline"] if p[1] > 0.45 * top), key=lambda p: p[0])
        h, k = heads[bid], scale[bid]["head_cm"]["length"] / heads[bid]["length"]
        tx, ty = (h["nose_tip"][0] - h["back"]) * k, (h["nose_tip"][1] - h["eye"]["centre"][1]) * k
        dx, dy = nx - tx, ny - ty
        shapes += [(c, [(x + dx, y + dy) for x, y in p]) for c, p in head_cm(bid)]
    return shapes


def sheet(tiles: list[Image.Image], path: Path) -> None:
    w, h = tiles[0].size
    rows = math.ceil(len(tiles) / COLS)
    im = Image.new("RGB", (COLS * w, rows * h), "white")
    d = ImageDraw.Draw(im)
    for i, t in enumerate(tiles):
        im.paste(t, ((i % COLS) * w, (i // COLS) * h))
    for c in range(1, COLS):
        d.line([(c * w, 0), (c * w, im.height)], fill="#d9dce1")
    for r in range(1, rows):
        d.line([(0, r * h), (im.width, r * h)], fill="#d9dce1")
    im.save(path)
    print(path)


def silhouettes() -> None:
    have = [b for b in ids if b in bodies]
    shapes = {b: dog(b) for b in have}
    size = {b: math.sqrt(area(bodies[b]["outline"])) for b in have}
    height = {b: bodies[b]["height_cm"] for b in have}
    big, tiny = max(height, key=height.get), min(height, key=height.get)    # the tallest and the shortest breed
    width = lambda b: bbox(shapes[b])[2] - bbox(shapes[b])[0]
    span = width(tiny) * 1.15 + width(big)
    span = max(span, max(width(b) for b in have))
    tall = max(bbox(s)[3] for s in shapes.values())
    TW, TH, LH = 460, 300, 54
    px = min((TW - 24) / span, (TH - 24) / tall)
    print(f"silhouettes: {px:.2f} px/cm; behind every dog {big} and {tiny}; {len(ids) - len(have)} without a photograph")
    left = (TW - span * px) / 2
    xs, xb = left + width(tiny) / 2 * px, left + (width(tiny) * 1.15 + width(big) / 2) * px

    def tile(n: int, bid: str) -> Image.Image:
        im = Image.new("RGB", (TW * SS, (TH + LH) * SS), "white")
        d = ImageDraw.Draw(im)
        gy = TH - 10
        for k in range(0, 200, 10):                              # a line every 10 cm, 50 cm stronger
            y = (gy - k * px) * SS
            if y < 0:
                break
            d.line([(0, y), (TW * SS, y)], fill=GRID if k % 50 else "#d9dce1", width=SS)
        d.text((4 * SS, (gy - 50 * px) * SS - 13 * SS), "50 cm", fill="#9aa0a8", font=small)

        def put(polys, at, colour=None):
            x0, _, x1, _ = bbox(polys)
            cx = at - (x0 + x1) / 2 * px
            for col, poly in polys:
                d.polygon([((cx + x * px) * SS, (gy - y * px) * SS) for x, y in poly], fill=colour or col)

        put(shapes[tiny][:1], xs, GHOST)
        put(shapes[big][:1], xb, GHOST)
        e = scale[bid]
        if bid in shapes:
            t = min(1.0, max(0.0, (size[bid] - size[tiny]) / (size[big] - size[tiny])))
            put(shapes[bid], xs + t * (xb - xs))
        else:
            d.text((TW / 2 * SS - 60 * SS, (gy - 40) * SS), "no side-view photograph", fill="#c00", font=small)
        d.line([(0, gy * SS), (TW * SS, gy * SS)], fill="#9aa0a8", width=SS)
        d.text((8 * SS, (TH + 4) * SS), f"{n}  {name(bid)}", fill=DARK, font=font)
        d.text((8 * SS, (TH + 22) * SS), f"head x{e['scale']:.2f}  (to body x{e['head_to_body']:.2f})",
               fill=EAR, font=small)
        src = bodies.get(bid, {}).get("source", {})
        d.text((8 * SS, (TH + 37) * SS), f"{e['inputs']['height_cm']:.0f} cm, {e['inputs']['weight_kg']:.0f} kg; "
               f"photo {src.get('licence', '-')}", fill="#6b717b", font=small)
        return im.resize((TW, TH + LH), Image.LANCZOS)

    tiles = [tile(i + 1, b) for i, b in enumerate(ids)]
    for s0 in range(0, len(tiles), COLS * ROWS):
        sheet(tiles[s0:s0 + COLS * ROWS], OUT / f"silhouettes-{s0 // (COLS * ROWS) + 1}.png")


def head_sheets() -> None:
    polys = {b: head_cm(b) for b in ids}
    x0 = min(bbox(p)[0] for p in polys.values())
    y0 = min(bbox(p)[1] for p in polys.values())
    x1 = max(bbox(p)[2] for p in polys.values())
    y1 = max(bbox(p)[3] for p in polys.values())
    TW, TH, LH = 300, 260, 40
    px = min((TW - 20) / (x1 - x0), (TH - 20) / (y1 - y0))
    print(f"heads: {px:.2f} px/cm")

    def tile(n: int, bid: str) -> Image.Image:
        im = Image.new("RGB", (TW * SS, (TH + LH) * SS), "white")
        d = ImageDraw.Draw(im)
        P = lambda x, y: ((10 + (x - x0) * px) * SS, (10 + (y1 - y) * px) * SS)
        for k in range(-40, 80, 5):                               # 5 cm; darker: the back of the skull, the eye line
            d.line([P(k, y0), P(k, y1)], fill="#f1f2f4" if k else "#dfe2e6", width=SS)
        for k in range(-40, 40, 5):
            d.line([P(x0, k), P(x1, k)], fill="#f1f2f4" if k else "#dfe2e6", width=SS)
        d.polygon([P(*p) for p in polys["labrador"][0][1]], fill=GHOST)
        for col, poly in polys[bid]:
            d.polygon([P(*p) for p in poly], fill=col)
        e = scale[bid]
        d.text((8 * SS, (TH + 2) * SS), f"{n}  {name(bid)}", fill=DARK, font=font)
        d.text((8 * SS, (TH + 20) * SS), f"x{e['scale']:.2f}; {e['head_cm']['length']:.0f} cm long", fill=EAR,
               font=small)
        return im.resize((TW, TH + LH), Image.LANCZOS)

    tiles = [tile(i + 1, b) for i, b in enumerate(ids)]
    for s0 in range(0, len(tiles), COLS * ROWS):
        sheet(tiles[s0:s0 + COLS * ROWS], OUT / f"heads-{s0 // (COLS * ROWS) + 1}.png")


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    head_sheets()
    silhouettes()
