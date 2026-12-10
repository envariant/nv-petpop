"""Check every conditioned head's mesh for holes and degenerate faces (decision 180).

    python scripts/heads/check_meshes.py [--breed BREED ...] [--no-crossings]

Reads step 04's heads (04-conditioned/passed/<breed>/<breed>__head.obj) and writes 04-conditioned/mesh-check.json and
mesh-check.md. For each head:
  holes        open edges (an edge of one face), non-manifold edges (of three or more), pieces beyond the first,
               and tunnels (genus): a head should be one closed surface, genus 0 (decisions 176, 177, 179)
  flipped      faces wound against a neighbour (an edge both use the same way round)
  degenerate   faces with a repeated corner, a zero-length edge (under ZERO mm), a needle corner (sharper than
               SHARP degrees) or no width (a sliver: its area under SLIVER of its longest edge squared), faces
               folded over (turned more than FOLD degrees from most of their neighbours), and the two faces of a
               doublet (a vertex on only two edges): pleats no unwrap can lay flat (decision 180)
  crossings    pairs of faces that pass through each other (pipelines/blender/mesh_crossings.py; --no-crossings skips)
and, noted but not failed: small faces (under SMALL of the head's median face: fine if well shaped, as a small cap's
are), flat corners (flatter than 180 - SHARP degrees: a quad that is a triangle), creases (neighbouring faces turned
more than CREASE degrees from each other: a sculpted lip line, or a pleat), faces that are not quads (heads are quad
meshes), and how far the head is from its mirror image.
The faces with a problem are grouped into spots (within SPOT mm of each other), each with where it is and the region
step 05 gives most of its faces, so a spot can be found and judged by eye.
Exit 0 when no head has a hole, a tunnel, a flipped or degenerate face or faces crossing; 1 otherwise.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import steps  # noqa: E402

ZERO = 1e-5       # mm
SMALL = 0.02      # of the head's median face area
SHARP = 5.0       # degrees
SLIVER = 0.05     # area over the longest edge squared (a square's is 1)
CREASE = 120.0    # degrees between neighbouring faces' normals
FOLD = 150.0      # degrees: a face turned this far from most of its neighbours is folded over
SPOT = 1.0        # mm
DEFECTS = ("open", "non_manifold", "flipped", "degenerate", "crossings")   # what spots are made of
CROSSER = steps.ROOT / "pipelines" / "blender" / "mesh_crossings.py"
REGIONS = ("eyes", "nose", "brows", "muzzle", "ears", "crest", "face")


def read(text: str) -> tuple[np.ndarray, list[list[int]]]:
    v, faces = [], []
    for ln in text.splitlines():
        if ln.startswith("v "):
            v.append([float(x) for x in ln.split()[1:4]])
        elif ln.startswith("f "):
            faces.append([int(c.split("/")[0]) - 1 for c in ln.split()[1:]])
    return np.asarray(v, float).reshape(-1, 3), faces


def check(text: str) -> dict[str, Any]:
    """What is wrong with one mesh: counts, and the faces of each kind of problem (OBJ face numbers from 0)."""
    v, faces = read(text)
    _, canon = np.unique(v, axis=0, return_inverse=True)
    canon = canon.ravel()
    f = [[int(canon[c]) for c in p] for p in faces]
    nv = int(canon.max()) + 1 if len(canon) else 0
    edges: dict[tuple[int, int], list[tuple[int, bool]]] = {}
    for i, p in enumerate(f):
        for a, b in zip(p, p[1:] + p[:1]):
            if a != b:
                edges.setdefault((min(a, b), max(a, b)), []).append((i, a < b))
    co = np.zeros((nv, 3))
    co[canon] = v
    centre = np.array([co[p].mean(0) for p in f])
    normal, area, bad = [], [], {k: set() for k in ("repeated", "zero_edge", "needle", "sliver", "folded")}
    flat = set()
    for i, p in enumerate(f):
        P = co[p]
        c = P.mean(0)
        n = sum(np.cross(P[k] - c, P[(k + 1) % len(P)] - c) for k in range(len(P)))
        area.append(0.5 * np.linalg.norm(n))
        normal.append(n / max(np.linalg.norm(n), 1e-15))
        if len(set(p)) < len(p):
            bad["repeated"].add(i)
        e = np.linalg.norm(P - np.roll(P, -1, axis=0), axis=1)
        if e.min() < ZERO:
            bad["zero_edge"].add(i)
        if area[-1] < SLIVER * e.max() ** 2:
            bad["sliver"].add(i)
        for k in range(len(P)):
            u, w = P[k - 1] - P[k], P[(k + 1) % len(P)] - P[k]
            cos = u @ w / max(np.linalg.norm(u) * np.linalg.norm(w), 1e-15)
            if cos > np.cos(np.radians(SHARP)):
                bad["needle"].add(i)
            elif cos < np.cos(np.radians(180 - SHARP)):
                flat.add(i)
    area, normal = np.array(area), np.array(normal)
    small = set(np.flatnonzero(area < SMALL * np.median(area)).tolist())
    open_, nonmanifold, flipped, fold = set(), set(), set(), set()
    limit = np.cos(np.radians(CREASE))
    for fs in edges.values():
        if len(fs) == 1:
            open_.add(fs[0][0])
        elif len(fs) > 2:
            nonmanifold.update(i for i, _ in fs)
        else:
            (i, di), (j, dj) = fs
            if di == dj:
                flipped.update((i, j))
            elif normal[i] @ normal[j] < limit:
                fold.update((i, j))
    parent = list(range(len(f)))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for fs in edges.values():
        for g, _ in fs[1:]:
            parent[find(g)] = find(fs[0][0])
    pieces = len({find(i) for i in range(len(f))})
    closed = not open_ and not nonmanifold
    genus = (2 * pieces - (nv - len(edges) + len(f))) // 2 if closed else None
    back = np.cos(np.radians(FOLD))
    near: dict[int, list[int]] = {}
    around: dict[int, set[int]] = {}
    for (a, b), fs in edges.items():
        around.setdefault(a, set()).add(b)
        around.setdefault(b, set()).add(a)
        if len(fs) == 2:
            (i, _), (j, _) = fs
            near.setdefault(i, []).append(j)
            near.setdefault(j, []).append(i)
    for i, js in near.items():   # turned back against most of its neighbours: a face folded over (a pleat)
        if len(js) >= 2 and sum(normal[i] @ normal[j] < back for j in js) * 2 > len(js):
            bad["folded"].add(i)
    rim = {x for (a, b), fs in edges.items() if len(fs) != 2 for x in (a, b)}   # on an open or odd edge
    doublets = {a for a, nb in around.items() if len(nb) <= 2 and a not in rim}   # two faces wrapped round it
    bad["doublet"] = {i for i, p in enumerate(f) if doublets & set(p)}
    from scipy.spatial import cKDTree
    d, _ = cKDTree(v).query(v * [-1, 1, 1])
    degenerate = set().union(*bad.values())
    return {"faces": len(f), "vertices": len(v), "coincident_vertices": len(v) - nv,
            "open_edges": sum(len(fs) == 1 for fs in edges.values()),
            "non_manifold_edges": sum(len(fs) > 2 for fs in edges.values()),
            "pieces": pieces, "genus": genus, "non_quads": sum(len(p) != 4 for p in faces),
            "mirror_error_mm": round(float(d.max()), 6), "median_face_mm2": round(float(np.median(area)), 4),
            "_faces": {"open": sorted(open_), "non_manifold": sorted(nonmanifold), "flipped": sorted(flipped),
                       **{k: sorted(s) for k, s in bad.items()}, "degenerate": sorted(degenerate),
                       "small": sorted(small), "flat_corner": sorted(flat), "creases": sorted(fold)},
            "_centre": centre}


def spots(centre: np.ndarray, kinds: dict[str, list[int]], labels: np.ndarray | None) -> list[dict[str, Any]]:
    """The problem faces grouped by nearness (within SPOT mm), largest first."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    from scipy.spatial import cKDTree
    faces = sorted({i for k, fs in kinds.items() if k in DEFECTS for i in fs})
    if not faces:
        return []
    pts = centre[faces]
    pairs = np.array(sorted(cKDTree(pts).query_pairs(SPOT)), int).reshape(-1, 2)
    n, comp = connected_components(coo_matrix((np.ones(len(pairs)), (pairs[:, 0], pairs[:, 1])),
                                              (len(faces), len(faces))), directed=False)
    out = []
    for k in range(n):
        mine = [faces[i] for i in np.flatnonzero(comp == k)]
        mset = set(mine)
        c = centre[mine].mean(0)
        spot = {"faces": len(mine), "at": [round(float(x), 1) for x in c],
                "kinds": {kind: sum(1 for i in fs if i in mset) for kind, fs in kinds.items()
                          if kind != "degenerate" and any(i in mset for i in fs)}}   # with what else is there
        if labels is not None:
            lab = labels[mine]
            lab = lab[lab >= 0]
            if len(lab):
                spot["region"] = REGIONS[int(np.bincount(lab).argmax())]
        out.append(spot)
    return sorted(out, key=lambda s: -s["faces"])


def labels_for(breed: str, nfaces: int) -> np.ndarray | None:
    """Step 05's region of each conditioned face, or None when step 05 does not follow this mesh."""
    path = steps.FACE_REGIONS / breed / "regions.json"
    if not path.is_file():
        return None
    r = json.loads(path.read_text())
    if not r.get("source_face") or not r.get("face_region") or max(r["source_face"]) >= nfaces:
        return None
    lab = np.full(nfaces, -1)
    lab[np.asarray(r["source_face"], int)] = r["face_region"]
    return lab


def crossings(paths: list[Path]) -> dict[str, list[tuple[int, int]]]:
    from condition_dog_heads import blender
    executable, env = blender()
    proc = subprocess.run([str(executable), "--background", "--factory-startup", "--python-exit-code", "1",
                           "--python", str(CROSSER), "--", *map(str, paths)], capture_output=True, text=True, env=env)
    found = {}
    for ln in proc.stdout.splitlines():
        if ln.startswith("[crossings] "):
            d = json.loads(ln[len("[crossings] "):])
            found[d["path"]] = [tuple(p) for p in d["pairs"]]
    if len(found) != len(paths):
        raise RuntimeError(f"mesh_crossings.py stopped: {(proc.stdout + proc.stderr)[-800:]}")
    return found


def serious(r: dict[str, Any]) -> list[str]:
    """What makes a head fail the check."""
    out = []
    if r["open_edges"] or r["non_manifold_edges"] or r["pieces"] > 1:
        out.append(f"holes ({r['open_edges']} open, {r['non_manifold_edges']} non-manifold edges, {r['pieces']} pieces)")
    if r["genus"]:
        out.append(f"{r['genus']} tunnel(s)")
    for k in ("flipped", "degenerate"):
        if r["counts"][k]:
            out.append(f"{r['counts'][k]} {k} faces")
    if r.get("crossing_pairs"):
        out.append(f"{r['crossing_pairs']} pairs of faces crossing")
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--breed", action="append", default=[])
    ap.add_argument("--source", type=Path, default=steps.CONDITIONED / "passed")
    ap.add_argument("--out", type=Path, default=steps.CONDITIONED)
    ap.add_argument("--no-crossings", action="store_true")
    args = ap.parse_args(argv)
    heads = {d.name: d / f"{d.name}__head.obj" for d in sorted(args.source.iterdir())
             if (d / f"{d.name}__head.obj").is_file()}
    chosen = args.breed or sorted(heads)
    missing = set(chosen) - set(heads)
    if missing:
        raise SystemExit(f"no conditioned head for {sorted(missing)}")
    crossed = {} if args.no_crossings else crossings([heads[b] for b in chosen])
    results = {}
    for b in chosen:
        r = check(heads[b].read_text())
        kinds, centre = r.pop("_faces"), r.pop("_centre")
        pairs = crossed.get(str(heads[b]), [])
        if not args.no_crossings:
            kinds["crossings"] = sorted({i for p in pairs for i in p})
            r["crossing_pairs"] = len(pairs)
        r["counts"] = {k: len(fs) for k, fs in kinds.items()}
        r["spots"] = spots(centre, kinds, labels_for(b, r["faces"]))
        r["fails"] = serious(r)
        results[b] = r
        print(f"{'FAIL' if r['fails'] else 'ok  '} {b}: " + ", ".join(f"{k} {n}" for k, n in r["counts"].items() if n)
              + (f"  [{'; '.join(r['fails'])}]" if r["fails"] else ""), flush=True)
    (args.out / "mesh-check.json").write_text(json.dumps(results, indent=1) + "\n")
    lines = ["# Mesh check of the conditioned heads", "",
             f"{len(results)} heads; {sum(bool(r['fails']) for r in results.values())} fail "
             "(a hole, a tunnel, a flipped or degenerate face, or faces crossing). Spots are made of those; "
             "coordinates in mm, x to the dog's left, y up, z front.",
             "", "| head | genus | open / non-manifold edges | flipped | degenerate (needle, sliver) | crossing pairs |"
             " small | creases | non-quads | worst spots |", "|---|---|---|---|---|---|---|---|---|---|"]
    for b, r in results.items():
        c = r["counts"]
        worst = "; ".join(f"{s['faces']} at {s['at']}" + (f" ({s['region']})" if "region" in s else "") + ": "
                          + ", ".join(f"{k} {n}" for k, n in s["kinds"].items()) for s in r["spots"][:3])
        lines.append(f"| {b} | {r['genus']} | {r['open_edges']} / {r['non_manifold_edges']} | {c['flipped']} | "
                     f"{c['degenerate']} ({c['needle']}, {c['sliver']}) | {r.get('crossing_pairs', '-')} | "
                     f"{c['small']} | {c['creases']} | {r['non_quads']} | {worst} |")
    (args.out / "mesh-check.md").write_text("\n".join(lines) + "\n")
    print(f"{args.out / 'mesh-check.md'}")
    return 1 if any(r["fails"] for r in results.values()) else 0


if __name__ == "__main__":
    raise SystemExit(main())
