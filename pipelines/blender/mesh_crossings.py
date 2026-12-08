"""Blender driver: the pairs of faces that pass through each other in each of some meshes (decision 180).

    blender -b --factory-startup --python mesh_crossings.py -- HEAD.obj [HEAD.obj ...]

For each OBJ, prints one line "[crossings] {json}": its path and the pairs of faces (OBJ face numbers from 0) that
overlap without sharing a vertex, from a BVH of the mesh against itself. One process takes the heads one at a time.
"""
import json
import sys

import bpy
from mathutils.bvhtree import BVHTree


def crossings(path: str) -> list[tuple[int, int]]:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.wm.obj_import(filepath=path)
    meshes = [o for o in bpy.context.scene.objects if o.type == 'MESH']
    me = max(meshes, key=lambda o: len(o.data.polygons)).data
    polys = [tuple(p.vertices) for p in me.polygons]
    tree = BVHTree.FromPolygons([v.co.copy() for v in me.vertices], polys, epsilon=0.0)
    return sorted((a, b) for a, b in tree.overlap(tree) if a < b and not set(polys[a]) & set(polys[b]))


def main(paths: list[str]) -> int:
    for path in paths:
        print("[crossings] " + json.dumps({"path": path, "pairs": crossings(path)}), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []))
