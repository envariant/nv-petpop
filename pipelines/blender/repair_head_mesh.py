"""Blender driver: close the cracks a conditioned head was left with (decision 176).

    blender -b --factory-startup --python-exit-code 1 --python repair_head_mesh.py -- --input HEAD.obj --output OUT.obj \
        [--plug FACES.json [--fill grid|auto|zip] [--dome D]] [--tidy]

Some conditioned heads come out of step 04 with hair-thin cracks: open edges whose sides lie 0.01 to 0.3 mm apart,
some holding loose slivers of faces joined to nothing. The repair, in quads where it can:
 1. deletes every piece of the mesh but the largest by area (the slivers);
 2. cuts out the faces on an open or non-manifold edge and the faces sharing a vertex with them, welds the rim's
    vertices that lie within WELD mm of each other, and fills what is left open (triangulated, then joined into
    quads where the triangles allow); again, a ring wider each time, until the mesh is closed and manifold;
 3. keeps the head symmetric: the half X > 0 is deleted and the half X < 0 mirrored onto it, welded on the plane.
With --plug (decision 177), first: the faces listed in FACES.json (OBJ face numbers from 0, as
condition_dog_heads.passage finds them: the lining of a passage right through the head, such as eye sockets open
from one side to the other) are deleted, and each opening left is capped: grid-filled with quads (an opening with an
odd number of sides gets one edge split first), smoothed into a membrane over the rim, domed outward (the way its
faces face, as the faces round it are wound) by DOME of its radius, as an eye would be. The same caps a tunnel that
does not run through the head: the faces listed are then a band round it (condition_dog_heads.tunnel_band, decision
179), which leaves two openings for each loop it is cut along. With --fill zip or auto an opening (every one, or
each narrower than SLOT of its length) is instead zipped shut: its two sides joined in quads along a seam down its
middle, which stays between the walls of a narrow slot where a membrane would bulge into them; first, where an
opening's rim turns back sharper than TIP (a slot's end), its walls are welded shut there (decision 180).
Writes OUT.obj (no materials: the caller restores the MTL lines) and prints one line "[repair] {json}" with what it
did, the mesh's open and non-manifold edges and pieces after, and how many pairs of faces pass through each other
before and after (crossings: a cap must not cut through the head). Exit 1 if it could not close the mesh.
Before the mirror, every doublet (a vertex on only two edges) is dissolved, its two faces merged (decision 180).
With --tidy (decision 180), it only mends degenerate faces (as check_meshes.py counts them) and faces that pass
through each other, by moving vertices: no face or vertex is added, removed or renumbered, so the OBJ's faces stay
in order and whatever later steps hold per face stays put. Spot by spot (see tidy), the X > 0 half mirrored from the
X < 0 half; each spot printed as "[tidy] {json}", and the report's "tidy" says how many of each were left and how
far vertices moved.
"""
import argparse
import json
import sys

import bmesh
import bpy
from mathutils import Vector

WELD = 0.06       # mm: a crack's two sides lie closer than this
ROUNDS = 6
PLANE = 1e-5      # mm: a vertex this close to X = 0 is on the plane
DOME = 0.25       # a cap's height at its centre, as a share of its radius
SMOOTH = 400      # rounds of smoothing a cap's inside before it is domed
TIP = 20.0        # degrees: an opening's rim turning back sharper than this at a vertex is welded shut there first
SLOT = 0.4        # with --fill auto, an opening narrower than this share of its length is zipped shut, not grid-filled
NEEDLE = 5.0      # degrees: a corner this sharp makes a face degenerate (as check_meshes.py counts them)
SLIVER = 0.05     # a face with less area than this share of its longest edge squared is degenerate
ZERO = 1e-5       # mm: an edge this short is degenerate
MIRROR = 1e-4     # mm: a head whose every vertex has a mirror image this close is symmetric
ITERATIONS = 10   # most rounds of relaxing a spot
RINGS = (1, 2, 3, 4)   # rings of neighbours round a spot that a tidy may move, tried in turn
SPOT = 1.0        # mm: problem faces this close are mended together
PASSES = 4        # most passes over a head's problem spots
FOLD = 150.0      # degrees: a face turned this far from most of its neighbours is folded over
MOST = 0.5        # mm: a tidy moves no vertex further than this off the surface (along its normal)


def import_mesh(path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.wm.obj_import(filepath=str(path))
    meshes = [o for o in bpy.context.scene.objects if o.type == 'MESH']
    return max(meshes, key=lambda o: len(o.data.vertices))


def pieces(bm):
    seen, out = set(), []
    for f in bm.faces:
        if f in seen:
            continue
        stack, piece = [f], []
        seen.add(f)
        while stack:
            g = stack.pop()
            piece.append(g)
            for e in g.edges:
                for h in e.link_faces:
                    if h not in seen:
                        seen.add(h)
                        stack.append(h)
        out.append(piece)
    return sorted(out, key=lambda p: -sum(f.calc_area() for f in p))


def health(bm):
    return {"open_edges": sum(1 for e in bm.edges if len(e.link_faces) == 1),
            "non_manifold_edges": sum(1 for e in bm.edges if len(e.link_faces) > 2),
            "pieces": len(pieces(bm))}


def drop_unused(bm):
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')


def repair(bm):
    done = {"before": health(bm)}
    loose = [f for p in pieces(bm)[1:] for f in p]
    bmesh.ops.delete(bm, geom=loose, context='FACES')
    drop_unused(bm)
    done["loose_faces"] = len(loose)
    cut = filled = rounds = 0
    for rounds in range(1, ROUNDS + 1):
        bad = [e for e in bm.edges if len(e.link_faces) != 2]
        if not bad:
            rounds -= 1
            break
        ring = {f for e in bad for f in e.link_faces}
        ring |= {g for f in list(ring) for v in f.verts for g in v.link_faces}
        cut += len(ring)
        bmesh.ops.delete(bm, geom=list(ring), context='FACES')
        drop_unused(bm)
        rim = [v for v in bm.verts if any(len(e.link_faces) == 1 for e in v.link_edges)]
        bmesh.ops.remove_doubles(bm, verts=rim, dist=WELD)
        if any(len(e.link_faces) > 2 for e in bm.edges):
            continue   # the weld folded something: cut a ring wider
        new = bmesh.ops.holes_fill(bm, edges=[e for e in bm.edges if len(e.link_faces) == 1], sides=0)["faces"]
        tris = bmesh.ops.triangulate(bm, faces=new)["faces"]
        filled += len(tris)
        bmesh.ops.join_triangles(bm, faces=tris, angle_face_threshold=3.14159, angle_shape_threshold=3.14159)
    done.update(cut_faces=cut, fill_triangles=filled, rounds=rounds)
    return done


def boundary_loops(bm):
    """Every hole's rim, as its vertices in order."""
    left = {e for e in bm.edges if len(e.link_faces) == 1}
    loops = []
    while left:
        e = left.pop()
        start, v = e.verts
        loop = [start]
        while v is not start:
            loop.append(v)
            nxt = [f for f in v.link_edges if f in left]
            if not nxt:
                break
            left.discard(nxt[0])
            v = nxt[0].other_vert(v)
        loops.append(loop)
    return loops


def weld_tips(bm) -> int:
    """Blunt every opening's sharp tips: where its rim turns back on itself sharper than TIP degrees at a vertex (the
    end of a narrow slot, whose walls meet there), the two rim vertices either side are welded at their middle, which
    zips the slot shut by one edge; again until no tip is that sharp (a cap face at such a tip would have a needle
    corner however it is filled). Returns how many welds."""
    import math
    welds = 0
    for _ in range(200):
        tip = None
        for loop in boundary_loops(bm):
            if len(loop) <= 4:
                continue
            for i, v in enumerate(loop):
                a, b = loop[i - 1].co - v.co, loop[(i + 1) % len(loop)].co - v.co
                if a.length and b.length and math.degrees(a.angle(b)) < TIP:
                    tip = (loop[i - 1], loop[(i + 1) % len(loop)])
                    break
            if tip:
                break
        if not tip:
            return welds
        bmesh.ops.pointmerge(bm, verts=list(tip), merge_co=(tip[0].co + tip[1].co) / 2)
        welds += 1
    return welds


def zip_shut(bm, loop: list, along: bool) -> list:
    """Close an opening by joining its two sides along a seam down its middle, in quads: the rim is split at the two
    vertices half its length apart whose pairing (each vertex with the one as far round the other way) spans the
    shortest rungs; each rung's middle is a new vertex on the seam, and the quads run between the sides and the seam
    (one quad closes each end). For a narrow slot the seam lies between its walls, where a grid-filled membrane would
    bulge into them. along: whether the faces outside the rim run round it in loop's order (the cap runs against it)."""
    import numpy as np
    from mathutils import Vector
    n = len(loop)
    h = n // 2
    pts = np.array([v.co[:] for v in loop])
    start = min(range(h), key=lambda a: sum(np.linalg.norm(pts[(a + i) % n] - pts[(a - i) % n]) for i in range(1, h)))
    one = [loop[(start + i) % n] for i in range(h + 1)]
    two = [loop[(start - i) % n] for i in range(h + 1)]
    mid = [None] + [bm.verts.new((Vector(one[i].co) + Vector(two[i].co)) / 2) for i in range(1, h)]
    rung = [None] + [Vector(m.co) for m in mid[1:]]
    seam = [one[0]] + mid[1:] + [one[h]]
    for _ in range(20):   # the seam relaxed along itself: at a blunt end it pulls in off the rim's straight line
        for i in range(1, h):
            mid[i].co = 0.5 * rung[i] + 0.25 * (Vector(seam[i - 1].co) + Vector(seam[i + 1].co))
    quads = [(one[0], one[1], mid[1], two[1])]
    for i in range(1, h - 1):
        quads += [(one[i], one[i + 1], mid[i + 1], mid[i]), (mid[i], mid[i + 1], two[i + 1], two[i])]
    quads.append((one[h - 1], one[h], two[h - 1], mid[h - 1]))
    # (one[0], one[1]) runs in loop's order: the cap must run against the faces outside
    return [bm.faces.new(q[::-1] if along else q) for q in quads]


def plug(obj, faces: list[int], dome: float = DOME, fill: str = "grid") -> dict:
    """Delete a passage's lining and cap each opening left (see the module's note). Works on obj's mesh. fill: grid
    (every opening grid-filled), zip (every opening zipped shut, zip_shut) or auto (zipped where narrower than SLOT of
    its length)."""
    import numpy as np
    from mathutils import Vector
    me = obj.data
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.faces.ensure_lookup_table()
    lining = [bm.faces[i] for i in faces]
    bmesh.ops.delete(bm, geom=lining, context='FACES')
    drop_unused(bm)
    welded = weld_tips(bm) if not dome else 0   # a tunnel's openings (an eye's are round)
    caps = []
    split = []
    for loop in boundary_loops(bm):
        pts = np.array([v.co[:] for v in loop])
        centre = pts.mean(0)
        normal = np.linalg.svd(pts - centre)[2][2]
        # outward is the way the cap faces: it runs round its rim against the face outside each rim edge
        face = bm.edges.get((loop[0], loop[1])).link_faces[0]
        along = any(c.vert is loop[0] and c.link_loop_next.vert is loop[1] for c in face.loops)
        newell = np.cross(pts, np.roll(pts, -1, axis=0)).sum(0)
        if (normal @ newell < 0) != along:
            normal = -normal
        spread = np.linalg.svd(pts - centre)[1]
        caps.append({"centre": centre, "normal": normal, "radius": float(np.linalg.norm(pts - centre, axis=1).mean()),
                     "rim": len(loop) + len(loop) % 2, "along": along,
                     "zip": fill == "zip" or (fill == "auto" and spread[1] < SLOT * spread[0])})
        if len(loop) % 2:   # grid fill needs an even rim: its longest edge is split (its face outside gets 5 sides)
            k = max(range(len(loop)), key=lambda i: (loop[i].co - loop[(i + 1) % len(loop)].co).length)
            split.append(bm.edges.get((loop[k], loop[(k + 1) % len(loop)])))
    if split:
        bmesh.ops.subdivide_edges(bm, edges=split, cuts=1)
    old = {v.index for v in bm.verts}
    bm.to_mesh(me)
    bm.free()
    import bpy
    for o in bpy.context.scene.objects:
        o.select_set(o == obj)
    bpy.context.view_layer.objects.active = obj
    for cap in [c for c in caps if not c["zip"]]:   # one hole at a time: select its rim, grid fill
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_mode(type='EDGE')
        bpy.ops.mesh.select_all(action='DESELECT')
        bm = bmesh.from_edit_mesh(me)
        for loop in boundary_loops(bm):
            pts = np.array([v.co[:] for v in loop])
            if np.linalg.norm(pts.mean(0) - cap["centre"]) < 0.5 * cap["radius"]:
                for i, v in enumerate(loop):
                    bm.edges.get((v, loop[(i + 1) % len(loop)])).select = True
                break
        bmesh.update_edit_mesh(me)
        bpy.ops.mesh.fill_grid(span=max(1, cap["rim"] // 4), offset=0)
        bpy.ops.object.mode_set(mode='OBJECT')
    bm = bmesh.new()
    bm.from_mesh(me)
    new_verts = [v for v in bm.verts if v.index not in old]
    for _ in range(SMOOTH):   # the grid fill's ridges smoothed away: a membrane over the rim, which stays put
        moved = [(v, sum((e.other_vert(v).co for e in v.link_edges), Vector()) / len(v.link_edges)) for v in new_verts]
        for v, co in moved:
            v.co = co
    for v in new_verts:   # each cap domed outward
        cap = min(caps, key=lambda c: np.linalg.norm(np.array(v.co[:]) - c["centre"]))
        d = np.array(v.co[:]) - cap["centre"]
        r = np.linalg.norm(d - (d @ cap["normal"]) * cap["normal"]) / cap["radius"]
        v.co += Vector(cap["normal"] * dome * cap["radius"] * max(0.0, 1 - r * r))
    for loop in boundary_loops(bm):   # the openings left are the ones to zip shut
        face = bm.edges.get((loop[0], loop[1])).link_faces[0]
        zip_shut(bm, loop, any(c.vert is loop[0] and c.link_loop_next.vert is loop[1] for c in face.loops))
    bm.to_mesh(me)
    bm.free()
    return {"faces_removed": len(faces), "caps": len(caps), "cap_rims": [c["rim"] for c in caps],
            "cap_radius_mm": [round(c["radius"], 2) for c in caps], "tips_welded": welded, "zipped": int(sum(bool(c["zip"]) for c in caps))}


def crossings(bm) -> int:
    """How many pairs of faces pass through each other (faces that share a vertex are not counted)."""
    from mathutils.bvhtree import BVHTree
    bm.faces.ensure_lookup_table()
    tree = BVHTree.FromBMesh(bm, epsilon=0.0)
    corners = [{v.index for v in f.verts} for f in bm.faces]
    return sum(1 for a, b in tree.overlap(tree) if a < b and not corners[a] & corners[b])


def dissolve_doublets(bm) -> int:
    """Every doublet (a vertex on only two edges, so two faces wrapped round it, folded onto each other: a pleat no
    unwrap can lay flat) dissolved: its two faces merged into one, the vertex gone (decision 180). Returns how many."""
    done = 0
    while True:
        v = next((v for v in bm.verts if len(v.link_edges) == 2 and len(v.link_faces) == 2
                  and not all(len(f.verts) == 3 for f in v.link_faces)), None)
        if v is None:
            return done
        bmesh.ops.dissolve_verts(bm, verts=[v])
        done += 1


def folded_faces(bm, faces=None) -> set:
    """The faces turned more than FOLD degrees from most of their neighbours: folded over (as check_meshes.py)."""
    from math import cos, radians
    back = cos(radians(FOLD))
    bm.normal_update()
    out = set()
    for f in (bm.faces if faces is None else faces):
        near = [g for e in f.edges for g in e.link_faces if g is not f]
        if len(near) >= 2 and 2 * sum(f.normal.dot(g.normal) < back for g in near) > len(near):
            out.add(f)
    return out


def bad_faces(bm, faces=None) -> set:
    """The faces check_meshes.py counts degenerate: a corner under NEEDLE degrees, a sliver (area under SLIVER of its
    longest edge squared, area as the Newell normal gives it), an edge under ZERO mm, a face folded over, or one of a
    doublet's two faces."""
    from math import cos, radians
    limit, bad = cos(radians(NEEDLE)), folded_faces(bm, faces)
    for f in (bm.faces if faces is None else faces):
        if any(len(v.link_edges) <= 2 for v in f.verts):
            bad.add(f)
            continue
        P = [v.co for v in f.verts]
        c = sum(P, P[0] * 0) / len(P)
        n = sum((((P[k] - c).cross(P[(k + 1) % len(P)] - c)) for k in range(len(P))), P[0] * 0)
        e = [(P[k] - P[(k + 1) % len(P)]).length for k in range(len(P))]
        if min(e) < ZERO or 0.5 * n.length < SLIVER * max(e) ** 2:
            bad.add(f)
            continue
        for k in range(len(P)):
            u, w = P[k - 1] - P[k], P[(k + 1) % len(P)] - P[k]
            if u.length * w.length > 0 and u.dot(w) / (u.length * w.length) > limit:
                bad.add(f)
                break
    return bad


def crossing_faces(bm) -> set:
    """The faces of the pairs that pass through each other (as crossings counts them)."""
    from mathutils.bvhtree import BVHTree
    bm.verts.index_update()
    bm.faces.ensure_lookup_table()
    tree = BVHTree.FromBMesh(bm, epsilon=0.0)
    corners = [{v.index for v in f.verts} for f in bm.faces]
    return {bm.faces[i] for a, b in tree.overlap(tree) if a < b and not corners[a] & corners[b] for i in (a, b)}


def mirror_partners(bm) -> dict:
    """Each vertex's mirror image across X = 0 (itself on the plane); empty if the head is not symmetric."""
    from mathutils.kdtree import KDTree
    tree = KDTree(len(bm.verts))
    for v in bm.verts:
        tree.insert(v.co, v.index)
    tree.balance()
    bm.verts.ensure_lookup_table()
    partner = {}
    for v in bm.verts:
        co = v.co.copy()
        co.x = -co.x
        _, i, d = tree.find(co)
        if d > MIRROR:
            return {}
        partner[v] = bm.verts[i]
    return partner


def spot(seeds: set, partner: dict, rings: int) -> list:
    """The vertices of seeds (faces), their mirror images and rings rings of neighbours; of a symmetric head, only
    those with X <= 0 (relax mirrors them)."""
    verts = {v for f in seeds for v in f.verts}
    verts |= {partner[v] for v in verts if v in partner}
    for _ in range(rings):
        verts |= {w for v in verts for e in v.link_edges for w in e.verts}
    return [v for v in verts if not partner or v.co.x <= 0.0]


def relax(bm, verts: list, tangential: bool, partner: dict) -> None:
    """One round of moving each vertex halfway to the mean of its neighbours (along the surface only, if
    tangential); the X > 0 half then mirrored from the X < 0 half, the plane's vertices kept on it."""
    bm.normal_update()
    moves = []
    for v in verts:
        near = [e.other_vert(v).co for e in v.link_edges]
        d = sum(near, v.co * 0) / len(near) - v.co
        if tangential:
            d -= v.normal * d.dot(v.normal)
        moves.append((v, v.co + 0.5 * d))
    for v, co in moves:
        v.co = co
        if partner:
            w = partner[v]
            if w is v:
                v.co.x = 0.0
            else:
                w.co = v.co.copy()
                w.co.x = -v.co.x


def spots(faces: set) -> list:
    """faces grouped into spots: faces whose centres lie within SPOT mm of each other, a face and its mirror image
    in one spot (centres compared with X folded onto the X < 0 side)."""
    faces = list(faces)
    centre = [f.calc_center_median() for f in faces]
    for c in centre:
        c.x = -abs(c.x)
    parent = list(range(len(faces)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for i in range(len(faces)):
        for j in range(i):
            if (centre[i] - centre[j]).length < SPOT:
                parent[find(i)] = find(j)
    groups = {}
    for i, f in enumerate(faces):
        groups.setdefault(find(i), set()).add(f)
    return list(groups.values())


def tidy(bm) -> dict:
    """Degenerate faces and faces that pass through each other, mended by moving vertices only (decision 180): every
    face and vertex keeps its place, so whatever later steps hold per face stays put. Spot by spot (problem faces
    within SPOT mm, with their mirror images): crossing faces are smoothed (which opens a fold and draws apart two
    bumps pressed into each other), then a degenerate face's corners are relaxed along the surface; each with a
    ring of neighbours, then wider, round by round until the spot is clean. A spot's mending is kept only if it
    leaves fewer problem faces there, adds none of either kind anywhere, and moves the surface (along its normal)
    no more than MOST mm; otherwise it is put back."""
    partner = mirror_partners(bm)
    bm.normal_update()
    start = {v: (v.co.copy(), v.normal.copy()) for v in bm.verts}
    find = {"crossing_faces": lambda bm, faces=None: crossing_faces(bm), "folded": folded_faces,
            "degenerate": bad_faces}
    found = {"crossing_faces": [len(crossing_faces(bm))], "degenerate": [len(bad_faces(bm))]}
    mended = 0
    for _ in range(PASSES):   # again while a pass mends something: a spot half mended may go further
        was = mended
        for kind, tangential in (("crossing_faces", False), ("folded", False), ("degenerate", True)):
            todo = find[kind](bm)
            for seeds in spots(todo):
                n_cross, n_bad = len(crossing_faces(bm)), len(bad_faces(bm))
                before, before_bad = {v: v.co.copy() for v in bm.verts}, bad_faces(bm)
                for rings in RINGS:
                    verts = spot(seeds, partner, rings)
                    near = {f for v in verts for f in v.link_faces} | {f for v in verts if v in partner
                                                                        for f in partner[v].link_faces}
                    for _ in range(ITERATIONS):
                        relax(bm, verts, tangential, partner)
                        left = (near & crossing_faces(bm)) if kind == "crossing_faces" else find[kind](bm, near)
                        if not left:
                            break
                    for _ in range(ITERATIONS if not tangential else 0):   # the slivers smoothing made, evened out
                        if len(bad_faces(bm, near)) <= len(bad_faces(bm, near) & before_bad):
                            break
                        relax(bm, verts, True, partner)
                    moved = verts + [partner[v] for v in verts if v in partner]
                    off = max(abs((v.co - start[v][0]).dot(start[v][1])) for v in moved)
                    cross, bad = len(crossing_faces(bm)), len(bad_faces(bm))
                    kept = off <= MOST and cross <= n_cross and bad <= n_bad and (cross, bad) != (n_cross, n_bad)
                    where = sum((f.calc_center_median() for f in seeds), Vector()) / len(seeds)
                    print("[tidy] " + json.dumps({"kind": kind, "at": [round(x, 2) for x in where],
                                                  "faces": len(seeds), "rings": rings,
                                                  "crossing_faces": [n_cross, cross], "degenerate": [n_bad, bad],
                                                  "off_mm": round(off, 3), "kept": kept}), flush=True)
                    if kept:
                        mended += 1
                        break
                    for v, co in before.items():   # no better, or worse elsewhere: as it was, and a ring wider
                        v.co = co
        if mended == was:
            break
    found["crossing_faces"].append(len(crossing_faces(bm)))
    found["degenerate"].append(len(bad_faces(bm)))
    shift = [(v.co - start[v][0]) for v in bm.verts]
    found.update(spots_mended=mended, moved_vertices=sum(s.length > 1e-6 for s in shift),
                 most_moved_mm=round(max((s.length for s in shift), default=0.0), 4),
                 most_off_surface_mm=round(max((abs(s.dot(start[v][1])) for s, v in zip(shift, bm.verts)),
                                               default=0.0), 4), symmetric=bool(partner))
    bm.normal_update()
    return found


def symmetrise(bm):
    """The half X < 0, mirrored onto X > 0 and welded on the plane: the head as symmetric as step 04 made it."""
    geom = bm.verts[:] + bm.edges[:] + bm.faces[:]   # a face the repair laid across the plane is split on it
    bmesh.ops.bisect_plane(bm, geom=geom, dist=PLANE, plane_co=(0.0, 0.0, 0.0), plane_no=(1.0, 0.0, 0.0))
    right = [f for f in bm.faces if f.calc_center_median().x > 0]
    bmesh.ops.delete(bm, geom=right, context='FACES')
    drop_unused(bm)
    for v in bm.verts:
        if abs(v.co.x) < PLANE:
            v.co.x = 0.0
    bmesh.ops.mirror(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], axis='X', merge_dist=PLANE)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])


def export(obj, path: str) -> None:
    for o in bpy.context.scene.objects:
        o.select_set(o == obj)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.wm.obj_export(filepath=path, export_selected_objects=True, export_materials=False,
                          export_normals=True, export_uv=True, export_triangulated_mesh=False, apply_modifiers=True)


def main(argv):
    ap = argparse.ArgumentParser(prog="repair_head_mesh")
    ap.add_argument("--input", required=True)
    ap.add_argument("--output", required=True)
    ap.add_argument("--plug", help="JSON list of the faces lining a passage, to delete and cap (decision 177)")
    ap.add_argument("--fill", choices=("grid", "auto", "zip"), default="grid",
                    help="how each opening is capped: grid-filled, zipped shut, or zipped where it is a narrow slot")
    ap.add_argument("--dome", type=float, default=DOME, help="a cap's height at its centre, as a share of its radius "
                    "(0 for a tunnel's band, whose openings lie in narrow gaps: decision 179)")
    ap.add_argument("--tidy", action="store_true", help="only mend degenerate and crossing faces, by moving vertices "
                    "(no face or vertex is added, removed or renumbered)")
    args = ap.parse_args(argv)
    obj = import_mesh(args.input)
    me = obj.data
    if args.tidy:
        bm = bmesh.new()
        bm.from_mesh(me)
        done = {"tidy": tidy(bm), "after": health(bm)}
        bm.to_mesh(me)
        bm.free()
        export(obj, args.output)
        print("[repair] " + json.dumps(done), flush=True)
        return 0
    bm = bmesh.new()
    bm.from_mesh(me)
    crossed = crossings(bm)
    bm.free()
    plugged = plug(obj, json.loads(open(args.plug).read()), args.dome, args.fill) if args.plug else None
    bm = bmesh.new()
    bm.from_mesh(me)
    done = {"vertices": [len(bm.verts)], "faces": [len(bm.faces)], **repair(bm)}
    if plugged:
        done["plugged"] = plugged
    done["doublets"] = dissolve_doublets(bm)
    symmetrise(bm)
    done["after"] = health(bm)
    bm.verts.index_update()
    done["crossings"] = [crossed, crossings(bm)]
    done["vertices"].append(len(bm.verts))
    done["faces"].append(len(bm.faces))
    for f in bm.faces:   # new faces come flat; all smooth, so the OBJ has one "s 1" and only faces after it
        f.smooth = True
    bm.to_mesh(me)
    bm.free()
    export(obj, args.output)
    print("[repair] " + json.dumps(done), flush=True)
    a = done["after"]
    return 0 if a["open_edges"] == a["non_manifold_edges"] == 0 and a["pieces"] == 1 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []))
