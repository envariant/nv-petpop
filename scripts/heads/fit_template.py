#!/usr/bin/env python3
"""Prototype: fit the border collie head (the template) to another head by landmarks, not by region borders.

    python scripts/heads/fit_template.py --breed pug --breed basset_hound [--no-render] [--ears closest]

The template is step 06's border collie: its OBJ (step 05's vertices, step 06's UVs), step 05's regions with step 06's
smoothed ears. Every head ends with the template's topology, so its UVs and regions carry to every head. The fit:

1. landmarks, found the same way on the template and the head: step 05's eyes, nose tip and stop; the centres of the
   brows and the muzzle; each ear's root (the centre of its border) and tip (the ear point furthest from it); the
   crown (highest midline point), the back (the rearmost point at eye height) and the chin (lowest midline point in
   front of the eyes);
2. a similarity on the skull's landmarks (eyes, nose, stop, crown, back, chin);
3. each ear turned and scaled about its root so its root-to-tip line meets the head's, the turn fading in from the
   root (a bend, not a shear);
4. a smooth warp taking every landmark to its place (bi-Laplacian displacement, landmarks as soft constraints);
5. non-rigid ICP with an as-similar-as-possible regulariser (each neighbourhood may turn and scale, its shape is
   held): the ears go to the matching place on the head's ear, both ears laid on a disc (angle round the root from a
   Tutte map, radius the geodesic distance from the root), so a folded ear needs no unfolding; the rest to closest
   points both ways (normals within 60 degrees); stiffness falling, landmarks kept.

Region borders are not pinned anywhere: the regions land where the surface fit puts them. Writes
var/imports/dog-heads/template/<breed>/<breed>__head.obj (the template's groups and UVs on the fitted vertices),
fit.json (distances both ways, landmark errors, face quality) and renders coloured by the template's regions.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import scipy.sparse as sp
import scipy.sparse.csgraph  # noqa: F401  (sp.csgraph, for the ears' pieces)
from scipy.sparse.linalg import factorized
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
HEADS = ROOT / "var" / "imports" / "dog-heads"
TEMPLATE = "border_collie"
TEMPLATE_DIR = HEADS / "06-unwrapped" / TEMPLATE
TARGETS = HEADS / "05-face-regions"
OUT = HEADS / "template"
REGIONS = ("eyes", "nose", "brows", "muzzle", "ears", "crest", "face")
EARS = REGIONS.index("ears")
SKULL = ("eye_L", "eye_R", "nose_tip", "stop", "crown", "back", "chin")


# ---------------------------------------------------------------- mesh

class Mesh:
    def __init__(self, v: np.ndarray, polys: list[np.ndarray], face_region: np.ndarray):
        self.v = v
        self.polys = polys
        self.face_region = face_region
        sizes = np.array([len(p) for p in polys])
        self.tri = np.concatenate([np.stack([p[np.zeros(len(p) - 2, int)], p[1:-1], p[2:]], 1) for p in polys])
        self.tri_face = np.repeat(np.arange(len(polys)), sizes - 2)
        a = np.concatenate([p for p in polys])
        b = np.concatenate([np.roll(p, -1) for p in polys])
        e = np.unique(np.sort(np.stack([a, b], 1), 1), axis=0)
        self.edges = e
        n = len(v)
        adj = sp.coo_matrix((np.ones(2 * len(e)), (np.r_[e[:, 0], e[:, 1]], np.r_[e[:, 1], e[:, 0]])), (n, n)).tocsr()
        self.lap = (sp.diags(np.asarray(adj.sum(1)).ravel()) - adj).tocsr()
        # a vertex's region: the region of most of its faces; ear vertices: every face around them is ear
        fv = np.repeat(np.arange(len(polys)), sizes)
        counts = np.zeros((n, len(REGIONS)))
        np.add.at(counts, (a, face_region[fv]), 1)
        self.vertex_region = counts.argmax(1)
        self.ear_vertex = counts[:, EARS] > 0
        self.ear_border = self.ear_vertex & (counts[:, EARS] < counts.sum(1))
        self.size = float(np.linalg.norm(v.max(0) - v.min(0)))

    def normals(self, v: np.ndarray | None = None) -> np.ndarray:
        v = self.v if v is None else v
        t = v[self.tri]
        fn = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
        vn = np.zeros_like(v)
        for k in range(3):
            np.add.at(vn, self.tri[:, k], fn)
        return vn / np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-12)

    def samples(self, v: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Dense points on the surface (vertices, triangle centres, edge midpoints), their normals and regions."""
        v = self.v if v is None else v
        vn = self.normals(v)
        t = v[self.tri]
        tn = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
        tn /= np.maximum(np.linalg.norm(tn, axis=1, keepdims=True), 1e-12)
        em = 0.5 * (v[self.edges[:, 0]] + v[self.edges[:, 1]])
        en = vn[self.edges[:, 0]] + vn[self.edges[:, 1]]
        en /= np.maximum(np.linalg.norm(en, axis=1, keepdims=True), 1e-12)
        ear_t = self.face_region[self.tri_face] == EARS
        ear_e = self.ear_vertex[self.edges[:, 0]] & self.ear_vertex[self.edges[:, 1]]
        return (np.r_[v, t.mean(1), em], np.r_[vn, tn, en],
                np.r_[self.vertex_region == EARS, ear_t, ear_e])


def labels(breed: str, order: str = "05") -> np.ndarray:
    """Step 05's regions with step 06's ears (their border smoothed for the seam), in the face order of step `order`'s
    OBJ. Step 05 was rerun after step 06 (decision 162's muzzle) and writes its faces grouped by region, so the two
    orders differ: faces are matched by `source_face`, their index in the conditioned OBJ."""
    j5 = json.loads((TARGETS / breed / "regions.json").read_text())
    six_path = HEADS / "06-unwrapped" / breed / "regions.json"
    j6 = json.loads(six_path.read_text()) if six_path.exists() else None
    by_source = dict(zip(j5["source_face"], j5["face_region"]))
    if j6 is not None:
        for src, lab in zip(j6["source_face"], j6["face_region"]):
            if lab == EARS:
                by_source[src] = EARS
            elif by_source[src] == EARS:
                by_source[src] = REGIONS.index("face")
    sources = (j6 if order == "06" else j5)["source_face"]
    return np.array([by_source[src] for src in sources], int)


def read_obj(path: Path, face_region: list[int] | None = None) -> tuple[Mesh, list[str]]:
    lines = path.read_text().splitlines()
    v, polys, groups = [], [], []
    group = len(REGIONS) - 1
    for line in lines:
        if line.startswith("v "):
            v.append([float(x) for x in line.split()[1:4]])
        elif line.startswith("g "):
            group = REGIONS.index(line.split()[1])
        elif line.startswith("f "):
            polys.append(np.array([int(t.split("/")[0]) - 1 for t in line.split()[1:]]))
            groups.append(group)
    fr = np.asarray(face_region if face_region is not None else groups, int)
    if len(fr) != len(polys):
        raise ValueError(f"{path}: {len(fr)} labels for {len(polys)} faces")
    return Mesh(np.asarray(v), polys, fr), lines


def write_obj(path: Path, lines: list[str], v: np.ndarray) -> None:
    """The template's OBJ with its vertices moved; normals dropped (stale), material dropped (the collie's)."""
    out, k = [], 0
    for line in lines:
        if line.startswith("v "):
            out.append("v %.6f %.6f %.6f" % tuple(v[k]))
            k += 1
        elif line.startswith(("vn ", "mtllib", "usemtl")):
            continue
        elif line.startswith("f "):
            out.append("f " + " ".join("/".join(t.split("/")[:2]) for t in line.split()[1:]))
        else:
            out.append(line)
    path.write_text("\n".join(out) + "\n")


# ---------------------------------------------------------------- landmarks

def ear_faces(m: Mesh, sign: int) -> np.ndarray:
    """One side's ear: the largest piece of ear faces (faces sharing an edge), strays on the skull left out."""
    if not hasattr(m, "_centres"):
        m._centres = np.array([m.v[p].mean(0) for p in m.polys])
    faces = np.flatnonzero((m.face_region == EARS) & (sign * m._centres[:, 0] > 0))
    if len(faces) < 20:
        return faces
    edge_face: dict[tuple[int, int], list[int]] = {}
    for k, f in enumerate(faces):
        p = m.polys[f]
        for a, b in zip(p, np.roll(p, -1)):
            edge_face.setdefault((min(a, b), max(a, b)), []).append(k)
    pairs = np.array([fs[:2] for fs in edge_face.values() if len(fs) >= 2])
    g = sp.coo_matrix((np.ones(len(pairs)), (pairs[:, 0], pairs[:, 1])), (len(faces), len(faces)))
    _, comp = sp.csgraph.connected_components(g, directed=False)
    return faces[comp == np.bincount(comp).argmax()]


def landmarks(m: Mesh, given: dict[str, list[float]]) -> dict[str, int]:
    """Each landmark as a vertex of the mesh."""
    v, tree = m.v, cKDTree(m.v)
    out = {k: int(tree.query(given[k])[1]) for k in ("eye_L", "eye_R", "nose_tip", "stop")}
    eye_y = 0.5 * (given["eye_L"][1] + given["eye_R"][1])
    eye_z = 0.5 * (given["eye_L"][2] + given["eye_R"][2])
    mid = (np.abs(v[:, 0]) < 0.01 * m.size) & ~m.ear_vertex
    mid_i = np.flatnonzero(mid)
    out["crown"] = int(mid_i[np.argmax(v[mid_i, 1])])
    zmin = v[mid_i, 2].min()
    back = mid_i[v[mid_i, 2] < zmin + 0.03 * m.size]
    out["back"] = int(back[np.argmin(np.abs(v[back, 1] - eye_y))])
    front = mid_i[v[mid_i, 2] > eye_z]
    out["chin"] = int(front[np.argmin(v[front, 1])])

    def centre(mask: np.ndarray) -> int | None:
        idx = np.flatnonzero(mask)
        if len(idx) == 0:
            return None
        return int(idx[np.argmin(np.linalg.norm(v[idx] - v[idx].mean(0), axis=1))])

    brows = m.vertex_region == REGIONS.index("brows")
    muzzle = m.vertex_region == REGIONS.index("muzzle")
    for side, sign in (("L", 1), ("R", -1)):
        c = centre(brows & (sign * v[:, 0] > 0))
        if c is not None:
            out[f"brow_{side}"] = c
        faces = ear_faces(m, sign)
        ear = np.zeros(len(v), bool)
        if len(faces) >= 20:
            ear[np.concatenate([m.polys[f] for f in faces])] = True
        border = ear & m.ear_border
        if ear.sum() > 20 and border.sum() > 3:
            root = v[border].mean(0)
            out[f"ear_root_{side}"] = int(np.flatnonzero(border)[np.argmin(np.linalg.norm(v[border] - root, axis=1))])
            ear_i = np.flatnonzero(ear)
            out[f"ear_tip_{side}"] = int(ear_i[np.argmax(np.linalg.norm(v[ear_i] - root, axis=1))])
    c = centre(muzzle & (np.abs(v[:, 0]) < 0.05 * m.size))
    if c is not None:
        out["muzzle"] = c
    return out


def ear_roots(m: Mesh, v: np.ndarray, sign: int) -> np.ndarray:
    faces = ear_faces(m, sign)
    ear = np.zeros(len(m.v), bool)
    ear[np.concatenate([m.polys[f] for f in faces])] = True
    return v[ear & m.ear_border].mean(0)


# ---------------------------------------------------------------- the fit

def similarity(src: np.ndarray, dst: np.ndarray) -> tuple[float, np.ndarray, np.ndarray]:
    """Umeyama: s, R, t with dst ~ s R src + t."""
    ms, md = src.mean(0), dst.mean(0)
    a, b = src - ms, dst - md
    u, d, vt = np.linalg.svd(b.T @ a)
    s_ = np.ones(3)
    if np.linalg.det(u @ vt) < 0:
        s_[-1] = -1
    r = u @ np.diag(s_) @ vt
    scale = float((d * s_).sum() / (a ** 2).sum())
    return scale, r, md - scale * r @ ms


def pose_ears(t: Mesh, x: np.ndarray, lt: dict[str, int], target: Mesh, ls: dict[str, int]) -> np.ndarray:
    """Turn and scale each template ear about its root so its root-to-tip line meets the head's ear."""
    x = x.copy()
    for side, sign in (("L", 1), ("R", -1)):
        if f"ear_tip_{side}" not in lt or f"ear_tip_{side}" not in ls:
            continue
        rt, pt = ear_roots(t, x, sign), x[lt[f"ear_tip_{side}"]]
        rs, ps = ear_roots(target, target.v, sign), target.v[ls[f"ear_tip_{side}"]]
        a, b = pt - rt, ps - rs
        rot, _ = Rotation.align_vectors([b], [a])
        rotvec = rot.as_rotvec()
        scale = np.linalg.norm(b) / np.linalg.norm(a)
        ear = np.flatnonzero(t.ear_vertex & (sign * t.v[:, 0] > 0))
        along = (x[ear] - rt) @ (a / np.linalg.norm(a)) / np.linalg.norm(a)
        w = np.clip(along / 0.35, 0, 1)
        w = w * w * (3 - 2 * w)
        turned = Rotation.from_rotvec(w[:, None] * rotvec).apply(x[ear] - rt)
        x[ear] = rt + w[:, None] * (rs - rt) + (scale ** w)[:, None] * turned
    return x


def ear_disc(m: Mesh, sign: int) -> tuple[np.ndarray, np.ndarray, np.ndarray] | None:
    """One side's ear (its largest piece) laid on the unit disc: the angle is a Tutte map's (the root on the circle by
    length from its front-most vertex, every other vertex the mean of its neighbours), the radius the geodesic
    distance from the root (1 at the root, 0 at the furthest point; a Tutte radius crowds a long ear's far end into a
    speck). Returns the ear's vertices, their disc positions (complex) and its triangles (indices into the vertices)."""
    faces = ear_faces(m, sign)
    if len(faces) < 20:
        return None
    half = set()
    for f in faces:
        p = m.polys[f]
        half.update(zip(p.tolist(), np.roll(p, -1).tolist()))
    nxt = {a: b for (a, b) in half if (b, a) not in half}   # the border, in the faces' own turning sense
    loops, seen = [], set()
    for s0 in nxt:
        loop, a = [], s0
        while a not in seen and a in nxt:
            seen.add(a)
            loop.append(a)
            a = nxt[a]
        if loop:
            loops.append(loop)
    root = np.array(max(loops, key=len))
    root = np.roll(root, -int(np.argmax(m.v[root, 2])))
    seg = np.linalg.norm(m.v[np.roll(root, -1)] - m.v[root], axis=1)
    ang = 2 * np.pi * np.r_[0, np.cumsum(seg)[:-1]] / seg.sum()
    verts = np.unique(np.concatenate([m.polys[f] for f in faces]))
    n = len(verts)
    local = -np.ones(len(m.v), int)
    local[verts] = np.arange(n)
    quad_e = set()
    for f in faces:   # the quads' own edges, not the diagonals a triangulation adds
        p = m.polys[f]
        quad_e.update(tuple(sorted(ab)) for ab in zip(p.tolist(), np.roll(p, -1).tolist()))
    e = np.array(sorted(quad_e))
    li, lj = local[e[:, 0]], local[e[:, 1]]
    adj = sp.coo_matrix((np.ones(2 * len(e)), (np.r_[li, lj], np.r_[lj, li])), (n, n)).tocsr()
    lap = (sp.diags(np.asarray(adj.sum(1)).ravel()) - adj).tocsr()
    fixed = local[root]
    free = np.setdiff1d(np.arange(n), fixed)
    zb = np.exp(1j * ang)
    rhs = -lap[free][:, fixed] @ np.c_[zb.real, zb.imag]
    f = factorized(lap[free][:, free].tocsc())
    z = np.zeros(n, complex)
    z[fixed] = zb
    z[free] = f(rhs[:, 0]) + 1j * f(rhs[:, 1])
    ln = np.linalg.norm(m.v[e[:, 0]] - m.v[e[:, 1]], axis=1)
    g = sp.coo_matrix((np.r_[ln, ln], (np.r_[li, lj], np.r_[lj, li])), (n, n)).tocsr()
    d = sp.csgraph.dijkstra(g, indices=fixed, min_only=True)
    centre = z[np.argmax(d)]
    z = (1 - d / d.max()) * np.exp(1j * np.angle(z - centre))
    tri = local[m.tri[np.isin(m.tri_face, faces)]]
    return verts, z, tri


def ear_matches(t: Mesh, target: Mesh) -> tuple[np.ndarray, np.ndarray]:
    """For every template ear vertex, the point of the head's ear at the same place on the disc."""
    idx, pts = [], []
    for sign in (1, -1):
        dt, ds = ear_disc(t, sign), ear_disc(target, sign)
        if dt is None or ds is None:
            continue
        vt_, zt, _ = dt
        vs, zs, tris = ds
        q, c = np.c_[zt.real, zt.imag], np.c_[zs.real, zs.imag]
        _, cand = cKDTree(c[tris].mean(1)).query(q, k=12)
        out = np.zeros((len(q), 3))
        found = np.zeros(len(q), bool)
        for k in range(cand.shape[1]):
            tr = tris[cand[:, k]]
            p0 = c[tr[:, 0]]
            v0, v1, v2 = c[tr[:, 1]] - p0, c[tr[:, 2]] - p0, q - p0
            den = v0[:, 0] * v1[:, 1] - v1[:, 0] * v0[:, 1]
            den = np.where(np.abs(den) < 1e-18, 1e-18, den)
            b1 = (v2[:, 0] * v1[:, 1] - v1[:, 0] * v2[:, 1]) / den
            b2 = (v0[:, 0] * v2[:, 1] - v2[:, 0] * v0[:, 1]) / den
            inside = (b1 >= -1e-9) & (b2 >= -1e-9) & (b1 + b2 <= 1 + 1e-9) & ~found
            pos = (target.v[vs[tr[:, 0]]] * (1 - b1 - b2)[:, None] + target.v[vs[tr[:, 1]]] * b1[:, None]
                   + target.v[vs[tr[:, 2]]] * b2[:, None])
            out[inside] = pos[inside]
            found |= inside
        if (~found).any():   # off every triangle (the rim, rounding): the nearest ear vertex
            _, j = cKDTree(c).query(q[~found])
            out[~found] = target.v[vs[j]]
        idx.append(vt_)
        pts.append(out)
    if not idx:
        return np.zeros(0, int), np.zeros((0, 3))
    return np.concatenate(idx), np.concatenate(pts)


def solve(lap2: sp.csr_matrix, alpha: float, w: np.ndarray, rhs: np.ndarray) -> np.ndarray:
    a = (alpha * lap2 + sp.diags(w)).tocsc()
    f = factorized(a)
    return np.stack([f(rhs[:, k]) for k in range(3)], 1)


def local_similarities(e: np.ndarray, rest: np.ndarray, x: np.ndarray, n: int, smooth: sp.csr_matrix) -> np.ndarray:
    """Per vertex, the similarity (scale times rotation) best taking its rest edges to its current edges."""
    pe = rest[e[:, 0]] - rest[e[:, 1]]
    xe = x[e[:, 0]] - x[e[:, 1]]
    cov = np.zeros((n, 3, 3))
    outer = pe[:, :, None] * xe[:, None, :]
    np.add.at(cov, e[:, 0], outer)
    np.add.at(cov, e[:, 1], outer)
    u, s, vt = np.linalg.svd(cov)
    r = np.transpose(vt, (0, 2, 1)) @ np.transpose(u, (0, 2, 1))
    bad = np.linalg.det(r) < 0
    vt[bad, 2] *= -1
    s[bad, 2] *= -1
    r[bad] = np.transpose(vt[bad], (0, 2, 1)) @ np.transpose(u[bad], (0, 2, 1))
    norm = np.zeros(n)
    np.add.at(norm, e[:, 0], (pe ** 2).sum(1))
    np.add.at(norm, e[:, 1], (pe ** 2).sum(1))
    scale = np.clip(s.sum(1) / np.maximum(norm, 1e-12), 0.25, 4.0)
    scale = np.exp(smooth @ np.log(scale))   # neighbours scale alike: no single crushed or blown-up quad
    return scale[:, None, None] * r


def asap_rhs(e: np.ndarray, rest: np.ndarray, tf: np.ndarray, n: int) -> np.ndarray:
    pe = rest[e[:, 0]] - rest[e[:, 1]]
    te = 0.5 * np.einsum("eij,ej->ei", tf[e[:, 0]] + tf[e[:, 1]], pe)
    b = np.zeros((n, 3))
    np.add.at(b, e[:, 0], te)
    np.add.at(b, e[:, 1], -te)
    return b


def fit(t: Mesh, target: Mesh, lt: dict[str, int], ls: dict[str, int], log,
        regulariser: str = "asap", ears_by: str = "disc") -> tuple[np.ndarray, dict]:
    if regulariser == "none":   # stop after the landmark warp, to see the start of the ICP
        x, keys, _, _, s = start(t, target, lt, ls, log)
        return x, {"similarity_scale": round(s, 4), "landmarks_used": keys, "regulariser": "none"}
    if regulariser == "asap":
        return fit_asap(t, target, lt, ls, log, ears_by)
    return fit_laplacian(t, target, lt, ls, log)


def correspondences(t: Mesh, target: Mesh, x: np.ndarray, data, w: np.ndarray, c: np.ndarray,
                    ears: tuple[np.ndarray, np.ndarray] | None = None) -> None:
    """Closest points both ways, ear to ear and the rest to the rest, normals within 60 degrees; with `ears` (matched
    on their discs) the ears take those points instead. Adds weights to w and weighted target points to c."""
    trees, pts, tvn = data
    skip = np.zeros(len(x), bool)
    if ears is not None and len(ears[0]):
        skip[ears[0]] = True
        w[ears[0]] += 1.0
        c[ears[0]] += ears[1]
    xn = t.normals(x)
    t_ear = t.vertex_region == EARS
    tv_ear = target.vertex_region == EARS
    h = target.size
    for ear in (True, False):
        idx = np.flatnonzero((t_ear == ear) & ~skip)
        if trees[ear].n and len(idx):
            d, j = trees[ear].query(x[idx])
            p, pn = pts[ear][0][j], pts[ear][1][j]
            ok = ((xn[idx] * pn).sum(1) > 0.5) & (d < 0.15 * h)
            proj = x[idx] - ((x[idx] - p) * pn).sum(1, keepdims=True) * pn
            w[idx[ok]] += 1.0
            c[idx[ok]] += proj[ok]
        hv = np.flatnonzero(tv_ear == ear)
        if ear and skip.any():
            continue
        if len(idx) and len(hv):
            d, j = cKDTree(x[idx]).query(target.v[hv])
            ok = ((xn[idx[j]] * tvn[hv]).sum(1) > 0.5) & (d < 0.15 * h)
            np.add.at(w, idx[j[ok]], 0.5)
            np.add.at(c, idx[j[ok]], 0.5 * target.v[hv[ok]])


def start(t: Mesh, target: Mesh, lt: dict[str, int], ls: dict[str, int], log):
    """Steps 2 to 4: similarity, ears posed, landmark warp. Returns the warped template and the landmarks."""
    keys = [k for k in lt if k in ls]
    skull = [k for k in SKULL if k in keys]
    s, r, tr = similarity(t.v[[lt[k] for k in skull]], target.v[[ls[k] for k in skull]])
    x = (s * (r @ t.v.T)).T + tr
    log(f"similarity: scale {s:.3f}, turn {np.degrees(Rotation.from_matrix(r).magnitude()):.1f} deg")
    x = pose_ears(t, x, lt, target, ls)
    n = len(x)
    li = np.array([lt[k] for k in keys])
    lp = target.v[[ls[k] for k in keys]]
    w = np.zeros(n)
    rhs = np.zeros((n, 3))
    w[li] = 1.0
    rhs[li] = lp - x[li]
    x = x + solve((t.lap.T @ t.lap).tocsr(), 1e-3, w, rhs)
    return x, keys, li, lp, s


def fit_asap(t: Mesh, target: Mesh, lt: dict[str, int], ls: dict[str, int], log,
             ears_by: str = "disc") -> tuple[np.ndarray, dict]:
    """Step 5 with an as-similar-as-possible regulariser: every vertex's neighbourhood may turn and scale (a hanging
    ear is the collie's ear turned), only its shape is held, against the shape after the landmark warp."""
    x, keys, li, lp, s = start(t, target, lt, ls, log)
    n = len(x)
    rest = x.copy()
    sp_, sn, se = target.samples()
    data = ({True: cKDTree(sp_[se]), False: cKDTree(sp_[~se])},
            {k: (sp_[se == k], sn[se == k]) for k in (True, False)}, target.normals())
    adj = sp.diags(np.ones(n)) + sp.diags(np.asarray(t.lap.diagonal())) - t.lap
    smooth = sp.diags(1.0 / np.asarray(adj.sum(1)).ravel()) @ adj
    smooth = smooth @ smooth @ smooth
    mean_edge = float(np.linalg.norm(rest[t.edges[:, 0]] - rest[t.edges[:, 1]], axis=1).mean())
    ears = ear_matches(t, target) if ears_by == "disc" else None
    if ears is not None:
        log(f"ears matched on their discs: {len(ears[0])} template vertices")
    for mu, iters in ((30.0, 4), (10.0, 4), (3.0, 4), (1.0, 6)):
        for _ in range(iters):
            w = np.zeros(n)
            c = np.zeros((n, 3))
            correspondences(t, target, x, data, w, c, ears)
            w[li] += 5.0
            c[li] += 5.0 * lp
            tf = local_similarities(t.edges, rest, x, n, smooth)
            b = asap_rhs(t.edges, rest, tf, n)
            a = (mu * t.lap + sp.diags(w + 1e-6)).tocsc()
            f = factorized(a)
            rhs = mu * b + c
            x = np.stack([f(rhs[:, k]) for k in range(3)], 1)
        d = data[0][False].query(x[t.vertex_region != EARS])[0]
        log(f"stiffness {mu:>5}: template->head mean {d.mean():.3f} mm, p95 {np.percentile(d, 95):.3f} mm "
            f"(edge {mean_edge:.3f} mm)")
    return x, {"similarity_scale": round(s, 4), "landmarks_used": keys, "regulariser": "asap", "ears": ears_by}


def fit_laplacian(t: Mesh, target: Mesh, lt: dict[str, int], ls: dict[str, int], log) -> tuple[np.ndarray, dict]:
    """Step 5 with a smooth-displacement regulariser (bi-Laplacian), against the shape after the landmark warp."""
    x, keys, li, lp, s = start(t, target, lt, ls, log)
    n = len(x)
    lap2 = (t.lap.T @ t.lap).tocsr()
    base = x.copy()
    sp_, sn, se = target.samples()
    data = ({True: cKDTree(sp_[se]), False: cKDTree(sp_[~se])},
            {k: (sp_[se == k], sn[se == k]) for k in (True, False)}, target.normals())
    for alpha, iters in ((30.0, 3), (10.0, 3), (3.0, 3), (1.0, 3), (0.3, 3), (0.1, 4)):
        for _ in range(iters):
            w = np.zeros(n)
            c = np.zeros((n, 3))
            correspondences(t, target, x, data, w, c)
            w[li] += 5.0
            c[li] += 5.0 * lp
            x = base + solve(lap2, alpha, w + 1e-6, c - w[:, None] * base)
        d = data[0][False].query(x[t.vertex_region != EARS])[0]
        log(f"stiffness {alpha:>5}: template->head mean {d.mean():.3f} mm, p95 {np.percentile(d, 95):.3f} mm")
    return x, {"similarity_scale": round(s, 4), "landmarks_used": keys, "regulariser": "laplacian"}


# ---------------------------------------------------------------- measures

def measure(t: Mesh, x: np.ndarray, target: Mesh, lt: dict[str, int], ls: dict[str, int]) -> dict:
    h = target.size
    sp_t, _, _ = target.samples()
    sp_f, _, _ = t.samples(x)
    d_fh, _ = cKDTree(sp_t).query(x)
    d_hf, _ = cKDTree(sp_f).query(target.v)

    def q(d):
        return {"mean_mm": round(float(d.mean()), 3), "p95_mm": round(float(np.percentile(d, 95)), 3),
                "max_mm": round(float(d.max()), 3), "p95_of_head": round(float(np.percentile(d, 95) / h), 4)}

    # faces: folded (turned more than 120 degrees against a neighbour), corner angles, area against the template's
    # (the whole head's scale taken out)
    def folded(v):
        tri = v[t.tri]
        fn = np.zeros((len(t.polys), 3))
        np.add.at(fn, t.tri_face, np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]))
        fn /= np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-12)
        a = np.concatenate(t.polys)
        b = np.concatenate([np.roll(p, -1) for p in t.polys])
        f = np.repeat(np.arange(len(t.polys)), [len(p) for p in t.polys])
        key = np.minimum(a, b) * len(v) + np.maximum(a, b)
        order = np.argsort(key, kind="stable")
        key, f = key[order], f[order]
        pair = np.flatnonzero(key[1:] == key[:-1])
        f0, f1 = f[pair], f[pair + 1]
        bad = (fn[f0] * fn[f1]).sum(1) < -0.5
        out = np.zeros(len(t.polys), bool)
        out[f0[bad]] = out[f1[bad]] = True
        return int(out.sum())

    def corner_angles(v):
        out = []
        for p in t.polys:
            q_ = v[p]
            a, b = np.roll(q_, 1, 0) - q_, np.roll(q_, -1, 0) - q_
            c = (a * b).sum(1) / np.maximum(np.linalg.norm(a, axis=1) * np.linalg.norm(b, axis=1), 1e-12)
            out.append(np.degrees(np.arccos(np.clip(c, -1, 1))))
        return out

    def areas(v):
        tri = v[t.tri]
        a = 0.5 * np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1)
        return np.bincount(t.tri_face, a, len(t.polys))

    ang_f, ang_t = corner_angles(x), corner_angles(t.v)
    bad = lambda angs: int(sum(1 for a in angs if a.min() < 20 or a.max() > 160))  # noqa: E731
    af, at = areas(x), areas(t.v)
    ratio = (af / af.sum()) / np.maximum(at / at.sum(), 1e-12)
    lm = {k: round(float(np.linalg.norm(x[lt[k]] - target.v[ls[k]])), 3) for k in lt if k in ls}
    region_on_head = {}
    for k, name in enumerate(REGIONS):   # how much of each fitted region lands on the head's same region
        sel = t.vertex_region == k
        if sel.any():
            _, jj = cKDTree(target.v).query(x[sel])
            region_on_head[name] = round(float((target.vertex_region[jj] == k).mean()), 3)
    return {"head_size_mm": round(h, 2), "template_to_head": q(d_fh), "head_to_template": q(d_hf),
            "landmark_error_mm": lm, "folded_faces": {"fitted": folded(x), "template": folded(t.v)},
            "bad_corner_faces": {"fitted": bad(ang_f), "template": bad(ang_t)},
            "area_scale": {f"p{p}": round(float(np.percentile(ratio, p)), 3) for p in (1, 10, 50, 90, 99)},
            "region_lands_on_same_region": region_on_head}


# ---------------------------------------------------------------- driver

def render(breeds: list[str]) -> None:
    from condition_dog_heads import blender
    executable, env = blender()
    driver = ROOT / "pipelines" / "blender" / "head_face_regions.py"
    cmd = [str(executable), "-b", "--factory-startup", "-P", str(driver), "--", "--work", str(OUT)]
    for b in breeds:
        cmd += ["--given", b]
    subprocess.run(cmd, env=env, check=False, stdout=subprocess.DEVNULL)


def contact(breeds: list[str]) -> Path:
    from PIL import Image, ImageDraw
    import sheets
    views = ("front", "side", "three_quarter")
    cell = 240
    sheet = Image.new("RGB", (cell * 2 * len(views), (cell + 24) * len(breeds)), "white")
    draw = ImageDraw.Draw(sheet)
    for row, b in enumerate(breeds):
        y = row * (cell + 24)
        draw.text((6, y + 4), f"{b}: head (step 05) | fitted template", fill="black", font=sheets.font(14))
        for k, view in enumerate(views):
            for c, folder in enumerate((TARGETS / b, OUT / b)):
                p = folder / f"{b}__{view}.png"
                if p.exists():
                    sheet.paste(Image.open(p).convert("RGB").resize((cell, cell)), ((2 * k + c) * cell, y + 24))
    path = OUT / "contact.png"
    sheet.save(path)
    return path


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--breed", action="append", required=True)
    ap.add_argument("--no-render", action="store_true")
    ap.add_argument("--regulariser", choices=("asap", "laplacian", "none"), default="asap")
    ap.add_argument("--ears", choices=("disc", "closest"), default="disc",
                    help="match the ears by closest points, or by laying each ear on a disc (asap only)")
    args = ap.parse_args(argv)
    tjson = json.loads((TEMPLATE_DIR / "regions.json").read_text())
    t_labels = labels(TEMPLATE, "06")
    t, tlines = read_obj(TEMPLATE_DIR / f"{TEMPLATE}__head.obj", t_labels)
    lt = landmarks(t, tjson["landmarks"])
    done = []
    for b in args.breed:
        started = time.monotonic()
        hjson = json.loads((TARGETS / b / "regions.json").read_text())
        target, _ = read_obj(TARGETS / b / f"{b}__head.obj", labels(b))
        ls = landmarks(target, hjson["landmarks"])
        print(f"== {b}: {len(target.polys)} faces, landmarks {sorted(ls)}")
        x, info = fit(t, target, lt, ls, lambda s: print("  ", s), args.regulariser, args.ears)
        result = {"breed_id": b, "template": TEMPLATE, **info, **measure(t, x, target, lt, ls),
                  "seconds": round(time.monotonic() - started, 1)}
        folder = OUT / b
        folder.mkdir(parents=True, exist_ok=True)
        write_obj(folder / f"{b}__head.obj", tlines, x)
        (folder / "fit.json").write_text(json.dumps(result, indent=1) + "\n")
        (folder / "regions.json").write_text(json.dumps({"breed_id": b, "status": "labelled",
                                                         "regions": list(REGIONS),
                                                         "face_region": t_labels.tolist()}) + "\n")
        print("  ", json.dumps({k: result[k] for k in ("template_to_head", "head_to_template", "folded_faces",
                                                       "bad_corner_faces", "area_scale")}))
        done.append(b)
    if not args.no_render:
        render(done)
        print("contact sheet:", contact(done))
    return 0


if __name__ == "__main__":
    sys.exit(main())
