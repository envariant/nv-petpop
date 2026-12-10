"""Experimental semantic UV placeholder for Blender's Text Editor.

This is an authoring experiment, not a PetPop pipeline stage or a supported Stage E
implementation. It runs immediately against the active mesh, modifies that mesh in
place (merging vertices, removing loose geometry and filling small holes), and writes
a ``SemanticUV`` layer plus an ``anatomy_region`` face attribute. Save a copy of the
Blender file before running it.

The experiment currently treats +Z as the front direction; PetPop meshes use front
-Y and up +Z. UV layout and artwork generation are intentionally left for later work.
"""

import bpy
import bmesh
import math
import time

from mathutils import Vector
from mathutils.bvhtree import BVHTree
from collections import deque
from array import array

# ============================================================
# CONFIGURATION
# ============================================================

FRONT_DIR = Vector((0.0, 0.0, 1.0))

# Cleanup
MERGE_DISTANCE = 0.0001
REMOVE_LOOSE_GEOMETRY = True
MAX_HOLE_EDGES = 24       # 0 disables hole filling

# Front patch detection
RAY_SAMPLES_X = 192
RAY_SAMPLES_Z = 192
FRONT_ANGLE_DEGREES = 90.0
GROW_PATCH = False

# UV
UV_NAME = "SemanticUV"
ATTRIBUTE_NAME = "anatomy_region"

FACE_BOX = (0.205, 0.39, 0.795, 0.97)
CYLINDER_BOX = (0.03, 0.03, 0.97, 0.35)

# Progress reporting
REPORT_INTERVAL = 2048


# ============================================================
# UTILITIES
# ============================================================

def log(message):
    elapsed = time.perf_counter() - START_TIME
    print(f"[Animal UV {elapsed:7.2f}s] {message}")


def get_object():

    obj = bpy.context.active_object

    if obj is None or obj.type != 'MESH':
        raise RuntimeError("Select an active mesh object.")

    if obj.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')

    return obj


# ============================================================
# 1. CLEANUP
# ============================================================

def cleanup_mesh(obj):

    log("Starting mesh cleanup")

    bm = bmesh.new()
    bm.from_mesh(obj.data)

    initial_vertices = len(bm.verts)
    initial_faces = len(bm.faces)

    # Merge nearby vertices
    bmesh.ops.remove_doubles(
        bm,
        verts=list(bm.verts),
        dist=MERGE_DISTANCE
    )

    log(f"Merge by distance: {initial_vertices - len(bm.verts)} vertices removed")

    # Remove degenerate geometry
    bmesh.ops.dissolve_degenerate(
        bm,
        edges=list(bm.edges),
        dist=MERGE_DISTANCE
    )

    # Remove loose geometry
    if REMOVE_LOOSE_GEOMETRY:

        loose_edges = [
            e for e in bm.edges
            if not e.link_faces
        ]

        if loose_edges:
            bmesh.ops.delete(
                bm,
                geom=loose_edges,
                context='EDGES'
            )

        loose_verts = [
            v for v in bm.verts
            if not v.link_edges
        ]

        if loose_verts:
            bmesh.ops.delete(
                bm,
                geom=loose_verts,
                context='VERTS'
            )

    # Find boundary loops
    remaining = {
        e for e in bm.edges
        if e.is_boundary
    }

    filled = 0
    skipped = 0

    while remaining:

        start = remaining.pop()

        component = {start}
        queue = deque([start])

        while queue:

            edge = queue.popleft()

            for vertex in edge.verts:

                for linked_edge in vertex.link_edges:

                    if linked_edge in remaining:

                        remaining.remove(linked_edge)
                        component.add(linked_edge)
                        queue.append(linked_edge)

        if MAX_HOLE_EDGES > 0 and len(component) <= MAX_HOLE_EDGES:

            try:
                bmesh.ops.holes_fill(
                    bm,
                    edges=list(component),
                    sides=0
                )
                filled += 1

            except Exception as exc:
                log(f"Hole filling failed: {exc}")
                skipped += 1

        else:
            skipped += 1

    # Recalculate normals
    if bm.faces:

        bmesh.ops.recalc_face_normals(
            bm,
            faces=list(bm.faces)
        )

    bm.normal_update()

    boundary_edges = sum(
        1 for e in bm.edges
        if e.is_boundary
    )

    non_manifold_edges = sum(
        1 for e in bm.edges
        if not e.is_manifold
    )

    final_vertices = len(bm.verts)
    final_faces = len(bm.faces)

    bm.to_mesh(obj.data)
    bm.free()

    obj.data.update()

    log(f"Vertices: {initial_vertices} -> {final_vertices}")
    log(f"Faces: {initial_faces} -> {final_faces}")
    log(f"Boundary loops filled: {filled}")
    log(f"Boundary loops skipped: {skipped}")
    log(f"Remaining boundary edges: {boundary_edges}")
    log(f"Non-manifold edges: {non_manifold_edges}")

    if boundary_edges == 0 and non_manifold_edges == 0:
        log("Mesh is closed and manifold.")
    else:
        log("WARNING: Mesh still has non-manifold geometry.")

    return {
        "boundary_edges": boundary_edges,
        "non_manifold_edges": non_manifold_edges
    }


# ============================================================
# 2. BUILD BVH
# ============================================================

def build_bvh(obj):

    log("Building BVH acceleration structure")

    mesh = obj.data

    vertices = [
        v.co.copy()
        for v in mesh.vertices
    ]

    polygons = [
        tuple(poly.vertices)
        for poly in mesh.polygons
    ]

    bvh = BVHTree.FromPolygons(
        vertices,
        polygons,
        all_triangles=False,
        epsilon=0.0
    )

    log("BVH construction complete")

    return bvh


# ============================================================
# 3. BUILD FACE ADJACENCY
# ============================================================

def build_adjacency(mesh):

    log("Building face adjacency")

    edge_faces = {}

    for poly in mesh.polygons:

        for edge_key in poly.edge_keys:

            key = tuple(sorted(edge_key))

            if key not in edge_faces:
                edge_faces[key] = []

            edge_faces[key].append(poly.index)

    adjacency = [
        set() for _ in mesh.polygons
    ]

    for faces in edge_faces.values():

        if len(faces) == 2:

            a, b = faces

            adjacency[a].add(b)
            adjacency[b].add(a)

    log("Face adjacency complete")

    return adjacency


# ============================================================
# 4. DETECT FRONTAL PATCH
# ============================================================

def detect_front_patch(obj, bvh):

    log("Detecting frontal patch")

    mesh = obj.data

    coords = [
        v.co for v in mesh.vertices
    ]

    min_x = min(v.x for v in coords)
    max_x = max(v.x for v in coords)

    min_y = min(v.y for v in coords)
    max_y = max(v.y for v in coords)

    min_z = min(v.z for v in coords)
    max_z = max(v.z for v in coords)

    size = max(
        max_x - min_x,
        max_y - min_y,
        max_z - min_z
    )

    margin = size * 0.1

    # Cast from the animal's front towards its back.
    direction = Vector((0.0, 0.0, -1.0))

    threshold = math.cos(
        math.radians(FRONT_ANGLE_DEGREES)
    )

    visible_faces = set()

    total = RAY_SAMPLES_X * RAY_SAMPLES_Z
    completed = 0

    for ix in range(RAY_SAMPLES_X):

        x = min_x + (
            ix / (RAY_SAMPLES_X - 1)
        ) * (max_x - min_x)

        for iz in range(RAY_SAMPLES_Z):

            y = min_y + (
                iz / (RAY_SAMPLES_Z - 1)
            ) * (max_y - min_y)

            origin = Vector((
                x,
                y,
                max_z + margin
            ))

            hit = bvh.ray_cast(
                origin,
                direction,
                size * 3.0
            )

            location, normal, face_index, distance = hit

            if face_index is not None:

                poly = mesh.polygons[face_index]

                if poly.normal.dot(FRONT_DIR) >= threshold:
                    visible_faces.add(face_index)

            completed += 1

            if completed % REPORT_INTERVAL == 0:

                log(
                    f"Ray casting: "
                    f"{completed}/{total}"
                )

    log(f"Visible frontal seed faces: {len(visible_faces)}")

    if not visible_faces:
        raise RuntimeError(
            "No frontal faces detected. Check mesh orientation."
        )

    # Expand seeds through connected front-facing polygons.
    # This fills small gaps caused by sampling resolution.

    if GROW_PATCH:

        adjacency = build_adjacency(mesh)

        candidates = set()

        for poly in mesh.polygons:

            if poly.normal.dot(FRONT_DIR) >= threshold:
                candidates.add(poly.index)

        front_faces = set()
        queue = deque(visible_faces & candidates)

        while queue:

            current = queue.popleft()

            if current in front_faces:
                continue

            front_faces.add(current)

            for neighbour in adjacency[current]:

                if neighbour in candidates and neighbour not in front_faces:
                    queue.append(neighbour)

        log(f"Expanded frontal patch: {len(front_faces)} faces")

    else:

        front_faces = visible_faces

    if len(front_faces) < 10:

        raise RuntimeError(
            "Frontal patch too small. Adjust FRONT_ANGLE_DEGREES."
        )

    return front_faces



def detect_front_faces_by_visibility(obj, bvh):

    log("Detecting frontal faces using per-face visibility")

    mesh = obj.data

    coords = [v.co for v in mesh.vertices]

    min_z = min(v.z for v in coords)
    max_z = max(v.z for v in coords)

    size = max(
        max(v.x for v in coords) - min(v.x for v in coords),
        max(v.y for v in coords) - min(v.y for v in coords),
        max_z - min_z
    )

    margin = size * 0.1

    direction = Vector((0.0, 0.0, -1.0))

    threshold = math.cos(
        math.radians(FRONT_ANGLE_DEGREES)
    )

    ray_length = (max_z - min_z) + margin * 2

    front_faces = set()

    total = len(mesh.polygons)

    for poly_index, poly in enumerate(mesh.polygons):

        if poly.normal.dot(FRONT_DIR) < threshold:
            continue

        centre = poly.center

        # First test the polygon centre.
        samples = [centre]

        # If necessary, test additional interior points.
        for vertex_index in poly.vertices:

            vertex = mesh.vertices[vertex_index]

            samples.append(
                centre.lerp(vertex.co, 0.65)
            )

        visible = False

        for point in samples:

            origin = Vector((
                point.x,
                point.y,
                max_z + margin
            ))

            location, normal, hit_index, distance = bvh.ray_cast(
                origin,
                direction,
                ray_length
            )

            if hit_index == poly_index:
                visible = True
                break

        if visible:
            front_faces.add(poly_index)

        if (poly_index + 1) % REPORT_INTERVAL == 0:
            log(
                f"Face visibility: "
                f"{poly_index+1}/{total}, "
                f"visible: {len(front_faces)}"
            )

    log(f"Visible faces: {len(front_faces)}")

    return front_faces

# ============================================================
# 5. CALCULATE RAW UV COORDINATES
# ============================================================

def calculate_raw_uvs(obj, front_faces):

    log("Calculating raw UV coordinates")

    mesh = obj.data
    vertices = mesh.vertices

    # Calculate XY centre using bounding box
    cx = (
        min(v.co.x for v in vertices) +
        max(v.co.x for v in vertices)
    ) * 0.5

    cz = (
        min(v.co.z for v in vertices) +
        max(v.co.z for v in vertices)
    ) * 0.5

    # Average radial distance
    radius = sum(
        math.hypot(
            v.co.x - cx,
            v.co.z - cz
        )
        for v in vertices
    ) / len(vertices)

    radius = max(radius, 0.0001)

    raw_face = {}
    raw_cylinder = {}

    for poly in mesh.polygons:

        if poly.index in front_faces:

            for loop_index in poly.loop_indices:

                vertex_index = mesh.loops[
                    loop_index
                ].vertex_index

                co = vertices[vertex_index].co

                raw_face[loop_index] = (
                    co.x,
                    co.y
                )

        else:

            angles = []

            for loop_index in poly.loop_indices:

                vertex_index = mesh.loops[
                    loop_index
                ].vertex_index

                co = vertices[vertex_index].co

                angle = math.atan2(
                    co.x - cx,
                    co.z - cz
                ) % (2.0 * math.pi)

                angles.append(angle)

            # Unwrap polygon angles locally
            unwrapped = [angles[0]]

            for angle in angles[1:]:

                previous = unwrapped[-1]

                while angle - previous > math.pi:
                    angle -= 2.0 * math.pi

                while angle - previous < -math.pi:
                    angle += 2.0 * math.pi

                unwrapped.append(angle)

            for loop_index, angle in zip(
                poly.loop_indices,
                unwrapped
            ):

                vertex_index = mesh.loops[
                    loop_index
                ].vertex_index

                co = vertices[vertex_index].co

                raw_cylinder[loop_index] = (
                    angle * radius,
                    co.y
                )

    log(
        f"Face loops: {len(raw_face)}, "
        f"Cylinder loops: {len(raw_cylinder)}"
    )

    return raw_face, raw_cylinder


# ============================================================
# 6. FIT UV COORDINATES INTO RECTANGLES
# ============================================================

def fit_coordinates(raw, target_box):

    if not raw:
        return {}

    xmin, ymin, xmax, ymax = target_box

    values = list(raw.values())

    rx0 = min(v[0] for v in values)
    rx1 = max(v[0] for v in values)

    ry0 = min(v[1] for v in values)
    ry1 = max(v[1] for v in values)

    rw = max(rx1 - rx0, 0.000001)
    rh = max(ry1 - ry0, 0.000001)

    tw = xmax - xmin
    th = ymax - ymin

    # Uniform scale preserves aspect ratio
    scale = min(
        tw / rw,
        th / rh
    )

    used_w = rw * scale
    used_h = rh * scale

    offset_x = xmin + (tw - used_w) * 0.5
    offset_y = ymin + (th - used_h) * 0.5

    result = {}

    for key, (x, y) in raw.items():

        result[key] = (
            offset_x + (x - rx0) * scale,
            offset_y + (y - ry0) * scale
        )

    return result


# ============================================================
# 7. GENERATE UV MAP
# ============================================================


def create_uv_map(obj, front_faces):

    log("Generating UV map")

    mesh = obj.data
    t0 = time.perf_counter()

    # --------------------------------------------------------
    # 1. Calculate raw UV coordinates
    # --------------------------------------------------------

    raw_face, raw_cylinder = calculate_raw_uvs(
        obj, front_faces
    )

    log(f"Raw coordinates calculated: {time.perf_counter()-t0:.2f}s")

    # --------------------------------------------------------
    # 2. Fit coordinates
    # --------------------------------------------------------

    t = time.perf_counter()

    face_uvs = fit_coordinates(raw_face, FACE_BOX)
    cylinder_uvs = fit_coordinates(raw_cylinder, CYLINDER_BOX)

    log(f"UV fitting complete: {time.perf_counter()-t:.2f}s")

    # --------------------------------------------------------
    # 3. Prepare UV layer
    # --------------------------------------------------------

    t = time.perf_counter()

    uv_layer = mesh.uv_layers.get(UV_NAME)

    if uv_layer is None:
        uv_layer = mesh.uv_layers.new(name=UV_NAME)

    log(f"UV layer ready: {time.perf_counter()-t:.2f}s")

    # --------------------------------------------------------
    # 4. Prepare semantic attribute
    # --------------------------------------------------------

    t = time.perf_counter()

    attribute = mesh.attributes.get(ATTRIBUTE_NAME)

    if attribute is None:
        attribute = mesh.attributes.new(
            name=ATTRIBUTE_NAME,
            type='INT',
            domain='FACE'
        )

    log(f"Semantic attribute ready: {time.perf_counter()-t:.2f}s")

    # --------------------------------------------------------
    # 5. Build UV array in memory
    # --------------------------------------------------------

    t = time.perf_counter()

    loop_count = len(mesh.loops)

    if len(face_uvs) + len(cylinder_uvs) != loop_count:
        raise RuntimeError(
            f"UV coverage mismatch: "
            f"{len(face_uvs) + len(cylinder_uvs)} / {loop_count}"
        )

    uv_values = array('f', [0.0]) * (loop_count * 2)

    for loop_index, (u, v) in face_uvs.items():

        offset = loop_index * 2
        uv_values[offset] = u
        uv_values[offset + 1] = v

    for loop_index, (u, v) in cylinder_uvs.items():

        offset = loop_index * 2
        uv_values[offset] = u
        uv_values[offset + 1] = v

    log(
        f"UV array prepared: {loop_count} loops, "
        f"{time.perf_counter()-t:.2f}s"
    )

    # --------------------------------------------------------
    # 6. Build semantic attribute array
    # --------------------------------------------------------

    t = time.perf_counter()

    face_values = array(
        'i',
        (
            1 if poly.index in front_faces else 2
            for poly in mesh.polygons
        )
    )

    log(f"Semantic array prepared: {time.perf_counter()-t:.2f}s")

    # --------------------------------------------------------
    # 7. Bulk write UV coordinates
    # --------------------------------------------------------

    t = time.perf_counter()

    uv_layer.data.foreach_set("uv", uv_values)

    log(f"Bulk UV assignment complete: {time.perf_counter()-t:.2f}s")

    # --------------------------------------------------------
    # 8. Bulk write semantic attributes
    # --------------------------------------------------------

    t = time.perf_counter()

    attribute.data.foreach_set("value", face_values)

    log(f"Bulk semantic assignment complete: {time.perf_counter()-t:.2f}s")

    # --------------------------------------------------------
    # 9. Update mesh
    # --------------------------------------------------------

    t = time.perf_counter()

    mesh.update()

    log(f"Mesh update complete: {time.perf_counter()-t:.2f}s")

    log(f"UV generation complete: {time.perf_counter()-t0:.2f}s")


# ============================================================
# 8. MAIN
# ============================================================

def main():

    global START_TIME
    START_TIME = time.perf_counter()

    obj = get_object()

    log("========================================")
    log(f"Processing: {obj.name}")
    log(f"Vertices: {len(obj.data.vertices)}")
    log(f"Faces: {len(obj.data.polygons)}")
    log("========================================")

    # Cleanup
    cleanup_result = cleanup_mesh(obj)

    # Build acceleration structure once
    bvh = build_bvh(obj)

    # Detect frontal patch
    front_faces = detect_front_faces_by_visibility(obj, bvh)

    # Generate UVs
    create_uv_map(obj, front_faces)

    log("----------------------------------------")
    log("ANIMAL UV GENERATION FINISHED")
    log(f"UV layer: {UV_NAME}")
    log(f"Face attribute: {ATTRIBUTE_NAME}")
    log(f"Frontal faces: {len(front_faces)}")
    log(
        f"Boundary edges remaining: "
        f"{cleanup_result['boundary_edges']}"
    )
    log("----------------------------------------")


main()
