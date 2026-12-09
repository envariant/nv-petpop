"""Face regions by painting (decision 170): a head made ready to paint in Blender, and the paint read back.

    blender --background --factory-startup --python paint_regions.py -- prepare HEAD.obj COLOURS.json OUT.blend
    blender --background OUT.blend --python paint_regions.py -- read PAINT.npz
    blender OUT.blend --python paint_regions.py -- resume

prepare  imports step 05's grouped OBJ as one mesh and colours every face with its region (a colour attribute
         "regions" on the face corners, the colours of head_face_regions.COLOURS, given as JSON [[r, g, b], ...] in
         region order, sRGB), so only the mistakes need paint. Each face keeps its line in the OBJ
         ("petpop_face") and its region before painting ("petpop_before"), each vertex its line ("petpop_vertex").
         Blender keeps the OBJ's vertex order and puts the axis turn on the object, so the mesh's own coordinates
         are the OBJ's. The OBJ's normals are not kept (the head is shaded from its faces). The file opens in
         Vertex Paint with
         X mirror on, the solid view showing the colours, a palette of the regions, and a note on how to paint.
read     writes the painted colours: rgb (corners x 3, 0..1 sRGB), face (each corner's face), per face its
         petpop_face and petpop_before, and the vertices' positions as they now are (co, in the OBJ's frame) with
         their petpop_vertex (an older painting has none: the vertices' own order), and each corner's vertex
         (corner_vertex), against which the head's faces are checked. Refuses a head with faces or vertices added or
         removed, modifiers, or shape keys. scripts/heads/group_head_regions.py --take-paint turns them into regions.
resume   (with Blender's window, every time a painting is opened) puts the head, as it was left, back in the state
         for painting, whatever mode it was saved in: active and selected, Vertex Paint, X mirror, the "regions"
         colours shown and painted, the palette of the regions on the brush. Nothing is saved.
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
A face takes the colour most of its corners have; on a tie it keeps its region.

Rules (a painting that breaks one is not taken in; the message says where):
- muzzle and nose: exactly one patch each, no strays and no pieces split off;
- crest: none or one patch;
- eyes, brows and ears: exactly one patch on each side, never joined into one patch across the midline.
Any patch counts, however small (a speck left by the brush is a patch).

The shape may be fixed too (blemishes): move vertices in Edit Mode or Sculpt Mode. Do not add or remove
vertices or faces (no Dyntopo, Remesh, Subdivide or Decimate), do not move, turn or scale the object, and apply
no modifiers or shape keys (remove them). X mirror is on; whichever side moved more is mirrored to the other.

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
    me.attributes.new("petpop_vertex", 'INT', 'POINT').data.foreach_set(
        "value", np.arange(len(me.vertices), dtype=np.int32))
    corner_face = np.repeat(np.arange(len(me.polygons)), [p.loop_total for p in me.polygons])
    rgba = np.ones((len(me.loops), 4), np.float32)
    rgba[:, :3] = np.asarray(colours, np.float32)[before[corner_face]]
    paint = me.color_attributes.new("regions", 'BYTE_COLOR', 'CORNER')
    paint.data.foreach_set("color_srgb", rgba.ravel())
    obj["petpop_faces"] = len(groups)
    obj["petpop_vertices"] = len(me.vertices)
    obj["petpop_colours"] = [list(map(float, c)) for c in colours]
    palette = bpy.data.palettes.new("PetPop regions")
    for c in colours:   # palette and brush colours are scene linear; the attribute is read back as sRGB
        palette.colors.new().color = [linear(v) for v in c]
    bpy.data.texts.new("PetPop painting").write(NOTE)
    ready(obj)
    out.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(out))
    return {"faces": len(groups), "corners": len(me.loops), "blend": str(out)}


def head() -> bpy.types.Object:
    found = [o for o in bpy.data.objects if o.type == 'MESH' and "petpop_face" in o.data.attributes]
    if len(found) != 1:
        raise RuntimeError(f"expected one head made by paint_regions.py prepare, found {len(found)}")
    return found[0]


def ready(obj: bpy.types.Object) -> dict:
    """The head in the state for painting: active, selected and visible, Vertex Paint, X mirror, the "regions"
    colours shown and painted, the regions' palette on the brush."""
    me = obj.data
    view_layer = bpy.context.view_layer
    if bpy.context.object is not None and bpy.context.object is not obj and bpy.context.object.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')   # another object left in a mode keeps the head from entering one
    obj.hide_set(False)
    obj.hide_viewport = False
    view_layer.objects.active = obj
    for o in view_layer.objects:
        o.select_set(o is obj)
    paint = me.color_attributes.get("regions")
    if paint is not None:
        me.color_attributes.active_color = paint
        me.color_attributes.render_color_index = me.color_attributes.active_color_index
    me.use_mirror_x = True
    cleared = clear_custom_normals(obj)
    if obj.mode != 'VERTEX_PAINT':
        bpy.ops.object.mode_set(mode='VERTEX_PAINT')
    palette = bpy.data.palettes.get("PetPop regions")
    if palette is None and "petpop_colours" in obj:   # deleted by hand: made again
        palette = bpy.data.palettes.new("PetPop regions")
        for c in obj["petpop_colours"]:
            palette.colors.new().color = [linear(v) for v in c]
    if palette is not None:
        bpy.context.scene.tool_settings.vertex_paint.palette = palette
    for screen in bpy.data.screens:
        for area in screen.areas:
            for space in area.spaces:
                if space.type == 'VIEW_3D':
                    space.shading.type = 'SOLID'
                    space.shading.color_type = 'VERTEX'
    return {"head": obj.name, "mode": obj.mode, "mirror": me.use_mirror_x,
            "colours": me.color_attributes.active_color.name if me.color_attributes.active_color else None,
            "palette": palette.name if palette else None, "custom_normals_cleared": cleared}


def clear_custom_normals(obj: bpy.types.Object) -> bool:
    """Drop the normals the OBJ importer kept as custom normals, so the head is shaded from its faces as they are:
    an OBJ's stored normals can be wrong (decision 185), and they would not follow a vertex moved by hand. The
    painting never reads normals back. True if there were any."""
    if not getattr(obj.data, "has_custom_normals", False):
        return False
    if obj.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    with bpy.context.temp_override(object=obj, active_object=obj, selected_objects=[obj],
                                   selected_editable_objects=[obj]):
        bpy.ops.mesh.customdata_custom_splitnormals_clear()
    return True


def read(out: Path) -> dict:
    obj = head()
    me = obj.data
    paint = me.color_attributes.get("regions")
    if paint is None or paint.domain != 'CORNER':
        raise RuntimeError("the head has no corner colour attribute 'regions': paint the one prepare made")
    if len(me.polygons) != obj.get("petpop_faces", -1) or len(me.vertices) != obj.get("petpop_vertices",
                                                                                     len(me.vertices)):
        # a painting made before vertex positions were read has no petpop_vertices: take_paint checks its vertex count
        # against the head and its corners against the head's faces
        raise RuntimeError(f"the head has {len(me.polygons)} faces and {len(me.vertices)} vertices, not the "
                           f"{obj.get('petpop_faces')} and {obj.get('petpop_vertices')} it was given: faces or "
                           "vertices were added or removed; only colours and vertex positions may change")
    if len(obj.modifiers):
        raise RuntimeError(f"the head has modifiers ({', '.join(m.name for m in obj.modifiers)}), which are not read: "
                           "apply or remove them")
    if me.shape_keys:
        raise RuntimeError("the head has shape keys, which are not read: remove them (or apply the one you want)")
    rgba = np.zeros(len(me.loops) * 4, np.float32)
    paint.data.foreach_get("color_srgb", rgba)
    totals = np.zeros(len(me.polygons), np.int32)
    me.polygons.foreach_get("loop_total", totals)
    face, before = np.zeros(len(me.polygons), np.int32), np.zeros(len(me.polygons), np.int32)
    me.attributes["petpop_face"].data.foreach_get("value", face)
    me.attributes["petpop_before"].data.foreach_get("value", before)
    co = np.zeros(len(me.vertices) * 3, np.float64)
    me.vertices.foreach_get("co", co)
    vertex = np.arange(len(me.vertices), dtype=np.int32)   # an older painting has no petpop_vertex: the importer
    if "petpop_vertex" in me.attributes:                    # kept the OBJ's vertex order, and the corners check it
        me.attributes["petpop_vertex"].data.foreach_get("value", vertex)
    corner_vertex = np.zeros(len(me.loops), np.int32)
    me.loops.foreach_get("vertex_index", corner_vertex)
    np.savez_compressed(out, rgb=rgba.reshape(-1, 4)[:, :3], face=np.repeat(np.arange(len(totals)), totals),
                        petpop_face=face, petpop_before=before, co=co.reshape(-1, 3), petpop_vertex=vertex,
                        corner_vertex=corner_vertex)
    return {"faces": len(me.polygons), "vertices": len(me.vertices), "corners": len(me.loops), "paint": str(out)}


def main() -> None:
    argv = sys.argv[sys.argv.index("--") + 1:]
    if argv[0] == "prepare":
        result = prepare(Path(argv[1]), json.loads(Path(argv[2]).read_text()), Path(argv[3]))
    elif argv[0] == "read":
        result = read(Path(argv[1]))
    elif argv[0] == "resume":
        result = ready(head())
    else:
        raise SystemExit(f"unknown command {argv[0]!r}: prepare or read")
    print("[paint]", json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
