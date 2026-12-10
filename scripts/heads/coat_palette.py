#!/usr/bin/env python3
"""A master coat palette proposed from every breed's vector coat (decision 198): each breed's colours (vector_coat.py
output, run without a palette) gathered with their share of the head; the fewest colours such that every coat colour
lies within RADIUS (CIE76 Delta E, Lab) of one (a greedy cover), refined (each the mean of the colours it takes,
weighted by share; a marking counts at least 2%), in hue families (neutrals under chroma 13; golds and reds either
side of hue 62) light to dark. Writes <out>/masters.json: the masters, and each breed colour with its master and how
far it moved. data/coat/palette.json is the reviewed palette, named and arranged by hand from it. With --against
PALETTE no palette is fitted: each breed colour is measured against that palette's colours as vector_coat.py snaps
to them (CIEDE2000, kiosk-only colours skipped; masters.json as before).

    python scripts/heads/coat_palette.py COAT_DIR OUT_DIR [RADIUS]
    python scripts/heads/coat_palette.py COAT_DIR OUT_DIR --against data/coat/palette.json
"""
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402

import steps  # noqa: E402
import vector_coat as V  # noqa: E402
from petpop_library import head_regions as H  # noqa: E402

AW = V.AW
args = sys.argv[1:]
against = None
if "--against" in args:
    i = args.index("--against"); against = Path(args[i + 1]); del args[i:i + 2]
coat_dir, out = Path(args[0]), Path(args[1])
RADIUS = float(args[2]) if len(args) > 2 else 14.0
PX = 256


def rgb_of(h):
    return np.array([int(h[i:i + 2], 16) for i in (1, 3, 5)], float)


rows = []
for d in sorted(p for p in coat_dir.iterdir() if (p / "coat.json").is_file()):
    b = d.name
    vm = json.loads((steps.VECTOR_MAPPED / b / "vector_map.json").read_text())
    coat = json.loads((d / "coat.json").read_text())
    island = AW.coverage(AW.fill([AW.Closed(AW.nodes_of(vm, "island")).ring()], PX)) > 127
    taken = np.zeros_like(island)
    shares = {}
    for art in reversed(V.artworks(coat)):          # top layer first: what shows of each
        m = (AW.mask(vm, art, PX) > 127) & island & ~taken
        shares[art["name"]] = m.sum() / island.sum()
        taken |= m
    shares["coat_a"] = (island & ~taken).sum() / island.sum()
    names = ["coat_a"] + [ly["name"] for ly in coat["layers"]]
    for n, h in zip(names, coat["colours"]):
        rows.append({"breed": b, "layer": n, "hex": h, "share": float(shares.get(n, 0.0))})

lab = H.srgb_to_lab(np.array([rgb_of(r["hex"]) for r in rows]))
w = np.array([max(r["share"], 0.02) for r in rows])   # a small marking still counts
de = np.linalg.norm(lab[:, None] - lab[None], axis=-1)

# fewest centres covering every colour within RADIUS (greedy cover), then Lloyd refinement keeping the count
uncovered = np.zeros(len(rows), bool) if against else np.ones(len(rows), bool)
centres = []
while uncovered.any():
    gain = ((de <= RADIUS) & uncovered[None]).astype(float) @ w
    i = int(np.argmax(np.where(uncovered, gain, -1)))   # the colour whose neighbourhood covers most
    near = (de[i] <= RADIUS) & uncovered
    centres.append(np.average(lab[near], axis=0, weights=w[near]))
    uncovered &= ~(de[i] <= RADIUS)
fixed = json.loads(against.read_text())["colours"] if against else []
C = H.srgb_to_lab(np.array([rgb_of(m["hex"]) for m in fixed])) if against else np.array(centres)
for _ in range(0 if against else 20):
    a = np.argmin(np.linalg.norm(lab[:, None] - C[None], axis=-1), 1)
    C = np.array([np.average(lab[a == k], axis=0, weights=w[a == k]) if (a == k).any() else C[k] for k in range(len(C))])
if against:   # as vector_coat.snapped measures: CIEDE2000, never a kiosk-only colour
    dd = np.where([bool(m.get("kiosk_only")) for m in fixed], np.inf, V.de2000(lab[:, None], C[None]))
    a = np.argmin(dd, 1)
    err = dd[np.arange(len(rows)), a]
else:
    a = np.argmin(np.linalg.norm(lab[:, None] - C[None], axis=-1), 1)
    err = np.linalg.norm(lab - C[a], axis=1)


def lab_to_hex(L):
    # Lab (D65) to sRGB hex
    fy = (L[0] + 16) / 116; fx = fy + L[1] / 500; fz = fy - L[2] / 200
    f = lambda t: t ** 3 if t ** 3 > 0.008856 else (t - 16 / 116) / 7.787  # noqa: E731
    X, Y, Z = 0.95047 * f(fx), 1.0 * f(fy), 1.08883 * f(fz)
    r = 3.2406 * X - 1.5372 * Y - 0.4986 * Z
    g = -0.9689 * X + 1.8758 * Y + 0.0415 * Z
    bb = 0.0557 * X - 0.2040 * Y + 1.0570 * Z
    c = [12.92 * v if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055 for v in (r, g, bb)]
    return "#" + "".join(f"{int(round(min(max(v, 0), 1) * 255)):02X}" for v in c)


def family(L):
    chroma, hue = math.hypot(L[1], L[2]), math.degrees(math.atan2(L[2], L[1])) % 360
    if chroma < 13:
        return "neutral"
    return "red_brown" if hue < 62 else "gold_cream"


masters = []
for k, c in enumerate(C):
    members = [rows[i] for i in np.flatnonzero(a == k)]
    masters.append({"hex": fixed[k]["hex"] if against else lab_to_hex(c), "lab": [round(float(x), 1) for x in c],
                    "family": fixed[k]["family"] if against else family(c), **({"name": fixed[k]["name"], "kiosk_only": bool(fixed[k].get("kiosk_only"))} if against else {}),
                    "breeds": sorted({m["breed"] for m in members}), "uses": len(members),
                    "share": round(float(sum(m["share"] for m in members)), 3),
                    "max_de": round(float(err[a == k].max()), 1) if (a == k).any() else 0.0})
order = {"neutral": 0, "gold_cream": 1, "red_brown": 2}
if not against:
    masters.sort(key=lambda m: (order[m["family"]], -m["lab"][0]))
for r, i in zip(rows, range(len(rows))):
    r["master"] = fixed[a[i]]["name"] if against else lab_to_hex(C[a[i]]); r["de"] = round(float(err[i]), 1)
out.mkdir(parents=True, exist_ok=True)
(out / "masters.json").write_text(json.dumps({"radius": None if against else RADIUS, "masters": masters, "colours": rows}, indent=1))
print(f"{against or f'radius {RADIUS}'}: {len(rows)} colours from {len({r['breed'] for r in rows})} breeds -> {len(masters)} masters; "
      f"Delta E mean {err.mean():.1f}, p95 {np.percentile(err, 95):.1f}, max {err.max():.1f}")
for m in masters:
    print(f"  {m.get('name', ''):10s} {m['family']:10s} {m['hex']} L{m['lab'][0]:5.1f} uses {m['uses']:3d} share {m['share']:6.2f} maxDE {m['max_de']}")
