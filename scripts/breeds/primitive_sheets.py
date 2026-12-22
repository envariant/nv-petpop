"""Contact sheets of every breed drawn in primitives (body_primitives.py), to one scale; and the check of each fit.

primitives-N.png: each breed in primitives, the ground at the bottom, in front of the shortest and the tallest breed
in grey and placed between them by its size; numbered alphabetically by breed id, 36 to a sheet.
check-N.png: each measured breed's primitives drawn as an outline over the silhouette it was measured from.
Both go to var/imports/breed-profiles/sheets/.
"""
from __future__ import annotations

import json
import math

from PIL import Image, ImageDraw, ImageFont

from body_primitives import OUT, SHEETS, data, shapes

SS, COLS, ROWS = 3, 6, 6
COLOUR = {"far": "#7a808a", "body": "#3b4049", "head": "#ff8a3d", "ear": "#c4621f", "dark": "#1d1f23"}
GHOST, GRID = "#e4e6ea", "#eef0f3"


def load():
    fitted = data("dog_body_proportions.json")["breeds"]
    heads = data("dog_head_profiles.json")["breeds"]
    scale = data("dog_head_scale.json")["breeds"]
    names = {b["id"]: b.get("short_label") or b["label"] for b in data("dog.json")["breeds"]}
    drawn = {b: shapes(b, fitted, heads, scale) for b in sorted(fitted)}
    return fitted, scale, names, drawn


def bbox(polys):
    xs = [x for _, p in polys for x, _ in p]
    ys = [y for _, p in polys for _, y in p]
    return min(xs), min(ys), max(xs), max(ys)


def area(polys) -> float:
    """The area the parts cover, roughly: rasterised at 2 px per cm."""
    x0, y0, x1, y1 = bbox(polys)
    im = Image.new("1", (int(x1 - x0) * 2 + 4, int(y1 - y0) * 2 + 4), 0)
    d = ImageDraw.Draw(im)
    for _, p in polys:
        d.polygon([((x - x0) * 2 + 2, (y - y0) * 2 + 2) for x, y in p], fill=1)
    return sum(im.getdata()) / 4


def save(tiles, path):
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


def sheets() -> None:
    fitted, scale, names, drawn = load()
    ids = sorted(fitted)
    size = {b: math.sqrt(area(drawn[b])) for b in ids}
    height = {b: fitted[b]["height_cm"] for b in ids}
    big, tiny = max(height, key=height.get), min(height, key=height.get)
    width = lambda b: bbox(drawn[b])[2] - bbox(drawn[b])[0]
    span = max(width(tiny) * 1.15 + width(big), max(width(b) for b in ids))
    tall = max(bbox(p)[3] for p in drawn.values())
    TW, TH, LH = 460, 300, 54
    px = min((TW - 24) / span, (TH - 24) / tall)
    left = (TW - span * px) / 2
    xs, xb = left + width(tiny) / 2 * px, left + (width(tiny) * 1.15 + width(big) / 2) * px
    font, small = ImageFont.load_default(size=13 * SS), ImageFont.load_default(size=11 * SS)
    print(f"primitives: {px:.2f} px/cm; behind every dog {big} and {tiny}")

    def tile(n: int, bid: str) -> Image.Image:
        im = Image.new("RGB", (TW * SS, (TH + LH) * SS), "white")
        d = ImageDraw.Draw(im)
        gy = TH - 10
        for k in range(0, 200, 10):
            y = (gy - k * px) * SS
            if y < 0:
                break
            d.line([(0, y), (TW * SS, y)], fill=GRID if k % 50 else "#d9dce1", width=SS)
        d.text((4 * SS, (gy - 50 * px) * SS - 13 * SS), "50 cm", fill="#9aa0a8", font=small)

        def put(polys, at, ghost=False):
            x0, _, x1, _ = bbox(polys)
            cx = at - (x0 + x1) / 2 * px
            for part, poly in polys:
                if ghost and part in ("far", "ear", "dark"):
                    continue
                d.polygon([((cx + x * px) * SS, (gy - y * px) * SS) for x, y in poly],
                          fill=GHOST if ghost else COLOUR[part])

        put(drawn[tiny], xs, ghost=True)
        put(drawn[big], xb, ghost=True)
        t = min(1.0, max(0.0, (size[bid] - size[tiny]) / (size[big] - size[tiny])))
        put(drawn[bid], xs + t * (xb - xs))
        d.line([(0, gy * SS), (TW * SS, gy * SS)], fill="#9aa0a8", width=SS)
        f, e = fitted[bid], scale[bid]
        d.text((8 * SS, (TH + 4) * SS), f"{n}  {names[bid]}", fill="#1d1f23", font=font)
        d.text((8 * SS, (TH + 22) * SS), f"head x{e['scale']:.2f}  (to body x{e['head_to_body']:.2f})",
               fill="#c4621f", font=small)
        d.text((8 * SS, (TH + 37) * SS),
               f"{f['height_cm']:.0f} cm, {e['inputs']['weight_kg']:.0f} kg; body {f['body_length']:.2f} H; "
               f"{'measured' if f['measured'] else 'from its group'}", fill="#6b717b", font=small)
        return im.resize((TW, TH + LH), Image.LANCZOS)

    tiles = [tile(i + 1, b) for i, b in enumerate(ids)]
    SHEETS.mkdir(parents=True, exist_ok=True)
    for s0 in range(0, len(tiles), COLS * ROWS):
        save(tiles[s0:s0 + COLS * ROWS], SHEETS / f"primitives-{s0 // (COLS * ROWS) + 1}.png")


def check() -> None:
    fitted, scale, names, drawn = load()
    profiles = data("dog_side_profiles.json")["breeds"]
    ids = [b for b in sorted(fitted) if b in profiles]
    T, LH = 360, 24
    font = ImageFont.load_default(size=12 * SS)

    def tile(bid: str) -> Image.Image:
        sil = [("body", [tuple(p) for p in profiles[bid]["outline"]])]
        x0, y0, x1, y1 = bbox(sil + drawn[bid])
        px = (T - 20) / max(x1 - x0, y1 - y0)
        im = Image.new("RGB", (T * SS, (T + LH) * SS), "white")
        d = ImageDraw.Draw(im)
        P = lambda x, y: ((10 + (x - x0) * px) * SS, (T - 10 - (y - y0) * px) * SS)
        d.polygon([P(*p) for p in sil[0][1]], fill="#c9ccd2")
        for part, poly in drawn[bid]:
            if part in ("body", "head"):
                d.line([P(*p) for p in poly + poly[:1]], fill="#d9480f" if part == "head" else "#1d1f23",
                       width=2 * SS)
        d.text((6 * SS, (T + 4) * SS), names[bid], fill="#1d1f23", font=font)
        return im.resize((T, T + LH), Image.LANCZOS)

    tiles = [tile(b) for b in ids]
    for s0 in range(0, len(tiles), COLS * ROWS):
        save(tiles[s0:s0 + COLS * ROWS], SHEETS / f"check-{s0 // (COLS * ROWS) + 1}.png")
