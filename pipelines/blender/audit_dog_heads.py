"""Native Blender audit and three-view renders for safely extracted dog-head OBJ ZIPs."""
from __future__ import annotations

import argparse
import json
import math
import re
import shutil
import stat
import sys
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

import bpy
import bmesh
from mathutils import Matrix, Vector

ROOT = Path(__file__).resolve().parents[2]
IMPORT_CONFIG = ROOT / "data" / "breeds" / "dog_head_import.json"
G2B = Matrix(((1, 0, 0, 0), (0, 0, -1, 0), (0, 1, 0, 0), (0, 0, 0, 1)))


def safe_infos(z: zipfile.ZipFile) -> list[zipfile.ZipInfo]:
    infos = z.infolist()
    files = [i for i in infos if not i.is_dir()]
    if len(files) > 32 or any(i.flag_bits & 1 for i in infos):
        raise ValueError("too many files or an encrypted archive")
    if any(i.file_size > 512 * 1024 * 1024 for i in files) or sum(i.file_size for i in files) > 1024 * 1024 * 1024:
        raise ValueError("archive exceeds the uncompressed-size limit")
    folded = [str(PurePosixPath(i.filename)).casefold() for i in infos]
    if len(set(folded)) != len(folded):
        raise ValueError("duplicate or case-colliding archive paths")
    for info in infos:
        p = PurePosixPath(info.filename)
        mode = info.external_attr >> 16
        if (p.is_absolute() or ".." in p.parts or "\\" in info.filename or "\x00" in info.filename
                or re.match(r"^[A-Za-z]:", info.filename) or (not info.is_dir() and str(p) in ("", "."))):
            raise ValueError(f"unsafe archive path: {info.filename!r}")
        if mode and stat.S_ISLNK(mode):
            raise ValueError(f"symlink not accepted: {info.filename!r}")
    return infos


def render_view(scene, camera, centre: Vector, extent: float, direction: Vector, path: Path) -> None:
    distance = max(extent * 3.0, 1.0)
    camera.location = centre + direction * distance
    camera.rotation_euler = (centre - camera.location).to_track_quat("-Z", "Y").to_euler()
    camera.data.ortho_scale = extent * 1.22
    bpy.context.view_layer.update()
    scene.camera = camera
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)


def main() -> None:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("source", type=Path)
    ap.add_argument("output", type=Path)
    ap.add_argument("temp", type=Path)
    ap.add_argument("--breed", action="append", default=[])
    ap.add_argument("--no-render", action="store_true")
    args = ap.parse_args(argv)
    import_config = json.loads(IMPORT_CONFIG.read_text())
    known = {b["id"] for b in json.loads((ROOT / "data" / "breeds" / "dog.json").read_text())["breeds"]} - {"mixed"}
    paths = sorted(args.source.glob("*.zip"))
    for path in paths:
        match = re.fullmatch(r"([a-z0-9_]+)__head\.zip", path.name)
        if not match or match.group(1) not in known:
            raise ValueError(f"not a known breed-head archive name: {path.name!r}")
    available = {p.name.removesuffix("__head.zip") for p in paths}
    wanted = set(args.breed)
    if wanted - available:
        raise ValueError(f"requested breeds have no source archive: {sorted(wanted - available)}")
    if wanted:
        paths = [p for p in paths if p.name.removesuffix("__head.zip") in wanted]
    if not paths:
        raise ValueError(f"no selected .zip archives under {args.source}")
    args.temp.mkdir(parents=True, exist_ok=True)
    renders = args.output.parent / "renders"
    renders.mkdir(parents=True, exist_ok=True)
    rows = []
    for index, path in enumerate(paths, 1):
        breed = path.name.removesuffix("__head.zip")
        where = Path(tempfile.mkdtemp(prefix=f"{breed}-", dir=args.temp))
        row = {"breed_id": breed, "issues": [], "renders": []}
        for view in ("front", "side", "top"):
            (renders / f"{breed}__{view}.png").unlink(missing_ok=True)
        try:
            with zipfile.ZipFile(path) as z:
                safe_infos(z)
                z.extractall(where)
            target_obj = f"{breed}__head.obj".casefold()
            objs = [p for p in where.rglob("*") if p.is_file() and p.name.casefold() == target_obj]
            if len(objs) != 1:
                raise ValueError(f"expected one {breed}__head.obj, found {len(objs)}")
            bpy.ops.wm.read_factory_settings(use_empty=True)
            bpy.ops.wm.obj_import(filepath=str(objs[0]), forward_axis="Y", up_axis="Z")
            meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
            if not meshes:
                raise ValueError("OBJ imported without a mesh")
            bpy.ops.object.select_all(action="DESELECT")
            for obj in meshes:
                obj.select_set(True)
            bpy.context.view_layer.objects.active = meshes[0]
            if len(meshes) > 1:
                bpy.ops.object.join()
            obj = bpy.context.view_layer.objects.active
            bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
            # Match compose_parts.py: import in the OBJ's own glTF frame, apply any configured
            # source-frame correction, then turn source (x, y, z) into Blender (x, -z, y).
            override = import_config["overrides"].get(breed, {})
            correction = Matrix.Rotation(math.radians(float(override.get("yaw_degrees", 0))), 4, "Y")
            obj.data.transform(G2B @ correction)
            row["orientation_yaw_degrees"] = float(override.get("yaw_degrees", 0))
            obj.data.update()
            bpy.context.view_layer.update()
            me = obj.data
            bm = bmesh.new()
            bm.from_mesh(me)
            row["raw_non_manifold_edges"] = sum(not e.is_manifold for e in bm.edges)
            raw_vertices = len(bm.verts)
            bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=0.000001)
            row.update(
                vertices=len(bm.verts),
                welded_vertices_removed=raw_vertices - len(bm.verts),
                faces=len(bm.faces),
                quads=sum(len(f.verts) == 4 for f in bm.faces),
                boundary_edges=sum(e.is_boundary for e in bm.edges),
                non_manifold_edges=sum(not e.is_manifold for e in bm.edges),
                wire_edges=sum(e.is_wire for e in bm.edges),
                loose_vertices=sum(not v.link_edges for v in bm.verts),
                signed_volume=bm.calc_volume(signed=True),
                uv_layers=[u.name for u in me.uv_layers],
            )
            bm.free()
            row["quad_ratio"] = row["quads"] / row["faces"] if row["faces"] else 0
            if row["non_manifold_edges"]:
                row["issues"].append(f"{row['non_manifold_edges']} non-manifold edges")
            if row["loose_vertices"]:
                row["issues"].append(f"{row['loose_vertices']} loose vertices")
            if not row["uv_layers"]:
                row["issues"].append("no UV layer")
            if row["signed_volume"] <= 0:
                row["issues"].append(f"non-positive signed volume {row['signed_volume']}")
            if not args.no_render:
                corners = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
                lo = Vector(tuple(min(c[k] for c in corners) for k in range(3)))
                hi = Vector(tuple(max(c[k] for c in corners) for k in range(3)))
                centre = (lo + hi) / 2
                extent = max(hi - lo)
                scene = bpy.context.scene
                scene.render.engine = "BLENDER_WORKBENCH"
                scene.render.resolution_x = 192
                scene.render.resolution_y = 192
                scene.render.resolution_percentage = 100
                scene.render.image_settings.file_format = "PNG"
                scene.render.film_transparent = False
                scene.display.shading.light = "STUDIO"
                scene.display.shading.color_type = "MATERIAL"
                scene.display.shading.show_shadows = True
                scene.display.shading.show_cavity = True
                scene.display.shading.cavity_type = "BOTH"
                scene.display.shading.background_type = "VIEWPORT"
                scene.display.shading.background_color = (0.12, 0.12, 0.12)
                camera_data = bpy.data.cameras.new("audit")
                camera_data.type = "ORTHO"
                camera = bpy.data.objects.new("audit", camera_data)
                scene.collection.objects.link(camera)
                for name, direction in (
                    ("front", Vector((0, -1, 0))),
                    ("side", Vector((1, 0, 0))),
                    ("top", Vector((0, 0, 1))),
                ):
                    render_view(scene, camera, centre, extent, direction, renders / f"{breed}__{name}.png")
                    row["renders"].append(f"{breed}__{name}.png")
        except Exception as exc:
            row["issues"].append(f"{type(exc).__name__}: {exc}")
            row["renders"] = []
        finally:
            shutil.rmtree(where, ignore_errors=True)
        rows.append(row)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps({"source": str(args.source), "complete": index == len(paths), "rows": rows}, indent=2) + "\n")
        print(f"[{index}/{len(paths)}] {breed}: {row.get('vertices', '?')} verts, {row.get('quads', '?')} quads, {len(row['issues'])} issues", flush=True)


if __name__ == "__main__":
    main()
