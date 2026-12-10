"""Blender driver for step 06, unwrap (scripts/heads/unwrap_heads.py): cut a head's seam at the back, unwrap it with
minimum stretch, and bake its artwork's diffuse colour into a texture on the new UVs.

    blender --background --factory-startup --python pipelines/blender/unwrap_head.py -- \\
        --work DIR --head BREED=PATH [--head ...] [--size 2048] [--render]

Input: the grouped OBJ of step 05 (<breed>__head.obj, its MTL and base-colour texture beside it), in the head frame:
Y up, Z front, mirrored about X = 0 with one edge line of vertices on the plane (decision 156). Blender's importer
turns the object, not the data, so the mesh data is in that frame.

1. The plane. A face is seen from the front when it faces forward (its normal has +Z) and a ray from its centre or
   from a point near one of its corners straight forward (+Z) leaves the head without hitting it: some of it is
   visible in an orthographic view from the front. The frontal plane z = z_cut goes through the rearmost point of the
   rearmost such face, wherever it is (on top of the head, at the side or under the jaw): the furthest back plane wins.
2. The seam: the midline edges (both ends on X = 0) behind that plane (both ends at z <= z_cut), the one connected
   run that holds the rearmost point of the midline, from where the midline crosses the plane over the top, down the
   back of the head, to where it crosses it underneath. Every other seam flag is cleared. By default (--ears
   attached, decision 178) that is the only seam: the head is one island, the ears in one piece with it, so artwork
   runs on from the face onto the ears; every head is genus 0 (decision 179), so it lies flat without folds. With
   --ears rim, each ear also gets a seam from the back seam across the nape to its root and along its rim to its tip,
   opening it like a book. With --ears cut (decision 160, the old default), each ear is cut off at its
   root as well, along the border between step 05's ear faces and the rest (regions.json beside the OBJ), so ears are
   islands of their own: a hanging ear in one piece with the head folds over in the unwrap (decision 160). That
   border is smoothed first (clean_ears): step 05's follows the quad grid in notches and spikes, which made ragged
   islands; the ears trade faces with the face and crest only, and the labels as cut are this step's regions.json
   (decision 161). And each
   ear is split into its two sides (front and back of a flap, inside and outside of a cup): cut off at its root, a
   flap is still a folded mitten that cannot lie flat. The sides are its faces facing either way along the ear's
   thinnest axis, smoothed by their neighbours, stray bits joined to the side around them.
3. Unwrap: a new UV map, Blender's Minimum Stretch (SLIM) unwrap with that seam, holes filled, no flipped faces. On
   some heads SLIM lays an island on a point or blows it up; then it is tried again with holes left open, then with
   10 iterations, then Angle Based, keeping the first acceptable layout (nothing collapsed, under half the surface
   off the mean texel density by more than two, at most 25 flipped faces) or else the best; then
   the layout stood up (the face's midline vertical, the top of the head up), packed with a margin and centred.
   Then untangled (decision 183): each flipped triangle's neighbourhood is laid out again in the UVs alone, a Tutte
   patch with its rim held or, where that still folds, each UV moved on its own into its kernel, until none is
   flipped; the island's edge never moves, so nothing can overlap.
   Reported per face (the heads are quads; each is measured on its two triangles): the stretch from the Jacobian
   (singular values s1 >= s2), the angle stretch s1/s2 and the area scale s1*s2 against the head's mean, as
   percentiles, and the faces flipped.
4. Bake: the artwork's base colour (map_Kd) through the original UVs into an Emission shader, baked with Cycles
   (type EMIT, one sample: the texel colour with no light or shading) into a new image on the new UVs, the margin
   extended. Only the diffuse colour is kept: no metallic, roughness or normal map. Checked by sampling triangles at
   random: the original texture at the old UVs against the baked one at the new.

Writes per head, in <work>/<breed>/: <breed>__head_basecolor.png (the baked texture), uv.npz (every face corner's new
UV in Blender's loop order, with each loop's vertex), regions.json (step 05's with the ears as cut) and unwrap.json
(the plane, the seam, the stretch and the bake check); with --render, the head textured from the front, back, side and three-quarter, the seam drawn in red. Prints
"[unwrap] {json}" per head.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
import traceback
from collections import defaultdict
from pathlib import Path

import numpy as np

SEAM_COLOUR = (0.9, 0.1, 0.1)


def import_head(path: Path):
    import bpy
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.wm.obj_import(filepath=str(path))
    meshes = [o for o in bpy.context.scene.objects if o.type == 'MESH']
    if len(meshes) != 1:
        raise RuntimeError(f"{path} gave {len(meshes)} mesh objects; expected one (import without Split by Group)")
    obj = meshes[0]
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    return obj


def frontal_plane(me) -> tuple[float, int, int]:
    """(z_cut, the deciding face, how many faces are seen from the front)."""
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    co = [v.co.copy() for v in me.vertices]
    bvh = BVHTree.FromPolygons(co, [p.vertices[:] for p in me.polygons])
    size = max(max(c[i] for c in co) - min(c[i] for c in co) for i in range(3))
    lift, forward = Vector((0, 0, 1e-4 * size)), Vector((0, 0, 1))
    z_cut, who, seen = math.inf, -1, 0
    for p in me.polygons:
        if p.normal.z <= 0:
            continue
        c = p.center
        for q in [c] + [c.lerp(co[i], 0.8) for i in p.vertices]:
            if bvh.ray_cast(q + lift, forward)[0] is None:
                seen += 1
                back = min(co[i].z for i in p.vertices)
                if back < z_cut:
                    z_cut, who = back, p.index
                break
    if who < 0:
        raise RuntimeError("no face is seen from the front (is the head turned?)")
    return z_cut, who, seen


def back_seam(me, z_cut: float) -> tuple[list[int], list[int], dict]:
    """The midline edges behind z_cut, as (edge indices, the path's vertices in order, notes)."""
    on_plane = np.array([abs(v.co.x) < 1e-5 for v in me.vertices])
    z = np.array([v.co.z for v in me.vertices])
    midline = [e for e in me.edges if on_plane[e.vertices[0]] and on_plane[e.vertices[1]]]
    if not midline:
        raise RuntimeError("no edges on the plane X = 0: is the head conditioned (step 04)?")
    behind = [e for e in midline if z[e.vertices[0]] <= z_cut and z[e.vertices[1]] <= z_cut]
    if not behind:
        raise RuntimeError(f"no midline edge behind the plane z = {z_cut:.2f}")
    adj: dict[int, list[tuple[int, int]]] = defaultdict(list)
    for e in behind:
        a, b = e.vertices
        adj[a].append((b, e.index))
        adj[b].append((a, e.index))
    rearmost = min(adj, key=lambda v: z[v])
    keep, stack = {rearmost}, [rearmost]
    while stack:
        for w, _ in adj[stack.pop()]:
            if w not in keep:
                keep.add(w)
                stack.append(w)
    edges = sorted({ei for v in keep for _, ei in adj[v]})
    ends = [v for v in keep if len(adj[v]) == 1]
    branched = [v for v in keep if len(adj[v]) > 2]
    path, notes = [], {}
    if len(ends) == 2 and not branched:
        prev, cur = None, ends[0]
        while True:
            path.append(cur)
            nxt = [w for w, _ in adj[cur] if w != prev]
            if not nxt:
                break
            prev, cur = cur, nxt[0]
    else:
        notes["seam_shape"] = f"{len(ends)} ends, {len(branched)} branch points (expected one open path)"
    dropped = len(behind) - len(edges)
    if dropped:
        notes["dropped_midline_edges"] = dropped   # behind the plane but not joined to the back of the head
    return edges, path, notes


def unwrap_attempts(iterations: int) -> list[tuple[str, dict]]:
    """Minimum Stretch is unstable on some heads: at one setting it lays an island on a point or blows it up, at
    another it does not. So the settings are tried in turn until one is acceptable, Angle Based last."""
    return [("MINIMUM_STRETCH", {"iterations": iterations, "fill_holes": True}),
            ("MINIMUM_STRETCH", {"iterations": iterations, "fill_holes": False}),
            ("MINIMUM_STRETCH", {"iterations": 10, "fill_holes": True}),
            ("ANGLE_BASED", {"fill_holes": True})]


def acceptable(st: dict) -> bool:
    return (st["collapsed_area"] < 0.001 and st["area_outside_half_to_double"] < 0.5 and st["flipped_faces"] <= 25
            and st.get("overlap", 0.0) < 0.001)


def overlap(me, layer: str, res: int = 1024) -> float:
    """The share of the laid-out area covered more than once: every triangle rasterised (pixel centres inside it) at
    res x res over the layout's bounds. A fold that flips no face (one part of the island laid over another) shows
    here and not in flipped_faces."""
    me.calc_loop_triangles()
    tri = np.empty(len(me.loop_triangles) * 3, np.int32)
    me.loop_triangles.foreach_get("loops", tri)
    uv = np.empty(len(me.loops) * 2)
    me.uv_layers[layer].data.foreach_get("uv", uv)
    uv = uv.reshape(-1, 2)
    lo, hi = uv.min(0), uv.max(0)
    q = (uv - lo) / max(float((hi - lo).max()), 1e-12) * (res - 1)
    t = q[tri.reshape(-1, 3)]
    count = np.zeros((res, res), np.int16)
    x0 = np.floor(t[:, :, 0].min(1)).astype(int)
    x1 = np.ceil(t[:, :, 0].max(1)).astype(int)
    y0 = np.floor(t[:, :, 1].min(1)).astype(int)
    y1 = np.ceil(t[:, :, 1].max(1)).astype(int)
    for k in range(len(t)):
        ys, xs = np.mgrid[y0[k]:y1[k] + 1, x0[k]:x1[k] + 1]
        px, py = xs + 0.0, ys + 0.0
        a, b, c = t[k]
        d1 = (px - b[0]) * (a[1] - b[1]) - (a[0] - b[0]) * (py - b[1])
        d2 = (px - c[0]) * (b[1] - c[1]) - (b[0] - c[0]) * (py - c[1])
        d3 = (px - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (py - a[1])
        inside = ~(((d1 < 0) | (d2 < 0) | (d3 < 0)) & ((d1 > 0) | (d2 > 0) | (d3 > 0)))
        count[ys[inside], xs[inside]] += 1
    covered = (count > 0).sum()
    return round(float((count > 1).sum() / max(covered, 1)), 4)


def attempt_score(attempt: dict) -> tuple:
    st = attempt["stretch"]
    return (st["collapsed_area"] >= 0.001, st.get("overlap", 0.0) >= 0.001,
            st["area_outside_half_to_double"] + st["collapsed_area"], st["flipped_faces"])


def unwrap_with(me, layer: str, seam_path: list[int], method: str, options: dict, margin: float):
    """Unwrap with one method, stand the layout up, pack it and centre it; return the UVs and the turn."""
    import bpy
    if layer in me.uv_layers:   # a fresh map for every attempt: a failed one must not seed the next
        me.uv_layers.remove(me.uv_layers[layer])
    me.uv_layers.new(name=layer)
    me.uv_layers.active = me.uv_layers[layer]
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    extra = {"no_flip": True} if method == "MINIMUM_STRETCH" else {}
    bpy.ops.uv.unwrap(method=method, correct_aspect=True, margin_method='FRACTION', margin=margin, **options,
                      **extra)
    bpy.ops.object.mode_set(mode='OBJECT')
    uv = np.empty(len(me.loops) * 2, np.float32)
    me.uv_layers[layer].data.foreach_get("uv", uv)
    if not np.isfinite(uv).all():
        uv = np.nan_to_num(uv, nan=0.0, posinf=0.0, neginf=0.0)
        me.uv_layers[layer].data.foreach_set("uv", uv)
    turned = stand_up(me, layer, seam_path)
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.uv.select_all(action='SELECT')
    bpy.ops.uv.pack_islands(rotate=False, margin_method='FRACTION', margin=margin, shape_method='CONCAVE')
    bpy.ops.object.mode_set(mode='OBJECT')
    me.uv_layers[layer].data.foreach_get("uv", uv)
    uv = uv.reshape(-1, 2)
    uv += (1 - uv.max(0) - uv.min(0)) / 2   # the layout centred in the texture
    me.uv_layers[layer].data.foreach_set("uv", uv.ravel())
    return uv.copy(), turned


def ear_roots(me, face_region: np.ndarray, ears: int = 4) -> list[int]:
    """The edges between an ear face and any other face."""
    loop_edge = np.empty(len(me.loops), np.int32)
    me.loops.foreach_get("edge_index", loop_edge)
    totals = np.empty(len(me.polygons), np.int32)
    me.polygons.foreach_get("loop_total", totals)
    is_ear = np.repeat(face_region == ears, totals)
    on_ear = np.bincount(loop_edge, weights=is_ear, minlength=len(me.edges))
    on_other = np.bincount(loop_edge, weights=~is_ear, minlength=len(me.edges))
    return np.flatnonzero((on_ear > 0) & (on_other > 0)).tolist()


def loops_of(me) -> dict[str, np.ndarray]:
    """Every face corner's face, vertex and edge, in Blender's loop order."""
    totals = np.empty(len(me.polygons), np.int32)
    me.polygons.foreach_get("loop_total", totals)
    out = {"face": np.repeat(np.arange(len(me.polygons)), totals)}
    for key, attr in (("vertex", "vertex_index"), ("edge", "edge_index")):
        out[key] = np.empty(len(me.loops), np.int32)
        me.loops.foreach_get(attr, out[key])
    return out


def face_adjacency(me):
    return face_adjacency_of(loops_of(me))


def face_adjacency_of(loops: dict[str, np.ndarray]):
    """For every face, the faces sharing an edge with it, and for every edge, its faces."""
    loop_e, loop_f = loops["edge"], loops["face"]
    edge_faces: dict[int, list[int]] = defaultdict(list)
    for e, f in zip(loop_e.tolist(), loop_f.tolist()):
        edge_faces[e].append(f)
    neighbours: dict[int, list[int]] = defaultdict(list)
    for fs in edge_faces.values():
        if len(fs) == 2:
            neighbours[fs[0]].append(fs[1])
            neighbours[fs[1]].append(fs[0])
    return neighbours, edge_faces


def _pieces(faces, neighbours, inside) -> list[list[int]]:
    seen, out = set(), []
    for f in faces:
        if f in seen:
            continue
        piece, stack = [], [f]
        seen.add(f)
        while stack:
            g = stack.pop()
            piece.append(g)
            for h in neighbours[g]:
                if h not in seen and inside(h, g):
                    seen.add(h)
                    stack.append(h)
        out.append(piece)
    return out


def blur(x: np.ndarray, loops: dict[str, np.ndarray], weight: np.ndarray | None = None, steps: int = 1) -> np.ndarray:
    """x per face averaged over its neighbourhood: each step takes x to the vertices (the mean of their faces), then
    back to the faces (the mean of their corners), which on a quad grid is a 3 x 3 block of faces, the face itself
    weighted most. Only faces with weight count (a face's own value stays where none of its neighbourhood does)."""
    lf, lv = loops["face"], loops["vertex"]
    nf, nv = len(x), int(lv.max()) + 1
    w = np.ones(nf) if weight is None else weight.astype(float)
    num, den = x * w, w.copy()
    for _ in range(steps):
        vn = np.bincount(lv, num[lf], nv) / np.maximum(np.bincount(lv, None, nv), 1)
        vd = np.bincount(lv, den[lf], nv) / np.maximum(np.bincount(lv, None, nv), 1)
        cnt = np.bincount(lf, None, nf)
        num, den = np.bincount(lf, vn[lv], nf) / cnt, np.bincount(lf, vd[lv], nf) / cnt
    return np.where(den > 1e-9, num / np.maximum(den, 1e-12), x)


def majority(flags: np.ndarray, loops: dict[str, np.ndarray], steps: int, may_change: np.ndarray | None = None,
             weight: np.ndarray | None = None) -> np.ndarray:
    """flags smoothed: blurred over steps rings of faces and cut at a half (an exact half keeps its flag), so a
    border loses notches and spikes narrower than about steps faces and runs as straight as the grid lets it."""
    x = blur(flags.astype(float), loops, weight, steps)
    out = np.where(x > 0.5, True, np.where(x < 0.5, False, flags))
    return out if may_change is None else np.where(may_change, out, flags)


def clean_ears(face_region: np.ndarray, names: list[str], loops: dict[str, np.ndarray], neighbours,
               steps: int = 3, min_share: float = 0.05, swappable: tuple[str, ...] = ("face", "crest")
               ) -> tuple[np.ndarray, dict]:
    """The ear faces' border smoothed for the seam that cuts the ears off: step 05's border (often a hand edit)
    follows the quad grid in notches and spikes, which become the ears' ragged islands. The ears are smoothed by
    majority (steps rings) against the regions they may trade faces with (the face and the crest; never the eyes,
    nose, brows or muzzle), a piece of ear under min_share of all the ear faces is dropped, and a hole in an ear
    filled. A face that leaves the ears takes the label most of its neighbours outside them have. Returns the new
    labels and what changed."""
    ears = names.index("ears")
    is_ear = face_region == ears
    stats = {"added": 0, "removed": 0, "pieces_dropped": 0, "holes_filled": 0}
    if not is_ear.any():
        return face_region.copy(), stats
    may = is_ear | np.isin(face_region, [names.index(n) for n in swappable if n in names])
    new = majority(is_ear, loops, steps, may)
    pieces = _pieces(np.flatnonzero(new).tolist(), neighbours, lambda h, g: new[h])
    for piece in pieces:
        if len(piece) < min_share * new.sum():
            new[piece] = False
            stats["pieces_dropped"] += 1
    rest = _pieces(np.flatnonzero(~new).tolist(), neighbours, lambda h, g: not new[h])
    for hole in sorted(rest, key=len)[:-1]:   # all but the head around the ears
        if may[hole].all():
            new[hole] = True
            stats["holes_filled"] += 1
    out = face_region.copy()
    out[new & ~is_ear] = ears
    stats["added"] = int((new & ~is_ear).sum())
    gone = np.flatnonzero(is_ear & ~new)
    stats["removed"] = len(gone)
    left = set(gone.tolist())
    while left:   # from the outside in: each face the label most of its labelled neighbours outside the ears have
        done = {}
        for f in left:
            around = [out[h] for h in neighbours[f] if h not in left and out[h] != ears]
            if around:
                done[f] = max(set(around), key=around.count)
        if not done:
            fallback = names.index("face")
            done = {f: fallback for f in left}
        for f, r in done.items():
            out[f] = r
        left -= set(done)
    return out, stats


def ear_sides(me, face_region: np.ndarray, ears: int = 4, smooth: int = 6, min_share: float = 0.05) -> tuple[list[int], int]:
    """Each ear (a connected piece of ear faces) split into its two sides, so a flap cut off at its root does not
    have to lie flat as a folded mitten: the faces whose normal points along the ear's thinnest axis (the least
    principal axis of its face centres) against those pointing the other way. Along the rim the faces point across
    that axis and the sign is noise, so it is not the sign that is smoothed but how far each face points along the
    axis, blurred over the ear's own faces (smooth rings) and cut at zero: the split runs along the rim as a line.
    Any piece of a side under min_share of the ear is joined to the other side. Returns
    the seam edges between the sides and the number of ears."""
    loops = loops_of(me)
    neighbours, edge_faces = face_adjacency_of(loops)
    is_ear = face_region == ears
    ear_faces = np.flatnonzero(is_ear).tolist()
    if not ear_faces:
        return [], 0
    normals = np.empty(len(me.polygons) * 3)
    me.polygons.foreach_get("normal", normals)
    normals = normals.reshape(-1, 3)
    centres = np.empty(len(me.polygons) * 3)
    me.polygons.foreach_get("center", centres)
    centres = centres.reshape(-1, 3)
    along = np.zeros(len(me.polygons))
    pieces = _pieces(ear_faces, neighbours, lambda h, g: is_ear[h])
    for piece in pieces:
        pts = centres[piece]
        thin = np.linalg.svd(pts - pts.mean(0))[2][2]
        along[piece] = normals[piece] @ thin
    side = (blur(along, loops, is_ear, smooth) > 0) & is_ear
    for piece in pieces:
        for flag in (True, False):
            mine = [f for f in piece if side[f] == flag]
            for bit in _pieces(mine, neighbours, lambda h, g: is_ear[h] and side[h] == side[g]):
                if len(bit) < min_share * len(piece):
                    side[bit] = not flag
    seams = [e for e, fs in edge_faces.items()
             if len(fs) == 2 and is_ear[fs[0]] and is_ear[fs[1]] and side[fs[0]] != side[fs[1]]]
    return seams, len(pieces)


def _shortest(adj, start: dict[int, float], stop=None) -> tuple[dict[int, float], dict[int, tuple[int, int]]]:
    """Dijkstra over adj[v] = [(w, edge, cost)] from the vertices in start (at their given distances); stops early
    once the vertex stop is settled."""
    import heapq
    dist, back = dict(start), {}
    heap = [(d, v) for v, d in start.items()]
    heapq.heapify(heap)
    while heap:
        d, v = heapq.heappop(heap)
        if d > dist.get(v, math.inf):
            continue
        if v == stop:
            break
        for w, ei, c in adj[v]:
            if d + c < dist.get(w, math.inf):
                dist[w] = d + c
                back[w] = (v, ei)
                heapq.heappush(heap, (d + c, w))
    return dist, back


def ear_rim_seams(me, face_region: np.ndarray, ears: int, seam_edges: list[int], z_cut: float,
                  front_cost: float = 20.0, off_rim_cost: float = 8.0, smooth: int = 6,
                  min_share: float = 0.05) -> tuple[list[int], list[dict]]:
    """For the ears left on the head (--ears rim): one clean seam per ear, from the back seam across the back of the
    head to the ear's root and along its rim to its tip, so the ear opens like a book along its other edge, its two
    sides laid side by side and both joined to the head at the root, and the seam stays one tree (the island one
    disc). The tip is the ear vertex furthest from the root (along the ear's edges). On the head an edge in front of
    the frontal plane costs front_cost times its length; on the ear an edge costs more the further it is from the
    rim, where the ear's faces turn from one side to the other (how far each face points along the ear's thinnest
    axis, blurred over smooth rings as in ear_sides, is near zero there): up to off_rim_cost times its length.
    Returns the seam edges and, per ear, its faces, the seam's length on the ear and off it."""
    loops = loops_of(me)
    neighbours, edge_faces = face_adjacency_of(loops)
    is_ear = face_region == ears
    co = np.array([v.co[:] for v in me.vertices])
    normals = np.empty(len(me.polygons) * 3)
    me.polygons.foreach_get("normal", normals)
    normals = normals.reshape(-1, 3)
    centres = np.empty(len(me.polygons) * 3)
    me.polygons.foreach_get("center", centres)
    centres = centres.reshape(-1, 3)
    pieces = [p for p in _pieces(np.flatnonzero(is_ear).tolist(), neighbours, lambda h, g: is_ear[h])]
    pieces = [p for p in pieces if len(p) >= min_share * is_ear.sum()]
    along = np.zeros(len(me.polygons))
    for piece in pieces:
        pts = centres[piece]
        thin = np.linalg.svd(pts - pts.mean(0))[2][2]
        along[piece] = normals[piece] @ thin
    along = np.abs(blur(along, loops, is_ear, smooth))
    lv, lf = loops["vertex"], loops["face"]
    nv = len(me.vertices)
    v_along = np.bincount(lv, along[lf] * is_ear[lf], nv) / np.maximum(np.bincount(lv, is_ear[lf], nv), 1)
    v_ear = np.bincount(lv, is_ear[lf], nv) > 0
    v_head = np.bincount(lv, ~is_ear[lf], nv) > 0
    seam_v = {v for i in seam_edges for v in me.edges[i].vertices}
    out, report = [], []
    for piece in pieces:
        fv = np.unique(np.concatenate([me.polygons[f].vertices[:] for f in piece]))
        mine = np.zeros(nv, bool)
        mine[fv] = True
        top = max(float(v_along[fv].max()), 1e-9)
        adj_ear: dict[int, list] = defaultdict(list)
        adj: dict[int, list] = defaultdict(list)
        for e in me.edges:
            a, b = e.vertices
            length = float(np.linalg.norm(co[a] - co[b]))
            if mine[a] and mine[b]:
                cost = length * (1 + (off_rim_cost - 1) * min(1.0, (v_along[a] + v_along[b]) / (2 * top)))
                adj_ear[a].append((b, e.index, length))
                adj_ear[b].append((a, e.index, length))
            elif v_ear[a] and v_ear[b] and not (v_head[a] or v_head[b]):
                continue   # another ear
            else:
                cost = length * (front_cost if co[a, 2] > z_cut or co[b, 2] > z_cut else 1.0)
            adj[a].append((b, e.index, cost))
            adj[b].append((a, e.index, cost))
        root = [int(v) for v in fv if v_head[v]]
        if not root:
            continue
        reach, _ = _shortest(adj_ear, {v: 0.0 for v in root})
        tip = max((v for v in fv if v in reach), key=lambda v: reach[v])
        _, back = _shortest(adj, {v: 0.0 for v in seam_v}, stop=tip)
        v, on_ear, off_ear = tip, 0.0, 0.0
        while v in back:
            w, ei = back[v]
            length = float(np.linalg.norm(co[v] - co[w]))
            if mine[v] and mine[w] and not (v_head[v] and v_head[w]):
                on_ear += length
            else:
                off_ear += length
            out.append(ei)
            v = w
        report.append({"faces": len(piece), "tip": [round(float(c), 2) for c in co[tip]],
                       "seam_on_ear_mm": round(on_ear, 1), "seam_on_head_mm": round(off_ear, 1)})
    return out, report


def stand_up(me, layer: str, seam_path: list[int]) -> float:
    """Turn the UVs so the layout stands up: the face's midline (the X = 0 vertices off the seam) vertical, the top of
    the head (the seam's upper end) above the nose. Returns the turn in degrees."""
    uv = np.empty(len(me.loops) * 2, np.float32)
    me.uv_layers[layer].data.foreach_get("uv", uv)
    uv = uv.reshape(-1, 2).astype(float)
    loop_v = np.empty(len(me.loops), np.int32)
    me.loops.foreach_get("vertex_index", loop_v)
    co = np.array([v.co[:] for v in me.vertices])
    seam = set(seam_path)
    mid = np.array([abs(co[v, 0]) < 1e-5 and v not in seam for v in loop_v])
    if mid.sum() < 3:
        return 0.0
    pts = uv[mid]
    centre = pts.mean(0)
    _, _, vt = np.linalg.svd(pts - centre)
    axis = vt[0]
    top = co[loop_v[mid], 1]   # the head's own up: the midline point highest on the head should be highest in UV
    if np.dot(pts[np.argmax(top)] - pts[np.argmin(top)], axis) < 0:
        axis = -axis
    angle = math.atan2(axis[0], axis[1])   # turn axis onto +v
    c, s_ = math.cos(angle), math.sin(angle)
    rot = np.array([[c, -s_], [s_, c]])
    turned = (uv - centre) @ rot.T + centre
    me.uv_layers[layer].data.foreach_set("uv", turned.astype(np.float32).ravel())
    return math.degrees(angle)


UNTANGLE_RINGS = (2, 3, 4, 6, 8, 12, 16, 24, 32)   # how far round a fold a patch's UVs are set free, tried in turn
UNTANGLE_MOST = 4000          # the most UVs a patch sets free at once (a dense solve)
UNTANGLE_AREA = 1e-12         # the least twice-area of a moved UV triangle: edges ~1e-6, clear of float32 rounding
UNTANGLE_SWEEP_RINGS = (1, 2, 4, 8)   # how far round the folds still left the one-at-a-time sweeps reach
UNTANGLE_SWEEPS = 30          # sweeps per reach
UNTANGLE_CLEAR = 1e-7         # how far a swept UV keeps off each line it must stay to one side of (float32 is ~3e-8)


def untangle_uv(co: np.ndarray, loop_v: np.ndarray, uv: np.ndarray, tri: np.ndarray,
                fixed: np.ndarray | None = None) -> tuple[np.ndarray, dict]:
    """Unfold a layout's flipped triangles; the island's edge never moves. The UVs are joined where loops share a
    vertex and a UV (not across the seam). First, each flipped triangle gets a patch, the triangles within a few rings
    of it, whose inner UVs are placed again as a Tutte embedding (each the weighted mean of its neighbours, with
    mean-value weights from the 3D corner angles), the patch's rim held where it is; a patch that still folds grows
    and is tried again. Where the rim is too far from convex for that (a layout squeezed hard, near the seam's ends
    or round a pinched vertex), each inner UV near a fold is then moved on its own to the middle of its kernel, the
    region where every triangle round it lies the right way up, sweep after sweep, the region growing. A move never
    turns a triangle over, so the folds only go; with the edge fixed and nothing turned over, the island cannot lie
    over itself. co: vertex positions; loop_v: each loop's vertex; uv: each loop's UV; tri: Blender's loop
    triangles (loops); fixed: optionally, per loop, UVs held where they are as the island's edge is (a template's
    region borders). Returns the new loop UVs and a report."""
    key = np.c_[loop_v, np.round(uv * 1e7).astype(np.int64)]
    _, at, uvv = np.unique(key, axis=0, return_index=True, return_inverse=True)
    uvv = uvv.ravel()
    pos = uv[at].astype(np.float64).copy()
    T = uvv[tri]                                                   # triangles over the joined UVs
    P = co[loop_v[tri]]                                            # their 3D corners
    n = len(pos)

    def signed(t):
        a, b, c = pos[t[:, 0]], pos[t[:, 1]], pos[t[:, 2]]
        return (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])

    sign = 1.0 if signed(T).sum() >= 0 else -1.0                   # the layout may be laid out mirrored
    flipped = np.flatnonzero(sign * signed(T) < 0)
    report = {"flipped_triangles_before": int(len(flipped)), "patches": [], "swept": 0}
    if not len(flipped):
        report["flipped_triangles_after"] = 0
        return uv, report
    edges = np.sort(np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]), axis=1)
    ue, count = np.unique(edges, axis=0, return_counts=True)
    rim = np.zeros(n, bool)
    rim[ue[count == 1].ravel()] = True                             # the island's edge: never moved
    if fixed is not None:
        rim[uvv[np.asarray(fixed, bool)]] = True
    degree = np.bincount(T.ravel(), minlength=n)
    by_uv = np.argsort(T.ravel(), kind="stable")
    by_uv_start = np.searchsorted(T.ravel()[by_uv], np.arange(n + 1))
    # mean-value weights, per triangle corner: tan(angle / 2) over the length of each edge leaving that corner
    I, J, W = [], [], []
    for c in range(3):
        a, b, d = P[:, c], P[:, (c + 1) % 3], P[:, (c + 2) % 3]
        u, v = b - a, d - a
        lu, lv = np.linalg.norm(u, axis=1), np.linalg.norm(v, axis=1)
        cos = np.einsum("ij,ij->i", u, v) / np.maximum(lu * lv, 1e-30)
        half = np.tan(np.clip(np.arccos(np.clip(cos, -1, 1)), 1e-3, math.pi - 1e-2) / 2)
        I += [T[:, c], T[:, c]]
        J += [T[:, (c + 1) % 3], T[:, (c + 2) % 3]]
        W += [half / np.maximum(lu, 1e-9), half / np.maximum(lv, 1e-9)]
    I, J, W = np.stack(I, 1), np.stack(J, 1), np.stack(W, 1)      # per triangle: its six (from, to, weight)

    def place(free, patch) -> bool:
        """Tutte: the free UVs as the weighted mean of their neighbours across the patch; kept only if every
        triangle that moved lies the right way up, else put back."""
        idx = -np.ones(n, np.int64)
        idx[free] = np.arange(len(free))
        i, j, w = I[patch].ravel(), J[patch].ravel(), W[patch].ravel()
        keep = idx[i] >= 0
        i, j, w = idx[i[keep]], j[keep], w[keep]
        A = np.zeros((len(free), len(free)))
        np.add.at(A, (i, i), w)
        inner = idx[j] >= 0
        np.add.at(A, (i[inner], idx[j[inner]]), -w[inner])
        rhs = np.zeros((len(free), 2))
        np.add.at(rhs, i[~inner], w[~inner, None] * pos[j[~inner]])
        try:
            placed = np.linalg.solve(A, rhs)
        except np.linalg.LinAlgError:
            return False
        if not np.isfinite(placed).all():
            return False
        was = pos[free].copy()
        pos[free] = placed.astype(np.float32)   # as Blender keeps them: the check must hold after rounding
        moving = np.zeros(n, bool)
        moving[free] = True
        if (sign * signed(T[moving[T].any(1)]) > UNTANGLE_AREA).all():
            return True
        pos[free] = was
        return False

    for t0 in flipped:
        if sign * signed(T[[t0]])[0] >= 0:   # a patch round an earlier fold has seen to it
            continue
        inside = np.zeros(n, bool)
        inside[T[t0]] = True
        grown = 0
        for rings in UNTANGLE_RINGS:
            for _ in range(rings - grown):
                inside[T[inside[T].any(1)].ravel()] = True
            grown = rings
            patch = np.flatnonzero(inside[T].any(1))
            whole = np.bincount(T[patch].ravel(), minlength=n) == degree   # every triangle round it is in the patch
            free = np.flatnonzero(inside & whole & ~rim)
            if 0 < len(free) <= UNTANGLE_MOST and place(free, patch):
                report["patches"].append({"rings": rings, "moved": int(len(free))})
                break
    flipped = np.flatnonzero(sign * signed(T) < 0)
    for rings in UNTANGLE_SWEEP_RINGS:
        if not len(flipped):
            break
        near = np.zeros(n, bool)
        near[T[flipped].ravel()] = True
        for _ in range(rings):
            near[T[near[T].any(1)].ravel()] = True
        for _ in range(UNTANGLE_SWEEPS):
            for v in np.flatnonzero(near & ~rim):
                spot = kernel_middle(pos, T[by_uv[by_uv_start[v]:by_uv_start[v + 1]] // 3], v, sign)
                if spot is not None:
                    pos[v] = spot.astype(np.float32)
                    report["swept"] += 1
            flipped = np.flatnonzero(sign * signed(T) < 0)
            if not len(flipped):
                break
    report["flipped_triangles_after"] = int(len(flipped))
    return pos[uvv].astype(uv.dtype), report


def kernel_middle(pos: np.ndarray, tris: np.ndarray, v: int, sign: float) -> np.ndarray | None:
    """The middle (area centroid) of the region where UV v can sit with every triangle round it the right way up,
    UNTANGLE_CLEAR off each line it must keep to one side of; None when there is no such region. The region is the
    box round its neighbours clipped by one half-plane per triangle; it holds v's place unless v is in a fold, and a
    move to anywhere in it turns none of v's triangles over."""
    lines = []
    for t in tris:
        k = int(np.flatnonzero(t == v)[0])
        a, b = pos[t[(k + 1) % 3]], pos[t[(k + 2) % 3]]
        lines.append((a, b) if sign > 0 else (b, a))   # v must lie to the left of a -> b
    ring = np.array([p for line in lines for p in line])
    lo, hi = ring.min(0), ring.max(0)
    poly = [np.array(p) for p in ((lo[0], lo[1]), (hi[0], lo[1]), (hi[0], hi[1]), (lo[0], hi[1]))]
    for a, b in lines:
        d = b - a
        length = float(np.hypot(*d))
        if length < 1e-12:
            return None
        side = [(d[0] * (p[1] - a[1]) - d[1] * (p[0] - a[0])) / length - UNTANGLE_CLEAR for p in poly]
        out = []
        for i in range(len(poly)):
            j = (i + 1) % len(poly)
            if side[i] >= 0:
                out.append(poly[i])
            if (side[i] >= 0) != (side[j] >= 0):
                out.append(poly[i] + (poly[j] - poly[i]) * (side[i] / (side[i] - side[j])))
        poly = out
        if len(poly) < 3:
            return None
    x, y = np.array(poly).T
    cross = x * np.roll(y, -1) - np.roll(x, -1) * y
    area = cross.sum() / 2
    if abs(area) < 1e-18:
        return None
    return np.array([((x + np.roll(x, -1)) * cross).sum(), ((y + np.roll(y, -1)) * cross).sum()]) / (6 * area)


def untangle(me, layer: str) -> dict:
    """untangle_uv on a mesh's UV map, in place."""
    me.calc_loop_triangles()
    tri = np.empty(len(me.loop_triangles) * 3, np.int32)
    me.loop_triangles.foreach_get("loops", tri)
    loop_v = np.empty(len(me.loops), np.int32)
    me.loops.foreach_get("vertex_index", loop_v)
    co = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get("co", co)
    uv = np.empty(len(me.loops) * 2)
    me.uv_layers[layer].data.foreach_get("uv", uv)
    start = time.monotonic()
    new, report = untangle_uv(co.reshape(-1, 3), loop_v, uv.reshape(-1, 2), tri.reshape(-1, 3))
    me.uv_layers[layer].data.foreach_set("uv", new.ravel())
    return {**report, "seconds": round(time.monotonic() - start, 2)}


def stretch(me, layer: str) -> dict:
    """The UV map's stretch, per face: each face is measured on the triangles Blender splits it into (a quad's two),
    from their Jacobians: angle stretch s1/s2 and area scale s1*s2 (against the mean), as percentiles over those
    triangles (a quad's two are near enough the same size); a face is flipped when any of its triangles is."""
    me.calc_loop_triangles()
    tri = np.empty(len(me.loop_triangles) * 3, np.int32)
    me.loop_triangles.foreach_get("loops", tri)
    tri = tri.reshape(-1, 3)
    tri_face = np.empty(len(me.loop_triangles), np.int32)
    me.loop_triangles.foreach_get("polygon_index", tri_face)
    loop_v = np.empty(len(me.loops), np.int32)
    me.loops.foreach_get("vertex_index", loop_v)
    co = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    uv = np.empty(len(me.loops) * 2)
    me.uv_layers[layer].data.foreach_get("uv", uv)
    uv = uv.reshape(-1, 2)
    p = co[loop_v[tri]]
    e1, e2 = p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]
    n = np.cross(e1, e2)
    area2 = np.linalg.norm(n, axis=1)
    len1 = np.linalg.norm(e1, axis=1)
    ok = (area2 > 1e-12) & (len1 > 0)
    e1, e2, n, area2, len1, tri, tri_face = e1[ok], e2[ok], n[ok], area2[ok], len1[ok], tri[ok], tri_face[ok]
    t1 = e1 / len1[:, None]
    t2 = np.cross(n / area2[:, None], t1)
    P = np.stack([np.stack([len1, (e2 * t1).sum(1)], 1), np.stack([np.zeros_like(len1), (e2 * t2).sum(1)], 1)], 1)
    q = uv[tri]
    Q = np.stack([q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]], 2)   # columns: the two UV edges
    J = Q @ np.linalg.inv(P)
    flipped = int(len(np.unique(tri_face[np.linalg.det(J) < 0])))
    s = np.linalg.svd(J, compute_uv=False)
    w = area2 / 2
    r = s[:, 0] * s[:, 1]
    mean = np.sum(r * w) / np.sum(w)
    r = r / mean if np.isfinite(mean) and mean > 0 else np.zeros_like(r)   # 1 = the head's mean texel density
    a = np.where(s[:, 1] > 1e-12 * max(float(s[:, 0].max()), 1e-300), s[:, 0] / np.maximum(s[:, 1], 1e-300), np.inf)
    collapsed = ~np.isfinite(a) | (r < 1e-3)   # laid out on (almost) nothing: a line or a point
    finite = np.isfinite(a)
    return {"angle_stretch": {f"p{k}": round(float(np.percentile(a[finite], k)), 3) if finite.any() else None
                              for k in (50, 90, 99)},
            "area_scale": {f"p{k}": round(float(np.percentile(r, k)), 3) for k in (1, 10, 50, 90, 99)},
            "area_outside_half_to_double": round(float(w[(r < 0.5) | (r > 2)].sum() / w.sum()), 4),
            "collapsed_area": round(float(w[collapsed].sum() / w.sum()), 4),
            "flipped_faces": flipped, "faces": len(me.polygons)}


def base_colour_image(obj):
    """The image the imported material uses for its base colour (map_Kd)."""
    for slot in obj.material_slots:
        nt = slot.material.node_tree if slot.material else None
        if not nt:
            continue
        for node in nt.nodes:
            if node.type == 'BSDF_PRINCIPLED':
                link = node.inputs["Base Color"].links
                if link and link[0].from_node.type == 'TEX_IMAGE' and link[0].from_node.image:
                    return link[0].from_node.image
    raise RuntimeError("the material has no base-colour texture (map_Kd)")


def bake(obj, source_image, old_uv: str, new_uv: str, size: int, margin: int):
    import bpy
    target = bpy.data.images.new("baked", size, size, alpha=False)
    mat = bpy.data.materials.new("bake")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    uvmap = nt.nodes.new("ShaderNodeUVMap")
    uvmap.uv_map = old_uv
    src = nt.nodes.new("ShaderNodeTexImage")
    src.image = source_image
    src.interpolation = 'Cubic'
    emit = nt.nodes.new("ShaderNodeEmission")
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(uvmap.outputs["UV"], src.inputs["Vector"])
    nt.links.new(src.outputs["Color"], emit.inputs["Color"])
    nt.links.new(emit.outputs["Emission"], out.inputs["Surface"])
    dst = nt.nodes.new("ShaderNodeTexImage")
    dst.image = target
    nt.nodes.active = dst
    obj.data.materials.clear()
    obj.data.materials.append(mat)
    obj.data.uv_layers.active = obj.data.uv_layers[new_uv]
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = 1
    scene.render.bake.margin = margin
    scene.render.bake.margin_type = 'EXTEND'
    bpy.ops.object.bake(type='EMIT', margin=margin, margin_type='EXTEND', use_clear=True, uv_layer=new_uv)
    return target


def bake_check(me, old_uv: str, new_uv: str, source, baked, n: int = 3000) -> dict:
    """The original texture at the old UVs against the baked one at the new, at random points inside triangles away
    from their edges (0-255 per channel)."""
    def pixels(img):
        a = np.empty(img.size[0] * img.size[1] * 4, np.float32)
        img.pixels.foreach_get(a)
        return a.reshape(img.size[1], img.size[0], 4)[..., :3]

    def sample(px, uv):
        h, w = px.shape[:2]
        x = np.clip((uv[:, 0] % 1.0) * w, 0, w - 1).astype(int)
        y = np.clip((uv[:, 1] % 1.0) * h, 0, h - 1).astype(int)
        return px[y, x]
    me.calc_loop_triangles()
    tris = np.array([t.loops[:] for t in me.loop_triangles])
    rng = np.random.default_rng(0)
    pick = tris[rng.choice(len(tris), min(n, len(tris)), replace=False)]
    bary = rng.dirichlet((4, 4, 4), len(pick))   # well inside each triangle

    def at(layer):
        uv = np.array([d.uv[:] for d in me.uv_layers[layer].data])
        return np.einsum("tk,tkd->td", bary, uv[pick])
    diff = np.abs(sample(pixels(source), at(old_uv)) - sample(pixels(baked), at(new_uv))).max(axis=1) * 255
    return {"samples": len(pick), "median": round(float(np.median(diff)), 2),
            "p95": round(float(np.percentile(diff, 95)), 2)}


def render(obj, baked, uv_layer: str, seam_path: list[int], stem: Path, size: int = 320,
           extra_edges: list[int] = ()) -> list[str]:
    import bpy
    mat = bpy.data.materials.new("review")
    mat.use_nodes = True
    nt = mat.node_tree
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = baked
    nt.links.new(tex.outputs["Color"], nt.nodes["Principled BSDF"].inputs["Base Color"])
    nt.nodes.active = tex
    obj.data.materials.clear()
    obj.data.materials.append(mat)
    obj.data.uv_layers[uv_layer].active_render = True
    me = obj.data
    extent = float(max(obj.dimensions)) * 1.1
    if len(seam_path) > 1:   # the seam as a thin red tube, in the head's own frame
        curve = bpy.data.curves.new("seam", 'CURVE')
        curve.dimensions = '3D'
        curve.bevel_depth = 0.004 * extent
        spline = curve.splines.new('POLY')
        spline.points.add(len(seam_path) - 1)
        for pt, v in zip(spline.points, seam_path):
            pt.co = (*me.vertices[v].co, 1.0)
        for i in extra_edges:   # the ears' seams, edge by edge
            spline = curve.splines.new('POLY')
            spline.points.add(1)
            for pt, v in zip(spline.points, me.edges[i].vertices):
                pt.co = (*me.vertices[v].co, 1.0)
        red = bpy.data.images.new("red", 1, 1)
        red.pixels[:] = (*SEAM_COLOUR, 1.0)
        seam_mat = bpy.data.materials.new("seam")
        seam_mat.use_nodes = True
        s_tex = seam_mat.node_tree.nodes.new("ShaderNodeTexImage")
        s_tex.image = red
        seam_mat.node_tree.nodes.active = s_tex
        curve.materials.append(seam_mat)
        seam = bpy.data.objects.new("seam", curve)
        seam.matrix_world = obj.matrix_world
        bpy.context.scene.collection.objects.link(seam)
    scene = bpy.context.scene
    scene.render.engine = 'BLENDER_WORKBENCH'
    scene.display.shading.light = 'FLAT'
    scene.display.shading.color_type = 'TEXTURE'
    scene.view_settings.view_transform = 'Standard'
    scene.render.resolution_x = scene.render.resolution_y = size
    camera = bpy.data.objects.new("review", bpy.data.cameras.new("review"))
    camera.data.type = 'ORTHO'
    camera.data.ortho_scale = extent
    scene.collection.objects.link(camera)
    scene.camera = camera
    d = 3 * extent   # world frame: the importer stood the head up, front -Y, up +Z
    views = {"front": ((0, -d, 0), (math.pi / 2, 0, 0)), "back": ((0, d, 0), (math.pi / 2, 0, math.pi)),
             "side": ((d, 0, 0), (math.pi / 2, 0, math.pi / 2)),
             "three_quarter": ((0.7 * d, -0.7 * d, 0.3 * d), (math.radians(73), 0, math.radians(45)))}
    written = []
    for name, (location, rotation) in views.items():
        camera.location, camera.rotation_euler = location, rotation
        scene.render.filepath = str(stem.parent / f"{stem.name}__{name}.png")
        bpy.ops.render.render(write_still=True)
        written.append(Path(scene.render.filepath).name)
    return written


def unwrap_one(breed: str, path: Path, folder: Path, size: int, margin: int, do_render: bool,
               iterations: int = 10, ears: str = "cut") -> dict:
    import bpy
    obj = import_head(path)
    me = obj.data
    if len(me.uv_layers) != 1:
        raise RuntimeError(f"expected the artwork's one UV map, found {len(me.uv_layers)}")
    old_uv = me.uv_layers[0].name
    source = base_colour_image(obj)
    clock = {"start": time.monotonic()}
    z_cut, who, seen = frontal_plane(me)
    clock["plane"] = time.monotonic()
    edges, path_v, notes = back_seam(me, z_cut)
    regions = json.loads((path.parent / "regions.json").read_text())
    labelled = np.asarray(regions["face_region"])
    if len(labelled) != len(me.polygons):
        raise RuntimeError(f"regions.json labels {len(labelled)} faces, the OBJ has {len(me.polygons)}")
    loops = loops_of(me)
    if ears == "cut":
        face_region, ear_border = clean_ears(labelled, regions["regions"], loops, face_adjacency_of(loops)[0])
        ear = regions["regions"].index("ears")
        ear_edges = ear_roots(me, face_region, ear)
        side_edges, n_ears = ear_sides(me, face_region, ear)
    elif ears == "rim":   # one island: a seam from the back seam along each ear's rim to its tip
        cleaned, _ = clean_ears(labelled, regions["regions"], loops, face_adjacency_of(loops)[0])
        ear_edges, ear_report = ear_rim_seams(me, cleaned, regions["regions"].index("ears"), edges, z_cut)
        face_region, ear_border, side_edges, n_ears = labelled.copy(), {"rim_seams": ear_report}, [], len(ear_report)
    else:   # attached: one island, the ears in one piece with the head; step 05's labels as they are
        face_region, ear_border, ear_edges, side_edges, n_ears = labelled.copy(), {}, [], [], 0
    for e in me.edges:
        e.use_seam = False
    for i in edges + ear_edges + side_edges:
        me.edges[i].use_seam = True
    new_uv = me.uv_layers.new(name="unwrap").name
    me.uv_layers.active = me.uv_layers[new_uv]
    attempts, best = [], None
    for method, options in unwrap_attempts(iterations):
        _, turned = unwrap_with(me, new_uv, path_v, method, options, margin / size)
        untangled = untangle(me, new_uv)
        uv = np.empty(len(me.loops) * 2, np.float32)
        me.uv_layers[new_uv].data.foreach_get("uv", uv)
        uv = uv.reshape(-1, 2)
        measured = stretch(me, new_uv)
        measured["overlap"] = overlap(me, new_uv)
        attempt = {"method": method, **options, "turned": turned, "untangled": untangled, "stretch": measured}
        attempts.append(attempt)
        if best is None or attempt_score(attempt) < attempt_score(best[0]):
            best = (attempt, uv)
        if acceptable(measured):
            break
    attempt, uv = best
    me.uv_layers[new_uv].data.foreach_set("uv", uv.ravel())
    measured, turned = attempt["stretch"], attempt["turned"]
    clock["unwrap"] = time.monotonic()
    clock["stretch"] = time.monotonic()
    baked = bake(obj, source, old_uv, new_uv, size, margin)
    clock["bake"] = time.monotonic()
    checked = bake_check(me, old_uv, new_uv, source, baked)
    clock["check"] = time.monotonic()
    folder.mkdir(parents=True, exist_ok=True)
    baked.filepath_raw = str(folder / f"{breed}__head_basecolor.png")
    baked.file_format = 'PNG'
    baked.save()
    loops_uv = np.empty(len(me.loops) * 2, np.float32)
    me.uv_layers[new_uv].data.foreach_get("uv", loops_uv)
    loops_v = np.empty(len(me.loops), np.int32)
    me.loops.foreach_get("vertex_index", loops_v)
    totals = np.empty(len(me.polygons), np.int32)
    me.polygons.foreach_get("loop_total", totals)
    np.savez_compressed(folder / "uv.npz", uv=loops_uv.reshape(-1, 2), vertex=loops_v, loop_total=totals)
    area = np.empty(len(me.polygons))
    me.polygons.foreach_get("area", area)
    share = np.bincount(face_region, area, len(regions["regions"])) / area.sum()
    (folder / "regions.json").write_text(json.dumps({
        **regions, "face_region": face_region.tolist(),
        "share": {n: round(float(v), 4) for n, v in zip(regions["regions"], share)},
        "ear_border": {**ear_border, "from": "step 05's labels, the ears' border smoothed for the seam"}}) + "\n")
    me.uv_layers.remove(me.uv_layers[old_uv])
    centre = me.polygons[who].center
    result = {
        "breed_id": breed, "status": "unwrapped",
        "plane": {"z_cut": round(z_cut, 3), "face": who, "face_centre": [round(c, 2) for c in centre],
                  "faces_seen_from_front": seen,
                  "head_z": [round(min(v.co.z for v in me.vertices), 2), round(max(v.co.z for v in me.vertices), 2)]},
        "seam": {"edges": len(edges),
                 "length_mm": round(sum((me.vertices[me.edges[i].vertices[0]].co
                                         - me.vertices[me.edges[i].vertices[1]].co).length for i in edges), 1),
                 "ends": [[round(c, 2) for c in me.vertices[v].co] for v in (path_v[0], path_v[-1])] if path_v else None,
                 "ear_root_edges": len(ear_edges), "ears": n_ears, "ear_side_edges": len(side_edges),
                 "ear_border": ear_border},
        "layout_turned_degrees": round(turned, 1), "stretch": measured,
        "unwrap": {"method": attempt["method"], **{k: attempt[k] for k in ("iterations", "fill_holes") if k in attempt},
                   "attempts": [{k: v for k, v in a.items() if k != "turned"} for a in attempts]},
        "bake": {"size": size, "margin_px": margin, "source": Path(source.filepath).name,
                                      "check": checked},
        "notes": [f"{k}: {v}" for k, v in notes.items()],
    }
    if do_render:
        result["renders"] = render(obj, baked, new_uv, path_v, folder / breed,
                                   extra_edges=ear_edges if ears != "cut" else [])
    clock["render"] = time.monotonic()
    names = list(clock)
    result["stage_seconds"] = {b: round(clock[b] - clock[a], 1) for a, b in zip(names, names[1:])}
    return result


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="unwrap_head")
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--head", action="append", default=[], help="BREED=PATH (repeatable)")
    ap.add_argument("--size", type=int, default=2048, help="the baked texture's size in pixels")
    ap.add_argument("--margin", type=int, default=16, help="island margin and bake margin, in pixels")
    ap.add_argument("--iterations", type=int, default=10, help="Minimum Stretch iterations")
    ap.add_argument("--render", action="store_true")
    ap.add_argument("--ears", choices=("cut", "attached", "rim"), default="attached",
                    help="cut: each ear its own two islands (decision 160); attached: one island, ears in one piece; "
                         "rim: one island, a seam along each ear's rim to its tip, joined to the back seam")
    args = ap.parse_args(argv)
    failed = 0
    for item in args.head:
        breed, _, path = item.partition("=")
        started = time.monotonic()
        folder = args.work / breed
        try:
            result = unwrap_one(breed, Path(path), folder, args.size, args.margin, args.render, args.iterations,
                                ears=args.ears)
        except Exception as exc:   # one head's failure is reported; the next head still runs
            failed += 1
            result = {"breed_id": breed, "status": "failed", "error": f"{type(exc).__name__}: {exc}",
                      "traceback": traceback.format_exc(limit=4)}
        result["seconds"] = round(time.monotonic() - started, 1)
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "unwrap.json").write_text(json.dumps(result, indent=1) + "\n")
        print("[unwrap]", json.dumps({k: v for k, v in result.items() if k != "traceback"}), flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    try:
        code = main(argv)
    except SystemExit as exc:
        code = 2 if exc.code not in (0, None) else 0
    sys.exit(code)
