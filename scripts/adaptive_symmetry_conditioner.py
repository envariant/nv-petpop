"""Adaptive Symmetry Seam Conditioner.

Cut a mesh (a dog head, say) at an axis-aligned symmetry plane, keep one side, condition the band next to the cut, and
mirror it: either live, as a Mirror modifier (PREVIEW), or as welded geometry (COMMIT). ANALYSE only measures.

Geometry of a mirrored seam. Mirroring across the plane with unit normal a maps a one-sided surface normal n to
R n = n - 2 (n.a) a. The two halves meet with a dihedral crease of

    crease = angle(n, R n) = 2 asin(|n . a|)

so the mirrored surface is tangent-continuous (G1) only where the one-sided normal lies in the plane (n.a = 0): where
the surface crosses the plane at right angles. Welding the seam vertices only makes it C0. Smooth shading and clearing
sharp-edge flags only change how the crease is shaded: a welded seam vertex's averaged normal lies in the plane by
symmetry whatever the crease is, so the crease looks softened but the geometry still bends there and still prints.
Every check here is therefore geometric: one-sided face and vertex normals against their mirror images, and discrete
mean curvature across the seam against the surface's own, never whether the seam is welded or how it is shaded.

Pipeline (each step a section below):
 1. Bisect at the plane, keeping the chosen side. Vertices within a snap band of the plane join the cut rather than
    leaving slivers. The original surface is kept (a BVH) to compare the mirror with.
 2. Find the cut boundary: open edges lying in the plane. Open edges that existed before the cut (the neck opening,
    eye holes, UV-split seams that could not be welded) are tagged first and ignored, even where the cut splits them.
 3. C1 (local tangent-plane conditioning). At each seam vertex, with seam tangent t and in-plane cross direction
    m = a x t (oriented with the surface), the band is a height field f(s, u) = (p - v).m over s, the distance from
    the plane, and u, the distance along the seam. A weighted local quadric fit
        f = f0 + b s + c s^2 + g u + h u^2 + k u s
    over rings 1 to 3 gives the cross-seam slope b. The mirror is G1 exactly when b = 0, so C1 removes the slope with
    the displacement -b s phi(s) along m, where phi is 1 up to ring 1 and falls smoothly to 0 just past the
    last blend ring: the curvature term c is kept, and the surface beyond the band is untouched.
    Only where the mirror changes the shape. At each seam vertex the original's own crease there is measured (the kept
    side's normal against the original other side's, from the BVH), and C1 removes only the slope beyond the one
    whose mirror makes that crease. C1 and C2 are weighted by how much the mirror adds to the original's crease: not
    at all up to Symmetric Tolerance, fully from 2.5 times it. So a seam the mesh was already symmetric along, a lip
    cleft or a fur parting included, is left as it is. A half with no other side is conditioned everywhere.
 4. C2 (adaptive curvature regularisation). Discrete mean curvature H from the cotangent Laplacian on the mirrored
    surface: at a seam vertex, its mirrored one-ring makes the Laplacian the in-plane part of the one-sided one. Each
    free vertex (the seam and the blend rings) moves along its normal towards the mean H of its neighbours (Delta H -> 0, a fairing
    step), weighted by how far its curvature departs from theirs, measured against the mesh's own curvature noise (the
    median roughness of the untouched surface): a vertex as consistent with its neighbours as the surface around it
    is does not move, an outlier (a ridge or groove along the seam) is pulled in. Strong existing features (dihedral
    above the feature angle) and a protect vertex group are left alone. Seam vertices move only within the plane.
 5. Deformation is limited to the seam (in-plane only) and rings 1 and 2 (Blend Rings: 2), with displacement
    constraints. C1 corrects a slope fully up to the Max Correction Angle and steeper ones by that angle (they stay
    flagged), so its displacement field is always whole: a per-vertex cap that cut it off part-way would leave a kink.
    Each vertex also has a total cap (Max Displacement per ring of distance from the seam, in local edge lengths,
    since removing a slope moves a vertex in proportion to its distance from the seam), and a guard halves any step
    that would turn a face by more than 60 degrees or collapse it. The seam itself stays put under C1, which keeps
    the head's midline profile. A tilted half needs a bend of its own slope on each side to meet its mirror smoothly:
    two rings take it as a sharper bend than the surface around it has, which the band check reports; widening Blend
    Rings spreads it.
 6. COMMIT mirrors the whole kept half (geometry, UVs, attributes), reverses the mirrored winding and welds exactly the
    seam vertices to their mirror images (no merge-by-distance elsewhere).
 7. Normals: winding consistency is checked edge by edge and repaired, and the overall orientation is checked against
    the original mesh (outward stays outward). Degenerate faces are counted.
 8. Diagnostics, before and after: seam crease from one-sided normals (per seam edge and per seam vertex), cross-seam
    slope from the fit, and curvature roughness at the seam, each compared with the same measure on the surface next
    to it, so the verdict reads "the seam is no worse than the surface around it". The reference is the three rings
    beyond the band (rings 3 to 5 by default), which conditioning never moves; the deformed band is held to it as
    well, so a crease cannot pass by being pushed outward. The verdict is local: each seam and band element is held to
    the looser of that limit and its own value in the original (plus the tolerance), and a check passes while at most
    5% of its elements are over. A midline feature the original has, and the mirror reproduces, is therefore not a
    failure; seam vertices the original itself creased beyond the limit are listed under midline_features. Seam
    vertices that fail are selected for inspection in Edit Mode.
 9. PREVIEW writes the conditioned half and adds a live Mirror modifier (clipping and merging on the plane, an empty
    for an offset plane); "Commit Preview" later turns it into welded geometry. COMMIT does it in one step.

Install as an add-on (Edit > Preferences > Add-ons > Install from disk), or run headless:

    blender -b --factory-startup --python-exit-code 1 --python adaptive_symmetry_conditioner.py -- \\
        --input head.glb --mode COMMIT --axis X --keep NEGATIVE --output head_sym.glb --report head_sym.json

The plane is in the object's local space, as with the Mirror modifier.
"""

bl_info = {
    "name": "Adaptive Symmetry Seam Conditioner",
    "author": "Nishant Vats",
    "version": (2, 1, 0),
    "blender": (3, 6, 0),
    "location": "View3D > Sidebar > Symmetry; Object menu; F3",
    "description": "Bisect a mesh at its symmetry plane, condition the cut so the mirrored seam is tangent- and "
                   "curvature-continuous, mirror and weld it, and measure the seam geometrically",
    "category": "Mesh",
}

import json
import math
import sys
from collections import defaultdict, deque

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

AXES = ("X", "Y", "Z")
PREVIEW_MOD = "ASC Mirror Preview"
PLANE_EMPTY_SUFFIX = "_asc_plane"
PROP_PLANE = "asc_plane"
PROP_DIAG = "asc_diagnostics"
PRE_LAYER = "asc_pre_boundary"
EPS = 1e-12
COT_MAX = 10.0
MAX_FACE_TURN_DEG = 60.0


class ASCError(Exception):
    """A condition the user has to fix (wrong axis, no cut, shape keys...)."""


# --------------------------------------------------------------------------------------------------------------------
# The plane and small helpers


class Plane:
    """The symmetry plane in the object's local space: normal along one axis, at an offset along it."""

    def __init__(self, axis, offset, keep):
        self.axis = axis
        self.i = AXES.index(axis)
        self.offset = float(offset)
        self.keep = keep
        self.side = -1.0 if keep == 'NEGATIVE' else 1.0
        self.a = Vector((0.0, 0.0, 0.0))
        self.a[self.i] = 1.0
        self.co = self.a * self.offset

    def dist(self, co):
        return co[self.i] - self.offset

    def kept_dist(self, co):
        """Distance into the kept half (positive inside it)."""
        return self.side * (co[self.i] - self.offset)

    def in_plane(self, vec):
        r = vec.copy()
        r[self.i] = 0.0
        return r

    def mirrored_crease(self, n):
        """The crease, in degrees, between a one-sided normal and its mirror image."""
        return math.degrees(2.0 * math.asin(min(1.0, abs(n[self.i]))))

    def matrix(self):
        s = Matrix.Identity(4)
        s[self.i][self.i] = -1.0
        return Matrix.Translation(self.co) @ s @ Matrix.Translation(-self.co)

    def as_dict(self):
        return {"axis": self.axis, "offset": self.offset, "keep": self.keep}


def smoothstep(e0, e1, x):
    if e1 <= e0:
        return 1.0 if x >= e1 else 0.0
    t = min(1.0, max(0.0, (x - e0) / (e1 - e0)))
    return t * t * (3.0 - 2.0 * t)


def summary(values):
    if not values:
        return {"count": 0}
    arr = np.asarray(values, dtype=float)
    return {"count": int(arr.size), "mean": round(float(arr.mean()), 4), "median": round(float(np.median(arr)), 4),
            "p95": round(float(np.percentile(arr, 95)), 4), "max": round(float(arr.max()), 4)}


def angle_deg(n1, n2):
    return math.degrees(math.acos(max(-1.0, min(1.0, n1.dot(n2)))))


def cot(u, w):
    cr = u.cross(w).length
    if cr < EPS:
        return 0.0
    return max(0.0, min(COT_MAX, u.dot(w) / cr))   # clamped: stable on the slivers a scan or a cut leaves


def mesh_scale(bm):
    cos = [v.co for v in bm.verts]
    lo = Vector((min(c.x for c in cos), min(c.y for c in cos), min(c.z for c in cos)))
    hi = Vector((max(c.x for c in cos), max(c.y for c in cos), max(c.z for c in cos)))
    diag = max((hi - lo).length, 1e-9)
    lengths = [e.calc_length() for e in bm.edges]
    mean_edge = sum(lengths) / len(lengths) if lengths else diag * 0.01
    centre = sum(cos, Vector()) / len(cos)
    return diag, max(mean_edge, diag * 1e-6), centre


def orientation(bm, centre):
    """Positive when the faces point away from the centre (outward), on the whole."""
    return sum(f.calc_area() * f.normal.dot(f.calc_center_median() - centre) for f in bm.faces)


def rings_from(seeds, depth):
    ring = {v: 0 for v in seeds}
    queue = deque(seeds)
    while queue:
        v = queue.popleft()
        d = ring[v]
        if d >= depth:
            continue
        for e in v.link_edges:
            w = e.other_vert(v)
            if w not in ring:
                ring[w] = d + 1
                queue.append(w)
    return ring


def rings_with_origin(seeds, depth):
    """rings_from, also naming the seed each vertex is nearest to (in rings): {v: (ring, seed)}."""
    out = {v: (0, v) for v in seeds}
    queue = deque(seeds)
    while queue:
        v = queue.popleft()
        d, origin = out[v]
        if d >= depth:
            continue
        for e in v.link_edges:
            w = e.other_vert(v)
            if w not in out:
                out[w] = (d + 1, origin)
                queue.append(w)
    return out


def local_edge_length(v, fallback):
    lengths = [e.calc_length() for e in v.link_edges]
    return sum(lengths) / len(lengths) if lengths else fallback


def side_normal(v, plane, sign):
    """Area-weighted normal of the faces at v on one side of the plane (sign +1: kept side)."""
    n = Vector()
    for f in v.link_faces:
        if sign * plane.kept_dist(f.calc_center_median()) > 0.0:
            n += f.normal * f.calc_area()
    return n.normalized() if n.length > EPS else None


# --------------------------------------------------------------------------------------------------------------------
# 1, 2. Bisect and find the cut boundary, ignoring holes that were already there


def tag_existing_boundaries(bm, plane, band):
    """Mark the open edges that exist before the cut and do not lie in the plane. Edges the bisect splits keep the
    mark on both halves, so a hole crossing the plane (a neck opening) never joins the seam. Open edges already in
    the plane (a half mesh, or a second run) are the seam and stay unmarked."""
    layer = bm.edges.layers.int.get(PRE_LAYER) or bm.edges.layers.int.new(PRE_LAYER)
    for e in bm.edges:
        e[layer] = int(e.is_boundary and not all(abs(plane.dist(v.co)) <= band for v in e.verts))
    return layer


def bisect_keep(bm, plane, band):
    geom = list(bm.verts) + list(bm.edges) + list(bm.faces)
    # clear_outer removes the side the plane normal points to, clear_inner the other
    bmesh.ops.bisect_plane(bm, geom=geom, dist=band, plane_co=plane.co, plane_no=plane.a,
                           clear_outer=(plane.keep == 'NEGATIVE'), clear_inner=(plane.keep == 'POSITIVE'))


def clean_cut(bm, plane, band, tol, pre):
    """Snap the cut onto the plane, drop faces lying in it (they would be doubled by the mirror), loose geometry and
    degenerate edges the snap made. Returns the number of vertices snapped."""
    snapped = set()
    for e in bm.edges:
        if e.is_boundary and not e[pre] and all(abs(plane.dist(v.co)) <= band for v in e.verts):
            snapped.update(e.verts)
    for v in snapped:
        v.co[plane.i] = plane.offset
    flat = [f for f in bm.faces if all(abs(plane.dist(v.co)) <= tol for v in f.verts)]
    if flat:
        bmesh.ops.delete(bm, geom=flat, context='FACES_ONLY')
    loose_e = [e for e in bm.edges if not e.link_faces]
    if loose_e:
        bmesh.ops.delete(bm, geom=loose_e, context='EDGES')
    loose_v = [v for v in bm.verts if not v.link_edges]
    if loose_v:
        bmesh.ops.delete(bm, geom=loose_v, context='VERTS')
    near = [e for e in bm.edges if any(abs(plane.dist(v.co)) <= 2.0 * band for v in e.verts)]
    if near:
        bmesh.ops.dissolve_degenerate(bm, dist=tol, edges=near)
    return len(snapped)


def find_cut(bm, plane, tol, pre):
    """The open edges in the plane that are not pre-existing holes; their vertices (the seam); and the seam vertices
    where the seam meets a pre-existing hole (its rim)."""
    cut = {e for e in bm.edges
           if e.is_boundary and (pre is None or not e[pre]) and all(abs(plane.dist(v.co)) <= tol for v in e.verts)}
    seam = {v for e in cut for v in e.verts}
    rim = {v for v in seam if any(e.is_boundary and e not in cut for e in v.link_edges)}
    return cut, seam, rim


def find_welded_seam(bm, plane, tol):
    """On a whole mesh: the vertices on the plane with faces on both sides, and the edges between them."""
    seam = set()
    for v in bm.verts:
        if abs(plane.dist(v.co)) <= tol:
            sides = {plane.kept_dist(f.calc_center_median()) > 0.0 for f in v.link_faces}
            if len(sides) == 2:
                seam.add(v)
    edges = {e for e in bm.edges if all(v in seam for v in e.verts)}
    return edges, seam


def seam_tangents(seam_edges, plane):
    adj = defaultdict(list)
    for e in seam_edges:
        a, b = e.verts
        adj[a].append(b)
        adj[b].append(a)
    tangents = {}
    for v, nb in adj.items():
        if len(nb) >= 2:   # the pair of seam neighbours farthest apart (a branch picks its through-line)
            pairs = [(x, y) for i, x in enumerate(nb) for y in nb[i + 1:]]
            x, y = max(pairs, key=lambda p: (p[1].co - p[0].co).length)
            t = y.co - x.co
        else:
            t = nb[0].co - v.co
        t = plane.in_plane(t)
        tangents[v] = t.normalized() if t.length > EPS else None
    return tangents


def seam_frame(v, tangent, plane):
    """(t, m) at a seam vertex: m = a x t, oriented with the one-sided normal; None where the surface does not cross
    the plane steeply enough to be a height field over it."""
    if tangent is None:
        return None
    m = plane.a.cross(tangent)
    if m.length < EPS:
        return None
    m.normalize()
    n = v.normal
    if m.dot(n) < 0.0:
        m.negate()
    if m.dot(n) < 0.25:
        return None
    return tangent, m


# --------------------------------------------------------------------------------------------------------------------
# 2b. Where the mirror changes the shape


def other_side_present(bm, plane, band):
    """Is there an original other half to compare the mirror with? (No for a half, or a preview rerun.)"""
    kept = removed = 0
    for v in bm.verts:
        d = plane.kept_dist(v.co)
        if d > band:
            kept += 1
        elif d < -band:
            removed += 1
    return removed >= max(16, 0.05 * kept)


def original_creases(seam, plane, bvh):
    """Per seam vertex: the crease the original mesh had there, in degrees, between the kept side's one-sided normal
    and the original other side's normal next to it (the faces nearest the mirror images of its first ring). Where
    the mesh is symmetric this equals the crease the mirror makes; where it is not, the mirror changes it."""
    M = plane.matrix()
    out = {}
    for v in seam:
        acc = Vector()
        for e in v.link_edges:
            p = e.other_vert(v)
            if p in seam:
                continue
            hit = bvh.find_nearest(M @ p.co)
            if hit[0] is not None:
                acc += hit[1]
        if acc.length > EPS and v.normal.length > EPS:
            out[v] = angle_deg(v.normal, acc.normalized())
    return out


def crease_weights(seam, seam_edges, plane, original, tolerance):
    """Conditioning weight per seam vertex, 0 to 1: how much the mirror adds to the original's crease there (the
    mirror's crease less the original's), 0 up to `tolerance` degrees and 1 from 2.5 times that, smoothed once along
    the seam so the correction does not step. With no original (a half) every vertex is conditioned."""
    nbrs = defaultdict(list)
    for e in seam_edges:
        a, b = e.verts
        nbrs[a].append(b)
        nbrs[b].append(a)
    raw = {}
    for v in seam:
        if v not in original:
            raw[v] = 1.0
            continue
        excess = plane.mirrored_crease(v.normal) - original[v]
        raw[v] = smoothstep(tolerance, 2.5 * tolerance, excess)
    return {v: (2.0 * w + sum(raw[x] for x in nbrs[v])) / (2.0 + len(nbrs[v])) for v, w in raw.items()}


# --------------------------------------------------------------------------------------------------------------------
# 3. C1: the cross-seam slope, from a local quadric fit, and its removal


def fit_profile(v, frame, near, ring, plane, scale, fit_rings):
    """Weighted least squares f = f0 + b s + c s^2 + g u + h u^2 + k u s around seam vertex v, in units of the local
    edge length. Returns b (the slope across the seam), f0 (the seam's offset from the fitted surface), c, and the
    mean distance from the plane of ring 1 (S1) and ring `fit_rings` (S3)."""
    t, m = frame
    rows, ys, ws, s1, s3 = [], [], [], [], []
    for p in near:
        r = ring.get(p, 0)
        if r < 1 or r > fit_rings:
            continue
        d = p.co - v.co
        s = plane.kept_dist(p.co) / scale
        if s <= 1e-6:
            continue
        u = d.dot(t) / scale
        w = math.exp(-(u / 1.5) ** 2)
        rows.append((1.0, s, s * s, u, u * u, u * s))
        ys.append(d.dot(m) / scale)
        ws.append(w)
        if r == 1:
            s1.append((s, w))
        if r == fit_rings:
            s3.append((s, w))
    if len(rows) < 4:
        return None
    X = np.asarray(rows)
    y = np.asarray(ys)
    sw = np.sqrt(np.asarray(ws))
    cols = [0, 1, 2, 3, 4, 5] if len(rows) >= 8 else [0, 1, 2]
    A = X[:, cols] * sw[:, None]
    yy = y * sw
    reg = [j for j, c in enumerate(cols) if c in (2, 4, 5)]   # mild ridge on the second-order terms
    if reg:
        R = np.zeros((len(reg), len(cols)))
        for row, j in enumerate(reg):
            R[row, j] = 1e-2
        A = np.vstack([A, R])
        yy = np.concatenate([yy, np.zeros(len(reg))])
    beta, _res, rank, _sv = np.linalg.lstsq(A, yy, rcond=None)
    if rank < len(cols):
        return None

    def mean(pairs, default):
        tw = sum(w for _s, w in pairs)
        return sum(s * w for s, w in pairs) / tw if tw > EPS else default

    S1 = mean(s1, 1.0) * scale
    S3 = max(mean(s3, 3.0 * S1 / scale) * scale, 1.5 * S1)
    return {"b": float(beta[1]), "f0": float(beta[0]) * scale, "c": float(beta[2]) / scale, "S1": S1, "S3": S3}


def c1_displacements(fits, ring, plane, strength, blend, fit_rings, max_slope, weights, keep_slope):
    """Remove a share `strength` of each fitted slope beyond the one the original had (keep_slope: the slope whose
    mirror makes the original's crease; 0 where it was smooth), at most max_slope and scaled by the seam vertex's
    weight: -b s phi(s) along m, blended along the seam. phi is 1 out to ring 1 and falls smoothly to 0 at ring
    blend + 1, so the bend that replaces the crease is spread over the band."""
    acc = {}
    for v, (frame, fit, near, scale) in fits.items():
        t, m = frame
        excess = max(0.0, abs(fit["b"]) - keep_slope.get(v, 0.0))
        b = math.copysign(min(max_slope, excess), fit["b"]) * weights.get(v, 1.0)
        spacing = (fit["S3"] - fit["S1"]) / max(1, fit_rings - 1)
        s_end = fit["S1"] + spacing * blend
        for p in near:
            r = ring.get(p, 0)
            if r < 1 or r > blend:
                continue
            s = plane.kept_dist(p.co)
            phi = 1.0 - smoothstep(fit["S1"], s_end, s)
            if phi <= 0.0:
                continue
            u = (p.co - v.co).dot(t) / scale
            w = math.exp(-u * u)
            vec, tw = acc.get(p, (Vector(), 0.0))
            acc[p] = (vec + m * (-strength * b * s * phi * w), tw + w)
    return {p: vec / tw for p, (vec, tw) in acc.items() if tw > 1e-9}


# --------------------------------------------------------------------------------------------------------------------
# 4. C2: mean curvature on the mirrored surface, and its adaptive regularisation


def curvature(v, plane, virtual_seam):
    """(H, n, A, W) at v from the cotangent Laplacian over its corner triangles: H the signed mean curvature along
    the unit normal n, A the barycentric area, W the sum of the cotangent weights. A seam vertex of a half mesh
    (virtual_seam) gets its mirrored one-ring: the Laplacian and the normal keep only their in-plane parts."""
    lap = Vector()
    area = 0.0
    wsum = 0.0
    p = v.co
    for loop in v.link_loops:
        a = loop.link_loop_next.vert.co
        b = loop.link_loop_prev.vert.co
        ea, eb = a - p, b - p
        tri = ea.cross(eb).length * 0.5
        if tri < EPS:
            continue
        cot_a = cot(p - a, b - a)   # weighs edge (v, b)
        cot_b = cot(p - b, a - b)   # weighs edge (v, a)
        lap += ea * cot_b + eb * cot_a
        wsum += cot_a + cot_b
        area += tri / 3.0
    if area < EPS or wsum < EPS:
        return None
    lap /= 2.0 * area
    n = v.normal.copy()
    if virtual_seam:
        lap = plane.in_plane(lap)
        n = plane.in_plane(n)
    if n.length < EPS:
        return None
    n.normalize()
    return -0.5 * lap.dot(n), n, area, wsum


def neighbour_mean_h(v, measured, seam, virtual):
    num = den = 0.0
    for e in v.link_edges:
        w = e.other_vert(v)
        mw = measured.get(w)
        if mw is None:
            continue
        k = 2.0 if (virtual and v in seam and w not in seam) else 1.0   # its mirror image is a neighbour too
        num += k * mw[0]
        den += k
    return num / den if den else None


def c2_displacements(free, measured, seam, virtual, strength, threshold, h_ref, feature_w, local_len, mirror_w):
    ups = {}
    for v in free:
        cur = measured.get(v)
        if cur is None:
            continue
        H, n, area, wsum = cur
        target = neighbour_mean_h(v, measured, seam, virtual)
        if target is None:
            continue
        dev = abs(target - H) / (abs(target) + h_ref)
        w = strength * smoothstep(threshold, 4.0 * threshold, dev) * feature_w.get(v, 1.0) * mirror_w.get(v, 1.0)
        if w <= 0.0:
            continue
        delta = 0.5 * w * (target - H) * 4.0 * area / wsum   # dH/d(normal offset) = W / 4A
        lim = 0.25 * local_len[v]
        ups[v] = n * max(-lim, min(lim, delta))
    return ups


# --------------------------------------------------------------------------------------------------------------------
# 5. Constrained deformation


def apply_constrained(ups, base, caps, plane, seam, protect, ref_normals, ref_area, stats):
    """Move the vertices, keeping seam vertices on the plane, each within its total displacement cap, and halving the
    step of any vertex whose faces would turn past MAX_FACE_TURN_DEG or shrink below a tenth of their area."""
    if not ups:
        return
    old = {}
    for v, d in ups.items():
        d = d * (1.0 - protect.get(v, 0.0))
        if d.length < EPS:
            continue
        old[v] = v.co.copy()
        new = v.co + d
        if v in seam:
            new[plane.i] = plane.offset
        off = new - base[v]
        cap = caps.get(v, 0.0)
        if off.length > cap:
            new = base[v] + off * (cap / off.length) if off.length > EPS else base[v].copy()
            stats["capped"].add(v)
        v.co = new
    faces = {f for v in old for f in v.link_faces}
    limit = math.cos(math.radians(MAX_FACE_TURN_DEG))
    for attempt in range(9):
        bad = []
        for f in faces:
            f.normal_update()
            ref = ref_normals.get(f)
            if ref is not None and (f.normal.dot(ref) < limit or f.calc_area() < 0.1 * ref_area[f]):
                bad.append(f)
        if not bad:
            return
        moved = {v for f in bad for v in f.verts if v in old}
        for v in moved:
            v.co = old[v] if attempt == 8 else old[v] + (v.co - old[v]) * 0.5
        stats["backtracked"] += len(moved)


def protect_weights(bm, obj, name):
    if not name or name not in obj.vertex_groups:
        return {}
    gi = obj.vertex_groups[name].index
    dl = bm.verts.layers.deform.active
    if dl is None:
        return {}
    return {v: min(1.0, max(0.0, v[dl][gi])) for v in bm.verts if gi in v[dl]}


def feature_weights(band, feature_angle):
    out = {}
    for v in band:
        worst = 0.0
        for e in v.link_edges:
            fs = e.link_faces
            if len(fs) == 2:
                worst = max(worst, angle_deg(fs[0].normal, fs[1].normal))
        out[v] = 1.0 - smoothstep(0.7 * feature_angle, feature_angle, worst)
    return out


def condition(bm, obj, plane, seam, seam_edges, o, diag, mean_edge, surface_roughness, weights, original):
    """Steps 3 to 5: alternate C1 and C2 over the seam and rings 1 to blend_rings, within the displacement
    constraints. surface_roughness is the median curvature roughness of the untouched surface: C2 leaves alone a
    vertex whose curvature departs from its neighbours' by less than c2_threshold times that. `weights` (per seam
    vertex, 0 to 1: how much the mirror adds to the original's crease there) scales C1 at that seam vertex and C2 on
    the band vertices nearest to it; `original` (the original's crease per seam vertex) is the crease C1 keeps."""
    stats = {"capped": set(), "backtracked": 0}
    steep = 0
    threshold = max(o.c2_threshold * surface_roughness, 0.005)
    blend = o.blend_rings
    origin = rings_with_origin(seam, blend + 1)
    ring = {v: r for v, (r, _o) in origin.items()}
    mirror_w = {v: weights.get(o, 1.0) for v, (_r, o) in origin.items()}
    band = list(ring)
    lens = {v: local_edge_length(v, mean_edge) for v in band}
    base = {v: v.co.copy() for v in band}
    caps = {v: o.max_displacement * lens[v] * max(1, ring[v]) for v in band if ring[v] <= blend}
    max_slope = math.tan(math.radians(o.max_correction_angle))
    keep_slope = {v: math.tan(math.radians(0.5 * c)) for v, c in original.items()}
    protect = protect_weights(bm, obj, o.protect_group)
    bm.normal_update()
    fweights = feature_weights(band, o.feature_angle)
    on_rim = {v for v in band if any(e.is_boundary and e not in seam_edges for e in v.link_edges)}
    measured_set = [v for v in band if v not in on_rim]
    free_c2 = [v for v in measured_set if ring[v] <= blend]
    ref_faces = {f for v in band for f in v.link_faces}
    ref_normals = {f: f.normal.copy() for f in ref_faces}
    ref_area = {f: f.calc_area() for f in ref_faces}
    tangents = seam_tangents(seam_edges, plane)
    near = {v: list(rings_from([v], max(4, blend + 2))) for v in seam}
    h_ref = 4.0 / diag
    invalid = set()
    for _ in range(o.iterations):
        if o.c1_strength > 0.0:
            bm.normal_update()
            fits = {}
            for v in seam:
                frame = seam_frame(v, tangents.get(v), plane)
                if frame is None:
                    invalid.add(v)
                    continue
                fit = fit_profile(v, frame, near[v], ring, plane, lens[v], o.fit_rings)
                if fit is not None:
                    fits[v] = (frame, fit, near[v], lens[v])
            steep = sum(1 for v, (_f, fit, _n, _s) in fits.items()
                        if abs(fit["b"]) - keep_slope.get(v, 0.0) > max_slope and weights.get(v, 1.0) >= 0.5)
            apply_constrained(c1_displacements(fits, ring, plane, o.c1_strength, blend, o.fit_rings, max_slope,
                                               weights, keep_slope),
                              base, caps,
                              plane, seam, protect, ref_normals, ref_area, stats)
        if o.apply_c2 and o.c2_strength > 0.0:
            for _sub in range(o.c2_substeps):
                bm.normal_update()
                measured = {}
                for v in measured_set:
                    c = curvature(v, plane, v in seam)
                    if c is not None:
                        measured[v] = c
                ups = c2_displacements(free_c2, measured, seam, True, o.c2_strength, threshold, h_ref,
                                       fweights, lens, mirror_w)
                apply_constrained(ups, base, caps, plane, seam, protect, ref_normals, ref_area, stats)
    for v in seam:   # exactly on the plane, whatever the arithmetic did
        v.co[plane.i] = plane.offset
    bm.normal_update()
    moved = [(v.co - base[v]).length / lens[v] for v in band if (v.co - base[v]).length > EPS]
    return {"band_vertices": len(band), "moved_vertices": len(moved),
            "displacement_in_edge_lengths": summary(moved), "capped_vertices": len(stats["capped"]),
            "backtracked_steps": stats["backtracked"], "seam_vertices_without_frame": len(invalid),
            "protected_vertices": sum(1 for w in protect.values() if w > 0.0),
            "c2_threshold_effective": round(threshold, 5),
            "seam_slopes_beyond_max_correction": steep}


# --------------------------------------------------------------------------------------------------------------------
# 6. Mirror and weld


def mirror_and_weld(bm, plane, seam, mirror_u):
    """Duplicate the half, reflect it, reverse its winding, and weld each seam vertex's image onto it."""
    # vert_map pairs each original with its copy. (No custom layer: adding a vertex layer invalidates held vertex
    # references in recent Blender versions.)
    res = bmesh.ops.duplicate(bm, geom=list(bm.verts) + list(bm.edges) + list(bm.faces))
    vert_map = res["vert_map"]
    new_verts = [g for g in res["geom"] if isinstance(g, bmesh.types.BMVert)]
    new_faces = [g for g in res["geom"] if isinstance(g, bmesh.types.BMFace)]
    bmesh.ops.transform(bm, matrix=plane.matrix(), verts=new_verts)
    bmesh.ops.reverse_faces(bm, faces=new_faces)
    if mirror_u:
        for uv in bm.loops.layers.uv.values():
            for f in new_faces:
                for loop in f.loops:
                    loop[uv].uv.x = 1.0 - loop[uv].uv.x
    target = {vert_map[v]: v for v in seam if v in vert_map}
    bmesh.ops.weld_verts(bm, targetmap=target)
    return len(target)


# --------------------------------------------------------------------------------------------------------------------
# 7. Normals


def inconsistent_edges(bm):
    n = 0
    for e in bm.edges:
        loops = e.link_loops
        if len(loops) == 2 and loops[0].vert == loops[1].vert:
            n += 1
    return n


def validate_normals(bm, centre, reference, tiny_area):
    bm.normal_update()
    out = {"inconsistent_edges": inconsistent_edges(bm), "recalculated": False, "orientation_restored": False}
    if out["inconsistent_edges"]:
        bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
        bm.normal_update()
        out["recalculated"] = True
        out["inconsistent_edges_after"] = inconsistent_edges(bm)
    now = orientation(bm, centre)
    if reference and now * reference < 0.0:
        bmesh.ops.reverse_faces(bm, faces=list(bm.faces))
        bm.normal_update()
        out["orientation_restored"] = True
        now = -now
    out["outward"] = bool(now > 0.0)
    out["degenerate_faces"] = sum(1 for f in bm.faces if f.calc_area() < tiny_area)
    out["non_manifold_edges"] = sum(1 for e in bm.edges if len(e.link_faces) > 2)
    return out


# --------------------------------------------------------------------------------------------------------------------
# 8. Diagnostics: geometric, never "is it welded"


def diagnostics(bm, plane, seam, seam_edges, virtual, diag, o, baseline=None):
    """Seam crease (one-sided normals against their mirror images), cross-seam slope and curvature roughness, and the
    same measures on the deformed band, all held to the untouched surface beyond it.
    `virtual`: a half mesh, measured as its mirror would be. The band is rings 1 to blend_rings (deformed by
    conditioning, held to the reference too so a crease cannot pass by moving outward); the reference is the three
    rings beyond it, which conditioning never moves.
    The verdict is local. `baseline` holds what the original had at each place: "crease" (seam vertex: the original's
    own crease there, degrees), "dihedral" (band edge, degrees) and "rough" (vertex, where conditioning left the seam
    alone). Each seam and band element is held to the surface-wide limit or to its own baseline plus the tolerance,
    whichever is looser, and a check passes when no more than 5% of its elements are over (the p95 of the local
    test). So conditioning must leave the seam no worse than the surface around it, nor than the original was at that
    very place, and a midline feature the mirror reproduces (a lip cleft, a fur parting) is not a failure; seam
    vertices the original itself creased beyond the limit are reported apart, under midline_features.
    Returns the figures, the failing seam vertices, and the per-element values ("crease" per seam vertex, "rough"
    per vertex, "dihedral" per band or reference edge) to serve as a later call's baseline."""
    base = baseline or {}
    b_crease, b_rough, b_dihedral = base.get("crease", {}), base.get("rough", {}), base.get("dihedral", {})
    band_rings = (1, o.blend_rings)
    reference_rings = (o.blend_rings + 1, o.blend_rings + 3)
    bm.normal_update()
    ring = rings_from(seam, reference_rings[1] + 1)
    rim = {v for v in ring if any(e.is_boundary and e not in seam_edges for e in v.link_edges)}
    h_ref = 4.0 / diag
    kept_tol = 1e-7 * diag

    def kept(xs):   # welded geometry: the mirrored half repeats the kept one, so only the kept half is judged
        return virtual or all(plane.kept_dist(x.co) > -kept_tol for x in xs)

    edge_crease = {}
    for e in seam_edges:
        fs = e.link_faces
        if virtual and len(fs) == 1:
            edge_crease[e] = plane.mirrored_crease(fs[0].normal)
        elif not virtual and len(fs) == 2:
            edge_crease[e] = angle_deg(fs[0].normal, fs[1].normal)
    vert_crease = {}
    for v in seam:
        if v in rim:
            continue
        if virtual:
            vert_crease[v] = plane.mirrored_crease(v.normal)
        else:
            n1, n2 = side_normal(v, plane, 1.0), side_normal(v, plane, -1.0)
            if n1 is not None and n2 is not None:
                vert_crease[v] = angle_deg(n1, n2)

    dihedral = {}
    for v, r in ring.items():
        if r > reference_rings[1]:
            continue
        for e in v.link_edges:
            if e in dihedral or e in seam_edges:
                continue
            fs = e.link_faces
            if len(fs) == 2 and all(ring.get(x, reference_rings[1] + 1) <= reference_rings[1] for x in e.verts):
                dihedral[e] = angle_deg(fs[0].normal, fs[1].normal)

    def in_rings(xs, lo, hi):
        return all(lo <= ring[x] <= hi for x in xs)

    measured = {}
    for v in ring:
        if v in rim:
            continue
        c = curvature(v, plane, virtual and v in seam)
        if c is not None:
            measured[v] = c

    def roughness(v):
        if v not in measured:
            return None
        target = neighbour_mean_h(v, measured, seam, virtual)
        if target is None:
            return None
        return abs(measured[v][0] - target) / (abs(target) + h_ref)

    rough = {v: r for v in ring if (r := roughness(v)) is not None}

    slopes = []
    tangents = seam_tangents(seam_edges, plane)
    for v in seam:   # on the kept side only (fit_profile skips the other): the slope the mirror has to meet
        frame = seam_frame(v, tangents.get(v), plane)
        if frame is None:
            continue
        fit = fit_profile(v, frame, list(rings_from([v], 4)), ring, plane, local_edge_length(v, diag * 0.01),
                          o.fit_rings)
        if fit is not None:
            slopes.append(math.degrees(math.atan(abs(fit["b"]))))

    band_edges = {e: d for e, d in dihedral.items() if in_rings(e.verts, *band_rings) and kept(e.verts)}
    seam_rough = {v: rough[v] for v in seam if v in rough}
    band_rough = {v: r for v, r in rough.items() if band_rings[0] <= ring[v] <= band_rings[1] and kept([v])}
    ec, band = summary(list(edge_crease.values())), summary(list(band_edges.values()))
    ref = summary([d for e, d in dihedral.items() if in_rings(e.verts, *reference_rings)])
    sr, brr = summary(list(seam_rough.values())), summary(list(band_rough.values()))
    rr = summary([r for v, r in rough.items() if reference_rings[0] <= ring[v] <= reference_rings[1]])
    crease_limit = ref.get("p95", 0.0) + o.crease_tolerance
    rough_limit = (1.0 + o.curvature_tolerance) * max(rr.get("p95", 0.0), 0.05)

    def crease_allowed(original):
        return max(crease_limit, original + o.crease_tolerance)

    def rough_allowed(original):
        return max(rough_limit, (1.0 + o.curvature_tolerance) * original)

    def seam_edge_base(e):
        return sum(b_crease.get(x, 0.0) for x in e.verts) / 2.0

    def share(bad, total):
        return round(len(bad) / total, 4) if total else 0.0

    creased = {e for e, c in edge_crease.items() if c > crease_allowed(seam_edge_base(e))}
    rougher = {v for v, r in seam_rough.items() if r > rough_allowed(b_rough.get(v, 0.0))}
    band_creased = {e for e, d in band_edges.items() if d > crease_allowed(b_dihedral.get(e, 0.0))}
    band_rougher = {v for v, r in band_rough.items() if r > rough_allowed(b_rough.get(v, 0.0))}
    crease_ok = bool(edge_crease) and share(creased, len(edge_crease)) <= 0.05
    curvature_ok = bool(seam_rough) and share(rougher, len(seam_rough)) <= 0.05
    band_ok = share(band_creased, len(band_edges)) <= 0.05 and share(band_rougher, len(band_rough)) <= 0.05
    offenders = {v for v, c in vert_crease.items() if c > crease_allowed(b_crease.get(v, 0.0))} | rougher
    features = [v for v in seam if b_crease.get(v, 0.0) > crease_limit]
    out = {
        "measured_on": "mirror of the half (virtual)" if virtual else "welded geometry",
        "seam_vertices": len(seam), "seam_edges": len(seam_edges), "seam_rim_vertices": len(rim & set(seam)),
        "seam_off_plane_max": round(max((abs(plane.dist(v.co)) for v in seam), default=0.0), 9),
        "crease_deg_seam_edges": ec, "crease_deg_seam_vertices": summary(list(vert_crease.values())),
        "crease_deg_band": band, "crease_deg_reference": ref, "crease_limit_deg": round(crease_limit, 4),
        "curvature_roughness_seam": sr, "curvature_roughness_band": brr, "curvature_roughness_reference": rr,
        "curvature_roughness_limit": round(rough_limit, 4), "cross_seam_slope_deg": summary(slopes),
        "over_limit_share": {"seam_edges_creased": share(creased, len(edge_crease)),
                             "seam_vertices_rougher": share(rougher, len(seam_rough)),
                             "band_edges_creased": share(band_creased, len(band_edges)),
                             "band_vertices_rougher": share(band_rougher, len(band_rough))},
        "crease_ok": bool(crease_ok), "curvature_ok": bool(curvature_ok), "band_ok": bool(band_ok),
        "failing_seam_vertices": len(offenders),
        "midline_features": {"seam_vertices": len(features),
                             "crease_deg": summary([vert_crease[v] for v in features if v in vert_crease]),
                             "original_crease_deg": summary([b_crease[v] for v in features])},
    }
    if not virtual:
        out["open_edges_on_plane"] = sum(1 for e in bm.edges
                                         if e.is_boundary and all(abs(plane.dist(x.co)) <= 1e-7 * diag for x in e.verts))
    return out, offenders, {"crease": vert_crease, "rough": rough, "dihedral": dihedral}


# --------------------------------------------------------------------------------------------------------------------
# 9. Preview modifier


def remove_preview(obj):
    mod = obj.modifiers.get(PREVIEW_MOD)
    if mod is not None:
        obj.modifiers.remove(mod)
    empty = bpy.data.objects.get(obj.name + PLANE_EMPTY_SUFFIX)
    if empty is not None and empty.parent == obj:
        bpy.data.objects.remove(empty, do_unlink=True)


def add_preview(obj, plane, merge):
    remove_preview(obj)
    mod = obj.modifiers.new(PREVIEW_MOD, 'MIRROR')
    mod.use_axis = [k == plane.i for k in range(3)]
    mod.use_bisect_axis = [False, False, False]
    mod.use_clip = True
    mod.use_mirror_merge = True
    mod.merge_threshold = merge
    if abs(plane.offset) > 0.0:
        empty = bpy.data.objects.new(obj.name + PLANE_EMPTY_SUFFIX, None)
        empty.empty_display_type = 'SINGLE_ARROW'
        for coll in obj.users_collection:
            coll.objects.link(empty)
            break
        empty.parent = obj
        empty.matrix_parent_inverse = Matrix.Identity(4)
        empty.location = plane.co   # unrotated: the modifier mirrors across the empty's own axes
        mod.mirror_object = empty
    index = list(obj.modifiers).index(mod)
    if index:
        try:
            obj.modifiers.move(index, 0)
        except (AttributeError, TypeError, RuntimeError):
            pass
    return mod


# --------------------------------------------------------------------------------------------------------------------
# The run


def clear_custom_normals(context, obj):
    me = obj.data
    if not getattr(me, "has_custom_normals", False):
        return False
    try:
        with context.temp_override(object=obj, active_object=obj, selected_objects=[obj],
                                   selected_editable_objects=[obj]):
            bpy.ops.mesh.customdata_custom_splitnormals_clear()
        return True
    except (RuntimeError, AttributeError, TypeError):
        return False


def write_attributes(me, values_by_name):
    for name, values in values_by_name.items():
        attr = me.attributes.get(name)
        if attr is None or attr.domain != 'POINT' or attr.data_type != 'FLOAT':
            if attr is not None:
                me.attributes.remove(attr)
            attr = me.attributes.new(name, 'FLOAT', 'POINT')
        data = [0.0] * len(me.vertices)
        for i, x in values.items():
            if i < len(data):
                data[i] = x
        attr.data.foreach_set("value", data)


def run(context, obj, o):
    if obj.data.shape_keys is not None:
        raise ASCError("The mesh has shape keys: apply or remove them first (a mirror would not carry them).")
    plane = Plane(o.axis, o.plane_offset, o.keep_side)
    me = obj.data
    bm = bmesh.new()
    original_bm = None
    try:
        bm.from_mesh(me)
        if not bm.verts:
            raise ASCError("The mesh is empty.")
        bm.normal_update()
        diag, mean_edge, centre0 = mesh_scale(bm)
        tol = max(1e-7 * diag, 1e-9)
        band = max(o.snap_fraction * mean_edge, tol)
        reference = orientation(bm, centre0)
        report = {"mode": o.mode, "plane": plane.as_dict(), "object": obj.name,
                  "vertices_in": len(bm.verts), "faces_in": len(bm.faces)}
        if o.weld_coincident:
            before = len(bm.verts)
            bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=max(1e-6 * diag, tol))
            report["coincident_vertices_welded"] = before - len(bm.verts)

        if o.mode == 'ANALYSE':
            pre = tag_existing_boundaries(bm, plane, tol)
            cut, seam, _rim = find_cut(bm, plane, tol, pre)
            virtual = bool(seam)
            if not virtual:
                cut, seam = find_welded_seam(bm, plane, max(tol, 1e-5 * diag))
            if not seam:
                raise ASCError("No seam on this plane: neither an open cut in it nor a welded seam across it.")
            after, offenders, _c = diagnostics(bm, plane, seam, cut, virtual, diag, o)
            report["after"] = after
            report["seam_lies_in_plane"] = after["seam_off_plane_max"] <= max(10 * tol, 1e-6 * diag)
            return report, None   # nothing written

        # the original surface, to tell where the mirror changes the shape (none for a half: condition everywhere)
        bvh = None
        if o.symmetric_tolerance > 0.0 and other_side_present(bm, plane, band):
            original_bm = bm.copy()
            bvh = BVHTree.FromBMesh(original_bm)
        pre = tag_existing_boundaries(bm, plane, band)
        report["pre_existing_open_edges"] = sum(1 for e in bm.edges if e[pre])
        if o.bisect:
            bisect_keep(bm, plane, band)
        report["cut_vertices_snapped"] = clean_cut(bm, plane, band, tol, pre)
        cut, seam, rim = find_cut(bm, plane, tol, pre)
        if not seam:
            raise ASCError("No cut on the symmetry plane: check the axis, the offset and the side kept "
                           "(with Bisect off the mesh must already be a half, open along the plane).")
        report["seam_rim_vertices"] = len(rim)
        bm.normal_update()
        original = original_creases(seam, plane, bvh) if bvh is not None else {}
        weights = crease_weights(seam, cut, plane, original, o.symmetric_tolerance)
        _first, _f, values = diagnostics(bm, plane, seam, cut, True, diag, o)
        # the baseline for the local verdict: the original's own crease along the seam, the band's own dihedrals
        # (the kept half is the original there), and its curvature roughness where the seam is left alone (there the
        # mirror reproduces the original, so the measure on the mirror is the original's)
        alone = {v for v in seam if weights[v] < 0.5}
        origin = rings_with_origin(seam, o.blend_rings + 4)
        baseline = {"crease": original, "dihedral": values["dihedral"],
                    "rough": {v: r for v, r in values["rough"].items() if v in origin and origin[v][1] in alone}}
        report["before"] = diagnostics(bm, plane, seam, cut, True, diag, o, baseline)[0]
        mirror_crease = values["crease"]
        added = [mirror_crease[v] - original[v] for v in seam if v in original and v in mirror_crease]
        report["mirror"] = {"compared_with_original": bvh is not None,
                            "original_crease_deg": summary(list(original.values())),
                            "crease_added_by_mirror_deg": summary(added),
                            "weight": summary(list(weights.values())),
                            "unconditioned_seam_vertices": sum(1 for w in weights.values() if w < 0.05),
                            "midline_feature_vertices": report["before"]["midline_features"]["seam_vertices"]}

        if o.c1_strength > 0.0 or (o.apply_c2 and o.c2_strength > 0.0):
            surface = report["before"]["curvature_roughness_reference"].get("median", 0.2)
            report["conditioning"] = condition(bm, obj, plane, seam, cut, o, diag, mean_edge, surface, weights,
                                               original)

        if o.mode == 'COMMIT':
            report["seam_vertices_welded"] = mirror_and_weld(bm, plane, seam, o.mirror_u)
            cut, seam = {e for e in bm.edges if all(v in seam for v in e.verts)}, seam
            _d, _e, centre = mesh_scale(bm)
        else:
            centre = centre0
        report["normals"] = validate_normals(bm, centre, reference, (1e-9 * diag) ** 2)
        if o.shade_smooth:   # display only: the diagnostics below do not look at shading
            for f in bm.faces:
                f.smooth = True
            for e in cut:
                e.smooth = True
        virtual = o.mode == 'PREVIEW'
        report["after"], offenders, _v = diagnostics(bm, plane, seam, cut, virtual, diag, o, baseline)

        if o.select_problems:
            for seq in (bm.verts, bm.edges, bm.faces):
                for x in seq:
                    x.select = False
            for v in offenders:
                v.select = True
            bm.select_flush(True)
        values = {}
        if o.write_attributes:
            bm.verts.index_update()
            crease = {}
            for v in seam:
                if virtual:
                    crease[v.index] = plane.mirrored_crease(v.normal)
                else:
                    n1, n2 = side_normal(v, plane, 1.0), side_normal(v, plane, -1.0)
                    if n1 is not None and n2 is not None:
                        crease[v.index] = angle_deg(n1, n2)
            values = {"asc_seam_crease_deg": crease, "asc_seam_flagged": {v.index: 1.0 for v in offenders},
                      "asc_mirror_weight": {v.index: weights[v] for v in seam},
                      "asc_midline_feature": {v.index: 1.0 for v in seam
                                              if original.get(v, 0.0) > report["after"]["crease_limit_deg"]}}
        bm.edges.layers.int.remove(pre)
        bm.to_mesh(me)
    finally:
        bm.free()
        if original_bm is not None:
            original_bm.free()
    me.update()
    if values:
        write_attributes(me, values)
    if o.clear_custom_normals:
        report["custom_normals_cleared"] = clear_custom_normals(context, obj)
    if o.mode == 'PREVIEW':
        add_preview(obj, plane, max(1e-6 * diag, 1e-5))
        obj[PROP_PLANE] = json.dumps(plane.as_dict())
    else:
        remove_preview(obj)
        if PROP_PLANE in obj:
            del obj[PROP_PLANE]
    report["vertices_out"] = len(me.vertices)
    report["faces_out"] = len(me.polygons)
    return report, plane


def verdict(report):
    after = report["after"]
    n = report.get("normals", {})
    normals_ok = (not n or (n.get("outward", True) and not n.get("degenerate_faces")
                            and not n.get("inconsistent_edges_after", 0)))
    welded_ok = after.get("open_edges_on_plane", 0) == 0
    ok = after["crease_ok"] and after["curvature_ok"] and after["band_ok"] and normals_ok and welded_ok
    reasons = [r for r, bad in (("seam crease", not after["crease_ok"]), ("seam curvature", not after["curvature_ok"]),
                                ("band next to the seam: widen Blend Rings", not after["band_ok"]),
                                ("normals", not normals_ok),
                                ("open edges left on the plane", not welded_ok)) if bad]
    return ok, reasons


def headline(report):
    after = report["after"]
    ok, reasons = verdict(report)

    def crease(d):
        return d["crease_deg_seam_edges"].get("p95", float("nan"))

    def rough(d):
        return d["curvature_roughness_seam"].get("p95", float("nan"))
    text = f"{report['mode']}: seam crease p95 "
    if "before" in report:
        text += f"{crease(report['before']):.2f}° → "
    text += f"{crease(after):.2f}° (limit {after['crease_limit_deg']:.2f}°), " \
            f"curvature roughness p95 "
    if "before" in report:
        text += f"{rough(report['before']):.2f} → "
    text += f"{rough(after):.2f} (limit {after['curvature_roughness_limit']:.2f}): "
    text += "PASS" if ok else "FAIL (" + ", ".join(reasons) + f"; {after['failing_seam_vertices']} seam vertices selected)"
    kept = after.get("midline_features", {}).get("seam_vertices", 0)
    if kept:
        text += f"; {kept} seam vertices on midline features, held to the original's own crease"
    return ok, text


# --------------------------------------------------------------------------------------------------------------------
# Operators and panel


class MESH_OT_adaptive_symmetry_conditioner(bpy.types.Operator):
    """Bisect at a symmetry plane, condition the cut for a tangent- and curvature-continuous mirror, and preview,
    commit or analyse the mirrored seam"""
    bl_idname = "mesh.adaptive_symmetry_conditioner"
    bl_label = "Condition Mesh for Symmetry"
    bl_options = {'REGISTER', 'UNDO'}

    mode: bpy.props.EnumProperty(
        name="Mode", default='PREVIEW',
        items=[('PREVIEW', "Preview", "Condition the kept half and show the mirror live with a Mirror modifier"),
               ('COMMIT', "Commit", "Condition, mirror, weld the seam and validate the result as real geometry"),
               ('ANALYSE', "Analyse", "Measure the seam only (a half open along the plane, or a whole mesh)")])
    axis: bpy.props.EnumProperty(name="Axis", default='X', items=[(a, a, f"Mirror across the {a} axis") for a in AXES])
    plane_offset: bpy.props.FloatProperty(name="Plane Offset", default=0.0, precision=5, subtype='DISTANCE',
                                          description="Plane position along the axis, in object space")
    keep_side: bpy.props.EnumProperty(
        name="Keep Side", default='NEGATIVE',
        items=[('NEGATIVE', "Negative", "Keep the half below the plane"),
               ('POSITIVE', "Positive", "Keep the half above the plane")])
    bisect: bpy.props.BoolProperty(name="Bisect", default=True,
                                   description="Cut at the plane (off: the mesh is already a half, open along it)")
    weld_coincident: bpy.props.BoolProperty(
        name="Weld Coincident Vertices", default=True,
        description="Merge vertices at the same place (UV-split seams from glTF/OBJ) so they are not taken for holes")
    snap_fraction: bpy.props.FloatProperty(
        name="Snap Band", default=0.1, min=0.0, max=0.5,
        description="Vertices this close to the plane (fraction of the mean edge length) join the cut instead of "
                    "leaving slivers")
    c1_strength: bpy.props.FloatProperty(name="C1 Strength", default=0.65, min=0.0, max=1.0,
                                         description="Share of the fitted cross-seam slope removed per iteration")
    fit_rings: bpy.props.IntProperty(name="Fit Rings", default=3, min=2, max=4,
                                     description="Rings next to the seam used to fit the local surface")
    apply_c2: bpy.props.BoolProperty(name="Adaptive C2", default=True)
    c2_strength: bpy.props.FloatProperty(name="C2 Strength", default=0.5, min=0.0, max=1.0,
                                         description="Curvature regularisation per sub-step")
    c2_threshold: bpy.props.FloatProperty(
        name="C2 Threshold", default=1.0, min=0.0, max=10.0,
        description="Curvature deviation left alone, in multiples of the surrounding surface's own (median) "
                    "curvature roughness: adapts to a noisy scan or a smooth model. Full strength at 4x")
    feature_angle: bpy.props.FloatProperty(
        name="Feature Angle", default=50.0, min=5.0, max=180.0,
        description="Vertices with a dihedral above this keep their curvature (C2 leaves them alone)")
    iterations: bpy.props.IntProperty(name="Iterations", default=4, min=1, max=20)
    c2_substeps: bpy.props.IntProperty(name="C2 Sub-steps", default=5, min=1, max=20)
    max_correction_angle: bpy.props.FloatProperty(
        name="Max Correction Angle", default=25.0, min=0.0, max=60.0,
        description="Steepest cross-seam slope (degrees) C1 removes fully; steeper ones are reduced by this much and "
                    "stay flagged (often a real feature meeting the plane, such as the mouth)")
    max_displacement: bpy.props.FloatProperty(
        name="Max Displacement", default=0.6, min=0.0, max=3.0,
        description="Total move allowed per vertex, in local edge lengths per ring of distance from the seam")
    blend_rings: bpy.props.IntProperty(
        name="Blend Rings", default=2, min=1, max=8,
        description="Rings next to the seam that are deformed (2: the first and second ring). The crease removed at "
                    "the seam becomes a bend spread over these rings: widen it when the band check fails")
    symmetric_tolerance: bpy.props.FloatProperty(
        name="Symmetric Tolerance", default=2.0, min=0.0, max=45.0,
        description="Where the mirror adds less than this (degrees) to the crease the original had at the seam, the "
                    "mesh is already symmetric and is left alone; full conditioning from 2.5x. C1 only removes the "
                    "slope beyond the original's own crease. 0: condition everywhere, towards a smooth seam")
    protect_group: bpy.props.StringProperty(
        name="Protect Group", default="",
        description="Vertex group whose weight (0 to 1) holds vertices still (a philtrum, say)")
    crease_tolerance: bpy.props.FloatProperty(
        name="Crease Tolerance", default=1.0, min=0.0, max=45.0,
        description="Degrees the seam crease (p95) may exceed the surface's own dihedral angles (p95)")
    curvature_tolerance: bpy.props.FloatProperty(
        name="Curvature Tolerance", default=0.5, min=0.0, max=10.0,
        description="How much rougher (relative) the seam's curvature may be than the surface around it")
    mirror_u: bpy.props.BoolProperty(name="Mirror U", default=False,
                                     description="Commit: flip the mirrored half's U (u -> 1 - u)")
    shade_smooth: bpy.props.BoolProperty(name="Shade Smooth", default=True,
                                         description="Display only: it cannot hide or fix a geometric crease")
    clear_custom_normals: bpy.props.BoolProperty(name="Clear Custom Normals", default=True,
                                                 description="Custom split normals would not match the new geometry")
    select_problems: bpy.props.BoolProperty(name="Select Failing Seam Vertices", default=True)
    write_attributes: bpy.props.BoolProperty(
        name="Write Diagnostic Attributes", default=False,
        description="asc_seam_crease_deg and asc_seam_flagged on the vertices (exporters may carry them)")
    keep_original: bpy.props.BoolProperty(name="Keep Original", default=False,
                                          description="Work on a copy and hide the original")

    @classmethod
    def poll(cls, context):
        obj = context.object
        return obj is not None and obj.type == 'MESH' and obj.mode == 'OBJECT'

    def draw(self, context):
        lay = self.layout
        lay.use_property_split = True
        lay.prop(self, "mode")
        col = lay.column(heading="Plane")
        col.prop(self, "axis")
        col.prop(self, "plane_offset")
        col.prop(self, "keep_side")
        if self.mode == 'ANALYSE':
            lay.prop(self, "weld_coincident")
            lay.prop(self, "blend_rings")
        else:
            col = lay.column(heading="Cut")
            col.prop(self, "bisect")
            col.prop(self, "weld_coincident")
            col.prop(self, "snap_fraction")
            col = lay.column(heading="Conditioning")
            col.prop(self, "c1_strength")
            col.prop(self, "fit_rings")
            col.prop(self, "apply_c2")
            sub = col.column()
            sub.active = self.apply_c2
            sub.prop(self, "c2_strength")
            sub.prop(self, "c2_threshold")
            sub.prop(self, "feature_angle")
            sub.prop(self, "c2_substeps")
            col.prop(self, "iterations")
            col = lay.column(heading="Constraints")
            col.prop(self, "blend_rings")
            col.prop(self, "max_displacement")
            col.prop(self, "max_correction_angle")
            col.prop(self, "symmetric_tolerance")
            col.prop_search(self, "protect_group", context.object, "vertex_groups")
            col = lay.column(heading="Output")
            if self.mode == 'COMMIT':
                col.prop(self, "mirror_u")
            col.prop(self, "shade_smooth")
            col.prop(self, "clear_custom_normals")
            col.prop(self, "keep_original")
        col = lay.column(heading="Diagnostics")
        col.prop(self, "crease_tolerance")
        col.prop(self, "curvature_tolerance")
        col.prop(self, "select_problems")
        col.prop(self, "write_attributes")

    def execute(self, context):
        obj = context.object
        if self.keep_original and self.mode != 'ANALYSE':
            copy = obj.copy()
            copy.data = obj.data.copy()
            copy.name = obj.name + "_sym"
            for coll in obj.users_collection:
                coll.objects.link(copy)
            obj.hide_set(True)
            obj.select_set(False)
            copy.select_set(True)
            context.view_layer.objects.active = copy
            obj = copy
        try:
            report, _plane = run(context, obj, self)
        except ASCError as ex:
            self.report({'ERROR'}, str(ex))
            return {'CANCELLED'}
        ok, text = headline(report)
        report["pass"] = ok
        print("[symmetry]", json.dumps(report))
        obj[PROP_DIAG] = json.dumps({"pass": ok, "headline": text, "after": report["after"]})
        self.report({'INFO'} if ok else {'WARNING'}, text)
        return {'FINISHED'}


class MESH_OT_asc_commit_preview(bpy.types.Operator):
    """Turn the live Mirror preview into welded geometry, without conditioning again"""
    bl_idname = "mesh.asc_commit_preview"
    bl_label = "Commit Symmetry Preview"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        obj = context.object
        return (obj is not None and obj.type == 'MESH' and obj.mode == 'OBJECT'
                and obj.modifiers.get(PREVIEW_MOD) is not None)

    def execute(self, context):
        obj = context.object
        try:
            plane = json.loads(obj.get(PROP_PLANE, "{}"))
        except ValueError:
            plane = {}
        mod = obj.modifiers[PREVIEW_MOD]
        axis = plane.get("axis") or next((a for k, a in enumerate(AXES) if mod.use_axis[k]), 'X')
        return bpy.ops.mesh.adaptive_symmetry_conditioner(
            mode='COMMIT', axis=axis, plane_offset=plane.get("offset", 0.0),
            keep_side=plane.get("keep", 'NEGATIVE'), c1_strength=0.0, apply_c2=False, keep_original=False)


class VIEW3D_PT_adaptive_symmetry(bpy.types.Panel):
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Symmetry"
    bl_label = "Symmetry Seam"

    def draw(self, context):
        lay = self.layout
        obj = context.object
        col = lay.column(align=True)
        op = MESH_OT_adaptive_symmetry_conditioner.bl_idname
        col.operator(op, text="Preview (live Mirror)", icon='MOD_MIRROR').mode = 'PREVIEW'
        col.operator(op, text="Condition and Commit", icon='CHECKMARK').mode = 'COMMIT'
        col.operator(op, text="Analyse Seam", icon='VIEWZOOM').mode = 'ANALYSE'
        if obj is not None and obj.modifiers.get(PREVIEW_MOD) is not None:
            lay.operator(MESH_OT_asc_commit_preview.bl_idname, icon='FILE_TICK')
        if obj is not None and PROP_DIAG in obj:
            try:
                d = json.loads(obj[PROP_DIAG])
            except ValueError:
                return
            box = lay.box()
            box.label(text="PASS" if d.get("pass") else "FAIL", icon='CHECKMARK' if d.get("pass") else 'ERROR')
            a = d.get("after", {})
            box.label(text=f"Crease p95 {a.get('crease_deg_seam_edges', {}).get('p95', 0):.2f}° "
                           f"(limit {a.get('crease_limit_deg', 0):.2f}°)")
            box.label(text=f"Band next to the seam: {'OK' if a.get('band_ok') else 'rougher than the surface'}")
            box.label(text=f"Curvature p95 {a.get('curvature_roughness_seam', {}).get('p95', 0):.2f} "
                           f"(limit {a.get('curvature_roughness_limit', 0):.2f})")
            box.label(text=f"Failing seam vertices: {a.get('failing_seam_vertices', 0)}")


def menu_func(self, context):
    self.layout.operator(MESH_OT_adaptive_symmetry_conditioner.bl_idname, icon='MOD_MIRROR')


CLASSES = (MESH_OT_adaptive_symmetry_conditioner, MESH_OT_asc_commit_preview, VIEW3D_PT_adaptive_symmetry)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.VIEW3D_MT_object.append(menu_func)


def unregister():
    bpy.types.VIEW3D_MT_object.remove(menu_func)
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)


# --------------------------------------------------------------------------------------------------------------------
# Headless use: blender -b --python-exit-code 1 --python adaptive_symmetry_conditioner.py -- --input head.glb ...
# (exit code 0: finished and passed; 1: failed the checks or did not finish)


def run_cli(argv):
    import argparse

    ap = argparse.ArgumentParser(prog="adaptive_symmetry_conditioner")
    ap.add_argument("--input", help=".blend, .glb/.gltf or .obj (default: the open file)")
    ap.add_argument("--object", help="mesh object name (default: the largest mesh)")
    ap.add_argument("--mode", default="COMMIT", choices=["PREVIEW", "COMMIT", "ANALYSE"])
    ap.add_argument("--axis", default="X", choices=list(AXES))
    ap.add_argument("--offset", type=float, default=0.0)
    ap.add_argument("--keep", default="NEGATIVE", choices=["NEGATIVE", "POSITIVE"])
    ap.add_argument("--set", action="append", default=[], metavar="NAME=VALUE",
                    help="any other operator property, e.g. --set c2_strength=0.3 --set bisect=false")
    ap.add_argument("--output", help=".blend, .glb or .obj to write")
    ap.add_argument("--report", help="write the diagnostics JSON here")
    args = ap.parse_args(argv)

    if args.input:
        low = args.input.lower()
        if low.endswith(".blend"):
            bpy.ops.wm.open_mainfile(filepath=args.input)
        else:
            bpy.ops.wm.read_factory_settings(use_empty=True)
            if low.endswith((".glb", ".gltf")):
                bpy.ops.import_scene.gltf(filepath=args.input)
            elif low.endswith(".obj"):
                bpy.ops.wm.obj_import(filepath=args.input)
            else:
                raise SystemExit(f"unsupported input {args.input}")
    meshes = [o for o in bpy.context.scene.objects if o.type == 'MESH']
    if args.object:
        meshes = [o for o in meshes if o.name == args.object]
    if not meshes:
        raise SystemExit("no mesh object found")
    obj = max(meshes, key=lambda o: len(o.data.vertices))
    for o in bpy.context.scene.objects:
        o.select_set(o == obj)
    bpy.context.view_layer.objects.active = obj

    props = {"mode": args.mode, "axis": args.axis, "plane_offset": args.offset, "keep_side": args.keep}
    rna = bpy.ops.mesh.adaptive_symmetry_conditioner.get_rna_type().properties
    for item in args.set:
        name, _, raw = item.partition("=")
        kind = rna[name].type if name in rna else "STRING"
        props[name] = (raw.lower() in ("1", "true", "yes", "on") if kind == 'BOOLEAN' else
                       int(raw) if kind == 'INT' else float(raw) if kind == 'FLOAT' else raw)
    result = bpy.ops.mesh.adaptive_symmetry_conditioner('EXEC_DEFAULT', **props)
    diag = json.loads(obj.get(PROP_DIAG, "{}"))
    print("[symmetry] result", result, "|", diag.get("headline", ""))
    if args.report:
        with open(args.report, "w") as fh:
            json.dump(diag, fh, indent=1)
    if args.output and 'FINISHED' in result:
        low = args.output.lower()
        if low.endswith(".blend"):
            bpy.ops.wm.save_as_mainfile(filepath=args.output)
        elif low.endswith((".glb", ".gltf")):
            bpy.ops.export_scene.gltf(filepath=args.output, use_selection=True,
                                      export_format='GLB' if low.endswith(".glb") else 'GLTF_SEPARATE')
        elif low.endswith(".obj"):
            bpy.ops.wm.obj_export(filepath=args.output, export_selected_objects=True)
    return 0 if 'FINISHED' in result and diag.get("pass") else 1


if __name__ == "__main__":
    register()
    if "--" in sys.argv:
        raise SystemExit(run_cli(sys.argv[sys.argv.index("--") + 1:]))
