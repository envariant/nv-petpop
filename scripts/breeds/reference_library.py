"""The reference library for the body editor: every accepted side-view photograph of each breed, cut out.

    .venv/bin/python scripts/breeds/reference_library.py [breed ...]

For each breed, the photographs the side-view pick accepted (score above 0 in var/imports/breed-profiles/judged/, and
the one picked, by hand or by score) are cut out with their SAM masks: the dog alone on a clear ground, turned to face
right, cropped to it and at most 900 pixels on its long side, as WebP, into var/imports/breed-profiles/library/<breed>/.
var/imports/breed-profiles/library/index.json says, for each, where it stands in cm the way the traced outlines do
(facing right, the ground at y = 0, the back at the breed standard's height at the withers): its box, and the x of its
front-most point (the nose, as a rule), so the editor can lay it under a drawing of any height, noses together. The
photographs' own credits (author, licence, page) go with them; a reference shown must credit its author.

The photographs are not in the repo (var/ is not committed), and nor are the cut-outs: run this where they were fetched.
"""
from __future__ import annotations

import json
import sys

import numpy as np
from PIL import Image

from profile_trace import SCALE, largest, load
from side_profiles import PHOTOS, PROFILES, WORK, sources

LIB = WORK / "library"
LONG = 900                       # pixels on a cut-out's long side, at most


def cut(bid: str, nn: str, photo: str, height_cm: float) -> dict | None:
    """One photograph cut out, facing right, and where it stands in cm (the frame of trace in profile_trace)."""
    meta, mask = load(bid, nn)
    if mask is None:
        return None
    keep = largest(mask)
    ys, xs = np.nonzero(keep)
    x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
    head = meta.get("head")
    if head and head["score"] < 0.15:
        head = None
    if head:
        flip = (head["box"][0] + head["box"][2]) / 2 < (x0 + x1) / 2
    else:
        mid = (x0 + x1) // 2
        flip = keep[:, x0:mid].sum() > keep[:, mid:x1 + 1].sum()
    rgb = np.asarray(Image.open(PHOTOS / bid / photo).convert("RGB"))
    if rgb.shape[:2] != keep.shape:
        return None
    rgba = np.dstack([rgb, (keep * 255).astype(np.uint8)])
    if flip:
        rgba, keep = rgba[:, ::-1], keep[:, ::-1]
        W = keep.shape[1]
        x0, x1 = W - 1 - x1, W - 1 - x0
        hb = [W - head["box"][2], head["box"][1], W - head["box"][0], head["box"][3]] if head else None
    else:
        hb = head["box"] if head else None
    # the back as the trace measures it: the top line between a third and three quarters of the way to the head
    front = hb[0] if hb else x1 - 0.25 * (x1 - x0)
    a, b = int(x0 + 0.35 * (front - x0)), int(x0 + 0.75 * (front - x0))
    tops = [np.argmax(keep[:, c]) for c in range(a, b + 1) if keep[:, c].any()]
    k = height_cm / (y1 - float(np.median(tops)))           # cm a pixel
    pad = 4
    cx0, cx1 = max(0, x0 - pad), min(keep.shape[1], x1 + pad + 1)
    cy0, cy1 = max(0, y0 - pad), min(keep.shape[0], y1 + pad + 1)
    img = Image.fromarray(np.ascontiguousarray(rgba[cy0:cy1, cx0:cx1]), "RGBA")
    s = min(1.0, LONG / max(img.size))
    if s < 1:
        img = img.resize((round(img.width * s), round(img.height * s)), Image.LANCZOS)
    out = LIB / bid / f"{nn}.webp"
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out, "WEBP", quality=82, method=6)
    r = lambda v: round(float(v), 1)
    return {
        "image": f"{nn}.webp", "px": list(img.size), "flipped": bool(flip),
        # the cut-out's box in cm, x from the dog's rear-most point, y up from the ground
        "box": {"x": r((cx0 - x0) * k), "y": r((y1 + 1 - cy1) * k), "w": r((cx1 - cx0) * k), "h": r((cy1 - cy0) * k)},
        "front": r((x1 - x0) * k), "back_cm": height_cm,
    }


def main() -> None:
    scale = json.loads(SCALE.read_text())["breeds"]
    picked = json.loads(PROFILES.read_text())["breeds"]
    src = sources()
    index_path = LIB / "index.json"
    index = json.loads(index_path.read_text()) if index_path.exists() else {"breeds": {}}
    ids = sys.argv[1:] or sorted(p.stem for p in (WORK / "judged").glob("*.json"))
    for bid in ids:
        jf, cf = WORK / "judged" / f"{bid}.json", PHOTOS / bid / "candidates.json"
        if not jf.exists() or not cf.exists():
            continue
        judged = dict((nn, j) for nn, j in json.loads(jf.read_text()))
        cands = {c["photo"][:-4]: c for c in json.loads(cf.read_text())["candidates"]}
        best = picked.get(bid, {}).get("photo")
        ok = [nn for nn, j in judged.items() if j.get("score", -1) > 0 and nn not in src.get(bid, {}).get("skip", [])]
        if best and best not in ok:
            ok.append(best)
        ok.sort(key=lambda nn: (nn != best, -judged.get(nn, {}).get("score", 0)))
        refs = []
        for nn in ok:
            c = cands.get(nn)
            if not c:
                continue
            placed = cut(bid, nn, c["photo"], scale[bid]["inputs"]["height_cm"])
            if not placed:
                continue
            refs.append({"id": nn, **placed, "picked": nn == best, "score": judged.get(nn, {}).get("score"),
                         "source": {"file": c["file"], "page": c["page"], "author": c["author"], "licence": c["licence"]}})
        if refs:
            index["breeds"][bid] = refs
        else:
            index["breeds"].pop(bid, None)
        print(f"{bid:28s} {len(refs)} reference(s)")
    index["breeds"] = dict(sorted(index["breeds"].items()))
    index["about"] = __doc__.split("\n\n")[2].replace("\n", " ")
    index_path.write_text(json.dumps(index, indent=1, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
