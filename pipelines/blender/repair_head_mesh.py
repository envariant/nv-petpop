"""Blender driver: close the cracks a conditioned head was left with (decision 176).

    blender -b --factory-startup --python-exit-code 1 --python repair_head_mesh.py -- --input HEAD.obj --output OUT.obj \
        [--plug FACES.json]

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
179), which leaves two openings for each loop it is cut along.
Writes OUT.obj (no materials: the caller restores the MTL lines) and prints one line "[repair] {json}" with what it
did, the mesh's open and non-manifold edges and pieces after, and how many pairs of faces pass through each other
before and after (crossings: a cap must not cut through the head). Exit 1 if it could not close the mesh.
"""
import argparse
import json
import sys

import bmesh
import bpy

WELD = 0.06       # mm: a crack's two sides lie closer than this
ROUNDS = 6
PLANE = 1e-5      # mm: a vertex this close to X = 0 is on the plane
DOME = 0.25       # a cap's height at its centre, as a share of its radius
SMOOTH = 400      # rounds of smoothing a cap's inside before it is domed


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


def plug(obj, faces: list[int], dome: float = DOME) -> dict:
    """Delete a passage's lining and cap each opening left (see the module's note). Works on obj's mesh."""
    import numpy as np
    from mathutils import Vector
    me = obj.data
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.faces.ensure_lookup_table()
    lining = [bm.faces[i] for i in faces]
    bmesh.ops.delete(bm, geom=lining, context='FACES')
    drop_unused(bm)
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
        caps.append({"centre": centre, "normal": normal, "radius": float(np.linalg.norm(pts - centre, axis=1).mean()),
                     "rim": len(loop) + len(loop) % 2})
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
    for cap in caps:   # one hole at a time: select its rim, grid fill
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
    bm.to_mesh(me)
    bm.free()
    return {"faces_removed": len(faces), "caps": len(caps), "cap_rims": [c["rim"] for c in caps],
            "cap_radius_mm": [round(c["radius"], 2) for c in caps]}


def crossings(bm) -> int:
    """How many pairs of faces pass through each other (faces that share a vertex are not counted)."""
    from mathutils.bvhtree import BVHTree
    bm.faces.ensure_lookup_table()
    tree = BVHTree.FromBMesh(bm, epsilon=0.0)
    corners = [{v.index for v in f.verts} for f in bm.faces]
    return sum(1 for a, b in tree.overlap(tree) if a < b and not corners[a] & corners[b])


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


def main(argv):
    ap = argparse.ArgumentParser(prog="repair_head_mesh")
    ap.add_argument("--input", required=True)
    ap.add_argument("--output", required=True)
    ap.add_argument("--plug", help="JSON list of the faces lining a passage, to delete and cap (decision 177)")
    ap.add_argument("--dome", type=float, default=DOME, help="a cap's height at its centre, as a share of its radius "
                    "(0 for a tunnel's band, whose openings lie in narrow gaps: decision 179)")
    args = ap.parse_args(argv)
    obj = import_mesh(args.input)
    me = obj.data
    bm = bmesh.new()
    bm.from_mesh(me)
    crossed = crossings(bm)
    bm.free()
    plugged = plug(obj, json.loads(open(args.plug).read()), args.dome) if args.plug else None
    bm = bmesh.new()
    bm.from_mesh(me)
    done = {"vertices": [len(bm.verts)], "faces": [len(bm.faces)], **repair(bm)}
    if plugged:
        done["plugged"] = plugged
    symmetrise(bm)
    done["after"] = health(bm)
    bm.verts.index_update()
    done["crossings"] = [crossed, crossings(bm)]
    done["vertices"].append(len(bm.verts))
    done["faces"].append(len(bm.faces))
    bm.to_mesh(me)
    bm.free()
    for o in bpy.context.scene.objects:
        o.select_set(o == obj)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.wm.obj_export(filepath=args.output, export_selected_objects=True, export_materials=False,
                          export_normals=True, export_uv=True, export_triangulated_mesh=False, apply_modifiers=True)
    print("[repair] " + json.dumps(done), flush=True)
    a = done["after"]
    return 0 if a["open_edges"] == a["non_manifold_edges"] == 0 and a["pieces"] == 1 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []))
