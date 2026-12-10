"""Fill a head's region vertex groups in Blender, from the `g <region>` blocks of its OBJ.

Blender 5.1's OBJ importer, with "Vertex Groups" ticked, makes one vertex group per `g` block but leaves every group
empty (so Select in Edit Mode selects nothing). This fills them. Import the grouped OBJ as one mesh (Split by Group
off), select it, open this file in the Scripting workspace's Text Editor, set OBJ_PATH below to the same file and
Run Script. The importer keeps the OBJ's face order, so the
n-th face of the mesh is the n-th `f` line of the file. A vertex on a border goes into both regions' groups, as the
importer intends.

Headless, the same: blender --background --python pipelines/blender/fill_region_groups.py -- HEAD.obj [OUT.blend]
"""
from __future__ import annotations

import sys
from pathlib import Path

import bpy

OBJ_PATH = ""   # e.g. "/Users/me/.../05-face-regions/border_collie/border_collie__head.obj"


def face_groups(path: Path) -> list[str]:
    """The `g` group of every face, in file order."""
    group, out = "", []
    with open(path) as fh:
        for line in fh:
            if line.startswith("g "):
                group = line[2:].strip()
            elif line.startswith("f "):
                out.append(group)
    return out


def fill(obj, path: Path) -> dict[str, int]:
    groups = face_groups(path)
    me = obj.data
    if len(groups) != len(me.polygons):
        raise RuntimeError(f"{path.name} has {len(groups)} faces, {obj.name} has {len(me.polygons)}: import it as one "
                           "mesh (Split by Group off), unchanged")
    members: dict[str, set[int]] = {}
    for poly, name in zip(me.polygons, groups):
        members.setdefault(name, set()).update(poly.vertices)
    if bpy.context.object is obj and obj.mode == 'EDIT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for name, verts in members.items():
        vg = obj.vertex_groups.get(name) or obj.vertex_groups.new(name=name)
        vg.remove(list(range(len(me.vertices))))
        vg.add(sorted(verts), 1.0, 'REPLACE')
    return {name: len(verts) for name, verts in members.items()}


def main() -> None:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if argv:   # headless: import, fill, optionally save
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.wm.obj_import(filepath=argv[0], import_vertex_groups=True)
        obj = [o for o in bpy.context.scene.objects if o.type == 'MESH'][0]
        print("[fill_region_groups]", fill(obj, Path(argv[0])))
        if len(argv) > 1:
            bpy.ops.wm.save_as_mainfile(filepath=argv[1])
        return
    obj = bpy.context.active_object
    if obj is None or obj.type != 'MESH':
        raise RuntimeError("select the imported head first")
    if not OBJ_PATH:
        raise RuntimeError("set OBJ_PATH at the top of this script to the OBJ you imported")
    print("[fill_region_groups]", fill(obj, Path(OBJ_PATH).expanduser()))


if __name__ == "__main__":
    main()
