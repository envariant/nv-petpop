"""Blender driver for scripts/heads/head_views.py: render a conditioned head from a ring of views and record, for every
pixel of every view, the face it shows, so labels drawn on the images (by an image segmenter) can be taken back onto
the mesh.

    blender --background --factory-startup --python pipelines/blender/render_head_views.py -- \
        --out DIR --head BREED=PATH [--head ...] [--size 512]

Per head, in DIR/BREED/:
    view_NN.png          the head as textured (Workbench, studio light), on a transparent background
    view_NN__faces.npy   int32 (size x size): the index of the face each pixel shows, in the OBJ's face order (the
                         order step 05 labels in), -1 where the pixel shows no face; row 0 is the image's top row
    view_NN__geom.npy    float16 (size x size x 4): the shown face's normal in the camera's frame (x right, y up, z
                         toward the camera) and the distance from the camera over the head's size; 0 off the head
    views.json           the faces' count, the image size and every view's camera (azimuth and elevation in degrees,
                         world location and rotation, lens and sensor in mm)
One line "[views] {json}" per head on stdout.

The faces are found by casting a ray through each pixel's centre against the mesh, not read from a render pass, so
the index is exact; a test of the driver is that the faces' silhouette is the render's alpha.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
import traceback
from pathlib import Path

import numpy as np

# (azimuth, elevation) in degrees: azimuth 0 looks at the face from the front, 90 from the head's left (world +X,
# the OBJ's +X), 270 from its right; a ring a little above the eyes, four from higher up for the top and the ears and
# four from below for the jaw and the throat
VIEWS = (tuple((a, 15) for a in range(0, 360, 45)) + tuple((a, 50) for a in (0, 90, 180, 270))
         + tuple((a, -35) for a in (0, 90, 180, 270)))
LENS, SENSOR = 50.0, 36.0


def import_head(path: Path):
    import bpy
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.wm.obj_import(filepath=str(path))
    meshes = [o for o in bpy.context.scene.objects if o.type == 'MESH']
    if not meshes:
        raise RuntimeError(f"no mesh in {path}")
    return max(meshes, key=lambda o: len(o.data.polygons))


def pixel_rays(frame: np.ndarray, size: int) -> np.ndarray:
    """The direction (camera frame) through every pixel's centre, row 0 at the top: frame is Blender's view_frame,
    the corners top-right, bottom-right, bottom-left, top-left."""
    tr, br, bl, tl = frame
    u = (np.arange(size) + 0.5) / size
    return tl + u[None, :, None] * (tr - tl) + u[:, None, None] * (bl - tl)   # (row, column, 3)


def camera_for(azimuth: float, elevation: float, centre: np.ndarray, distance: float):
    from mathutils import Vector
    a, e = math.radians(azimuth), math.radians(elevation)
    direction = Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)))   # front is world -Y
    location = Vector(centre) + distance * direction
    rotation = (Vector(centre) - location).to_track_quat('-Z', 'Y')
    return location, rotation


def views_of(obj, folder: Path, size: int) -> dict:
    import bpy
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree

    me = obj.data
    world = obj.matrix_world
    co = [world @ v.co for v in me.vertices]
    tree = BVHTree.FromPolygons(co, [tuple(p.vertices) for p in me.polygons])
    pts = np.array([tuple(c) for c in co])
    lo, hi = pts.min(0), pts.max(0)
    centre, extent = (lo + hi) / 2, float(np.linalg.norm(hi - lo))
    distance = 0.55 * extent / math.tan(math.atan(SENSOR / 2 / LENS))   # the head's bounding sphere fills ~90 %

    scene = bpy.context.scene
    scene.render.engine = 'BLENDER_WORKBENCH'
    scene.display.shading.light = 'STUDIO'
    scene.display.shading.color_type = 'TEXTURE'
    scene.render.film_transparent = True
    scene.render.resolution_x = scene.render.resolution_y = size
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGBA'
    cam = bpy.data.cameras.new("view")
    cam.lens, cam.sensor_width, cam.sensor_fit = LENS, SENSOR, 'HORIZONTAL'
    camera = bpy.data.objects.new("view", cam)
    scene.collection.objects.link(camera)
    scene.camera = camera
    frame = np.array([tuple(v) for v in cam.view_frame(scene=scene)])
    rays = pixel_rays(frame, size).reshape(-1, 3)

    views = []
    for n, (azimuth, elevation) in enumerate(VIEWS):
        location, rotation = camera_for(azimuth, elevation, centre, distance)
        camera.location, camera.rotation_mode, camera.rotation_quaternion = location, 'QUATERNION', rotation
        name = f"view_{n:02d}"
        scene.render.filepath = str(folder / f"{name}.png")
        bpy.ops.render.render(write_still=True)
        faces = np.full(size * size, -1, np.int32)
        geom = np.zeros((size * size, 4), np.float32)
        turn = np.asarray(rotation.to_matrix())   # camera frame to world
        for i, d in enumerate(rays @ turn.T):
            _, normal, index, dist = tree.ray_cast(location, Vector(d))
            if index is not None:
                faces[i] = index
                geom[i, :3] = tuple(normal)
                geom[i, 3] = dist / extent
        geom[:, :3] = geom[:, :3] @ turn   # world to the camera's frame
        np.save(folder / f"{name}__faces.npy", faces.reshape(size, size))
        np.save(folder / f"{name}__geom.npy", geom.reshape(size, size, 4).astype(np.float16))
        views.append({"name": name, "azimuth": azimuth, "elevation": elevation, "location": list(location),
                      "rotation": list(rotation), "lens": LENS, "sensor": SENSOR,
                      "image": f"{name}.png", "faces": f"{name}__faces.npy", "geom": f"{name}__geom.npy"})
    return {"faces": len(me.polygons), "size": size, "views": views}


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="render_head_views")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--head", action="append", default=[], help="BREED=PATH (repeatable)")
    ap.add_argument("--size", type=int, default=512)
    args = ap.parse_args(argv)
    failed = 0
    for item in args.head:
        breed, _, path = item.partition("=")
        started = time.monotonic()
        folder = args.out / breed
        folder.mkdir(parents=True, exist_ok=True)
        try:
            found = views_of(import_head(Path(path)), folder, args.size)
            result = {"breed_id": breed, "status": "rendered", "views": len(found["views"]), "faces": found["faces"],
                      "seconds": round(time.monotonic() - started, 1)}
            (folder / "views.json").write_text(json.dumps({"breed_id": breed, "source": path, **found}, indent=1) + "\n")
        except Exception as exc:   # one head's failure is reported; the next head still runs
            failed += 1
            result = {"breed_id": breed, "status": "failed", "error": f"{type(exc).__name__}: {exc}",
                      "traceback": traceback.format_exc(limit=4)}
        print("[views]", json.dumps(result), flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    try:
        code = main(argv)
    except SystemExit as exc:
        code = 2 if exc.code not in (0, None) else 0
    sys.exit(code)
