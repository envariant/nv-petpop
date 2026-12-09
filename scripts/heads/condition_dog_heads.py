#!/usr/bin/env python3
"""Step 04, condition: condition every oriented breed head for symmetry in its quad topology, and report each failure
as it happens.

    python scripts/heads/04_condition.py [--breed doberman ...] [--jobs 4] [--force | --retry-failed]
    (the same as python scripts/heads/condition_dog_heads.py ...)

For each oriented head step 03 wrote (default var/imports/dog-heads/03-oriented/<breed>/<breed>__head.obj, in the
library's placement, symmetry plane X = 0):
 1. Blender runs adaptive_symmetry_conditioner.py (beside this file) on it (pipelines/blender/condition_dog_head.py):
    COMMIT with each attempt in turn (default: keep the negative side, then the positive, with Blend Rings 2, then 4,
    then 6) until one passes the geometric seam checks;
 2. the result is filed and printed at once.

Output (default var/imports/dog-heads/04-conditioned/):
    passed/<breed>/     <breed>__head.obj (conditioned, mirrored, welded; quads), its MTL and colour texture (no normal,
                        metallic or roughness maps: decision 186), report.json
    failed/<breed>/     <breed>__head_best.obj and .blend (the best attempt; in the .blend the failing seam vertices
                        are selected: Tab into Edit Mode), <breed>__head_oriented.obj (to start over by hand), the
                        MTL and textures, report.json with every attempt's verdict
    failures.jsonl      one line per failure, appended the moment it happens
    results.jsonl       one line per breed, as each finishes
    summary.json        written at the end
A passed head whose mesh is left with cracks (open or non-manifold edges, loose pieces) has them closed and stays
symmetric (pipelines/blender/repair_head_mesh.py, decision 176); its repair.json maps each face to the one it was.
A passage right through the head (eye sockets open from one side to the other) is plugged the same way, its openings
capped (decision 177), and every other tunnel (an ear fused to the cheek, a hole in an ear) is cut out along a band
round its shortest loop and its mirror, the openings capped, until the head has none (genus 0, decision 179).
Doublets (a vertex on only two edges: two faces folded round it) are dissolved, their two faces merged. Last,
degenerate faces (needles, slivers, faces folded over) and faces that pass through each other are mended by moving
vertices only, no face added or removed, the head kept symmetric (a tidy, decision 180).
--repair does only that to heads already filed. A breed already filed under passed/ or failed/ is skipped (resume),
unless --force; --retry-failed redoes failed/.
A head judged acceptable by eye although its seam fails the checks is listed under "conditioning" in
data/breeds/dog_head_import.json, with the attempt to use and the reason ({"accept": "POSITIVE:6", "reason": ...}):
only that attempt runs, and its result is filed under passed/ marked "accepted", its failed checks kept in the report.
Exit 0 when every selected breed passed, 1 otherwise.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Iterator

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))

import import_dog_heads as I  # noqa: E402
import steps  # noqa: E402

DRIVER = ROOT / "pipelines" / "blender" / "condition_dog_head.py"
REPAIRER = ROOT / "pipelines" / "blender" / "repair_head_mesh.py"
CONDITIONER = Path(__file__).resolve().parent / "adaptive_symmetry_conditioner.py"
DEFAULT_SOURCE = steps.ORIENTED
DEFAULT_OUT = steps.CONDITIONED
MAX_TUNNEL_CUTS = 4
PASSAGE_DOMES = (0.25, 0.1, 0.0)   # a passage's caps: domed like eyes, lower where the dome would cross the head
BAND_WIDTHS = (0.3, 0.5, 0.8, 1.2)   # mm each side of a tunnel's loop (decisions 179, 180)
DEFAULT_ATTEMPTS = "NEGATIVE:2,POSITIVE:2,NEGATIVE:4,POSITIVE:4,NEGATIVE:6,POSITIVE:6"


def parse_attempts(text: str) -> list[tuple[str, int]]:
    out = []
    for item in text.split(","):
        keep, _, blend = item.strip().partition(":")
        keep = keep.strip().upper()
        if keep not in ("NEGATIVE", "POSITIVE") or not blend.strip().isdigit() or not 1 <= int(blend) <= 8:
            raise ValueError(f"bad attempt {item!r}: expected NEGATIVE|POSITIVE:<blend rings 1-8>")
        out.append((keep, int(blend)))
    if not out:
        raise ValueError("no attempts")
    return out


def accepted_by_hand() -> dict[str, dict[str, str]]:
    """Heads accepted by eye though their seam fails the checks: breed -> {"accept": "KEEP:BLEND", "reason": ...}."""
    out = I.import_config().get("conditioning", {})
    for breed, entry in out.items():
        if len(parse_attempts(entry["accept"])) != 1 or not entry.get("reason"):
            raise ValueError(f"conditioning.{breed}: expected one attempt in 'accept' and a 'reason'")
    return out


def accept(result: dict[str, Any], entry: dict[str, str]) -> dict[str, Any]:
    """File a failed result whose attempt was accepted by eye as passed, keeping the checks it failed."""
    best = result.get("best")
    if result["status"] != "failed" or "error" in result or not best or "error" in best:
        return result
    return {**{k: v for k, v in result.items() if k != "best"}, "status": "passed", "chosen": best,
            "accepted": {"attempt": entry["accept"], "reason": entry["reason"], "failed_checks": best["reasons"]}}


def blender() -> tuple[Path, dict[str, str]]:
    executable = Path(os.environ.get("PETPOP_BLENDER") or shutil.which("blender") or "")
    if not executable.is_file():
        raise SystemExit("Blender not found; set PETPOP_BLENDER to its executable")
    executable = executable.resolve()  # the Mac app finds its bundled Python from the real path, not a symlink
    return executable, I._blender_environment(executable)


def stem(breed: str) -> str:
    return f"{breed}__head"


COLOUR_MAP = "map_kd"   # the one texture a head keeps: its colour; normal, bump, metallic and roughness maps are dropped
MTL_MAPS = ("map_", "bump", "norm", "disp", "decal", "refl")   # MTL keywords that name a texture


def colour_only_mtl(text: str) -> tuple[str, list[str]]:
    """An MTL with every texture line but map_Kd dropped (decision 186), and the files its map_Kd lines name."""
    lines, kept = [], []
    for ln in text.splitlines():
        word = ln.split(None, 1)[0].lower() if ln.strip() else ""
        if word.startswith(MTL_MAPS):
            if word != COLOUR_MAP:
                continue
            kept.append(ln.split()[-1])
        lines.append(ln)
    return "\n".join(lines) + "\n", kept


def copy_colour_material(source: Path, folder: Path) -> list[str]:
    """Every MTL in source written into folder with only its colour texture, and those textures copied (decision
    186); the files written."""
    written = []
    for mtl in sorted(source.glob("*.mtl")):
        text, textures = colour_only_mtl(mtl.read_text())
        (folder / mtl.name).write_text(text)
        written.append(mtl.name)
        for name in textures:
            if (source / name).is_file():
                shutil.copy2(source / name, folder / name)
                written.append(name)
    return written


def with_material(obj_text: str, source_obj: str, mtl_name: str) -> str:
    """Give an OBJ Blender wrote without materials the source's mtllib and (single) usemtl back."""
    materials = [ln.split(None, 1)[1].strip() for ln in source_obj.splitlines() if ln.startswith("usemtl ")]
    lines = [ln for ln in obj_text.splitlines() if not ln.startswith(("mtllib ", "usemtl "))]
    head = [f"mtllib {mtl_name}"]
    if len(set(materials)) == 1:
        first_face = next((i for i, ln in enumerate(lines) if ln.startswith("f ")), len(lines))
        lines.insert(first_face, f"usemtl {materials[0]}")
    return "\n".join(head + lines) + "\n"


def file_result(breed: str, out: Path, oriented: Path, work: Path, result: dict[str, Any]) -> Path:
    """Move a finished breed into passed/ or failed/ with its MTL and textures; returns its folder."""
    status = result["status"]
    folder = out / status / breed
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    mtl = f"{stem(breed)}.mtl"
    source_obj = (oriented / f"{stem(breed)}.obj").read_text()
    copy_colour_material(oriented, folder)
    if status == "passed":
        made = work / f"{stem(breed)}.obj"
        if not made.is_file():   # accepted by hand: the best attempt is the result
            made = work / f"{stem(breed)}_best.obj"
        (folder / f"{stem(breed)}.obj").write_text(with_material(made.read_text(), source_obj, mtl))
    else:
        best = work / f"{stem(breed)}_best.obj"
        if best.is_file():
            (folder / best.name).write_text(with_material(best.read_text(), source_obj, mtl))
        blend = work / f"{stem(breed)}_best.blend"
        if blend.is_file():
            shutil.copy2(blend, folder / blend.name)
        shutil.copy2(oriented / f"{stem(breed)}.obj", folder / f"{stem(breed)}_oriented.obj")
        log = work / "blender.log"
        if log.is_file():
            shutil.copy2(log, folder / log.name)
    (folder / "report.json").write_text(json.dumps({"breed_id": breed, **result}, indent=1) + "\n")
    return folder


def _faces(text: str) -> tuple[np.ndarray, list[list[int]]]:
    """An OBJ's positions and each face's vertices (0-based)."""
    v, faces = [], []
    for ln in text.splitlines():
        if ln.startswith("v "):
            v.append([float(x) for x in ln.split()[1:4]])
        elif ln.startswith("f "):
            faces.append([int(c.split("/")[0]) - 1 for c in ln.split()[1:]])
    return np.asarray(v, float).reshape(-1, 3), faces


def defects(text: str) -> dict[str, int]:
    """What keeps a head's mesh from being one closed surface: open edges (an edge of one face), non-manifold edges
    (of three or more) and pieces (sets of faces joined by edges) beyond the first. Coincident vertices count as one."""
    v, faces = _faces(text)
    _, canon = np.unique(v, axis=0, return_inverse=True)
    canon = canon.ravel()
    edges: dict[tuple[int, int], list[int]] = {}
    for i, f in enumerate(faces):
        for a, b in zip(f, f[1:] + f[:1]):
            a, b = canon[a], canon[b]
            edges.setdefault((min(a, b), max(a, b)), []).append(i)
    parent = list(range(len(faces)))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for fs in edges.values():
        for g in fs[1:]:
            parent[find(g)] = find(fs[0])
    return {"open_edges": sum(len(fs) == 1 for fs in edges.values()),
            "non_manifold_edges": sum(len(fs) > 2 for fs in edges.values()),
            "pieces": len({find(i) for i in range(len(faces))})}


def healthy(found: dict[str, int]) -> bool:
    return found["open_edges"] == found["non_manifold_edges"] == 0 and found["pieces"] <= 1


def genus(text: str) -> int:
    """How many tunnels a closed head has (its genus, from V - E + F = 2 - 2g); coincident vertices count as one."""
    v, faces = _faces(text)
    _, canon = np.unique(v, axis=0, return_inverse=True)
    canon = canon.ravel()
    edges = {(min(a, b), max(a, b)) for f in faces for a, b in zip(canon[f], np.roll(canon[f], -1)) if a != b}
    return (2 - (int(canon.max()) + 1 - len(edges) + len(faces))) // 2


def _tunnel_loops(text: str, samples: int = 60) -> dict[str, Any] | None:
    """A closed head's tunnel loops, shortest first, and what finding them used (None for a head with no tunnel or
    not closed and manifold): tree-cotree (a shortest-path tree from a base point, a cotree of the rest by greatest
    loop length: the edges left over close one loop per tunnel side), from samples base points. Each loop is a list
    of vertices (canonical: coincident vertices count as one), its first and last joined."""
    import scipy.sparse as sp
    from scipy.sparse.csgraph import dijkstra, minimum_spanning_tree
    v, faces = _faces(text)
    if not faces or genus(text) <= 0:
        return None
    _, canon = np.unique(v, axis=0, return_inverse=True)
    canon = canon.ravel()
    co = np.zeros((int(canon.max()) + 1, 3))
    co[canon] = v
    eid: dict[tuple[int, int], int] = {}
    edge_faces: list[list[int]] = []
    for i, f in enumerate(faces):
        for a, b in zip(canon[f], np.roll(canon[f], -1)):
            if a == b:
                continue
            key = (min(a, b), max(a, b))
            if key not in eid:
                eid[key] = len(edge_faces)
                edge_faces.append([])
            edge_faces[eid[key]].append(i)
    if any(len(fs) != 2 for fs in edge_faces):
        return None   # not closed and manifold: close the cracks first
    ev = np.array(list(eid), int)
    ef = np.array(edge_faces, int)
    length = np.linalg.norm(co[ev[:, 0]] - co[ev[:, 1]], axis=1)
    n, nf = len(co), len(faces)
    graph = sp.coo_matrix((np.r_[length, length], (np.r_[ev[:, 0], ev[:, 1]], np.r_[ev[:, 1], ev[:, 0]])),
                          (n, n)).tocsr()
    loops: list[tuple[float, list[int]]] = []
    rng = np.random.default_rng(0)
    for x in rng.choice(n, min(samples, n), replace=False):
        dist, pred = dijkstra(graph, indices=int(x), return_predecessors=True)
        tree = (pred[ev[:, 0]] == ev[:, 1]) | (pred[ev[:, 1]] == ev[:, 0])
        rest = np.flatnonzero(~tree)
        sigma = dist[ev[rest, 0]] + length[rest] + dist[ev[rest, 1]]
        weight = sigma.max() + 1.0 - sigma   # the greatest loops into the cotree: the shortest are left over
        cot = minimum_spanning_tree(sp.coo_matrix((weight, (ef[rest, 0], ef[rest, 1])), (nf, nf)).tocsr()).tocoo()
        joined = set(zip(cot.row.tolist(), cot.col.tolist()))
        for e in rest:
            a, b = ef[e]
            if (a, b) in joined or (b, a) in joined:
                continue
            path = []
            for w in (ev[e, 0], ev[e, 1]):
                side = [int(w)]
                while pred[side[-1]] >= 0:
                    side.append(int(pred[side[-1]]))
                path.append(side)
            a_side, b_side = path[0][::-1], path[1]
            while len(a_side) > 1 and len(b_side) > 1 and a_side[0] == b_side[-1] and a_side[1] == b_side[-2]:
                a_side, b_side = a_side[1:], b_side[:-1]   # the stem both halves share from the base point
            loop = a_side + b_side[:-1] if a_side[0] == b_side[-1] else a_side + b_side
            loops.append((float(np.linalg.norm(co[loop] - co[np.roll(loop, -1)], axis=1).sum()), loop))
    loops.sort(key=lambda t: t[0])
    return {"v": v, "faces": faces, "canon": canon, "co": co, "eid": eid, "ev": ev, "ef": ef, "graph": graph,
            "loops": loops}


def _cut_edges(t: dict[str, Any], *paths: list[int]) -> set[int]:
    """The edges (ids in t["eid"]) along closed paths of vertices."""
    cut = set()
    for path in paths:
        for a, b in zip(path, path[1:] + path[:1]):
            if a != b and (min(a, b), max(a, b)) in t["eid"]:
                cut.add(t["eid"][(min(a, b), max(a, b))])
    return cut


def _mirror(t: dict[str, Any], loop: list[int]) -> list[int] | None:
    from scipy.spatial import cKDTree
    d, mirror = cKDTree(t["co"]).query(t["co"][loop] * [-1, 1, 1])
    return None if d.max() > 1e-4 else mirror.tolist()


def passage(text: str, samples: int = 60, max_share: float = 0.25) -> list[int]:
    """The faces lining a passage through the head, or [] if it has none: a tunnel from one side to the other that
    crosses the midline (eye sockets open right through the skull, decision 177). A loop (_tunnel_loops, shortest
    first) is a passage's when it and its mirror image (x -> -x) cut off a piece that is not the largest, holds under
    max_share of the faces, has faces on both sides of the midline and is a tube (a disc
    cut off by a loop that crosses the midline and its mirror is not a passage), and the line from the middle of the cut on one
    side to its mirror runs through air (outside the solid; a band of the head itself cut off between two loops does
    not): that piece lines the passage. A tunnel on one side only, such as an ear joined to the cheek, is not a
    passage (its loop and its mirror cut off nothing): see tunnel_band."""
    import scipy.sparse as sp
    from scipy.sparse.csgraph import connected_components
    t = _tunnel_loops(text, samples)
    if t is None:
        return []
    v, faces, canon, co, ev, ef = t["v"], t["faces"], t["canon"], t["co"], t["ev"], t["ef"]
    nf = len(faces)
    centre_x = np.array([co[canon[f]].mean(0)[0] for f in faces])
    for _, loop in t["loops"]:
        mirror = _mirror(t, loop)
        if mirror is None:
            continue
        cut = _cut_edges(t, loop, mirror)
        keep = np.ones(len(ev), bool)
        keep[list(cut)] = False
        pairs = ef[keep]
        adj = sp.coo_matrix((np.ones(len(pairs)), (pairs[:, 0], pairs[:, 1])), (nf, nf))
        count, piece = connected_components(adj, directed=False)
        if count < 2:
            continue
        largest = np.bincount(piece).argmax()
        for p in range(count):
            mine = piece == p
            if p != largest and mine.sum() <= max_share * nf and (centre_x[mine] < 0).any() \
                    and (centre_x[mine] > 0).any() and _euler(faces, canon, np.flatnonzero(mine)) == 0:
                rim = co[[w for e in cut for w in ev[e]]]
                end = rim[rim[:, 0] > 0].mean(0)
                if all(not _inside(end + (end * [-1, 1, 1] - end) * s, v, faces) for s in np.linspace(0.1, 0.9, 9)):
                    return np.flatnonzero(mine).tolist()
    return []


def _euler(faces: list[list[int]], canon: np.ndarray, which: np.ndarray) -> int:
    """V - E + F of some of a mesh's faces: 0 for a tube (a passage's lining, open at both ends), 1 for a disc."""
    verts = {int(canon[c]) for i in which for c in faces[i]}
    edges = {(min(a, b), max(a, b)) for i in which for a, b in zip(canon[faces[i]], np.roll(canon[faces[i]], -1))
             if a != b}
    return len(verts) - len(edges) + len(which)


def tunnel_bands(text: str, widths: tuple[float, ...] = (0.5,), most: int = 8, apart: float = 0.6,
                 samples: int = 60, kinds: tuple[str, ...] = ("hole", "bridge")) -> Iterator[dict[str, Any]]:
    """Where a tunnel that does not run through the head could be cut (decision 179), best first: the faces of a
    band about width mm each side of one of its loops and of that loop's mirror image (x -> -x), so the head stays
    symmetric. Taking the band out and capping each opening it leaves (repair_head_mesh.py --plug) cuts a bridge (an
    ear fused to the cheek: the loop runs round the bridge, its middle inside the solid), leaving a gap of about
    2 * width, or closes a hole (the loop runs round the hole, its middle in air). A band must come out leaving the
    head in one piece with two openings per loop, and its edge is rounded (a face beside it on two sides or more is
    taken in), so no cap has a notch in its rim. Loops are taken by kind in the order kinds gives (holes first: a
    hole closed is hidden, a bridge cut can show where it reached the surface, decision 180), shortest first, up to
    most of each kind that lie apart (a loop of the same kind whose middle lies within apart mm of one taken, or of
    its mirror, is the same cut), each at every width in turn. Yields {"faces", "loop_mm", "kind": "bridge" or "hole", "centre", "openings", "width_mm"};
    nothing for a head with no tunnel."""
    import scipy.sparse as sp
    from scipy.sparse.csgraph import connected_components, dijkstra
    t = _tunnel_loops(text, samples)
    if t is None:
        return
    v, faces, canon, co, ef, ev = t["v"], t["faces"], t["canon"], t["co"], t["ef"], t["ev"]
    nf, tunnels = len(faces), genus(text)
    taken: list[tuple[str, np.ndarray]] = []

    def band_of(loop: list[int], mirror: list[int], width: float) -> tuple[np.ndarray, int] | None:
        near = dijkstra(t["graph"], indices=sorted(set(loop) | set(mirror)), min_only=True, limit=width)
        band = np.array([bool(np.isfinite(near[canon[f]]).any()) for f in faces])
        for _ in range(4):   # its edge rounded: a face beside it on two or more sides is taken in (no notches)
            beside = np.bincount(np.r_[ef[band[ef[:, 1]] & ~band[ef[:, 0]], 0], ef[band[ef[:, 0]] & ~band[ef[:, 1]], 1]],
                                 minlength=nf)
            if not (beside >= 2).any():
                break
            band |= beside >= 2
        pairs = ef[~band[ef].any(1)]
        adj = sp.coo_matrix((np.ones(len(pairs)), (pairs[:, 0], pairs[:, 1])), (nf, nf))
        _, piece = connected_components(adj, directed=False)
        if len({int(piece[i]) for i in np.flatnonzero(~band)}) != 1:
            return None   # the band would cut the head in two
        rim: dict[int, list[int]] = {}
        for (a, b), fs in zip(ev, ef):
            if band[fs].sum() == 1:
                rim.setdefault(int(a), []).append(int(b))
                rim.setdefault(int(b), []).append(int(a))
        if any(len(n) != 2 for n in rim.values()):
            return None   # an opening that touches itself: not a clean band
        openings, seen = 0, set()
        for start in rim:
            if start in seen:
                continue
            openings += 1
            stack = [start]
            while stack:
                w = stack.pop()
                if w not in seen:
                    seen.add(w)
                    stack.extend(rim[w])
        if openings % 2 or not 0 < openings // 2 <= tunnels:
            return None   # each band, an annulus, leaves two openings, and takes one tunnel away
        return band, openings

    kind_of: dict[int, str] = {}
    for wanted in kinds:
        for n, (length, loop) in enumerate(t["loops"]):
            if sum(k == wanted for k, _ in taken) >= most:
                break
            mirror = _mirror(t, loop)
            if mirror is None:
                continue
            centre = co[loop].mean(0)
            if n not in kind_of:
                kind_of[n] = "bridge" if _inside(centre, v, faces) else "hole"
            kind = kind_of[n]
            if kind != wanted or any(k == kind and min(np.linalg.norm(c - centre),
                                                         np.linalg.norm(c * [-1, 1, 1] - centre)) < apart
                                     for k, c in taken):
                continue
            if not any(band_of(loop, mirror, w) for w in widths[:1]):
                continue
            taken.append((kind, centre))
            for width in widths:
                found = band_of(loop, mirror, width)
                if found:
                    yield {"faces": np.flatnonzero(found[0]).tolist(), "loop_mm": round(length, 2),
                           "openings": found[1], "kind": kind, "centre": [round(float(x), 2) for x in centre],
                           "width_mm": width}


def tunnel_band(text: str, width: float = 0.5, samples: int = 60) -> dict[str, Any] | None:
    """The first of tunnel_bands at one width, or None."""
    return next(tunnel_bands(text, (width,), samples=samples), None)


def _inside(point: np.ndarray, v: np.ndarray, faces: list[list[int]], rays: int = 5) -> bool:
    """Whether a point is inside a closed mesh: most of a few rays in random directions cross it an odd number of
    times."""
    tris = np.array([(f[0], f[k], f[k + 1]) for f in faces for k in range(1, len(f) - 1)])
    t0, e1, e2 = v[tris[:, 0]], v[tris[:, 1]] - v[tris[:, 0]], v[tris[:, 2]] - v[tris[:, 0]]
    votes = 0
    for d in np.random.default_rng(3).normal(size=(rays, 3)):
        d = d / np.linalg.norm(d)
        h = np.cross(d, e2)
        det = (e1 * h).sum(1)
        ok = np.abs(det) > 1e-12
        inv = np.where(ok, 1 / np.where(ok, det, 1), 0)
        s = point - t0
        u = (s * h).sum(1) * inv
        q = np.cross(s, e1)
        w = (q * d).sum(1) * inv
        t = (e2 * q).sum(1) * inv
        votes += int((ok & (u >= 0) & (w >= 0) & (u + w <= 1) & (t > 1e-9)).sum() % 2)
    return votes > rays // 2


def face_map(before: str, after: str) -> list[int]:
    """For each face of the repaired head (after), the face of the head it was repaired from (before) with the same
    corners, or -1 for a face the repair made. A corner is matched to the vertex within 0.0001 mm of it; a head whose
    faces are the same corners in the same order (a tidy only moves vertices: decision 180) keeps every face."""
    from scipy.spatial import cKDTree
    v0, f0 = _faces(before)
    v1, f1 = _faces(after)
    if len(v0) == len(v1) and f0 == f1:
        return list(range(len(f1)))
    _, canon = np.unique(v0, axis=0, return_inverse=True)
    canon = canon.ravel()
    dist, near = cKDTree(v0).query(v1)
    same = np.where(dist < 1e-4, canon[near], -1)
    old = {frozenset(canon[c] for c in f): i for i, f in enumerate(f0)}
    return [old.get(frozenset(int(same[c]) for c in f), -1) if all(same[c] >= 0 for c in f) else -1 for f in f1]


def vertex_map(before: str, after: str) -> list[int]:
    """For each vertex of the repaired head (after), the vertex of the head it was repaired from (before) within
    0.0001 mm of it, or -1 for a new one: a hand edit's moves follow their vertices (decision 180)."""
    from scipy.spatial import cKDTree
    v0, v1 = _faces(before)[0], _faces(after)[0]
    dist, near = cKDTree(v0).query(v1)
    return np.where(dist < 1e-4, near, -1).astype(int).tolist()


def doublets(text: str) -> int:
    """How many vertices lie on only two edges (two faces wrapped round them, folded: decision 180)."""
    v, faces = _faces(text)
    _, canon = np.unique(v, axis=0, return_inverse=True)
    canon = canon.ravel()
    near: dict[int, set[int]] = {}
    for f in faces:
        f = [int(canon[c]) for c in f]
        for a, b in zip(f, f[1:] + f[:1]):
            near.setdefault(a, set()).add(b)
            near.setdefault(b, set()).add(a)
    return sum(len(s) <= 2 for s in near.values())


def degenerate_faces(text: str) -> int:
    """How many faces check_meshes.py counts degenerate (a needle corner, a sliver, a zero-length edge)."""
    from check_meshes import check
    return len(check(text)["_faces"]["degenerate"])


def _run_repairer(text: str, work: Path, executable: Path, env: dict[str, str],
                  lining: list[int] | None = None, dome: float | None = None,
                  fill: str = "grid", tidy: bool = False) -> tuple[str, dict[str, Any] | None, str]:
    """repair_head_mesh.py on an OBJ's text: (the repaired OBJ's text without materials, its report, the log's tail)."""
    source, out, plug = (work.with_name(work.stem + s) for s in ("__in.obj", "__out.obj", "__plug.json"))
    source.write_text(text)
    command = [str(executable), "--background", "--factory-startup", "--python-exit-code", "1", "--python",
               str(REPAIRER), "--", "--input", str(source), "--output", str(out)]
    if lining:
        plug.write_text(json.dumps(lining))
        command += ["--plug", str(plug), "--fill", fill] + ([] if dome is None else ["--dome", str(dome)])
    if tidy:
        command.append("--tidy")
    try:
        proc = subprocess.run(command, capture_output=True, text=True, env=env)
        line = next((ln for ln in proc.stdout.splitlines() if ln.startswith("[repair] {")), None)
        done = json.loads(line[len("[repair] "):]) if line and not proc.returncode else None
        repaired = out.read_text() if out.is_file() else ""
    finally:
        for f in (source, out, plug):
            f.unlink(missing_ok=True)
    tail = " | ".join([ln for ln in (proc.stdout + proc.stderr).splitlines() if ln.strip()][-3:])
    return repaired, done, tail


def tidy_head(text: str, work: Path, executable: Path,
              env: dict[str, str]) -> tuple[str, dict[str, Any]] | None:
    """The head with its degenerate and crossing faces mended by moving vertices (repair_head_mesh.py --tidy), and
    what the tidy did; None if it mended nothing, or would change a face or add a degenerate one."""
    result, done, _ = _run_repairer(text, work, executable, env, tidy=True)
    if not done or not result or _faces(result)[1] != _faces(text)[1] or not healthy(defects(result)):
        return None
    t = done["tidy"]
    fewer = t["degenerate"][1] < t["degenerate"][0] or t["crossing_faces"][1] < t["crossing_faces"][0]
    if not fewer or degenerate_faces(result) > degenerate_faces(text):
        return None
    v0, v1 = _faces(text)[0], _faces(result)[0]
    moved = np.flatnonzero(np.linalg.norm(v1 - v0, axis=1) > 1e-5)   # not the export's rounding (32-bit floats)
    # where each vertex the tidy moved was, so a hand edit that moved vertices too can keep its own (decision 180)
    t["moved_from"] = [[int(i), *map(float, v0[i])] for i in moved]
    return result, t


def repair_head(breed: str, folder: Path, executable: Path, env: dict[str, str]) -> dict[str, Any] | None:
    """Close the cracks a passed head was left with (decision 176), plug a passage right through it (decision 177)
    and cut out its other tunnels (decision 179): pipelines/blender/repair_head_mesh.py, in place. None for a sound
    head with no tunnel. Writes repair.json (what was wrong, what it did, and for each face of the repaired head the face it was, face_from, -1 for a new one, so what
    later steps hold per face can follow) and adds a summary to report.json. RuntimeError if the mesh could not be
    closed or a tunnel stays; the head is then left as it was."""
    path = folder / f"{stem(breed)}.obj"
    text = path.read_text()
    found = defects(text)
    work = folder / f"{stem(breed)}__repairing"
    current, did = text, {}
    if not healthy(found):
        current, done, tail = _run_repairer(current, work, executable, env)
        after = defects(current) if current else None
        if done is None or not after or not healthy(after):
            raise RuntimeError(f"{breed}: the mesh could not be closed ({after or tail})")
        did.update(loose_faces=done["loose_faces"], cut_faces=done["cut_faces"])
        if done.get("doublets"):
            did["doublets"] = done["doublets"]
    elif doublets(current):   # a sound head with pleats: the repairer dissolves them (decision 180)
        result, done, tail = _run_repairer(current, work, executable, env)
        if done and result and healthy(defects(result)) and genus(result) == genus(current) \
                and done["crossings"][1] <= done["crossings"][0]:
            current, did["doublets"] = result, done["doublets"]
    plugged = []
    for _ in range(MAX_TUNNEL_CUTS):   # a passage first, then the other tunnels, each with its mirror image
        tunnels = genus(current)
        if tunnels <= 0:
            break
        lining = passage(current)
        cuts = iter([{"kind": "passage", "faces": lining}]) if lining else tunnel_bands(current, BAND_WIDTHS)
        tried, degenerate_before = [], degenerate_faces(current)
        # eyes domed (lower if the dome crosses the head), a band's caps flat: zipped shut where an opening is a slot,
        # then every opening zipped
        ways = [(d, "grid") for d in PASSAGE_DOMES] if lining else [(0.0, "auto"), (0.0, "zip")]
        attempts = ((cut, dome, fill) for cut in cuts for dome, fill in ways)
        for cut, dome, fill in attempts:   # the next way, band (wider, or round another loop), till one is clean
            result, done, tail = _run_repairer(current, work, executable, env, cut["faces"], dome, fill)
            said = f"{cut['kind']} {cut.get('loop_mm', '')} mm, band {cut.get('width_mm', '')} mm, {fill} {dome}"
            if done is None or not result or not healthy(defects(result)) or genus(result) >= tunnels:
                tried.append(f"{said}: not plugged ({tail})")
                continue
            if done["crossings"][1] > done["crossings"][0]:
                tried.append(f"{said}: its caps cross the head ({done['crossings'][1] - done['crossings'][0]} "
                             "face pairs)")
                continue
            made = degenerate_faces(result) - degenerate_before
            if made > 0:
                tried.append(f"{said}: {made} degenerate faces")
                continue
            cut = {**cut, "fill": fill, "dome": dome}
            break
        else:
            raise RuntimeError(f"{breed}: {tunnels} tunnel(s) left that could not be cut out cleanly: "
                               + "; ".join(tried or ["no band leaves the head in one piece"]))
        current = result
        plugged.append({**{k: x for k, x in cut.items() if k != "faces"}, **done["plugged"],
                        "genus": [tunnels, genus(current)], "crossings": done["crossings"]})
    if genus(current) > 0:
        raise RuntimeError(f"{breed}: still {genus(current)} tunnel(s) after {MAX_TUNNEL_CUTS} cuts")
    if plugged:
        did["plugged"] = plugged
    face_from = face_map(text, current)   # before the tidy, which moves vertices but keeps every face in its place
    vertex_from = vertex_map(text, current)
    tidied = tidy_head(current, work, executable, env)
    if tidied:
        current, did["tidied"] = tidied
    if not did:
        return None
    repaired = with_material(current, text, f"{stem(breed)}.mtl")
    summary = {"before": {**found, "genus": genus(text) if healthy(found) else None},
               "after": {**defects(repaired), "genus": genus(repaired)},
               "faces": [len(_faces(text)[1]), len(face_from)], **did,
               "new_faces": sum(f < 0 for f in face_from),
               "faces_gone": len(_faces(text)[1]) - len({f for f in face_from if f >= 0}),
               "head_sha": hashlib.sha1(repaired.encode()).hexdigest()[:16]}
    earlier = folder / "repair.json"   # a repair of a repaired head: face_from is from the head it replaces
    if earlier.is_file():
        summary["earlier"] = {k: x for k, x in json.loads(earlier.read_text()).items()
                              if k not in ("face_from", "vertex_from")}
    path.write_text(repaired)
    (folder / "repair.json").write_text(json.dumps({"breed_id": breed, **summary, "face_from": face_from,
                                                    "vertex_from": vertex_from}) + "\n")
    report = folder / "report.json"
    if report.is_file():
        r = json.loads(report.read_text())
        r["repair"] = summary
        report.write_text(json.dumps(r, indent=1) + "\n")
    return summary


def oriented_heads(source: Path) -> dict[str, Path]:
    """Every oriented head step 03 wrote: breed -> its folder (<breed>/<breed>__head.obj, MTL and textures)."""
    if not source.is_dir():
        return {}
    return {d.name: d for d in sorted(source.iterdir()) if d.is_dir() and (d / f"{stem(d.name)}.obj").is_file()}


def condition_breed(breed: str, oriented: Path, out: Path, attempts: str, executable: Path, env: dict[str, str],
                    timeout: float, accepted: dict[str, str] | None = None) -> dict[str, Any]:
    started = time.monotonic()
    work = out / "work" / breed
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    command = [str(executable), "--background", "--factory-startup", "--python-exit-code", "1", "--python",
               str(DRIVER), "--", "--input", str(oriented / f"{stem(breed)}.obj"), "--work", str(work),
               "--attempts", attempts, "--conditioner", str(CONDITIONER)]
    error = None
    with (work / "blender.log").open("w") as log:
        try:
            subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, env=env, timeout=timeout, check=False)
        except subprocess.TimeoutExpired:
            error = f"Blender timed out after {timeout:.0f} s"
    result_path = work / "result.json"
    if error is None and not result_path.is_file():
        error = "Blender wrote no result (crashed?)"
    result = (json.loads(result_path.read_text()) if error is None
              else {"status": "failed", "stage": "blender", "error": error})
    result["seconds"] = round(time.monotonic() - started, 1)
    if accepted:
        result = accept(result, accepted)
    folder = file_result(breed, out, oriented, work, result)
    shutil.rmtree(work, ignore_errors=True)
    if result["status"] == "passed":
        try:
            fixed = repair_head(breed, folder, executable, env)
        except RuntimeError as exc:   # filed as conditioned; the open mesh is reported, not hidden
            fixed = {"error": str(exc)}
        if fixed:
            result["repair"] = fixed
    return {"breed_id": breed, "folder": str(folder), **result}


def line_for(result: dict[str, Any], out: Path) -> str:
    breed, status = result["breed_id"], result["status"]
    where = Path(result["folder"]).relative_to(out) if "folder" in result else ""
    if "error" in result:
        return f"FAIL {breed}: {result['error']} ({result.get('stage', '?')}) {where}"
    pick = result.get("chosen") if status == "passed" else result.get("best")
    if not pick:
        return f"FAIL {breed}: every attempt errored {where}"
    a = pick["after"]
    figures = (f"{pick['keep_side'].lower()} side, blend {pick['blend_rings']}: crease p95 "
               f"{pick['before']['crease_p95']:.1f}° → {a['crease_p95']:.1f}° (limit {a['crease_limit']:.1f}°)")
    not_quads = (pick.get("quads_at_seam") or {}).get("left", 0)
    if not_quads:
        figures += f"; {not_quads} face(s) at the seam not made quads (each half)"
    if status == "passed" and "accepted" in result:
        return f"ACCEPTED {breed}: fails {', '.join(result['accepted']['failed_checks'])} but accepted by eye; " \
               f"{figures} {where}"
    if status == "passed":
        return f"PASS {breed}: {figures}{repair_note(result.get('repair'))} {where}"
    return f"FAIL {breed}: {', '.join(pick['reasons'])}; best {figures}; " \
           f"{a['failing_seam_vertices']} seam vertices selected {where}"


def repair_note(fixed: dict[str, Any] | None) -> str:
    if not fixed:
        return ""
    if "error" in fixed:
        return f"; NOT CLOSED: {fixed['error']}"
    b, said = fixed["before"], []
    if "cut_faces" in fixed:
        said.append(f"cracks closed ({b['open_edges']} open edges, {b['pieces'] - 1} loose pieces)")
    for p in fixed.get("plugged", []):
        said.append({"passage": "a passage through the head plugged", "bridge": "a bridge cut",
                     "hole": "a hole closed"}[p["kind"]] + f" ({p['caps']} openings capped)")
    if fixed.get("doublets"):
        said.append(f"{fixed['doublets']} doublets dissolved")
    if "tidied" in fixed:
        t = fixed["tidied"]
        said.append(f"tidied (degenerate faces {t['degenerate'][0]} to {t['degenerate'][1]}, crossing faces "
                    f"{t['crossing_faces'][0]} to {t['crossing_faces'][1]}, vertices moved up to "
                    f"{t['most_moved_mm']} mm)")
    return f"; {' and '.join(said)}: {fixed['faces_gone']} faces gone, {fixed['new_faces']} new"


def repair_passed(breeds: list[str], out: Path) -> int:
    """--repair: close the cracks of heads already filed under passed/ (decision 176); a sound head is left as it is."""
    executable, env = blender()
    bad = 0
    for breed in breeds:
        folder = out / "passed" / breed
        try:
            fixed = repair_head(breed, folder, executable, env)
        except RuntimeError as exc:
            print(f"FAIL {exc}", flush=True)
            bad += 1
            continue
        print(f"{'REPAIRED' if fixed else 'SOUND'} {breed}{repair_note(fixed)}", flush=True)
    return 1 if bad else 0


def compact(result: dict[str, Any]) -> dict[str, Any]:
    """A results.jsonl/failures.jsonl line: the verdicts, not every attempt's statistics."""
    keep = {k: result[k] for k in ("breed_id", "status", "folder", "stage", "error", "seconds", "accepted")
            if k in result}
    pick = result.get("chosen") or result.get("best")
    if pick:
        keep["attempt"] = {k: pick.get(k) for k in ("keep_side", "blend_rings", "reasons", "before", "after")}
    keep["attempts_tried"] = len(result.get("attempts", []))
    return keep


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source", type=Path, default=DEFAULT_SOURCE,
                    help="the oriented heads, <breed>/<breed>__head.obj (step 03's output)")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--breed", action="append", default=[], help="breed id; repeatable (default: every head)")
    ap.add_argument("--jobs", type=int, default=max(1, min(4, (os.cpu_count() or 2) // 2)),
                    help="Blender processes at once")
    ap.add_argument("--attempts", default=DEFAULT_ATTEMPTS, help="KEEP:BLEND_RINGS in order, comma-separated")
    ap.add_argument("--timeout", type=float, default=900.0, help="seconds per breed")
    group = ap.add_mutually_exclusive_group()
    group.add_argument("--force", action="store_true", help="redo breeds already filed under passed/ or failed/")
    group.add_argument("--retry-failed", action="store_true", help="redo the breeds filed under failed/")
    group.add_argument("--repair", action="store_true",
                       help="only close the cracks of heads already filed under passed/ (decision 176), in place; "
                            "then 05_face_regions.py --follow-repair carries step 05 and the views over")
    args = ap.parse_args(argv)
    if args.repair:
        filed = sorted(d.name for d in (args.out / "passed").iterdir() if (d / f"{stem(d.name)}.obj").is_file())
        unknown = set(args.breed) - set(filed)
        if unknown:
            raise SystemExit(f"not filed under passed/: {sorted(unknown)}")
        return repair_passed(args.breed or filed, args.out.resolve())
    parse_attempts(args.attempts)
    by_hand = accepted_by_hand()
    out = args.out.resolve()
    heads = oriented_heads(args.source)
    selected = set(args.breed)
    unknown = selected - set(heads)
    if unknown:
        raise SystemExit(f"no oriented head for {sorted(unknown)} in {args.source}: run step 03 first "
                         f"(python scripts/heads/03_orient.py --breed {' --breed '.join(sorted(unknown))})")
    if not heads:
        raise SystemExit(f"no oriented heads in {args.source}: run step 03 first (python scripts/heads/03_orient.py)")
    todo, skipped = [], []
    for breed in heads:
        if selected and breed not in selected:
            continue
        passed, failed = (out / "passed" / breed / "report.json").is_file(), (out / "failed" / breed / "report.json").is_file()
        if not args.force and (passed or (failed and not args.retry_failed)):
            skipped.append(breed)
            continue
        if passed or failed:
            shutil.rmtree(out / ("passed" if passed else "failed") / breed, ignore_errors=True)
        todo.append(breed)
    executable, env = blender()
    out.mkdir(parents=True, exist_ok=True)
    print(f"{len(todo)} heads to condition with {args.jobs} Blender process(es); {len(skipped)} already filed "
          f"(--force or --retry-failed to redo). Output: {out}", flush=True)
    lock = threading.Lock()
    results: list[dict[str, Any]] = []
    started = time.monotonic()
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futures = {}
        for breed in todo:
            entry = by_hand.get(breed)
            futures[pool.submit(condition_breed, breed, heads[breed], out,
                                entry["accept"] if entry else args.attempts, executable, env, args.timeout,
                                entry)] = breed
        for n, future in enumerate(as_completed(futures), 1):
            breed = futures[future]
            try:
                result = future.result()
            except Exception as exc:  # a bug in filing one breed must not stop the others
                result = {"breed_id": breed, "status": "failed", "stage": "filing",
                          "error": f"{type(exc).__name__}: {exc}"}
            results.append(result)
            with lock:
                print(f"[{n}/{len(todo)}] {line_for(result, out)}", flush=True)
                with (out / "results.jsonl").open("a") as fh:
                    fh.write(json.dumps(compact(result)) + "\n")
                if result["status"] != "passed":
                    with (out / "failures.jsonl").open("a") as fh:
                        fh.write(json.dumps(compact(result)) + "\n")
    shutil.rmtree(out / "work", ignore_errors=True)
    failed = sorted(r["breed_id"] for r in results if r["status"] != "passed")
    summary = {"out": str(out), "attempts": args.attempts, "conditioned": len(results),
               "passed": len(results) - len(failed), "failed": len(failed), "skipped": len(skipped),
               "failed_breeds": failed,
               "accepted_by_eye": sorted(r["breed_id"] for r in results if "accepted" in r),
               "minutes": round((time.monotonic() - started) / 60, 1)}
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
