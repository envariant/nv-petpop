#!/usr/bin/env python3
"""Group the unwrapped heads by where their regions lie in the unwrap: the heads of a group share one UV template
(decisions 178 and 184).

    python scripts/heads/uv_template_groups.py [--k 2.0] [--source DIR] [--out DIR]

Input (default var/imports/dog-heads/06-unwrapped/): every <breed>/<breed>__head.obj with its regions.json.
Each head is measured in a common frame: the layout as step 06 stands it up (midline vertical, top up), the origin at
the island's area centroid, the unit the square root of its UV area. Per region, the UV-area-weighted centroid (the
paired regions, eyes, brows and ears, with one side mirrored onto the other), and for the ears also their share of
the layout and their shape in it (the spread along and across their longest direction, and the angle it lies at),
which tells a hanging ear from an upright one.

Each head's region topology in the unwrap is read too: which regions share a border (at least MIN_EDGES UV edges)
and which reach the island's edge. Every template keeps the same rules (ALLOWED): eyes and brows are each ringed by
face alone, the nose lies inside the muzzle, the muzzle touches only face and nose, the ears touch face (and the
crest, where a head has its ears on it), and only face and crest reach the island's edge. A head's topology variant
is whether it has a crest and, if so, whether its ears touch it and whether it reaches the island's edge (a cap over
the top of the head) or floats, ringed by face (a topknot); a contact outside ALLOWED is listed as a break, to be
repainted or left to the template's remap.

Two heads can share a template when they have the same variant and every feature (FEATURES) lies within k standard
deviations, taken over all the heads, of the other's. An exact cover (a small integer program) picks the fewest
representatives that put every head within k of one and, among those, the ones that keep the heads nearest; each head
joins the representative nearest it (the largest feature difference, in standard deviations).

Output (default 06-unwrapped/templates/): features.json (every head's measures), topology.json (every head's
contacts, edge regions, variant and breaks), groups.json (the representatives and their heads and variant, the
features and k) and groups.png (one row per group, the representative outlined, each head its
step 06 picture: the baked texture tinted by region, as laid out).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import steps  # noqa: E402

DEFAULT_SOURCE = steps.UNWRAPPED
FEATURES = ["eyes_x", "eyes_y", "nose_y", "muzzle_y", "brows_y", "ears_x", "ears_y", "ears_share", "ears_long",
            "ears_wide", "ears_angle"]
PAIRED = ("eyes", "ears", "brows")
MIN_EDGES = 3   # UV edges two regions must share to count as touching
ALLOWED = {("eyes", "face"), ("brows", "face"), ("ears", "face"), ("face", "muzzle"), ("muzzle", "nose"),
           ("crest", "face"), ("crest", "ears")}
ON_EDGE = {"face", "crest"}   # the only regions that may reach the island's edge (the back seam)


def read_layout(obj: Path) -> tuple[np.ndarray, list[list[int]]]:
    """An OBJ's UVs and each face's UV indices."""
    uv, faces = [], []
    for ln in obj.read_text().splitlines():
        if ln.startswith("vt "):
            uv.append(ln.split()[1:3])
        elif ln.startswith("f "):
            faces.append([int(a.split("/")[1]) - 1 for a in ln.split()[1:]])
    return np.array(uv, float), faces


def measure(uv: np.ndarray, faces: list[list[int]], face_region: np.ndarray, names: list[str]) -> dict[str, float]:
    """One head's features (see the module's docstring)."""
    area, centre = np.zeros(len(faces)), np.zeros((len(faces), 2))
    for k, f in enumerate(faces):
        p = uv[f]
        for j in range(1, len(f) - 1):
            a = 0.5 * abs((p[j, 0] - p[0, 0]) * (p[j + 1, 1] - p[0, 1]) - (p[j, 1] - p[0, 1]) * (p[j + 1, 0] - p[0, 0]))
            area[k] += a
            centre[k] += a * (p[0] + p[j] + p[j + 1]) / 3
        centre[k] /= max(area[k], 1e-30)
    total = area.sum()
    xy = (centre - (centre * area[:, None]).sum(0) / total) / np.sqrt(total)
    feats = {"island_w": float(np.ptp(uv[:, 0]) / np.sqrt(total)), "island_h": float(np.ptp(uv[:, 1]) / np.sqrt(total))}
    for r, name in enumerate(names):
        m = face_region == r
        feats[f"{name}_share"] = float(area[m].sum() / total)
        if area[m].sum() < 1e-12:
            continue
        w = area[m] / area[m].sum()
        p = xy[m].copy()
        p[:, 0] = np.abs(p[:, 0])   # one side mirrored onto the other; an unpaired region's distance off the midline
        feats[f"{name}_y"] = float((p[:, 1] * w).sum())
        if name != "face":
            feats[f"{name}_x"] = float((p[:, 0] * w).sum())
        if name == "ears":
            q = p - (p * w[:, None]).sum(0)
            ev, vec = np.linalg.eigh((q * w[:, None]).T @ q)
            feats["ears_long"], feats["ears_wide"] = float(np.sqrt(ev[1])), float(np.sqrt(max(ev[0], 0.0)))
            feats["ears_angle"] = float(np.degrees(np.arctan2(vec[1, 1], vec[0, 1])) % 180)   # 90: up and down
    return feats


def topology(faces: list[list[int]], face_region: np.ndarray, names: list[str]) -> dict:
    """Which regions share a border in the layout, which reach its edge, the head's variant and its breaks."""
    from collections import Counter, defaultdict
    by_edge = defaultdict(list)
    for k, f in enumerate(faces):
        for i in range(len(f)):
            by_edge[tuple(sorted((f[i], f[(i + 1) % len(f)])))].append(k)
    touch, edge = Counter(), Counter()
    for fs in by_edge.values():
        if len(fs) == 1:
            edge[names[face_region[fs[0]]]] += 1
        elif len(fs) == 2 and face_region[fs[0]] != face_region[fs[1]]:
            touch[tuple(sorted((names[face_region[fs[0]]], names[face_region[fs[1]]])))] += 1
    pairs = {p: n for p, n in touch.items() if n >= MIN_EDGES}
    rims = sorted(r for r, n in edge.items() if n >= MIN_EDGES)
    crest = ("crest", "face") in pairs
    variant = "no crest"
    if crest:
        variant = ("crest" if "crest" in rims else "floating crest") + (", ears on it" if ("crest", "ears") in pairs else ", ears apart")
    breaks = [f"{a}-{b} ({n} edges)" for (a, b), n in sorted(pairs.items()) if (a, b) not in ALLOWED]
    breaks += [f"{r} on the edge ({edge[r]} edges)" for r in rims if r not in ON_EDGE]
    return {"touch": {f"{a}-{b}": n for (a, b), n in sorted(pairs.items())}, "edge": rims, "variant": variant,
            "breaks": breaks}


def distances(features: dict[str, dict[str, float]], keys: list[str] = FEATURES,
              variant: dict[str, str] | None = None) -> tuple[list[str], np.ndarray]:
    """The heads, and between every two the largest feature difference in standard deviations (inf between heads
    of different variants; without variants given, between a head with a crest and one without)."""
    names = sorted(features)
    X = np.array([[features[b][k] for k in keys] for b in names])
    sd = X.std(0)
    Z = (X - X.mean(0)) / np.where(sd > 0, sd, 1)
    D = np.abs(Z[:, None] - Z[None]).max(2)
    kind = np.array([variant[b] if variant else str("crest_y" in features[b]) for b in names])
    D[kind[:, None] != kind[None]] = np.inf
    return names, D


def cover(D: np.ndarray, k: float) -> dict[int, list[int]]:
    """Representative -> its heads (the representative first): the fewest representatives that put every head within
    k of one (an exact set cover, not a greedy one, which can need more), and among those the ones whose heads lie
    nearest them (the sum of each head's distance to its representative); each head joins the nearest."""
    from scipy.optimize import Bounds, LinearConstraint, milp
    from scipy.sparse import lil_matrix
    n = len(D)
    pairs = [(r, h) for r in range(n) for h in range(n) if D[r, h] <= k]   # head h may join representative r
    nv = n + len(pairs)                                                     # y_r, then x_rh
    eps = 0.5 / (n * max(k, 1e-9))                  # all the distances together weigh less than one representative
    c = np.r_[np.ones(n), [eps * D[r, h] for r, h in pairs]]
    A = lil_matrix((n + len(pairs) + n, nv))
    for i, (r, h) in enumerate(pairs):
        A[h, n + i] = 1                          # each head joins exactly one representative
        A[n + i, n + i] = 1                      # and only one that is picked: x_rh - y_r <= 0
        A[n + i, r] = -1
        if r == h:
            A[n + len(pairs) + r, n + i] = 1     # a representative is in its own group: x_rr - y_r >= 0
            A[n + len(pairs) + r, r] = -1
    lo = np.r_[np.ones(n), np.full(len(pairs), -np.inf), np.zeros(n)]
    hi = np.r_[np.ones(n), np.zeros(len(pairs)), np.full(n, np.inf)]
    res = milp(c, constraints=LinearConstraint(A.tocsr(), lo, hi), integrality=np.ones(nv), bounds=Bounds(0, 1),
               options={"mip_rel_gap": 0, "time_limit": 300})
    if not res.success:
        raise RuntimeError(f"the cover's integer program failed: {res.message}")
    x = np.round(res.x).astype(int)
    reps = [r for r in range(n) if x[r]]
    groups: dict[int, list[int]] = {r: [r] for r in reps}
    for i, (r, h) in enumerate(pairs):
        if x[n + i] and h != r:
            groups[r].append(h)
    return dict(sorted(groups.items(), key=lambda g: (-len(g[1]), g[0])))


def sheet(groups: dict[str, list[str]], source: Path, out: Path, tile: int = 150, per_row: int = 14) -> None:
    from PIL import Image, ImageDraw
    lines = [(hs[i:i + per_row]) for hs in groups.values() for i in range(0, len(hs), per_row)]
    img = Image.new("RGB", (tile * per_row + 10, len(lines) * (tile + 18) + 10), (30, 30, 30))
    draw = ImageDraw.Draw(img)
    reps = set(groups)
    for row, heads in enumerate(lines):
        y = 5 + row * (tile + 18)
        for col, b in enumerate(heads):
            x = 5 + col * tile
            pic = source / b / f"{b}__uv.png"
            if pic.is_file():
                img.paste(Image.open(pic).convert("RGB").resize((tile - 4, tile - 4)), (x + 2, y + 2))
            if b in reps:
                draw.rectangle([x, y, x + tile - 1, y + tile - 1], outline=(255, 220, 0), width=3)
            draw.text((x + 3, y + tile + 2), b[:22], fill=(220, 220, 220))
    img.save(out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    ap.add_argument("--out", type=Path, default=None, help="default: SOURCE/templates")
    ap.add_argument("--k", type=float, default=2.0, help="standard deviations (decision 184: 2)")
    args = ap.parse_args(argv)
    out = args.out or args.source / "templates"
    features, topo = {}, {}
    for d in sorted(p for p in args.source.iterdir() if (p / "regions.json").is_file()):
        regions = json.loads((d / "regions.json").read_text())
        uv, faces = read_layout(d / f"{d.name}__head.obj")
        face_region = np.asarray(regions["face_region"])
        features[d.name] = measure(uv, faces, face_region, regions["regions"])
        topo[d.name] = topology(faces, face_region, regions["regions"])
    names, D = distances(features, variant={b: t["variant"] for b, t in topo.items()})
    groups = {names[r]: [names[h] for h in hs] for r, hs in cover(D, args.k).items()}
    out.mkdir(parents=True, exist_ok=True)
    (out / "features.json").write_text(json.dumps(features, indent=1) + "\n")
    (out / "topology.json").write_text(json.dumps(topo, indent=1) + "\n")
    (out / "groups.json").write_text(json.dumps({
        "k": args.k, "features": FEATURES, "allowed": sorted(f"{a}-{b}" for a, b in ALLOWED),
        "groups": groups, "variant": {r: topo[r]["variant"] for r in groups}}, indent=1) + "\n")
    sheet(groups, args.source, out / "groups.png")
    for rep, heads in groups.items():
        print(f"{rep} ({len(heads)}, {topo[rep]['variant']}): {', '.join(heads[1:])}")
    broken = {b: t["breaks"] for b, t in topo.items() if t["breaks"]}
    print(f"{len(broken)} heads break the rules:")
    for b, why in broken.items():
        print(f"  {b}: {'; '.join(why)}")
    print(f"{len(features)} heads, {len(groups)} templates at k = {args.k}: {out / 'groups.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
