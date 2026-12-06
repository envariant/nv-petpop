"""Face regions by painting (decision 170): a head made ready to paint in Blender, and the paint read back.

    blender --background --factory-startup --python paint_regions.py -- prepare HEAD.obj COLOURS.json OUT.blend
    blender --background OUT.blend --python paint_regions.py -- read PAINT.npz

prepare  imports step 05's grouped OBJ as one mesh and colours every face with its region (a colour attribute
         "regions" on the face corners, the colours of head_face_regions.COLOURS, given as JSON [[r, g, b], ...] in
         region order, sRGB), so only the mistakes need paint. Each face keeps its line in the OBJ
         ("petpop_face") and its region before painting ("petpop_before"). The file opens in Vertex Paint with
         X mirror on, the solid view showing the colours, a palette of the regions, and a note on how to paint.
read     writes the painted colours: rgb (corners x 3, 0..1 sRGB), face (each corner's face), and per face its
         petpop_face and petpop_before. scripts/heads/group_head_regions.py --take-paint turns them into regions.
Prints one line "[paint] {json}".
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import bpy
import numpy as np

NOTE = """PetPop: painting face regions

Paint each face the colour of its region; the palette holds them in this order:
eyes, nose, brows, muzzle, ears, crest, face.

Brush: pick a colour from the palette, Strength 1, and a hard brush (no falloff), so no colour is blended.
X mirror is on: one side paints both.
Exact faces: turn on Face Selection Masking (the cube-face icon in the header, or press 1), select faces
(click, Shift-click, L for linked, B for box), then Paint > Set Color (Shift K) fills them with the brush colour.
A face takes the colour most of its corners have; on a tie it keeps its region. Do not add, remove or move
faces: only the colours are read.

Save (Ctrl S), then:  python scripts/heads/05_face_regions.py --take-paint BREED
"""


def linear(v: float) -> float:
    """An sRGB channel (0..1) as scene linear."""
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


def face_groups(path: Path) -> list[str]:
    group, out = "", []
    with open(path) as fh:
        for line in fh:
            if line.startswith("g "):
                group = line[2:].strip()
            elif line.startswith("f "):
                out.append(group)
    return out


def prepare(obj_path: Path, colours: list[list[float]], out: Path) -> dict:
    regions = ("eyes", "nose", "brows", "muzzle", "ears", "crest", "face")
    groups = face_groups(obj_path)
    before = np.array([regions.index(g) for g in groups], np.int32)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.wm.obj_import(filepath=str(obj_path))
    obj = [o for o in bpy.context.scene.objects if o.type == 'MESH'][0]
    me = obj.data
    if len(me.polygons) != len(groups):
        raise RuntimeError(f"{obj_path.name}: {len(groups)} faces in the file, {len(me.polygons)} imported")
    me.attributes.new("petpop_face", 'INT', 'FACE').data.foreach_set("value", np.arange(len(groups), dtype=np.int32))
    me.attributes.new("petpop_before", 'INT', 'FACE').data.foreach_set("value", before)
    corner_face = np.repeat(np.arange(len(me.polygons)), [p.loop_total for p in me.polygons])
    rgba = np.ones((len(me.loops), 4), np.float32)
    rgba[:, :3] = np.asarray(colours, np.float32)[before[corner_face]]
    paint = me.color_attributes.new("regions", 'BYTE_COLOR', 'CORNER')
    paint.data.foreach_set("color_srgb", rgba.ravel())
    me.color_attributes.active_color = paint
    me.color_attributes.render_color_index = me.color_attributes.active_color_index
    me.use_mirror_x = True
    obj["petpop_faces"] = len(groups)

    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.mode_set(mode='VERTEX_PAINT')
    palette = bpy.data.palettes.new("PetPop regions")
    for c in colours:   # palette and brush colours are scene linear; the attribute is read back as sRGB
        palette.colors.new().color = [linear(v) for v in c]
    vp = bpy.context.scene.tool_settings.vertex_paint
    vp.palette = palette
    bpy.data.texts.new("PetPop painting").write(NOTE)
    for screen in bpy.data.screens:
        for area in screen.areas:
            for space in area.spaces:
                if space.type == 'VIEW_3D':
                    space.shading.type = 'SOLID'
                    space.shading.color_type = 'VERTEX'
    out.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(out))
    return {"faces": len(groups), "corners": len(me.loops), "blend": str(out)}


def read(out: Path) -> dict:
    found = [o for o in bpy.data.objects if o.type == 'MESH' and "petpop_face" in o.data.attributes]
    if len(found) != 1:
        raise RuntimeError(f"expected one head made by paint_regions.py prepare, found {len(found)}")
    obj = found[0]
    me = obj.data
    paint = me.color_attributes.get("regions")
    if paint is None or paint.domain != 'CORNER':
        raise RuntimeError("the head has no corner colour attribute 'regions': paint the one prepare made")
    if len(me.polygons) != obj.get("petpop_faces", -1):
        raise RuntimeError(f"the head has {len(me.polygons)} faces, not the {obj.get('petpop_faces')} it was given: "
                           "faces were added or removed; only colours may change")
    rgba = np.zeros(len(me.loops) * 4, np.float32)
    paint.data.foreach_get("color_srgb", rgba)
    totals = np.zeros(len(me.polygons), np.int32)
    me.polygons.foreach_get("loop_total", totals)
    face, before = np.zeros(len(me.polygons), np.int32), np.zeros(len(me.polygons), np.int32)
    me.attributes["petpop_face"].data.foreach_get("value", face)
    me.attributes["petpop_before"].data.foreach_get("value", before)
    np.savez_compressed(out, rgb=rgba.reshape(-1, 4)[:, :3], face=np.repeat(np.arange(len(totals)), totals),
                        petpop_face=face, petpop_before=before)
    return {"faces": len(me.polygons), "corners": len(me.loops), "paint": str(out)}


def main() -> None:
    argv = sys.argv[sys.argv.index("--") + 1:]
    if argv[0] == "prepare":
        result = prepare(Path(argv[1]), json.loads(Path(argv[2]).read_text()), Path(argv[3]))
    elif argv[0] == "read":
        result = read(Path(argv[1]))
    else:
        raise SystemExit(f"unknown command {argv[0]!r}: prepare or read")
    print("[paint]", json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
