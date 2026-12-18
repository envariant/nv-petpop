"""Group a conditioned dog head's faces by the part of the face they belong to (scripts/heads/group_head_regions.py).

    blender -b --factory-startup --python-exit-code 1 --python head_face_regions.py -- \
        --work DIR --head beagle=path/to/beagle__head.obj [--head ...] [--overrides overrides.json] [--render]

The regions are eyes, nose, brows, muzzle, ears, crest and face (the rest). The head is a conditioned head
(scripts/heads/condition_dog_heads.py): Y up, Z front, mirrored about X = 0, so everything is found on the half x < 0 and
mirrored. Every boundary that the sculpt draws as a crease is followed; where it draws none, a rule in the head's own
landmarks places it. Per face (all sizes relative to S, the head's largest extent):

    thickness   distance inwards to the opposite surface (one ray), over S: low on ear flaps and hair strands
    relief      height above the mean surface within r, along the normal, over r; at r = 0.03 S (fine: creases, the
                nose pad) and r = 0.10 S (coarse: eye sockets); negative is concave
    patches     crease-bounded pieces: a watershed of the fine concavity from its convex cores, pieces joined where
                their shared boundary is mostly weak (its 65th percentile concavity below 0.05) and its creased
                part is shorter than 0.25 S (a hanging ear's flap is creased down both edges, not at the top)

and then:

    eyes    the deepest local minimum of the coarse relief in the front of the head that is a round bowl opening
            forwards: the concave socket around it (inside the rim), at most 1.9 core radii from it
    nose    the strongly convex core (fine relief > 0.06) on the midline, below the eyes and in front of them, frontmost
            and highest first, grown by watershed to the crease at its base (nostrils included); found after the eyes,
            so a topknot or a forehead fold is never taken for it
    ears    thin sheets away from the midline, and crease patches at the side behind the eyes that protrude or are
            partly thin, grown by watershed against what is surely not ear (the top of the skull, the skull between the
            eyes, what is in front of them and not out beyond them, so a hanging ear's front edge stays ear, the
            midline): to the crease at the root, or to where the ear meets the skull; the largest piece
    crest   rough or stranded surface (hair), or a crease-bounded dome, above the brows that reaches the midline and
            covers at least 3 % of the half: the topknot, the crest of hair; none on a smooth skull
    brows   a band above each eye: within 1.0 eye radius of the socket and less than about 60 degrees from straight up
    muzzle  in front of a plane through the stop (the midline at eye level), leaning back 35 degrees at the bottom,
            below the stop and no further out than half an eye radius beyond the eye centres: snout, lips, jowls, chin;
            then grown from there by watershed of the relief at 0.05 S against what is surely face (eyes, brows,
            ears, crest, the head more than an eye radius behind the eye centre, the forehead above the stop, the
            cheeks two eye radii out), so it reaches the shallow crease where the snout meets the cheeks
    face    everything else: skull, cheeks, the back of the head

Later regions win where they overlap; pieces below 0.1 % of the half go to their neighbours. Then the borders are
straightened (quad_borders.py): each region's outline, nose, eyes, ears, crest, brows, muzzle in turn, moves to the
nearby path along the mesh's edge loops that turns least, a closed loop where it can, so a border has at most one step
(a turn and a turn back) beyond the corners the mesh's poles force on it, or as few as it can within 8 rings of where
the rules drew it; regions.json's border_excess gives each outline's quarter turns beyond those. Last each eye is
made a circle where it lies, of one of three sizes (round_eyes; eye_circle). Writes to DIR/<breed>/
regions.json: the region names, face_region (one index per face, in the OBJ's face order, which Blender keeps), the
landmarks, each region's share of the surface and notes on anything found by a fallback. --render adds review PNGs
(front, side, top, three-quarter). Prints one "[regions] {json}" line per head as it finishes.
Exit 0 when every head was labelled, 1 when one failed, 2 on a usage error.

The core needs only numpy: neighbour queries and the thickness rays use Blender's mathutils, or scipy and trimesh
without Blender (the unit tests).
"""
from __future__ import annotations

import argparse
import heapq
import json
import sys
import time
import traceback
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import quad_borders  # noqa: E402  (numpy only, beside this file)

REGIONS = ("eyes", "nose", "brows", "muzzle", "ears", "crest", "face")
EYES, NOSE, BROWS, MUZZLE, EARS, CREST, FACE = range(7)
STRAIGHTEN = (NOSE, EYES, EARS, CREST, BROWS, MUZZLE)   # the order the borders are straightened in; face is the rest
# a region whose outline does not part it from the head (an ear's handle, soft coated wheaten's muzzle) would all but
# vanish if straightened, so its outline stays as drawn; but an eye's first mask takes in the socket round it, and
# straightening it to the eyeball is right
BORDERS = {"max_loss": {k: 0.6 for k in STRAIGHTEN if k != EYES}}
COLOURS = {EYES: (0.15, 0.15, 0.20), NOSE: (0.90, 0.25, 0.30), BROWS: (0.55, 0.80, 0.35), MUZZLE: (0.95, 0.70, 0.35),
           EARS: (0.35, 0.60, 0.90), CREST: (0.70, 0.45, 0.85), FACE: (0.80, 0.78, 0.74)}
PARAMS = {
    "fine": 0.03,            # fine relief radius, over S
    "coarse": 0.10,          # coarse relief radius, over S
    "merge": 0.05,           # concavity of a crease
    "crease_length": 0.25,   # crease patches stay apart where their boundary has this much crease (over S)
    "nose_core": 0.06,       # fine relief of the nose pad's core
    "thin": 0.15,            # thickness below which a face is a sheet (ear, strand)
    "ear_root": 0.12,        # an erect ear's root reaches this far in front of its thin sheet over the surface (over S)
    "ear_root_back": 0.24,   # ...and this far behind it, where the sheet's back runs smoothly into the skull
    "ear_sheet": 0.45,       # ...where the sheet runs this share of the way from the tip to the eye (else no bound)
    "ear_bulge": 0.15,       # a folded ear's upright base: the coarse relief above which it stands out from the head
    "ear_clear": 1.5,        # a bare drop ear comes no nearer the eye centre than this many eye radii
    "ear_drop_reach": 2.0,   # ...and reaches this many times as far from its fold as the eye is
    "ear_rule": "sheet",     # a coated drop ear: sheet (the thin sheets and bulges at the side, grown to their crease)
                             # or lobe (from its fold, the lobe of coat below it; the breed's face_regions says which)
    "ear_lobe_thin": 0.45,   # a coat lobe hanging beside the cheek is thinner than this (over S)
    "ear_lead": 0.0,         # ...and its flood crosses creases this much deeper than the face's (fine relief): a solid
                             # lobe of locks (havanese) whose shallow grooves part it (the breed's face_regions says)
    "ear_flat": 0.04,        # a drop ear found as less than this share of the half is looked for from its fold
    "votes": True,           # False: the rules alone, even where the segmenter's votes are given
    "vote_sure": 0.8,        # with the segmenter's votes: a face is surely a region where this share of the pixels
                             # showing it, and its mirror image, say so
    "vote_keep": ("eyes", "nose"),   # with the votes: the regions the rules still decide; a segmenter
                             # retrained on hand-corrected eyes can be given them by leaving "eyes" out
    "eye_reach": 1.9,        # the eye socket reaches this many core radii from its pit
    "brow_band": 1.0,        # brow band width, in eye radii
    "brow_up": 0.45,         # brow: the minimum upward share of the direction from the eye centre
    "muzzle_tilt": 35.0,     # degrees the muzzle's back plane leans back at the bottom
    "muzzle_side": 0.5,      # the muzzle reaches this many eye radii outside the eye centre
    "muzzle_crease": True,   # grow the muzzle from that rule to the shallow crease where the snout meets the face
    "muzzle_scale": 0.05,    # relief radius for that crease, over S (between fine and coarse)
    "muzzle_back": 1.0,      # surely face: further back than this many eye radii behind the eye centre
    "muzzle_out": 2.0,       # surely face: further out than this many eye radii beyond the eye centre
    "crest": True,           # False: the breed has no crest, whatever the surface looks like
    "crest_rough": 0.05,     # local spread of the fine relief that counts as hair
    "crest_min": 0.03,       # the smallest crest, as a share of the half
    "min_piece": 0.001,      # pieces smaller than this share of the half join their neighbours
    "straighten": True,      # False: leave the borders face by face, as the rules drew them
    # the breed's ear profile (scripts/heads/ear_profiles.py), given by the step's script; None: unknown
    "ear_carriage": None,    # erect | semi_erect | folded | rose | drop
    "ear_size": None,        # small | medium | large
    "ear_coat": None,        # bare | fringed | covered
    "head_coat": None,       # smooth | ruff | shaggy
}


# ---------------------------------------------------------------- mesh

class Faces:
    """Face centres, normals, areas and adjacency (across shared edges) of a polygon mesh."""

    def __init__(self, co: np.ndarray, polys: list[np.ndarray]):
        self.co = np.asarray(co, float)
        self.fv = [np.asarray(p, int) for p in polys]
        self.nf = len(self.fv)
        self.S = float(np.ptp(self.co, 0).max())
        self.fc = np.array([self.co[p].mean(0) for p in self.fv])
        newell = np.zeros((self.nf, 3))
        for i, p in enumerate(self.fv):
            a, b = self.co[p], self.co[np.roll(p, -1)]
            newell[i] = np.cross(a, b).sum(0)
        length = np.linalg.norm(newell, axis=1)
        self.fa = 0.5 * length
        self.fn = newell / np.maximum(length, 1e-12)[:, None]
        first: dict[tuple[int, int], int] = {}
        pairs = []
        for f, p in enumerate(self.fv):
            for a, b in zip(p, np.roll(p, -1)):
                key = (int(a), int(b)) if a < b else (int(b), int(a))
                g = first.setdefault(key, f)
                if g != f:
                    pairs.append((g, f))
        self.fe = np.array(pairs, int).reshape(-1, 2)
        self.index = np.arange(self.nf)
        self._adjacency()

    def _adjacency(self) -> None:
        self.fadj: list[list[int]] = [[] for _ in range(self.nf)]
        for a, b in self.fe:
            self.fadj[a].append(int(b))
            self.fadj[b].append(int(a))

    def subset(self, keep: np.ndarray) -> "Faces":
        """The faces where keep is true, with adjacency among them; .index maps back."""
        h = object.__new__(Faces)
        idx = np.flatnonzero(keep)
        remap = np.full(self.nf, -1)
        remap[idx] = np.arange(len(idx))
        h.co, h.S, h.nf, h.index = self.co, self.S, len(idx), idx
        h.fv = [self.fv[i] for i in idx]
        h.fc, h.fn, h.fa = self.fc[idx], self.fn[idx], self.fa[idx]
        e = remap[self.fe]
        h.fe = e[(e >= 0).all(1)]
        h._adjacency()
        return h


def _balls(points: np.ndarray, queries: np.ndarray, r: float) -> list[list[int]]:
    try:
        from mathutils.kdtree import KDTree
    except ImportError:
        from scipy.spatial import cKDTree
        return cKDTree(points).query_ball_point(queries, r)
    kd = KDTree(len(points))
    for i, p in enumerate(points):
        kd.insert(p, i)
    kd.balance()
    return [[k for _, k, _ in kd.find_range(q, r)] for q in queries]


def _nearest(points: np.ndarray, queries: np.ndarray) -> np.ndarray:
    try:
        from mathutils.kdtree import KDTree
    except ImportError:
        from scipy.spatial import cKDTree
        return cKDTree(points).query(queries)[1]
    kd = KDTree(len(points))
    for i, p in enumerate(points):
        kd.insert(p, i)
    kd.balance()
    return np.array([kd.find(q)[1] for q in queries])


def thickness(m: Faces, faces: np.ndarray) -> np.ndarray:
    """For the given faces: the distance inwards from the centre to the opposite surface, over S (2 when none)."""
    t = np.full(len(faces), 2.0)
    origins = m.fc[faces] - m.fn[faces] * 1e-4 * m.S
    try:
        from mathutils import Vector
        from mathutils.bvhtree import BVHTree
    except ImportError:
        import trimesh
        tris = np.array([[p[0], p[k], p[k + 1]] for p in m.fv for k in range(1, len(p) - 1)])
        mesh = trimesh.Trimesh(m.co, tris, process=False)
        for s in range(0, len(faces), 500):   # in batches: without Embree each ray's candidates are most of the mesh
            o, d = origins[s:s + 500], -m.fn[faces[s:s + 500]]
            loc, ray, _ = mesh.ray.intersects_location(o, d, multiple_hits=False)
            t[s + ray] = np.linalg.norm(loc - o[ray], axis=1) / m.S
        return t
    bvh = BVHTree.FromPolygons([tuple(p) for p in m.co], [tuple(int(i) for i in p) for p in m.fv])
    for k, f in enumerate(faces):
        hit = bvh.ray_cast(Vector(origins[k]), -Vector(m.fn[f]), 2 * m.S)
        if hit[0] is not None:
            t[k] = hit[3] / m.S
    return t


def neighbourhood(m: Faces, faces: np.ndarray, r: float, sample: int = 6000, seed: int = 0):
    """For the given faces: the relief (height above the area-weighted mean surface within r, along the face's normal,
    over r) and the mean normal within r, both from an area-weighted sample of all faces."""
    rng = np.random.default_rng(seed)
    pick = rng.choice(m.nf, min(sample, m.nf), replace=False, p=m.fa / m.fa.sum())
    pc, pa, pn = m.fc[pick], m.fa[pick], m.fn[pick] * m.fa[pick, None]
    relief, normal = np.zeros(len(faces)), m.fn[faces].copy()
    for k, idx in enumerate(_balls(pc, m.fc[faces], r)):
        if idx:
            mean = (pc[idx] * pa[idx, None]).sum(0) / pa[idx].sum()
            relief[k] = np.dot(m.fc[faces[k]] - mean, m.fn[faces[k]]) / r
            normal[k] = pn[idx].sum(0)
    return relief, normal / np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-12)


def smooth(m: Faces, x: np.ndarray, n: int = 2) -> np.ndarray:
    a, b = m.fe[:, 0], m.fe[:, 1]
    x = x.astype(float)
    for _ in range(n):
        s = np.zeros_like(x)
        c = np.zeros(len(x))
        np.add.at(s, a, x[b])
        np.add.at(s, b, x[a])
        np.add.at(c, a, 1)
        np.add.at(c, b, 1)
        x = 0.5 * x + 0.5 * s / np.maximum(c, 1).reshape((-1,) + (1,) * (x.ndim - 1))
    return x


# ---------------------------------------------------------------- graph tools

def geodesic(m: Faces, seeds, limit: float) -> np.ndarray:
    """Distance over the faces (centre to centre) from the seed faces, up to limit; inf beyond."""
    d = np.full(m.nf, np.inf)
    seeds = [int(s) for s in seeds]
    d[seeds] = 0.0
    heap = [(0.0, s) for s in seeds]
    heapq.heapify(heap)
    while heap:
        dist, f = heapq.heappop(heap)
        if dist > d[f] or dist > limit:
            continue
        for g in m.fadj[f]:
            nd = dist + float(np.linalg.norm(m.fc[g] - m.fc[f]))
            if nd < d[g]:
                d[g] = nd
                heapq.heappush(heap, (nd, g))
    return d


def watershed(m: Faces, markers: dict[int, np.ndarray], height: np.ndarray,
              lead: dict[int, float] | None = None) -> np.ndarray:
    """Meyer flooding: every face reachable from a marker takes the label that reaches it over the lowest height; a
    label with a lead floods as though every face were that much lower for it."""
    lead = lead or {}
    lab = np.full(m.nf, -1)
    heap, k = [], 0
    for label, faces in markers.items():
        lab[faces] = label
    for label, faces in markers.items():
        for f in faces:
            for g in m.fadj[f]:
                if lab[g] < 0:
                    heap.append((height[g] - lead.get(label, 0.0), k, g, label))
                    k += 1
    heapq.heapify(heap)
    while heap:
        _, _, f, label = heapq.heappop(heap)
        if lab[f] >= 0:
            continue
        lab[f] = label
        for g in m.fadj[f]:
            if lab[g] < 0:
                heapq.heappush(heap, (height[g] - lead.get(label, 0.0), k, g, label))
                k += 1
    return lab


def components(m: Faces, mask: np.ndarray) -> tuple[np.ndarray, int]:
    comp = np.full(m.nf, -1)
    n = 0
    for s in np.flatnonzero(mask):
        if comp[s] >= 0:
            continue
        comp[s] = n
        stack = [s]
        while stack:
            f = stack.pop()
            for g in m.fadj[f]:
                if mask[g] and comp[g] < 0:
                    comp[g] = n
                    stack.append(g)
        n += 1
    return comp, n


def grow(m: Faces, mask: np.ndarray, seeds) -> np.ndarray:
    """The faces of mask connected to the seeds."""
    out = np.zeros(m.nf, bool)
    stack = [int(s) for s in seeds if mask[s]]
    out[stack] = True
    while stack:
        f = stack.pop()
        for g in m.fadj[f]:
            if mask[g] and not out[g]:
                out[g] = True
                stack.append(g)
    return out


def fill_holes(m: Faces, mask: np.ndarray, share: float) -> np.ndarray:
    """The mask with every pocket of other faces smaller than share of its area added."""
    comp, n = components(m, ~mask)
    out = mask.copy()
    limit = share * m.fa[mask].sum()
    for k in range(n):
        piece = comp == k
        if m.fa[piece].sum() < limit:
            out |= piece
    return out


# Every eye a circle round where it is painted, its radius one of three sizes, as a share of the head's
# height (the bust is printed to a set height, so a size is the same on every printed head); measured on the 129
# hand-painted heads: the radius of the largest circle inside each painted eye, clustered in three, each size the
# smallest in its cluster (small: the 5th percentile, one outlier below), so a circle snapped down fits inside the paint.
EYE_SIZES = {"small": 0.043, "medium": 0.058, "large": 0.078}
EYE_GAP = 2.0   # the band of face round an eye, in faces (the square root of the median face's area): its edge an arc


def eye_circle(m: Faces, mask: np.ndarray, px: int = 160) -> tuple[np.ndarray, np.ndarray, float]:
    """A painted eye's centre, axis (the way it looks: its faces' area vector) and radius: of the largest circle that
    fits inside its silhouette seen along that axis (every face drawn flat on a grid px cells across, so a bulging
    eyeball counts to its rim and a fold or a groove once; a hole in it filled)."""
    faces = np.flatnonzero(mask)
    vector = (m.fn[faces] * m.fa[faces, None]).sum(0)
    axis = vector / max(float(np.linalg.norm(vector)), 1e-12)
    u = np.cross(axis, [0.0, 1.0, 0.0] if abs(axis[1]) < 0.9 else [1.0, 0.0, 0.0])
    u /= np.linalg.norm(u)
    v = np.cross(axis, u)
    origin = (m.fc[faces] * m.fa[faces, None]).sum(0) / m.fa[faces].sum()
    corners = np.unique(np.concatenate([m.fv[f] for f in faces]))
    flat = np.zeros((len(m.co), 2))
    flat[corners] = (m.co[corners] - origin) @ np.stack([u, v], 1)
    lo, hi = flat[corners].min(0), flat[corners].max(0)
    step = float((hi - lo).max()) / px
    gx, gy = np.meshgrid(lo[0] + step * (np.arange(px + 2) + 0.5), lo[1] + step * (np.arange(px + 2) + 0.5))
    seen = np.zeros(gx.shape, bool)
    for f in faces:
        p = flat[m.fv[f]]
        for k in range(1, len(p) - 1):   # each face a fan of triangles
            a, b, c = p[0], p[k], p[k + 1]
            i0, j0 = np.floor((np.minimum(np.minimum(a, b), c) - lo) / step).astype(int)
            i1, j1 = np.ceil((np.maximum(np.maximum(a, b), c) - lo) / step).astype(int) + 1
            x, y = gx[j0:j1, i0:i1], gy[j0:j1, i0:i1]
            d = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
            if abs(d) < 1e-15:
                continue
            w0 = ((b[1] - c[1]) * (x - c[0]) + (c[0] - b[0]) * (y - c[1])) / d
            w1 = ((c[1] - a[1]) * (x - c[0]) + (a[0] - c[0]) * (y - c[1])) / d
            seen[j0:j1, i0:i1] |= (w0 >= 0) & (w1 >= 0) & (w0 + w1 <= 1)
    # numpy only (this runs in Blender's Python too): the outside is what the grid's edge reaches without crossing the
    # eye; every other cell is in it, a hole too (a border of empty cells round the grid, so it reaches every side)
    seen = np.pad(seen, 1)
    gx, gy = np.meshgrid(lo[0] + step * (np.arange(-1, px + 3) + 0.5), lo[1] + step * (np.arange(-1, px + 3) + 0.5))
    out = np.zeros_like(seen)
    out[0, :] = out[-1, :] = out[:, 0] = out[:, -1] = True
    out &= ~seen
    while True:
        grown = out.copy()
        grown[1:] |= out[:-1]; grown[:-1] |= out[1:]; grown[:, 1:] |= out[:, :-1]; grown[:, :-1] |= out[:, 1:]
        grown &= ~seen
        if (grown == out).all():
            break
        out = grown
    edge = out & ~(np.roll(out, 1, 0) & np.roll(out, -1, 0) & np.roll(out, 1, 1) & np.roll(out, -1, 1))
    ex, ey = gx[edge], gy[edge]
    px_in, py_in = gx[~out], gy[~out]
    depth = np.empty(len(px_in))
    for k in range(0, len(px_in), 2048):   # each inside cell's distance to the nearest outside one
        depth[k:k + 2048] = np.sqrt(((px_in[k:k + 2048, None] - ex) ** 2 + (py_in[k:k + 2048, None] - ey) ** 2).min(1))
    deepest = depth >= depth.max() - 1e-9 * step   # a ridge of equal depth: its middle
    centre = origin + px_in[deepest].mean() * u + py_in[deepest].mean() * v
    return centre, axis, float(max(depth.max() - 0.5 * step, 0.5 * step))


def rim_depth(m: Faces, mask: np.ndarray, centre: np.ndarray, axis: np.ndarray) -> float:
    """How far in front of centre, along axis, a painted eye's rim lies (the mean over the corners its faces share
    with the rest of the head): the opening of its socket, where the eye's centre is recorded."""
    inside = np.zeros(len(m.co), bool)
    outside = np.zeros(len(m.co), bool)
    for f in range(m.nf):
        (inside if mask[f] else outside)[m.fv[f]] = True
    rim = inside & outside
    return float(((m.co[rim] - centre) @ axis).mean()) if rim.any() else 0.0


def off_axis(m: Faces, centre: np.ndarray, axis: np.ndarray) -> np.ndarray:
    """Every face centre's distance from the line through centre along axis."""
    p = m.fc - centre
    return np.linalg.norm(p - np.outer(p @ axis, axis), axis=1)


def round_eyes(m: Faces, lab: np.ndarray, sizes: dict[str, float] | None = None) -> tuple[np.ndarray, dict | None]:
    """lab with each eye made a circle: the largest circle that fits inside the eye as painted, looking
    the way it looks, its radius the largest size in sizes (share of the head's height) not above that circle's (the smallest when every size
    is), the same both sides (the left the
    mirror of the right, each the average of its own and the other's mirror image). The eye is the faces whose centres
    lie within that radius of its axis, joined to the face nearest the axis, with any face that has three or more eye
    neighbours (a notch where the line runs along a steep wall, which the eye's 8-node spline in step 07 cannot
    follow; dropping the teeth too made it worse); the nose keeps its faces. The eyes stay
    ringed by face, as painted: what was eye outside the circle is face, and so is any brow, muzzle, crest or ear face
    near the eye within EYE_GAP faces of the circle (so the other region's edge there is an arc round it, not the
    circle's steps), that shares a corner with it, or that the circle cuts off from the rest of its region. Returns the
    labels and the circle (None, the labels unchanged, when an eye is missing on a side: rule_breaks says so); the
    circle's centre recorded at the painted eye's rim (rim_depth), in front of the faces' own centre, which sits down
    in a socket and, for an eye looking sideways, nearer the midline: the screen's iris and dome stand there. Only
    distance from the axis cuts the labels (and step 08's masks), so the move changes neither."""
    sizes = sizes or EYE_SIZES
    lab = np.asarray(lab, int)
    left = m.fc[:, 0] < 0
    sides = [(lab == EYES) & left, (lab == EYES) & ~left]
    if not all(s.any() for s in sides) or not all(sizes.values()):
        return lab, None
    flip = np.array([-1.0, 1.0, 1.0])
    (cR, nR, rR), (cL, nL, rL) = (eye_circle(m, s) for s in sides)
    centre, axis, painted = (cR + cL * flip) / 2, nR + nL * flip, (rR + rL) / 2
    axis /= max(float(np.linalg.norm(axis)), 1e-12)
    height = float(np.ptp(m.co[:, 1]))
    fits = [k for k in sizes if sizes[k] * height <= painted]   # snapped down: an eye is never drawn bigger than painted
    size = max(fits, key=sizes.get) if fits else min(sizes, key=sizes.get)
    radius = sizes[size] * height
    out = lab.copy()
    out[out == EYES] = FACE
    band = np.zeros(m.nf, bool)
    gap = EYE_GAP * float(np.sqrt(np.median(m.fa)))
    for (c, n), side, was in (((centre, axis), left, sides[0]), ((centre * flip, axis * flip), ~left, sides[1])):
        d = off_axis(m, c, n)
        seed = int(np.argmin(np.where(was, d, np.inf)))
        disc = grow(m, (d < radius) & side & (lab != NOSE), [seed])
        for _ in range(3):   # no notch of single faces where the circle's line runs along a steep wall
            count = np.array([sum(disc[g] for g in m.fadj[f]) for f in range(m.nf)])
            add = ~disc & side & (lab != NOSE) & (count >= 3)
            if not add.any():
                break
            disc |= add
        out[grow(m, disc, [seed])] = EYES
        band |= side & (d < radius + gap) & (np.linalg.norm(m.fc - c, axis=1) < 3 * radius)
    corners = np.zeros(len(m.co), bool)
    corners[np.concatenate([m.fv[f] for f in np.flatnonzero(out == EYES)])] = True
    ring = (np.array([corners[p].any() for p in m.fv]) | band) & np.isin(out, (BROWS, MUZZLE, CREST, EARS))
    out[ring] = FACE
    moved = np.zeros(len(m.co), bool)   # the corners of every face the circles changed
    moved[np.concatenate([m.fv[f] for f in np.flatnonzero(out != lab)] or [np.zeros(0, int)])] = True
    by_moved = np.array([moved[p].any() for p in m.fv])
    for k in (BROWS, MUZZLE, CREST, EARS):   # a piece the circles cut off (beside what they changed): face
        comp, n = components(m, out == k)
        for side in ((left, ~left) if k in PAIRED else (np.ones(m.nf, bool),)):
            mine = [c for c in range(n) if side[comp == c].mean() > 0.5]
            if len(mine) > 1:
                largest = max(mine, key=lambda c: m.fa[comp == c].sum())
                for c in mine:
                    if c != largest and by_moved[comp == c].any():
                        out[comp == c] = FACE
    depth = (rim_depth(m, sides[0], centre, axis) + rim_depth(m, sides[1], centre * flip, axis * flip)) / 2
    front = centre + depth * axis
    return out, {"size": size, "radius": round(radius, 3), "painted_radius": round(painted, 3),
                 "share_of_height": sizes[size], "centre_R": front.round(4).tolist(), "axis_R": axis.round(5).tolist(),
                 "centre_L": (front * flip).round(4).tolist(), "axis_L": (axis * flip).round(5).tolist()}


ONE_PIECE = (MUZZLE, NOSE)       # Exactly one patch over the whole head
AT_MOST_ONE = (CREST,)           # None (most breeds) or one
PAIRED = (EYES, BROWS, EARS)     # Exactly two, one each side, never one patch across the midline


def rule_breaks(m: Faces, lab: np.ndarray) -> list[str]:
    """What a whole head's regions break of the rules every head keeps: the muzzle and the nose are each exactly one
    patch (joined across edges, not at a corner), the crest at most one; the eyes, the brows and the ears are exactly
    two patches, one on each side of the midline, never one patch running across it. Any patch counts, however small.
    One message a broken rule, naming where (Blender's frame, as the painting shows it: X, -Z, Y of the OBJ, in mm),
    so it can be found and fixed."""
    out = []

    def at(faces: np.ndarray, mirrored: bool = False) -> str:
        c = np.average(m.fc[faces], axis=0, weights=m.fa[faces])
        return f"at X {'±' if mirrored else ''}{abs(c[0]) if mirrored else c[0]:.1f} Y {-c[2]:.1f} Z {c[1]:.1f}"

    def extra(comp: np.ndarray, ids: list[int], mirrored: bool = False) -> str:
        """Every patch but the largest of ids: its share of the region and where it is (the first five)."""
        areas = {c: m.fa[comp == c].sum() for c in ids}
        total = sum(m.fa[comp >= 0]) or 1.0
        order = sorted(ids, key=lambda c: -areas[c])
        more = f"; and {len(order) - 6} more" if len(order) > 6 else ""
        return "; ".join(f"{100 * areas[c] / total:.1f}% {at(np.flatnonzero(comp == c), mirrored)}"
                         for c in order[1:6]) + more

    for k in ONE_PIECE + AT_MOST_ONE:
        comp, n = components(m, lab == k)
        if n == 0 and k in ONE_PIECE:
            out.append(f"{REGIONS[k]}: there is none; paint one")
        elif n > 1:
            out.append(f"{REGIONS[k]} is in {n} separate patches, not one: besides the largest, "
                       f"{extra(comp, list(range(n)))}")
    for k in PAIRED:
        comp, n = components(m, lab == k)
        sides: dict[str, list[int]] = {"X < 0": [], "X > 0": []}
        for c in range(n):
            mine = np.flatnonzero(comp == c)
            if (m.fc[mine, 0] < 0).any() and (m.fc[mine, 0] > 0).any():
                middle = mine[np.abs(m.fc[mine, 0]) <= np.quantile(np.abs(m.fc[mine, 0]), 0.05)]
                out.append(f"{REGIONS[k]}: one patch runs across the midline, joining left and right, {at(middle)}")
            else:
                sides["X < 0" if m.fc[mine, 0].mean() < 0 else "X > 0"].append(c)
        crossed = len(sides["X < 0"]) + len(sides["X > 0"]) < n
        said = {}
        for side, ids in sides.items():
            if len(ids) > 1:
                said[side] = (f"{len(ids)} patches on the {side} side, not one: besides the largest, "
                              f"{extra(comp, ids)}", f"{len(ids)} patches on each side, not one: besides the largest, "
                              f"{extra(comp, ids, mirrored=True)}")
            elif not ids and not crossed:
                said[side] = (f"none on the {side} side; paint one", "none on either side; paint one each side")
        if len(said) == 2 and said["X < 0"][1] == said["X > 0"][1]:   # mirrored, as a head should be: said once
            out.append(f"{REGIONS[k]}: {said['X < 0'][1]}")
        else:
            out.extend(f"{REGIONS[k]}: {one}" for one, _ in said.values())
    return out


def largest(m: Faces, mask: np.ndarray) -> np.ndarray:
    comp, n = components(m, mask)
    if n <= 1:
        return mask
    areas = np.bincount(comp[mask], weights=m.fa[mask], minlength=n)
    return comp == int(np.argmax(areas))


def patches(m: Faces, fine: np.ndarray, merge: float, crease_length: float) -> tuple[np.ndarray, int]:
    """Crease-bounded pieces: a watershed of the concavity from the convex cores, joined across weak boundaries."""
    comp, n = components(m, fine > 0)
    sizes = np.bincount(comp[comp >= 0], minlength=n)
    keep = np.flatnonzero(sizes >= 12)
    pid = watershed(m, {k: np.flatnonzero(comp == c) for k, c in enumerate(keep)}, -fine)
    n = len(keep)
    if n == 0:
        return np.zeros(m.nf, int), 1
    a, b = m.fe[:, 0], m.fe[:, 1]
    cross = (pid[a] != pid[b]) & (pid[a] >= 0) & (pid[b] >= 0)
    h = np.maximum(-fine[a], -fine[b])[cross]
    key = np.minimum(pid[a], pid[b])[cross].astype(np.int64) * n + np.maximum(pid[a], pid[b])[cross]
    order = np.argsort(key, kind="stable")
    key, h = key[order], h[order]
    parent = list(range(n))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    starts = np.flatnonzero(np.r_[True, key[1:] != key[:-1]]) if len(key) else np.zeros(0, int)
    edge = float(np.sqrt(m.fa.mean()))
    for s0, s1 in zip(starts, list(starts[1:]) + [len(key)]):
        strong = float((h[s0:s1] >= merge).sum()) * edge   # length of the boundary that is a crease
        if s1 - s0 < 4 or (np.percentile(h[s0:s1], 65) < merge and strong < crease_length * m.S):
            i, j = find(int(key[s0] // n)), find(int(key[s0] % n))
            parent[max(i, j)] = min(i, j)
    _, relabel = np.unique([find(i) for i in range(n)], return_inverse=True)
    pid = np.where(pid >= 0, relabel[np.maximum(pid, 0)], 0)
    return pid, int(relabel.max()) + 1


def shape(m: Faces, mask: np.ndarray) -> dict:
    a = m.fa[mask]
    c = (m.fc[mask] * a[:, None]).sum(0) / a.sum()
    compact = 0.0
    if mask.sum() >= 6:
        ev = np.sort(np.linalg.eigvalsh(np.cov((m.fc[mask] - c).T, aweights=a)))[::-1]
        compact = float(np.sqrt(max(ev[1], 1e-12) / max(ev[0], 1e-12)))
    n = (m.fn[mask] * a[:, None]).sum(0)
    return {"area": float(a.sum()), "centre": c, "normal": n / max(float(np.linalg.norm(n)), 1e-12), "compact": compact}


def tidy(m: Faces, lab: np.ndarray, min_area: float) -> np.ndarray:
    """Pieces of a region below min_area join the region around them."""
    lab = lab.copy()
    for k in list(range(7)):
        comp, n = components(m, lab == k)
        if n == 0:
            continue
        areas = np.bincount(comp[comp >= 0], weights=m.fa[comp >= 0], minlength=n)
        for c in np.flatnonzero(areas < min_area):
            piece = np.flatnonzero(comp == c)
            around = [lab[g] for f in piece for g in m.fadj[f] if lab[g] != k]
            if around:
                lab[piece] = max(set(around), key=around.count)
    return lab


# ---------------------------------------------------------------- labelling

def erect_ears(centre: np.ndarray, m: Faces, E: np.ndarray, Re: float, th: np.ndarray, fine: np.ndarray,
               features: np.ndarray, p: dict, coarse: np.ndarray | None = None) -> np.ndarray:
    """An erect, semi-erect or rose ear (a semi-erect ear's folded tip and a rose ear's folded-back flap
    are the same thin sheet, and the fold is where it reaches furthest): from its tip, the point behind and above the
    eye furthest from the head's centre, the tip and the thin sheet joined to the thin faces near it are surely ear;
    surely not are what is further from the tip over the surface than the eye is, what is below the eye centre (two
    eye radii lower for a fringed ear, whose fringe hangs), in front of the eyes and not out beyond them, the
    midline, and, where the sheet runs most of the way down the ear, what is further over the surface from it than an
    ear's root reaches: not far in front (a wrinkled forehead's folds are creases too), twice as far behind, where the
    back of the ear runs into the skull with no crease (a thick or furry ear has no such sheet, and only the crease
    bounds it). Between them the ear grows over the concavity to the crease at its root, so a ruff or shaggy coat
    beside it, thin as its strands are, is not taken for ear. A folded ear also takes its thick upright base, where it
    stands out from the head at the coarse scale. A bare drop ear lying flat on the skull (bullmastiff), looked for
    here when the sheets miss it, starts from its fold where the head is widest, hangs below the eye and reaches
    twice as far, the crease round its edge bounding it. A coated drop ear whose breed takes the lobe rule starts the
    same way and takes the lobe of coat hanging outside and behind the eye, thinner than the head beside it; it stays
    off the top of the skull, the skull above and inside the eyes, and the cheek beside the eye. A solid lobe of locks
    (havanese) has no thin sheet to start from, and the shallow grooves between its locks part it before the face is
    kept out: where the breed gives the ear a lead, its flood crosses grooves that much deeper than the face's does."""
    S = m.S
    x, y, z = m.fc.T
    behind = (y > E[1] + 0.5 * Re) & (z < E[2] + Re) & (x < -0.05 * S) & ~features
    if not behind.any():
        return np.zeros(m.nf, bool)
    reach_out = -x[behind] if p["ear_carriage"] == "drop" else np.linalg.norm(m.fc[behind] - centre, axis=1)
    tip = int(np.flatnonzero(behind)[np.argmax(reach_out)])   # a drop ear's fold: where the head is widest
    dt = geodesic(m, [tip], 1.5 * S)
    reach = float(dt[int(np.argmin(np.linalg.norm(m.fc - E, axis=1)))])
    reach = reach if np.isfinite(reach) else 0.6 * S
    if p["ear_carriage"] == "drop":   # a hanging ear can be longer than its fold is far from the eye
        reach *= p["ear_drop_reach"]
    coated = p["ear_carriage"] == "drop" and p["ear_coat"] != "bare"   # a lobe of coat (ear_rule lobe)
    thin = (th < (p["ear_lobe_thin"] if coated else p["thin"])) & (dt < 0.8 * reach)
    near = dt < 0.03 * S   # the tip itself is seldom thin: its rays run along the ear
    if coated:   # a coat lobe hangs outside the eye and behind it
        thin &= (x < E[0] - Re) & (z < E[2])
    seeds = near | grow(m, thin, np.flatnonzero(thin & (dt < 0.1 * S)))
    low = E[1] - (2 * Re if p["ear_coat"] == "fringed" else 0.0)
    if p["ear_carriage"] == "drop":   # a drop ear hangs as far as it likes; the crease round its edge bounds it
        low = -np.inf
    surely_not = ((dt > reach) | (y < low) | ((z > E[2]) & (x > E[0] - 1.5 * Re)) | (x > -0.02 * S)
                  | features) & ~seeds
    if coated:   # nor reaches the top of the skull, or the skull above and inside the eyes, or beside the eye
        surely_not |= ((y > E[1] + 3 * Re) | ((y > E[1] + 1.5 * Re) & (x > E[0]))
                       | (np.linalg.norm(m.fc - E, axis=1) < p["ear_clear"] * Re)) & ~seeds
    if p["ear_carriage"] != "drop" and dt[seeds].max() >= p["ear_sheet"] * reach:   # its root: near the sheet's edge
        front, back = p["ear_root"] * S, p["ear_root_back"] * S
        ds = geodesic(m, np.flatnonzero(seeds), max(front, back))
        ahead = z > m.fc[seeds, 2].mean()
        surely_not |= ((ds > front) & ahead | (ds > back) & ~ahead) & ~seeds
    lead = {EARS: p["ear_lead"]} if coated else None   # a solid lobe split by its locks: the ear crosses the shallow ones
    ws = watershed(m, {EARS: np.flatnonzero(seeds), FACE: np.flatnonzero(surely_not)}, -fine, lead)
    ear = fill_holes(m, largest(m, seeds | (ws == EARS)), 0.2)
    if coarse is not None and p["ear_carriage"] == "folded":
        # a folded ear's fold is a crease of its own, and the upright base below it is thick, not sheet: it is taken
        # where it stands out from the head at the coarse scale, joined to the flap
        ear = fill_holes(m, grow(m, ear | ((coarse > p["ear_bulge"]) & ~surely_not), np.flatnonzero(ear)), 0.2)
    return ear


def from_votes(m_full: Faces, m: Faces, votes: np.ndarray, fine: np.ndarray, sure: float,
               keep: dict[int, np.ndarray] | None = None) -> np.ndarray:
    """The half m's regions from the segmenter's votes on the whole head: each face's votes averaged with its mirror
    image's (a region has no side, and the two views of it are twice the evidence), the faces whose vote for a
    region reaches sure are that region, and the watershed over the concavity gives the rest to the region that
    reaches them over the shallowest crease. keep: regions found otherwise (the rules' eyes and nose, from the
    sockets and the snout's tip), kept as they are; the votes decide such a region only where keep found none."""
    keep = {k: mask for k, mask in (keep or {}).items() if mask.any()}
    kept = np.any(list(keep.values()), axis=0) if keep else np.zeros(m.nf, bool)
    right = np.flatnonzero(m_full.fc[:, 0] >= 0)
    twin = right[_nearest(m_full.fc[right] * [-1, 1, 1], m.fc)]
    both = np.stack([votes[m.index], votes[twin]])
    seen = ~np.isnan(both).all(2)
    v = np.where(seen[..., None], np.nan_to_num(both), 0).sum(0) / np.maximum(seen.sum(0), 1)[:, None]
    markers = {k: np.flatnonzero(mask) for k, mask in keep.items()}
    for k in range(len(REGIONS)):
        f = np.flatnonzero((v[:, k] >= sure) & ~kept)
        if len(f) and k not in keep:
            markers[k] = f
    if not markers:
        return np.full(m.nf, FACE)
    ws = watershed(m, markers, -fine)
    ws = np.where(ws < 0, FACE, ws)
    for k, mask in keep.items():   # the watershed grows a kept region too: it keeps only what was found
        ws[(ws == k) & ~mask] = FACE
    return ws


def label(m_full: Faces, params: dict | None = None, votes: np.ndarray | None = None) -> tuple[np.ndarray, dict]:
    """Every face's region index (into REGIONS) and what was found. votes (faces x REGIONS, NaN where no view shows a
    face), the face-region segmenter's (scripts/heads/head_views.py), replace the rules' regions: a face and its
    mirror image together surely a region where their votes for it reach vote_sure, and the rest grown from those
    over the concavity, so the creases bound them as they bound the rules'; the eyes, the nose and
    the landmarks are still the rules'."""
    p = {**PARAMS, **(params or {})}
    S = m_full.S
    half = m_full.fc[:, 0] < 0
    m = m_full.subset(half)
    idx = m.index
    th = smooth(m, thickness(m_full, idx), 2)
    fine = smooth(m, neighbourhood(m_full, idx, p["fine"] * S)[0], 2)
    coarse_raw, ns = neighbourhood(m_full, idx, p["coarse"] * S, seed=1)
    coarse = smooth(m, coarse_raw, 2)
    total = m.fa.sum()
    x, y, z = m.fc.T
    lo, hi = m_full.fc.min(0), m_full.fc.max(0)
    D = hi[2] - lo[2]
    pid, npatch = patches(m, fine, p["merge"], p["crease_length"])
    mid = smooth(m, neighbourhood(m_full, idx, p["muzzle_scale"] * S, seed=2)[0], 2)   # the shallow creases
    notes: list[str] = []

    # eyes: the deepest local minima of the coarse relief; the roundest bowl that opens forwards
    taken, pits = np.zeros(m.nf, bool), []
    for i in np.argsort(coarse):
        if coarse[i] > -0.12 or len(pits) >= 12:
            break
        if not taken[i]:
            pits.append(int(i))
            taken |= np.linalg.norm(m.fc - m.fc[i], axis=1) < 0.08 * S
    bowls = []
    for i in pits:
        if x[i] > -0.04 * S or z[i] < lo[2] + 0.4 * D or th[i] < 0.12 or ns[i][2] < 0.0:
            continue
        bowl = grow(m, (coarse < 0.5 * coarse[i]) & (np.linalg.norm(m.fc - m.fc[i], axis=1) < 0.15 * S), [i])
        bowls.append((-coarse[i] * shape(m, bowl)["compact"] * (0.4 + 0.6 * float(ns[i][2])), i, bowl))
    if not bowls:
        raise RuntimeError("no eye socket found")

    def eye_at(pit: int, bowl: np.ndarray) -> tuple[np.ndarray, np.ndarray, float]:
        reach = p["eye_reach"] * float(np.sqrt(m.fa[bowl].sum() / np.pi))
        eye = grow(m, (coarse < 0) & (np.linalg.norm(m.fc - m.fc[pit], axis=1) < reach), [pit])
        eye = fill_holes(m, eye, 0.5)
        est = shape(m, eye)
        return eye, est["centre"], float(np.sqrt(est["area"] / np.pi))

    def nose_pad(eye: np.ndarray, E: np.ndarray, Re: float) -> np.ndarray | None:
        """the strongly convex core on the midline below the eyes and in front of them, frontmost first"""
        comp, nc = components(m, (fine > p["nose_core"]) & ~eye)
        best = None
        for k in range(nc):
            piece = comp == k
            a = m.fa[piece].sum() / total
            if not (0.0003 < a < 0.04 and np.abs(x[piece]).min() < 0.01 * S and z[piece].max() > E[2]):
                continue
            st = shape(m, piece)
            if st["normal"][2] < 0.2 or st["centre"][1] > E[1] + 0.5 * Re:
                continue
            score = (z[piece].max() - lo[2]) / D + 0.5 * (st["centre"][1] - lo[1]) / (hi[1] - lo[1])
            if best is None or score > best[0]:
                best = (score, piece)
        return None if best is None else best[1]

    # the eyes are the best bowl with a nose pad below and in front of it (a pocket left between a drop ear and the
    # cheek can be a deeper bowl than the sockets); with none, the best bowl, the nose grown below
    bowls.sort(key=lambda t: -t[0])
    found = None
    for rank, (_, pit, bowl) in enumerate(bowls):
        eye, E, Re = eye_at(pit, bowl)
        pad = nose_pad(eye, E, Re)
        if pad is not None:
            found = (eye, E, Re, pad)
            if rank:
                notes.append(f"eyes: the {rank} deeper bowl(s) have no nose pad below them; the next one has")
            break
    if found is None:
        eye, E, Re = eye_at(*bowls[0][1:])
        pad = None
    else:
        eye, E, Re, pad = found

    # nose: that pad, grown to its rim
    if pad is None:
        notes.append("nose: no convex pad on the midline below the eyes; grown from the frontmost midline point")
        midline = (np.abs(x) < 0.01 * S) & (y < E[1])   # not mid: that is the creases, for the muzzle below
        core = np.zeros(m.nf, bool)
        core[np.flatnonzero(midline)[np.argmax(z[midline])]] = True
    else:
        core = pad
    rn = max(float(np.sqrt(2 * m.fa[core].sum() / np.pi)), 0.01 * S)
    dn = geodesic(m, np.flatnonzero(core), 0.3 * S)
    ring = (dn > 1.5 * rn) & (dn < 1.5 * rn + 0.03 * S)
    nose = (watershed(m, {NOSE: np.flatnonzero(core), FACE: np.flatnonzero(ring)}, -fine) == NOSE) & (dn <= 1.5 * rn)
    nose = fill_holes(m, nose, 0.3) & ~eye
    tip = int(np.flatnonzero(nose)[np.argmax(z[nose])])
    N = m.fc[tip]

    # ears
    comp, nc = components(m, (th < p["thin"]) & ~eye & ~nose)
    marks, strands = np.zeros(m.nf, bool), np.zeros(m.nf, bool)
    for k in range(nc):
        piece = comp == k
        if m.fa[piece].sum() / total < 0.006 or np.abs(x[piece]).min() < 0.05 * S:
            strands |= piece
        else:
            marks |= piece
    for k in range(npatch):
        piece = pid == k
        a = m.fa[piece].sum() / total
        if not (0.006 < a < 0.5) or eye[piece].any() or nose[piece].any():
            continue
        st = shape(m, piece)
        c = st["centre"]
        if np.abs(x[piece]).min() > 0.8 * abs(E[0]) and c[0] < E[0] - Re and y[piece].max() > E[1] - Re and c[2] < E[2]:
            if coarse[piece].mean() > 0.0 or (th[piece] < p["thin"]).mean() > 0.3:
                marks |= piece
    bare_drop = p["ear_carriage"] == "drop" and p["ear_coat"] == "bare"   # coat-covered drop ears: still the old rule
    if p["ear_rule"] == "lobe" and p["ear_carriage"] == "drop" and p["ear_coat"] != "bare":
        ears = erect_ears(m_full.fc.mean(0), m, E, Re, th, fine, eye | nose, p)
    elif p["ear_carriage"] in ("erect", "semi_erect", "rose", "folded"):
        ears = erect_ears(m_full.fc.mean(0), m, E, Re, th, fine, eye | nose, p, coarse)
        if not ears.any():
            notes.append(f"ears: no {p['ear_carriage'].replace('_', '-')} ear found behind and above the eyes")
    elif marks.any():
        # grown over the concavity against what is surely not ear: the top of the skull, the skull between the eyes,
        # everything in front of the eyes, the midline; so the ear stops at the crease at its root, or where it meets
        # the skull
        de = geodesic(m, np.flatnonzero(marks), 0.5 * S)
        skull = ((y > E[1] + 3 * Re) | ((y > E[1] + 1.5 * Re) & (x > E[0])) | ((z > E[2]) & (x > E[0] - 1.5 * Re))
                 | (x > -0.02 * S)) & (de > 0.03 * S)
        if bare_drop:   # nor does a bare drop ear reach the cheek beside the eye
            skull |= np.linalg.norm(m.fc - E, axis=1) < p["ear_clear"] * Re
        ws = watershed(m, {EARS: np.flatnonzero(marks), FACE: np.flatnonzero(skull & ~marks)}, -fine)
        ears = largest(m, marks | (ws == EARS))
        ears = fill_holes(m, ears, 0.2)
    else:
        ears = marks
    if bare_drop and m.fa[ears].sum() / total < p["ear_flat"]:
        # a drop ear lying flat on the skull is neither sheet nor bulge: looked for from its fold, the crease round
        # its edge bounding it
        flat = erect_ears(m_full.fc.mean(0), m, E, Re, th, fine, eye | nose, p)
        if m.fa[flat].sum() > m.fa[ears].sum():
            ears = flat
    if not ears.any():
        notes.append("ears: none found (no thin sheet or protruding patch at the side)")

    # crest
    crest = np.zeros(m.nf, bool)
    top = (y > E[1] + 1.3 * Re) & ~ears
    if p["crest"] and top.any():
        rough = np.sqrt(np.maximum(smooth(m, fine ** 2, 6) - smooth(m, fine, 6) ** 2, 0))
        hairy = smooth(m, (top & ((rough > p["crest_rough"]) | strands)).astype(float), 8) > 0.5
        comp, nc = components(m, hairy)
        for k in range(nc):
            piece = comp == k
            if np.abs(x[piece]).min() < 0.02 * S and m.fa[piece].sum() / total > p["crest_min"]:
                crest |= piece
        for k in range(npatch):
            piece = pid == k
            a = m.fa[piece].sum() / total
            if p["crest_min"] < a < 0.4 and np.abs(x[piece]).min() < 0.01 * S and top[piece].mean() > 0.8 \
                    and coarse[piece].mean() > 0.02:
                crest |= piece & top
        crest = fill_holes(m, crest, 0.3) & top if crest.any() else crest

    # brows
    dE = geodesic(m, np.flatnonzero(eye), 0.2 * S)
    rel = m.fc - E
    up = rel[:, 1] / np.maximum(np.linalg.norm(rel, axis=1), 1e-9)
    brows = (dE > 0) & (dE < p["brow_band"] * Re) & (up > p["brow_up"]) & ~eye

    # muzzle
    level = (np.abs(x) < 0.01 * S) & (np.abs(y - (E[1] - 0.5 * Re)) < 0.02 * S) & (m.fn[:, 2] > 0)
    T = m.fc[np.flatnonzero(level)[np.argmax(z[level])]] if level.any() else np.array([0.0, E[1], E[2]])
    tilt = np.radians(p["muzzle_tilt"])
    muzzle = (((m.fc - T) @ np.array([0.0, -np.sin(tilt), np.cos(tilt)]) > 0) & (x > E[0] - p["muzzle_side"] * Re)
              & (y < T[1] + 0.2 * Re))
    if p["muzzle_crease"] and muzzle.any():
        # the plane's muzzle is surely muzzle but stops short of its sides; grown over the concavity at a scale
        # between the creases and the sockets against what is surely face (the eyes, brows, ears and crest, the head
        # behind the eyes, the forehead above the stop, the cheeks well outside the eyes), it stops at the shallow
        # crease where the snout meets the cheeks, or halfway where the sculpt draws none
        surely_face = (eye | brows | ears | crest | (z < E[2] - p["muzzle_back"] * Re) | (y > T[1] + Re)
                       | (x < E[0] - p["muzzle_out"] * Re)) & ~muzzle & ~nose
        ws = watershed(m, {MUZZLE: np.flatnonzero(muzzle | nose), FACE: np.flatnonzero(surely_face)}, -mid)
        muzzle = largest(m, (ws == MUZZLE) & ~nose | muzzle)

    lab = np.full(m.nf, FACE)
    for k, mask in ((MUZZLE, muzzle), (BROWS, brows), (CREST, crest), (EARS, ears), (EYES, eye), (NOSE, nose)):
        lab[mask] = k
    if votes is not None and p["votes"]:
        rules = {EYES: eye, NOSE: nose}
        unknown = set(p["vote_keep"]) - {REGIONS[k] for k in rules}
        if unknown:
            raise ValueError(f"vote_keep: the rules can keep only {[REGIONS[k] for k in rules]}, not {sorted(unknown)}")
        lab = from_votes(m_full, m, votes, fine, p["vote_sure"],
                         {k: mask for k, mask in rules.items() if REGIONS[k] in p["vote_keep"]})
    lab = tidy(m, lab, p["min_piece"] * total)
    borders = {}
    if p["straighten"]:
        # each region's outline along the mesh's edge loops, inner regions first (quad_borders.py)
        lab, report = quad_borders.straighten(quad_borders.Quads(m.co, m.fv), lab, STRAIGHTEN, BORDERS)
        lab = tidy(m, lab, p["min_piece"] * total)
        for k, r in report.items():
            borders[REGIONS[k]] = r["after"]
            notes += [f"{REGIONS[k]} border: {why}, left as drawn" for why in r["skipped"]]

    out = np.full(m_full.nf, FACE)
    out[idx] = lab
    right = np.flatnonzero(~half)
    mirrored = m_full.fc[right] * [-1, 1, 1]
    out[right] = out[idx[_nearest(m_full.fc[idx], mirrored)]]
    out, circle = round_eyes(m_full, out)   # each eye a circle of one of three sizes
    area = m_full.fa.sum()
    found = {
        "landmarks": {"nose_tip": [0.0, *N[1:].round(3).tolist()],
                      "eye_R": E.round(3).tolist(), "eye_L": (E * [-1, 1, 1]).round(3).tolist(),
                      "stop": [0.0, *T[1:].round(3).tolist()]},
        "eye_radius": round(Re, 3),
        "eye_circle": circle,
        "share": {REGIONS[k]: round(float(m_full.fa[out == k].sum() / area), 4) for k in range(7)},
        "border_excess": borders,
        "notes": notes + [f"rule: {b}" for b in rule_breaks(m_full, out)],
    }
    return out, found


# ---------------------------------------------------------------- Blender

def import_head(path: Path):
    import bpy
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.wm.obj_import(filepath=str(path))
    meshes = [o for o in bpy.context.scene.objects if o.type == 'MESH']
    if not meshes:
        raise RuntimeError(f"no mesh in {path}")
    return max(meshes, key=lambda o: len(o.data.polygons))


def faces_of(obj) -> Faces:
    """The mesh in the OBJ file's frame: the importer turns the object, not the data."""
    me = obj.data
    co = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get("co", co)
    loops = np.empty(len(me.loops), int)
    me.loops.foreach_get("vertex_index", loops)
    start = np.empty(len(me.polygons), int)
    total = np.empty(len(me.polygons), int)
    me.polygons.foreach_get("loop_start", start)
    me.polygons.foreach_get("loop_total", total)
    return Faces(co.reshape(-1, 3), [loops[s:s + t] for s, t in zip(start, total)])


def render(obj, lab: np.ndarray, stem: Path, size: int = 320) -> list[str]:
    import math

    import bpy
    me = obj.data
    attr = me.color_attributes.new("regions", 'FLOAT_COLOR', 'CORNER')
    colours = np.array([COLOURS[k] + (1.0,) for k in range(7)])
    total = np.empty(len(me.polygons), int)
    me.polygons.foreach_get("loop_total", total)
    attr.data.foreach_set("color", colours[np.repeat(lab, total)].ravel())
    me.color_attributes.active_color = attr
    scene = bpy.context.scene
    scene.render.engine = 'BLENDER_WORKBENCH'
    scene.display.shading.light = 'STUDIO'
    scene.display.shading.color_type = 'VERTEX'
    scene.render.resolution_x = scene.render.resolution_y = size
    camera = bpy.data.objects.new("review", bpy.data.cameras.new("review"))
    camera.data.type = 'ORTHO'
    scene.collection.objects.link(camera)
    scene.camera = camera
    extent = float(max(obj.dimensions)) * 1.1
    camera.data.ortho_scale = extent
    d = 3 * extent   # world frame: the importer stood the head up, front -Y, up +Z
    views = {"front": ((0, -d, 0), (math.pi / 2, 0, 0)), "side": ((d, 0, 0), (math.pi / 2, 0, math.pi / 2)),
             "top": ((0, 0, d), (0, 0, 0)),
             "three_quarter": ((0.7 * d, -0.7 * d, 0.3 * d), (math.radians(73), 0, math.radians(45)))}
    written = []
    for name, (location, rotation) in views.items():
        camera.location, camera.rotation_euler = location, rotation
        scene.render.filepath = str(stem.parent / f"{stem.name}__{name}.png")
        bpy.ops.render.render(write_still=True)
        written.append(Path(scene.render.filepath).name)
    return written


def read_votes(path: Path, nf: int) -> np.ndarray:
    """votes.npz as faces x REGIONS: a region the segmenter gave no mask for has no votes (0), not unknown."""
    z = np.load(path)
    share = z["share"]
    if share.shape[0] != nf:
        raise ValueError(f"{path} votes for {share.shape[0]} faces, the head has {nf}")
    out = np.where(np.isnan(share).all(1, keepdims=True), np.nan, 0.0) * np.ones((1, len(REGIONS)))
    for j, name in enumerate(z["regions"]):
        out[:, REGIONS.index(str(name))] = share[:, j]
    return out


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="head_face_regions")
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--head", action="append", default=[], help="BREED=PATH (repeatable)")
    ap.add_argument("--overrides", type=Path, help="JSON {breed: {param: value}}")
    ap.add_argument("--render", action="store_true")
    ap.add_argument("--votes", action="append", default=[],
                    help="BREED=PATH (repeatable): the segmenter's votes.npz for that head")
    ap.add_argument("--given", action="append", default=[],
                    help="BREED (repeatable): render <work>/BREED/BREED__head.obj with the labels already in its "
                         "regions.json (a head taken back in after editing by hand) instead of labelling it")
    args = ap.parse_args(argv)
    overrides = json.loads(args.overrides.read_text()) if args.overrides else {}
    votes = dict(v.partition("=")[::2] for v in args.votes)
    failed = 0
    for breed in args.given:
        folder = args.work / breed
        try:
            regions = json.loads((folder / "regions.json").read_text())
            obj = import_head(folder / f"{breed}__head.obj")
            lab = np.asarray(regions["face_region"], int)
            if len(lab) != len(obj.data.polygons):
                raise ValueError(f"regions.json labels {len(lab)} faces, the OBJ has {len(obj.data.polygons)}")
            regions["renders"] = render(obj, lab, folder / breed)
            (folder / "regions.json").write_text(json.dumps(regions) + "\n")
            result = {k: v for k, v in regions.items() if k not in ("face_region", "source_face")}
        except Exception as exc:
            failed += 1
            result = {"breed_id": breed, "status": "failed", "error": f"render: {type(exc).__name__}: {exc}"}
        print("[regions]", json.dumps(result), flush=True)
    for item in args.head:
        breed, _, path = item.partition("=")
        started = time.monotonic()
        folder = args.work / breed
        folder.mkdir(parents=True, exist_ok=True)
        try:
            obj = import_head(Path(path))
            m = faces_of(obj)
            given = read_votes(Path(votes[breed]), m.nf) if breed in votes else None
            lab, found = label(m, overrides.get(breed), given)
            if given is not None and {**PARAMS, **overrides.get(breed, {})}["votes"]:
                found["votes"] = votes[breed]   # the regions are the segmenter's but those vote_keep names
            result = {"breed_id": breed, "status": "labelled", "regions": list(REGIONS), **found,
                      "params": overrides.get(breed, {}), "faces": m.nf}
            if args.render:
                result["renders"] = render(obj, lab, folder / breed)
            result["seconds"] = round(time.monotonic() - started, 1)
            (folder / "regions.json").write_text(json.dumps({**result, "face_region": lab.tolist()}) + "\n")
        except Exception as exc:   # one head's failure is reported; the next head still runs
            failed += 1
            result = {"breed_id": breed, "status": "failed", "error": f"{type(exc).__name__}: {exc}",
                      "traceback": traceback.format_exc(limit=4), "seconds": round(time.monotonic() - started, 1)}
            (folder / "regions.json").write_text(json.dumps(result) + "\n")
        print("[regions]", json.dumps({k: v for k, v in result.items() if k != "traceback"}), flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    try:
        code = main(argv)
    except SystemExit as exc:
        code = 2 if exc.code not in (0, None) else 0
    sys.exit(code)
