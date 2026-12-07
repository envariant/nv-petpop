"""Blender driver: close the cracks a conditioned head was left with (decision 176).

    blender -b --factory-startup --python-exit-code 1 --python repair_head_mesh.py -- --input HEAD.obj --output OUT.obj

Some conditioned heads come out of step 04 with hair-thin cracks: open edges whose sides lie 0.01 to 0.3 mm apart,
some holding loose slivers of faces joined to nothing. The repair, in quads where it can:
 1. deletes every piece of the mesh but the largest by area (the slivers);
 2. cuts out the faces on an open or non-manifold edge and the faces sharing a vertex with them, welds the rim's
    vertices that lie within WELD mm of each other, and fills what is left open (triangulated, then joined into
    quads where the triangles allow); again, a ring wider each time, until the mesh is closed and manifold;
 3. keeps the head symmetric: the half X > 0 is deleted and the half X < 0 mirrored onto it, welded on the plane.
Writes OUT.obj (no materials: the caller restores the MTL lines) and prints one line "[repair] {json}" with what it
did and the mesh's open and non-manifold edges and pieces after. Exit 1 if it could not close the mesh.
"""
import argparse
import json
import sys

import bmesh
import bpy

WELD = 0.06       # mm: a crack's two sides lie closer than this
ROUNDS = 6
PLANE = 1e-5      # mm: a vertex this close to X = 0 is on the plane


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
    args = ap.parse_args(argv)
    obj = import_mesh(args.input)
    me = obj.data
    bm = bmesh.new()
    bm.from_mesh(me)
    done = {"vertices": [len(bm.verts)], "faces": [len(bm.faces)], **repair(bm)}
    symmetrise(bm)
    done["after"] = health(bm)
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
