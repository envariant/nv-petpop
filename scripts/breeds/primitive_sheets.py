"""Contact sheets of every breed drawn in primitives (body_primitives.py), to one scale; and the check of each fit.

primitives-N.png: each breed in primitives, the ground at the bottom, in front of the shortest and the tallest breed
in grey and placed between them by its size; numbered alphabetically by breed id, 36 to a sheet.
check-N.png: each measured breed's primitives drawn as an outline over the silhouette it was measured from.
review.pdf: the primitives sheets for printing, A4, 15 breeds to a page (3 by 5), each named in bold over a line
for a reviewer's notes.
All go to var/imports/breed-profiles/sheets/.
"""
from __future__ import annotations

import json
import math
from datetime import date
from pathlib import Path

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


FONTS = Path("/System/Library/Fonts/Supplemental")


def font(size: int, bold: bool = False):
    """Arial (bold) where the system has it, else Pillow's own font."""
    f = FONTS / ("Arial Bold.ttf" if bold else "Arial.ttf")
    return ImageFont.truetype(str(f), size) if f.exists() else ImageFont.load_default(size=size)


def wrap(text: str, f, width: float) -> list[str]:
    lines, line = [], ""
    for word in text.split():
        if line and f.getlength(f"{line} {word}") > width:
            lines.append(line)
            line = word
        else:
            line = f"{line} {word}".strip()
    return lines + [line]


def review_pdf() -> None:
    """The primitives sheets as an A4 PDF to print and hand to a reviewer: 15 breeds a page, at 300 dpi."""
    fitted, scale, names, drawn = load()
    ids = sorted(fitted)
    size = {b: math.sqrt(area(drawn[b])) for b in ids}
    height = {b: fitted[b]["height_cm"] for b in ids}
    big, tiny = max(height, key=height.get), min(height, key=height.get)
    width = lambda b: bbox(drawn[b])[2] - bbox(drawn[b])[0]
    span = max(width(tiny) * 1.15 + width(big), max(width(b) for b in ids))
    tall = max(bbox(p)[3] for p in drawn.values())

    mm = 300 / 25.4
    W, H, M = round(210 * mm), round(297 * mm), round(12 * mm)
    COLS_, ROWS_ = 3, 5
    head_h, foot_h = round(28 * mm), round(7 * mm)
    cw, ch = (W - 2 * M) // COLS_, (H - 2 * M - head_h - foot_h) // ROWS_
    draw_h = ch - round(21 * mm)
    px = min((cw - 2 * mm * 3) / span, (draw_h - 3 * mm) / tall)
    left = (cw - span * px) / 2
    xs, xb = left + width(tiny) / 2 * px, left + (width(tiny) * 1.15 + width(big) / 2) * px
    title, bold, text, small = font(round(5.6 * mm), True), font(round(3.7 * mm), True), font(round(2.9 * mm)), \
        font(round(2.5 * mm))
    pages_n = math.ceil(len(ids) / (COLS_ * ROWS_))

    def cell(d: ImageDraw.ImageDraw, ox: int, oy: int, n: int, bid: str) -> None:
        gy = oy + draw_h
        for k in range(10, 200, 10):
            y = gy - k * px
            if y < oy + mm:
                break
            d.line([(ox, y), (ox + cw, y)], fill="#e3e5e9" if k % 50 else "#cdd0d5", width=2)
            if k == 50:
                d.text((ox + 1.5 * mm, y - 0.6 * mm), "50 cm", fill="#8a9099", font=small, anchor="ls")

        def put(polys, at, ghost=False):
            x0, _, x1, _ = bbox(polys)
            cx = ox + at - (x0 + x1) / 2 * px
            for part, poly in polys:
                if ghost and part in ("far", "ear", "dark"):
                    continue
                d.polygon([(cx + x * px, gy - y * px) for x, y in poly], fill="#d6d9de" if ghost else COLOUR[part])

        put(drawn[tiny], xs, ghost=True)
        put(drawn[big], xb, ghost=True)
        t = min(1.0, max(0.0, (size[bid] - size[tiny]) / (size[big] - size[tiny])))
        put(drawn[bid], xs + t * (xb - xs))
        d.line([(ox, gy), (ox + cw, gy)], fill="#8a9099", width=3)
        f, e = fitted[bid], scale[bid]
        y = gy + 5.5 * mm
        d.text((ox + 2 * mm, y), f"{n}. {names[bid]}", fill="#111111", font=bold, anchor="ls")
        y += 4.3 * mm
        facts = (f"{f['height_cm']:.0f} cm, {e['inputs']['weight_kg']:.0f} kg  ·  head {e['scale']:.2f} × Labrador"
                 f"{'' if f['measured'] else '  ·  no photo'}")
        fs = round(2.7 * mm)
        while font(fs).getlength(facts) > cw - 4 * mm:
            fs -= 1
        d.text((ox + 2 * mm, y), facts, fill="#5f6570", font=font(fs), anchor="ls")
        y += 7.5 * mm
        d.text((ox + 2 * mm, y), "Notes", fill="#5f6570", font=text, anchor="ls")
        d.line([(ox + 13 * mm, y + 0.4 * mm), (ox + cw - 3 * mm, y + 0.4 * mm)], fill="#555b64", width=3)

    pages = []
    for pi in range(pages_n):
        im = Image.new("RGB", (W, H), "white")
        d = ImageDraw.Draw(im)
        d.text((M, M + 6 * mm), "PetPop breed bodies: review", fill="#111111", font=title, anchor="ls")
        d.text((W - M, M + 6 * mm), f"Page {pi + 1} of {pages_n}", fill="#5f6570", font=text, anchor="rs")
        intro = (f"Every dog at one scale (grid lines every 10 cm). Behind each, in grey, the smallest breed "
                 f"({names[tiny]}) on the left and the largest ({names[big]}) on the right; each dog stands between "
                 f"them by its size. Orange is the head, drawn from the breed's own head mesh; its size is given "
                 f"against a Labrador's. \"No photo\": the body's shape is taken from similar breeds. Note whether "
                 f"the head, body, legs or tail look wrong: too big, too small or out of place.")
        for li, line in enumerate(wrap(intro, small, W - 2 * M)):
            d.text((M, M + (11.5 + li * 3.6) * mm), line, fill="#5f6570", font=small, anchor="ls")
        d.text((M, M + 24 * mm), "Reviewer", fill="#5f6570", font=text, anchor="ls")
        d.line([(M + 19 * mm, M + 24.4 * mm), (M + 95 * mm, M + 24.4 * mm)], fill="#555b64", width=3)
        d.text((M + 102 * mm, M + 24 * mm), "Date", fill="#5f6570", font=text, anchor="ls")
        d.line([(M + 113 * mm, M + 24.4 * mm), (W - M, M + 24.4 * mm)], fill="#555b64", width=3)
        top = M + head_h
        chunk = ids[pi * COLS_ * ROWS_:(pi + 1) * COLS_ * ROWS_]
        for i, bid in enumerate(chunk):
            ox, oy = M + (i % COLS_) * cw, top + (i // COLS_) * ch
            cell(d, ox, oy, pi * COLS_ * ROWS_ + i + 1, bid)
        rows = math.ceil(len(chunk) / COLS_)
        for c in range(COLS_ + 1):
            d.line([(M + c * cw, top), (M + c * cw, top + rows * ch)], fill="#b9bdc4", width=2)
        for r in range(rows + 1):
            d.line([(M, top + r * ch), (W - M, top + r * ch)], fill="#b9bdc4", width=2)
        d.text((W / 2, H - M), f"Generated {date.today().isoformat()} by scripts/breeds/body_primitives.py pdf",
               fill="#9aa0a8", font=small, anchor="ms")
        pages.append(im)
    SHEETS.mkdir(parents=True, exist_ok=True)
    out = SHEETS / "review.pdf"
    pages[0].save(out, save_all=True, append_images=pages[1:], resolution=300, quality=92)
    print(out, pages_n, "pages")
