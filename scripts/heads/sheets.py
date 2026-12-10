"""Contact sheets for the head steps: every head of a step's output on a few pages, to review by eye.

Each page holds per_page heads, two to a row, each shown in the step's views (the PNGs <breed>/<breed>__<view>.png
in the step's folder), numbered in alphabetical order, with a caption line, the notes in orange and a legend.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

PER_PAGE = 12


def font(size: int):
    from PIL import ImageFont
    for name in ("/System/Library/Fonts/Helvetica.ttc", "/System/Library/Fonts/Supplemental/Arial.ttf",
                 "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default(size)


def write(out: Path, results: list[dict[str, Any]], views: tuple[str, ...], prefix: str,
          caption: Callable[[dict[str, Any]], str], ok_status: str,
          legend: list[tuple[str, tuple[int, int, int]]] = (), per_page: int = PER_PAGE,
          cell: int = 200) -> list[Path]:
    """Write out/contact/<prefix>-NN.png, removing the earlier pages first; return the pages."""
    from PIL import Image, ImageDraw
    folder = out / "contact"
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob(f"{prefix}-*.png"):
        old.unlink()
    results = sorted(results, key=lambda r: r["breed_id"])
    big, small = font(15), font(12)
    top, strip = 34, 38
    pages = []
    for p in range(0, len(results), per_page):
        heads_here = results[p:p + per_page]
        rows = (len(heads_here) + 1) // 2
        img = Image.new("RGB", (cell * 2 * len(views), top + rows * (cell + strip)), (17, 17, 17))
        dr = ImageDraw.Draw(img)
        x = 8
        for name, rgb in legend:
            dr.rectangle((x, 10, x + 14, 24), fill=rgb, outline=(120, 120, 120))
            dr.text((x + 19, 9), name, font=big, fill=(221, 221, 221))
            x += 30 + round(dr.textlength(name, font=big))
        page_no = f"page {p // per_page + 1} of {(len(results) + per_page - 1) // per_page}"
        dr.text((img.width - 8 - dr.textlength(page_no, font=big), 9), page_no, font=big, fill=(150, 150, 150))
        for i, r in enumerate(heads_here):
            b = r["breed_id"]
            ox, oy = (i % 2) * cell * len(views), top + (i // 2) * (cell + strip)
            for j, v in enumerate(views):
                f = out / b / f"{b}__{v}.png"
                if f.is_file():
                    img.paste(Image.open(f).convert("RGB").resize((cell, cell)), (ox + j * cell, oy))
            dr.text((ox + 6, oy + 4), f"#{p + i + 1} {b}", font=big, fill=(255, 221, 0))
            if r.get("status") == ok_status:
                dr.text((ox + 6, oy + cell + 3), caption(r), font=small, fill=(200, 200, 200))
                notes = "; ".join(r.get("notes", []))
            else:
                notes = f"FAILED: {r.get('error', 'no result')}"
            if notes:
                dr.text((ox + 6, oy + cell + 19), notes, font=small, fill=(255, 153, 102))
        path = folder / f"{prefix}-{p // per_page + 1:02d}.png"
        img.save(path)
        pages.append(path)
    return pages
