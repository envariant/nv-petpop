"""A breed's vector map (decision 189): its face regions as splines with a fixed number of nodes, in one frame.

From a head's UV layout (step 06) and its face regions:
  - the frame: the symmetry axis vertical (x = 0, midway between the eyes), the eye-line horizontal at y = EYE_Y (both
    eyes' centres on it, the layout turned to put them there), the island of unit area;
  - the island: a superellipse |x / a|^n + |(y - c) / b|^n = 1 on the axis, its height above its centre (bt) and below
    it (bb) apart, fitted to the island's rim and its mirror;
  - every other region: a closed periodic spline through NODES[region] nodes, symmetric across the axis:
      central regions (muzzle, nose, crest) cross the axis at node 0 (the top) and node N / 2 (the bottom), their right
      half the mirror of their left, and their left the average of the two sides;
      paired regions (ears, eyes, brows) are drawn on the left (x < 0) and mirrored to the right, the left the average
      of the left and the mirrored right; node 0 is on an anatomical point, then clockwise: the eye's inner corner,
      the brow's inner end, the corner of the ear's base nearest the eye (an ear's outline in the layout is where it
      joins the head: its front and back both lie inside, the tip in the middle);
  - landmarks inside a region: the ears' tip (the ear's point farthest in 3D from its base), on the left;
  - landmarks on a region's outline, as fractional node numbers: the muzzle's nose_level (its side level with the
    nose) and widest (its side at its widest);
  - the nodes are spaced evenly by arc length from their anchors, so node k of one breed's ear sits about where node
    k of another's does: what is drawn on the nodes (flash lines, colours) carries over from breed to breed;
  - the regions bent with the rim onto the superellipse (rim_warp), so a region near the edge keeps its band of face.
Regions stack in ORDER (later on top).

The structure is fixed (Nishant, 2026-12-10): NODES are the fewest that fit all 129 heads of 2026-12, and a new
breed is held to them. LIMITS are the fit aimed for: a painted border further from its spline than its limit does not
fail the head (Nishant, 2026-12-12, decision 200): the spline stands, simpler than the paint, and the map lists the
border under "loose". Its map complies when the rim bends at most RIM_BEND_LIMIT; a breed that does not comply fails,
and the counts are not raised for it.
"""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, NamedTuple

import numpy as np
from scipy.interpolate import CubicSpline
from scipy.optimize import least_squares
from scipy.spatial import cKDTree

EYE_Y = 0.0
NODES = {"ears": 24, "eyes": 8, "brows": 12, "muzzle": 20, "nose": 6, "crest": 40}
# the most a painted border may lie from its spline (frame units; a quad edge is about 0.0045): about 1.15 times the
# worst of the 129 reference heads; the remap holds within them (brows at 0.022 did not: they sit by the eyes)
LIMITS = {"ears": 0.027, "eyes": 0.017, "brows": 0.017, "muzzle": 0.024, "nose": 0.010, "crest": 0.028}
RIM_BEND_LIMIT = 0.035   # the most a region moves as the rim bends onto the superellipse (worst reference: 0.031)
ISLAND_NODES = 64
CENTRAL = ("muzzle", "nose", "crest")
PAIRED = ("ears", "eyes", "brows")
ORDER = ["crest", "ears", "muzzle", "nose", "eyes", "brows"]   # stacking over the face, bottom first
VERSION = 4   # 2: node 0 of a paired region on an anatomical point, the ears' tips; 3: the muzzle's landmarks;
#              4: a drop ear's tip is its lowest point


class Layout(NamedTuple):
    """A head's UV layout in the map's frame: one row of xy per UV vertex (the OBJ's vt lines), the faces as UV
    indices, each face's region, the region names, and the island's rim (its UV vertices' ids, in order round it)."""
    uv: np.ndarray        # the layout as read (0..1 UV), per vt
    xy: np.ndarray        # the same in the map's frame
    faces: list[list[int]]
    region: np.ndarray
    names: list[str]
    by: dict[str, list[int]]   # faces per region, paired ones split: "earsL", "earsR", ...
    tilt_deg: float
    offset: list[float]
    scale: float
    eye_half_spacing: float
    co: np.ndarray        # each UV vertex's 3D position (the library's frame: Y up, Z to the front)
    ear_carriage: str | None = None   # step 05's ear_carriage: erect, semi_erect, drop, rose, folded


def read_layout(obj: Path) -> tuple[np.ndarray, list[list[int]]]:
    """An OBJ's UVs and each face's UV indices."""
    uv, faces, _ = read_obj(obj)
    return uv, faces


def read_obj(obj: Path) -> tuple[np.ndarray, list[list[int]], np.ndarray]:
    """An OBJ's UVs, each face's UV indices, and each UV's 3D position."""
    co, uv, faces, at = [], [], [], {}
    for ln in obj.read_text().splitlines():
        if ln.startswith("v "):
            co.append(ln.split()[1:4])
        elif ln.startswith("vt "):
            uv.append(ln.split()[1:3])
        elif ln.startswith("f "):
            corners = [a.split("/") for a in ln.split()[1:]]
            faces.append([int(c[1]) - 1 for c in corners])
            for c in corners:
                at[int(c[1]) - 1] = int(c[0]) - 1
    co = np.array(co, float)
    return np.array(uv, float), faces, co[[at.get(i, 0) for i in range(len(uv))]]


def face_areas(xy: np.ndarray, faces: list[list[int]]) -> tuple[np.ndarray, np.ndarray]:
    area, cen = np.zeros(len(faces)), np.zeros((len(faces), 2))
    for k, f in enumerate(faces):
        p = xy[f]
        for j in range(1, len(f) - 1):
            a = 0.5 * abs((p[j, 0] - p[0, 0]) * (p[j + 1, 1] - p[0, 1]) - (p[j, 1] - p[0, 1]) * (p[j + 1, 0] - p[0, 0]))
            area[k] += a
            cen[k] += a * (p[0] + p[j] + p[j + 1]) / 3
        cen[k] /= max(area[k], 1e-30)
    return area, cen


def layout(folder: Path, breed: str) -> Layout:
    """A step 06 head's layout, in the map's frame."""
    uv, faces, co = read_obj(folder / f"{breed}__head.obj")
    reg = json.loads((folder / "regions.json").read_text())
    region, names = np.asarray(reg["face_region"], int), list(reg["regions"])
    if len(region) != len(faces):
        raise ValueError(f"the OBJ has {len(faces)} faces but regions.json labels {len(region)}")
    area, cen = face_areas(uv, faces)
    o = (cen * area[:, None]).sum(0) / area.sum()
    s = float(np.sqrt(area.sum()))
    xy, cen = (uv - o) / s, (cen - o) / s
    by: dict[str, list[int]] = defaultdict(list)
    for k, (r, c) in enumerate(zip(region, cen)):
        nm = names[r]
        by[nm + (("L" if c[0] < 0 else "R") if nm in PAIRED else "")].append(k)
    if not (by.get("eyesL") and by.get("eyesR")):
        raise ValueError("the head has no eye on one side: the frame needs both")
    eL = (cen[by["eyesL"]] * area[by["eyesL"], None]).sum(0) / area[by["eyesL"]].sum()
    eR = (cen[by["eyesR"]] * area[by["eyesR"], None]).sum(0) / area[by["eyesR"]].sum()
    ang = float(np.arctan2(eR[1] - eL[1], eR[0] - eL[0]))
    mid = 0.5 * (eL + eR)
    rot = np.array([[np.cos(-ang), -np.sin(-ang)], [np.sin(-ang), np.cos(-ang)]])
    xy = (xy - mid) @ rot.T + [0, EYE_Y]
    return Layout(uv, xy, faces, region, names, dict(by), float(np.degrees(ang)), (-mid).tolist(), s,
                  float(0.5 * np.linalg.norm(eR - eL)), co, (reg.get("params") or {}).get("ear_carriage"))


def loops(faces: list[list[int]], ks) -> list[list[int]]:
    """The boundary loops of a set of faces, as closed lists of vertex ids (first repeated last)."""
    count: Counter = Counter()
    for k in ks:
        f = faces[k]
        for i in range(len(f)):
            count[tuple(sorted((f[i], f[(i + 1) % len(f)])))] += 1
    edges = [e for e, n in count.items() if n == 1]
    adj = defaultdict(list)
    for a, b in edges:
        adj[a].append(b)
        adj[b].append(a)
    seen, out = set(), []
    for a, b in edges:
        if (a, b) in seen or (b, a) in seen:
            continue
        loop = [a, b]
        seen.add((a, b))
        while loop[-1] != loop[0]:
            nxt = [v for v in adj[loop[-1]] if (loop[-1], v) not in seen and (v, loop[-1]) not in seen]
            if not nxt:
                break
            seen.add((loop[-1], nxt[0]))
            loop.append(nxt[0])
        if loop[-1] == loop[0] and len(loop) > 3:
            out.append(loop)
    return out


def signed_area(p: np.ndarray) -> float:
    return 0.5 * float((p[:-1, 0] * p[1:, 1] - p[1:, 0] * p[:-1, 1]).sum())


def outer_ids(xy: np.ndarray, faces: list[list[int]], ks) -> list[int]:
    """The outer boundary of a set of faces as vertex ids, anticlockwise, first repeated last (the largest loop if the
    set is in pieces; holes, other regions inside it, are not part of it)."""
    ls = loops(faces, ks)
    if not ls:
        raise ValueError("the faces have no boundary")
    loop = max(ls, key=lambda l: abs(signed_area(xy[l])))
    return loop if signed_area(xy[loop]) > 0 else loop[::-1]


def resample(p: np.ndarray, n: int) -> np.ndarray:
    """An open polyline resampled to n points evenly by arc length (ends kept)."""
    d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
    t = np.linspace(0, d[-1], n)
    return np.c_[np.interp(t, d, p[:, 0]), np.interp(t, d, p[:, 1])]


def axis_cuts(p: np.ndarray) -> list[tuple[int, float, float]]:
    """Where a closed polyline crosses x = 0: (index of the segment, fraction along it, y) for each crossing."""
    out = []
    for i in range(len(p) - 1):
        x0, x1 = p[i, 0], p[i + 1, 0]
        if (x0 <= 0 < x1) or (x1 <= 0 < x0):
            t = x0 / (x0 - x1)
            out.append((i, float(t), float(p[i, 1] + t * (p[i + 1, 1] - p[i, 1]))))
    return out


def half_arcs(p: np.ndarray, co: np.ndarray | None = None):
    """A central region's closed outline (anticlockwise, first repeated last) cut at its top and bottom crossings of
    the axis: its left and right arcs, each from the top crossing down to the bottom one, as (points, 3D positions
    or None), the crossings interpolated."""
    cuts = axis_cuts(p)
    if len(cuts) < 2:   # it does not reach the axis: centred on it first
        p = p - [p[:-1, 0].mean(), 0]
        cuts = axis_cuts(p)
    top, bot = max(cuts, key=lambda c: c[2]), min(cuts, key=lambda c: c[2])
    q = p[:-1]
    c3 = None if co is None else co[:-1]
    m = len(q)

    def pt(arr, c):
        return arr[c[0] % m] + c[1] * (arr[(c[0] + 1) % m] - arr[c[0] % m])

    def arc(c0, c1):   # anticlockwise from crossing c0 to crossing c1
        idx = [(c0[0] + 1 + j) % m for j in range((c1[0] - c0[0]) % m)]
        xy_ = np.vstack([pt(q, c0), q[idx], pt(q, c1)])
        return xy_, None if c3 is None else np.vstack([pt(c3, c0), c3[idx], pt(c3, c1)])

    (l, lc), (r, rc) = arc(top, bot), arc(bot, top)   # anticlockwise from the top runs down the left (x < 0)
    return (l, lc), (r[::-1], None if rc is None else rc[::-1])


def central(p: np.ndarray, n: int) -> np.ndarray:
    """A central region's closed outline (anticlockwise, first repeated last) as n symmetric nodes: node 0 at its top
    crossing of the axis, node n / 2 at its bottom one, down the left first; each half the average of the left and
    the mirrored right."""
    if n % 2:
        raise ValueError("a central region needs an even number of nodes")
    (left, _), (right, _) = half_arcs(p)
    h = n // 2 + 1
    half = 0.5 * (resample(left, h) + resample(right, h) * [-1, 1])
    half[0, 0] = half[-1, 0] = 0.0
    return np.vstack([half, (half[1:-1] * [-1, 1])[::-1]])


def arc_fraction(points: np.ndarray, k: float) -> float:
    """How far along a polyline (0 to 1, by arc length) its point k lies (k fractional between points)."""
    d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(points, axis=0), axis=1))]
    return float(np.interp(k, np.arange(len(points)), d) / max(d[-1], 1e-12))


def level_crossing(values: np.ndarray, level: float) -> float | None:
    """Where a sequence first crosses a level, as a fractional index; None if it never does."""
    s = values - level
    for i in range(len(s) - 1):
        if s[i] == 0:
            return float(i)
        if s[i] * s[i + 1] < 0:
            return i + s[i] / (s[i] - s[i + 1])
    return None


def muzzle_landmarks(lay: "Layout", ids: list[int], n: int) -> dict[str, float]:
    """Landmarks on the muzzle's outline, as fractional node numbers on its spline (down its left side, node 0 the
    top of the axis, node n / 2 the bottom): nose_level, the side level with the nose's centre on the face as laid
    out (eye-line level; not its height in 3D, which misses the outline on a long snout pointing down); widest, the
    side at the muzzle's widest (its point furthest from the axis in 3D). Each the average of the left side and the
    mirrored right."""
    out: dict[str, list[float]] = {"nose_level": [], "widest": []}
    nose = lay.xy[sorted({v for k in lay.by.get("nose", []) for v in lay.faces[k]})]
    for P, C in half_arcs(lay.xy[ids], lay.co[ids]):
        if len(nose):
            k = level_crossing(P[:, 1], float(nose[:, 1].mean()))
            if k is not None:
                out["nose_level"].append(arc_fraction(P, k))
        out["widest"].append(arc_fraction(P, float(np.argmax(np.abs(C[:, 0])))))
    return {name: float(np.mean(f)) * n / 2 for name, f in out.items() if f}


def start_key(region: str, xy: np.ndarray, co: np.ndarray, eye: np.ndarray | None = None) -> np.ndarray:
    """Where a paired region's node 0 goes, on the left one (the right one mirrored onto it): the outline point with
    the highest key. Eyes: the inner corner, brows: the inner end (both nearest the axis); ears: the corner of the
    ear's base nearest the eye in 3D (an ear's outline is where it joins the head; nearest the eye is sharper than
    front-most, which slides along a drop ear's upright front edge)."""
    if region == "ears":
        return -np.linalg.norm(co - eye, axis=1)
    return xy[:, 0]


def eye_centre(lay: "Layout", side: str) -> np.ndarray:
    """An eye's centre in 3D (side "L" or "R")."""
    return lay.co[sorted({v for k in lay.by["eyes" + side] for v in lay.faces[k]})].mean(0)


def left_outline(xy: np.ndarray, co: np.ndarray, ids: list[int], mirror: bool) -> tuple[np.ndarray, np.ndarray, list[int]]:
    """One of a pair's outlines (anticlockwise ids, first repeated last) as the left one, clockwise and not closed:
    its points (mirrored onto the left if it is the right one), their 3D positions and their ids."""
    q = ids[:-1]
    if mirror:
        q = q[::-1]   # mirroring turns anticlockwise to clockwise; reversed, it is anticlockwise again
    q = q[::-1]       # clockwise
    return xy[q] * ([-1.0, 1.0] if mirror else [1.0, 1.0]), co[q], q


def paired_start(region: str, P: np.ndarray, C: np.ndarray, eye: np.ndarray | None = None) -> int:
    return int(np.argmax(start_key(region, P, C, eye)))


def paired(region: str, sides: list[tuple], n: int) -> np.ndarray:
    """A pair's outlines, each (points, 3D positions, that side's eye centre) with the points and positions as
    left_outline gives them, as n nodes on the left one from its anatomical start (start_key), clockwise; the left
    the average of the left and the mirrored right."""
    out = []
    for P, C, eye in sides:
        i = paired_start(region, P, C, eye)
        q = np.roll(P, -i, 0)
        out.append(resample(np.vstack([q, q[:1]]), n + 1)[:-1])
    return np.mean(out, axis=0)


def ear_tip(lay: "Layout", ks: list[int], mirror: bool) -> np.ndarray:
    """An ear's tip in the layout (mirrored onto the left for the right ear). A drop ear's is its lowest point in 3D:
    where a hanging ear ends (a long-coated drop ear, a shih tzu's, joins the head down the whole of its outline, so
    the outline's middle is not its root). Any other ear's is its point farthest in 3D from where it joins the head
    (its outline): an erect ear's top, a folded one's turned-over tip. It lies inside the ear's outline, the base."""
    vs = sorted({v for k in ks for v in lay.faces[k]})
    if lay.ear_carriage == "drop":
        tip = vs[int(np.argmin(lay.co[vs, 1]))]
    else:
        base = lay.co[outer_ids(lay.xy, lay.faces, ks)[:-1]].mean(0)
        tip = vs[int(np.argmax(np.linalg.norm(lay.co[vs] - base, axis=1)))]
    return lay.xy[tip] * ([-1.0, 1.0] if mirror else [1.0, 1.0])


def se_size(d: np.ndarray, se: dict[str, float]) -> np.ndarray:
    """A point's size against the island (1 on its rim), d measured from the island's centre (0, c)."""
    d = np.atleast_2d(d)
    b = np.where(d[:, 1] >= 0, se["bt"], se["bb"])
    return (np.abs(d[:, 0] / se["a"]) ** se["n"] + np.abs(d[:, 1] / b) ** se["n"]) ** (1 / se["n"])


def superellipse_fit(rim: np.ndarray) -> dict[str, float]:
    """The island's superellipse on the axis, its heights above and below its centre apart, fitted to the rim and its
    mirror (least squares on the radial distance)."""
    pts = np.vstack([rim, rim * [-1, 1]])

    def res(q):
        se = dict(zip(("a", "bt", "bb", "c", "n"), q))
        d = pts - [0, se["c"]]
        return (se_size(d, se) - 1) * np.hypot(d[:, 0], d[:, 1])

    a0, b0 = np.abs(pts[:, 0]).max(), 0.5 * np.ptp(pts[:, 1])
    m = 0.5 * (pts[:, 1].max() + pts[:, 1].min())
    q = least_squares(res, [a0, b0, b0, m, 2.5], bounds=([0.1, 0.1, 0.1, m - 0.3, 1.5], [3, 3, 3, m + 0.3, 8])).x
    return dict(zip(("a", "bt", "bb", "c", "n"), map(float, q)))


def superellipse(se: dict[str, float], k: int = ISLAND_NODES) -> np.ndarray:
    """k points round the island, the first at its top (on the axis), anticlockwise."""
    t = np.pi / 2 + np.linspace(0, 2 * np.pi, k, endpoint=False)
    c, s = np.cos(t), np.sin(t)
    b = np.where(s >= 0, se["bt"], se["bb"])
    return np.c_[se["a"] * np.sign(c) * np.abs(c) ** (2 / se["n"]), se["c"] + b * np.sign(s) * np.abs(s) ** (2 / se["n"])]


def rim_warp(rim: np.ndarray, se: dict[str, float], bins: int = 180):
    """The bend that takes the head's own rim onto its superellipse, applied inside the island too: along each ray
    from the island's centre a point at radius r goes to r * (1 + (k - 1) * (r / R)^2), R the head's rim on that ray,
    k the superellipse's radius there over R. Symmetric (the rim is taken with its mirror)."""
    c0 = np.array([0.0, se["c"]])
    pts = np.vstack([rim, rim * [-1, 1]]) - c0
    th, r = np.arctan2(pts[:, 1], pts[:, 0]), np.hypot(pts[:, 0], pts[:, 1])
    edges = np.linspace(-np.pi, np.pi, bins + 1)
    mid = 0.5 * (edges[:-1] + edges[1:])
    R = np.full(bins, np.nan)
    b = np.clip(np.digitize(th, edges) - 1, 0, bins - 1)
    for i in range(bins):
        if (b == i).any():
            R[i] = r[b == i].max()
    ok = ~np.isnan(R)
    R = np.interp(mid, mid[ok], R[ok], period=2 * np.pi)
    S = 1.0 / se_size(np.c_[np.cos(mid), np.sin(mid)], se)

    def warp(P):
        d = np.atleast_2d(P) - c0
        t, rr = np.arctan2(d[:, 1], d[:, 0]), np.hypot(d[:, 0], d[:, 1])
        Rh = np.interp(t, mid, R, period=2 * np.pi)
        k = np.interp(t, mid, S, period=2 * np.pi) / Rh
        return c0 + d * (1 + (k - 1) * np.minimum(rr / Rh, 1.0) ** 2)[:, None]

    return warp


def curve(nodes: np.ndarray, per: int = 16) -> np.ndarray:
    """The closed spline through the nodes (periodic cubic, by node index), per points to a span, closed (the first
    point repeated last)."""
    k = len(nodes)
    sp = CubicSpline(np.arange(k + 1), np.vstack([nodes, nodes[:1]]), bc_type="periodic")
    return sp(np.linspace(0, k, k * per + 1))


def deviation(loop: np.ndarray, dense: np.ndarray) -> tuple[float, float]:
    """How far a border lies from a spline: its 95th percentile and the most."""
    d = cKDTree(dense).query(resample(loop, 400))[0]
    return float(np.percentile(d, 95)), float(d.max())


def vector_map(lay: Layout, breed: str) -> dict[str, Any]:
    """The breed's vector map from its layout; "complies" says whether it holds to the fixed structure."""
    xy, faces = lay.xy, lay.faces
    rim = xy[outer_ids(xy, faces, range(len(faces)))[:-1]]
    out: dict[str, Any] = {
        "breed": breed, "version": VERSION, "nodes": NODES,
        "frame": {"tilt_deg": lay.tilt_deg, "eye_offset": lay.offset, "eye_y": EYE_Y,
                  "eye_half_spacing": lay.eye_half_spacing},
        "island": superellipse_fit(rim), "regions": {}, "fit": {}, "order": ORDER}
    out["island_nodes"] = superellipse(out["island"]).tolist()
    border: dict[str, list[np.ndarray]] = {}
    landmarks: dict[str, np.ndarray] = {}
    for r in CENTRAL:
        if lay.by.get(r):
            ids = outer_ids(xy, faces, lay.by[r])
            p = xy[ids]
            border[r] = [p]
            out["regions"][r] = central(p, NODES[r])
            if r == "muzzle":
                out["landmark_nodes"] = {"muzzle": muzzle_landmarks(lay, ids, NODES[r])}
    for r in PAIRED:
        if lay.by.get(r + "L") and lay.by.get(r + "R"):
            sides = [left_outline(xy, lay.co, outer_ids(xy, faces, lay.by[r + s]), s == "R") for s in "LR"]
            border[r] = [xy[outer_ids(xy, faces, lay.by[r + s])] for s in "LR"]
            out["regions"][r] = paired(r, [(P, C, eye_centre(lay, s)) for (P, C, _), s in zip(sides, "LR")], NODES[r])
            if r == "ears":
                landmarks["ears_tip"] = np.mean([ear_tip(lay, lay.by["ears" + s], s == "R") for s in "LR"], axis=0)
    warp = rim_warp(rim, out["island"])
    bent = 0.0
    for r, nd in out["regions"].items():
        wn = warp(nd)
        bent = max(bent, float(np.abs(wn - nd).max()))
        if r in CENTRAL:
            wn[[0, len(wn) // 2], 0] = 0.0
        out["regions"][r] = wn.tolist()
    out["frame"]["rim_bend_most"] = bent
    out["landmarks"] = {k: warp(v)[0].tolist() for k, v in landmarks.items()}
    order = np.argsort(np.arctan2(rim[:, 1] - out["island"]["c"], rim[:, 0]))
    out["fit"]["island"] = deviation(rim[order], superellipse(out["island"], 400))
    for r, ls in border.items():
        dense = curve(np.array(out["regions"][r]))
        if r in PAIRED:
            dense = np.vstack([dense, dense * [-1, 1]])
        out["fit"][r] = max((deviation(warp(l), dense) for l in ls), key=lambda d: d[1])
    # decision 200: a border off its spline by more than its limit is loose, not a breach: the spline stands
    out["loose"] = [f"{r} lies off its spline by {m:.4f} (aimed for {LIMITS[r]})" for r, (_, m) in out["fit"].items()
                    if r in LIMITS and m > LIMITS[r]]
    breaches = []
    if bent > RIM_BEND_LIMIT:
        breaches.append(f"its regions bend {bent:.4f} with the rim onto the superellipse (limit {RIM_BEND_LIMIT})")
    out["complies"], out["breaches"] = not breaches, breaches
    return out


COLOURS = {"face": (222, 218, 205), "crest": (196, 120, 200), "ears": (100, 150, 230), "muzzle": (240, 180, 90),
           "nose": (230, 70, 80), "eyes": (40, 40, 60), "brows": (140, 200, 90)}


def shapes(vm: dict[str, Any]):
    """(region, closed outline) for the island and every region, the pairs' right sides included, bottom first."""
    yield "face", superellipse(vm["island"], 400)
    for r in vm["order"]:
        if r in vm["regions"]:
            dense = curve(np.array(vm["regions"][r]))
            yield r, dense
            if r in PAIRED:
                yield r, dense * [-1, 1]


def pictures(vm: dict[str, Any], lay: Layout, layout_png: Path, map_png: Path, size: int = 900,
             span: float = 1.5) -> None:
    """layout_png: the head's own layout, painted by region, with the splines over it; map_png: the vector map with
    its nodes (node 0 white). The axis and the eye-line on both."""
    from PIL import Image, ImageDraw
    def to(p):
        return [((x + span / 2) / span * size, (span / 2 - y) / span * size) for x, y in p]
    own, img = Image.new("RGB", (size, size), (24, 24, 24)), Image.new("RGB", (size, size), (24, 24, 24))
    do, d = ImageDraw.Draw(own), ImageDraw.Draw(img)
    for f, r in zip(lay.faces, lay.region):
        c = COLOURS.get(lay.names[r], (128, 128, 128))
        do.polygon(to(lay.xy[f]), fill=tuple(int(0.55 * v) for v in c))
    for r, p in shapes(vm):
        do.line(to(p), fill=COLOURS[r], width=2)
        d.polygon(to(p), fill=COLOURS[r])
    for r, nd in vm["regions"].items():
        nd = np.array(nd)
        for side in ([1, 1], [-1, 1]) if r in PAIRED else ([1, 1],):
            for i, (x, y) in enumerate(to(nd * side)):
                rr = 5 if i == 0 else 2.5
                d.ellipse([x - rr, y - rr, x + rr, y + rr], fill=(255, 255, 255) if i == 0 else (20, 20, 20))
    y = to([(0, vm["frame"]["eye_y"])])[0][1]
    for dr in (do, d):
        dr.line([(size / 2, 0), (size / 2, size)], fill=(90, 90, 90))
        dr.line([(0, y), (size, y)], fill=(90, 90, 90))
    if not vm["complies"]:
        d.text((8, 8), "DOES NOT COMPLY", fill=(255, 110, 110))
    elif vm.get("loose"):
        d.text((8, 8), "LOOSE: " + ", ".join(x.split(" ")[0] for x in vm["loose"]), fill=(255, 200, 90))
    own.save(layout_png)
    img.save(map_png)


def overlay(vm: dict[str, Any], texture, path: Path, ext: float, margin: float, size: int = 900) -> None:
    """The remapped texture with the map's outlines over it (cyan) and the eye-line (magenta)."""
    from PIL import ImageDraw
    im = texture.convert("RGB").resize((size, size))
    d = ImageDraw.Draw(im)
    def to(p):
        return [((0.5 + x / (2 * ext) * (1 - 2 * margin)) * size,
                 (0.5 - y / (2 * ext) * (1 - 2 * margin)) * size) for x, y in p]
    for _, p in shapes(vm):
        d.line(to(p), fill=(0, 230, 230), width=1)
    y = to([(0, vm["frame"]["eye_y"])])[0][1]
    d.line([(0, y), (size, y)], fill=(230, 0, 230))
    im.save(path)
