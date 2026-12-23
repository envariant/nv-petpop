"""Every breed's body as a few primitives, its proportions measured from its traced side view.

    .venv/bin/python scripts/breeds/body_primitives.py fit      # data/breeds/dog_body_proportions.json
    .venv/bin/python scripts/breeds/body_primitives.py check    # each fit over the silhouette it was measured on
    .venv/bin/python scripts/breeds/body_primitives.py sheets   # contact sheets of the primitives, to one scale

The body's length to its height, its chest's depth and its tail's kind come from the breed's standard
(data/breeds/dog_body_research.json): photographs overstate the length (coat, three-quarter poses) and hide the elbow.
The silhouettes (data/breeds/dog_side_profiles.json, traced from photographs) are measurements, not pictures: from
each, in units of the height at the withers H, the body's length from rump to forechest, the croup's height, the
brisket's (the chest's lowest point) and the loin's (the tuck-up), the legs' thickness, how far the hind feet stand
behind the rump (the angulation), where the nose is carried, and the tail's angle, length and thickness. A breed
without a usable photograph takes the median of the breeds measured with its torso type and leg length (the breed
presets in data/breeds/dog.json and dog_breeds_anatomical.json), else of all.

The primitives: trunk and neck one shape, by the breed's torso type (dog_breeds_anatomical.json): a rounded
triangle (bowed sides, arcs at the corners) for the deep-chested wedge, the standard and the compact, its rear corner
the rump, its lower front corner the brisket and its upper front corner drawn out into the neck, ending under the back
of the head; a rounded oblong, with a fourth corner under the rump, for the heavy barrel, the fluffy and the long and
low. The hind leg a second rounded triangle, its top the thigh from the buttock to the stifle, its point the foot, its
back bowed through the hock and set back by the angulation; the fore leg an oblong from the elbow down. Each leg is
stretched from its top to stand on the ground: photographs a little off the side make the measures that place them
uncertain, and a foot is not left in the air. The head mesh (data/breeds/dog_head_profiles.json) at the researched
length (dog_head_scale.json) times head_seen, how much bigger the head looks than its skull (coat, ears), its nose where the breed carries it; a tail of the breed's kind (bob, curled, sickle,
plume, sabre, whip, otter) at its measured angle and length.
"""
from __future__ import annotations

import json
import math
import statistics
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "data/breeds/dog_body_proportions.json"
SHEETS = REPO / "var/imports/breed-profiles/sheets"
PPC = 4.0                                  # raster pixels per cm, for measuring

data = lambda name: json.loads((REPO / "data/breeds" / name).read_text())


# ---------------------------------------------------------------- measuring a silhouette

def raster(outline: list) -> np.ndarray:
    """The outline filled, rows from the ground up (row r is y = r / PPC cm), columns from x = 0."""
    xs, ys = [p[0] for p in outline], [p[1] for p in outline]
    w, h = int(max(xs) * PPC) + 4, int(max(ys) * PPC) + 4
    im = Image.new("L", (w, h), 0)
    ImageDraw.Draw(im).polygon([(x * PPC, h - 1 - y * PPC) for x, y in outline], fill=255)
    return np.asarray(im)[::-1] > 127


def runs(line: np.ndarray) -> list[tuple[int, int]]:
    """The filled runs of a row or column, as (start, end) inclusive."""
    d = np.diff(np.concatenate([[0], line.astype(int), [0]]))
    return list(zip(np.nonzero(d == 1)[0], np.nonzero(d == -1)[0] - 1))


def disk(radius: int) -> np.ndarray:
    y, x = np.ogrid[-radius:radius + 1, -radius:radius + 1]
    return x * x + y * y <= radius * radius


def measure(outline: list, H: float) -> dict | None:
    """The body's proportions, in units of H, from a silhouette facing right with the ground at y = 0.

    The legs and the tail are opened away first (a disk 7% of H across: anything thinner goes), leaving the torso,
    neck and head, on which the torso is measured; the tail is the thin part left behind the rump."""
    from scipy.ndimage import binary_opening, label
    m = raster(outline)
    rows, cols = m.shape
    u = lambda px: px / PPC / H                                  # pixels to units of H
    body = binary_opening(m, structure=disk(max(1, int(0.07 * H * PPC))))
    lab, n = label(body)
    if n == 0:
        return None
    body = lab == (1 + int(np.bincount(lab.ravel())[1:].argmax()))
    filled = np.nonzero(body.any(0))[0]
    under = np.array([np.nonzero(body[:, c])[0].min() if body[:, c].any() else rows for c in range(cols)])
    topl = np.array([np.nonzero(body[:, c])[0].max() if body[:, c].any() else -1 for c in range(cols)])
    rump_c = int(filled.min())
    # The forechest: the front-most torso column below the neck (under 0.6 H).
    low = body[: int(0.6 * H * PPC)]
    chest_c = int(np.nonzero(low.any(0))[0].max()) if low.any() else int(filled.max())
    L = u(chest_c - rump_c)
    if L < 0.5:
        return None
    at = lambda f: int(rump_c + f * (chest_c - rump_c))
    brisket = u(min(under[at(f)] for f in np.linspace(0.6, 0.95, 15)))
    loin = u(float(np.median([under[at(f)] for f in np.linspace(0.25, 0.45, 9)])))
    croup = u(topl[at(0.1)])
    withers = u(topl[at(0.75)])

    foot_runs = runs(m[int(0.12 * H * PPC)])
    feet = [b - a + 1 for a, b in foot_runs]
    leg_w = u(statistics.median(feet)) if feet else 0.1
    # The feet: the front-most and the rear-most at a foot's height, against the forechest and the rump; the forechest
    # against the front of the forearm, at 0.3 H.
    fore_foot = u((foot_runs[-1][0] + foot_runs[-1][1]) / 2 - chest_c) if len(foot_runs) >= 2 else None
    hind_foot = u((foot_runs[0][0] + foot_runs[0][1]) / 2 - rump_c) if len(foot_runs) >= 2 else None
    arm = runs(m[int(0.3 * H * PPC)])
    forechest = u(chest_c - arm[-1][1]) if len(arm) >= 2 else None
    ground = np.nonzero(m[: int(0.3 * H * PPC)].any(0))[0]
    hind_back = u(rump_c - ground.min()) if len(ground) else 0.0

    upper = [(x / H, y / H) for x, y in outline if y > 0.45 * max(p[1] for p in outline)]
    nose = max(upper, key=lambda p: p[0])

    # The tail: what the opening took away behind the rump and above the hocks, the part that touches the rump.
    thin = m & ~body
    thin[: int(0.3 * H * PPC)] = False
    thin[:, rump_c + int(0.06 * H * PPC):] = False
    lab, n = label(thin)
    tail = None
    root = np.array([rump_c, topl[at(0.05)] * 0.97])
    best = None
    for k in range(1, n + 1):
        ys, xs = np.nonzero(lab == k)
        if xs.min() < rump_c and np.hypot(xs - root[0], ys - root[1]).min() < 0.15 * H * PPC:
            if best is None or len(xs) > len(best[0]):
                best = (xs, ys)
    if best is not None:
        xs, ys = best
        d = np.hypot(xs - root[0], ys - root[1])
        far = int(d.argmax())
        length = u(d[far])
        if length > 0.1:
            tail = {"angle": round(float(math.degrees(math.atan2(ys[far] - root[1], root[0] - xs[far]))), 1),
                    "length": round(float(length), 3),
                    "thickness": round(float(u(len(xs)) / PPC / H / length), 3)}
    r3 = lambda v: round(float(v), 3)
    return {"body_length": r3(L), "croup": r3(croup), "withers": r3(withers), "brisket": r3(brisket),
            "loin": r3(loin), "leg_width": r3(leg_w), "hind_angulation": r3(hind_back),
            "nose": [r3(nose[0] - u(chest_c)), r3(nose[1])], "nose_cm": [nose[0] * H, nose[1] * H], "tail": tail,
            "fore_foot": None if fore_foot is None else r3(fore_foot),
            "hind_foot": None if hind_foot is None else r3(hind_foot),
            "forechest": None if forechest is None else r3(forechest)}


def head_tilt(outline: list, nose: tuple, head: dict, cm_per_unit: float) -> float | None:
    """How far the head is carried nose up (degrees), from the photograph: the head mesh's outline, its nose tip on
    the silhouette's, turned until it covers the silhouette best (the overlap over the union, in a window round the
    head)."""
    from PIL import Image, ImageDraw
    sil = raster(outline)
    tz, ty = head["nose_tip"]
    pts = np.array(head["outline"] + [q for e in head["ears"] for q in e], float)
    rel = (pts - [tz, ty]) * cm_per_unit
    cand = {}
    for t in range(-40, 41, 2):
        a = math.radians(t)
        rot = rel @ np.array([[math.cos(a), math.sin(a)], [-math.sin(a), math.cos(a)]])
        cand[t] = (rot + nose) * PPC
    allp = np.vstack(list(cand.values()))
    x0, y0 = np.floor(allp.min(0)).astype(int) - 2
    x1, y1 = np.ceil(allp.max(0)).astype(int) + 2
    x0, y0 = max(x0, 0), max(y0, 0)
    x1, y1 = min(x1, sil.shape[1]), min(y1, sil.shape[0])
    if x1 - x0 < 4 or y1 - y0 < 4:
        return None
    win = sil[y0:y1, x0:x1]
    best, score = None, -1.0
    for t, poly in cand.items():
        im = Image.new("1", (x1 - x0, y1 - y0), 0)
        ImageDraw.Draw(im).polygon([(x - x0, y - y0) for x, y in poly], fill=1)
        hm = np.array(im, bool)
        iou = (hm & win).sum() / max((hm | win).sum(), 1)
        if iou > score:
            best, score = t, iou
    return float(best)


# ---------------------------------------------------------------- the proportions of every breed

# What a measurement may be, in units of H; outside it, the photograph is not trusted for it.
PLAUSIBLE = {"body_length": (0.85, 2.4), "brisket": (0.1, 0.62), "loin": (0.15, 0.7), "leg_width": (0.05, 0.22),
             "hind_angulation": (-0.05, 0.3), "nose_dx": (0.0, 0.65), "nose_y": (0.85, 1.5),
             "tail_angle": (-110.0, 110.0), "tail_length": (0.12, 0.75),
             "fore_foot": (-0.5, 0.12), "hind_foot": (-0.45, 0.3), "forechest": (-0.05, 0.35), "head_tilt": (-24.0, 24.0)}
# The structure the presets give, where nothing better is known (H units).
BRISKET = {"short": 0.2, "medium": 0.45, "long": 0.52}
TUCK = {"deep_lean": 0.17, "standard": 0.08, "compact": 0.06, "broad_heavy": 0.04, "fluffy_round": 0.04,
        "long_low": 0.03}
TAIL = {  # kind (dog_body_research.json): default angle (degrees above the horizontal, pointing back), length, thickness
    "bob": (20.0, 0.12, 0.1), "curled": (70.0, 0.4, 0.09), "sickle": (40.0, 0.5, 0.07),
    "plume": (10.0, 0.5, 0.14), "sabre": (-55.0, 0.5, 0.07), "whip": (-70.0, 0.6, 0.04),
    "otter": (-20.0, 0.5, 0.1)}
WITHERS_TO_TAIL = 0.15     # withers-to-tail-set falls short of point of shoulder to point of buttock by about this


def tail_kind(preset: dict) -> str:
    t, curl = preset["tail"]["type"], preset["tail"].get("curl")
    if t == "bob":
        return "bob"
    if t == "curled" or curl == "tight":
        return "curled"
    if curl == "slight":
        return "sickle"
    return {"plume": "plume", "long_thin": "whip"}.get(t, "sabre")


def standard_length(r: dict) -> float | None:
    """The standard's body length to height, point of shoulder to point of buttock."""
    v = r.get("body_length_to_height")
    if v is None:
        return None
    frm = (r.get("measured_from") or "").lower()
    return v + WITHERS_TO_TAIL if "withers" in frm and "tail" in frm else v


def groups(bid: str) -> tuple[str, str]:
    p = data_cache["breeds"][bid]["preset"]
    torso = data_cache["anat"].get(bid, {}).get("part_types", {}).get("torso", "standard")
    return torso, p["body"]["leg_length"]


data_cache: dict = {}


def fit() -> dict:
    """Every breed's proportions: measured where its photograph is usable, blended half and half with the median of
    its group (torso type and leg length, else all breeds); the group's median, or the presets', where not."""
    data_cache["breeds"] = {b["id"]: b for b in data("dog.json")["breeds"]}
    data_cache["anat"] = {b["id"]: b for b in data("dog_breeds_anatomical.json")["breeds"]}
    scale = data("dog_head_scale.json")["breeds"]
    profiles = data("dog_side_profiles.json")["breeds"]
    research = {r["breed_id"]: r for r in data("dog_body_research.json")["breeds"]}
    std = {b: standard_length(r) for b, r in research.items() if standard_length(r) is not None}
    raw = {}
    for bid, p in profiles.items():
        mm = measure(p["outline"], p["height_cm"])
        if not mm:
            continue
        flat = {k: mm[k] for k in ("body_length", "brisket", "loin", "leg_width", "hind_angulation", "fore_foot",
                                    "hind_foot", "forechest")}
        flat["nose_dx"], flat["nose_y"] = mm["nose"]
        h = data("dog_head_profiles.json")["breeds"][bid]
        flat["head_tilt"] = head_tilt(p["outline"], mm["nose_cm"], h, scale[bid]["head_cm"]["length"] * 1.1 / h["length"])
        if mm["tail"]:
            flat["tail_angle"], flat["tail_length"] = mm["tail"]["angle"], mm["tail"]["length"]
        raw[bid] = {k: v for k, v in flat.items() if v is not None and PLAUSIBLE[k][0] <= v <= PLAUSIBLE[k][1]}

    def median(key: str, members) -> float | None:
        vals = [raw[b][key] for b in members if b in raw and key in raw[b]]
        return statistics.median(vals) if len(vals) >= 3 else None

    # How much bigger the head looks than its skull: the photographed head (its box where the detector was sure, ears
    # and coat and all) over the head mesh at the researched skull length, ears included. Coat, ears and soft tissue
    # make the visible head of a fluffy or long-coated breed far bigger than its skull. A breed without a sure box
    # takes the median of its coat length's (short about 1.0, medium 1.1, long 1.3), never below its skull.
    heads = data("dog_head_profiles.json")["breeds"]
    seen = {}
    for bid, p in profiles.items():
        if "head_box" not in p:
            continue
        x0, y0, x1, y1 = p["head_box"]
        h = heads[bid]
        k = scale[bid]["head_cm"]["length"] / h["length"]
        pts = np.array(h["outline"] + [q for e in h["ears"] for q in e])
        seen[bid] = math.sqrt((x1 - x0) * (y1 - y0) / (np.ptp(pts[:, 0]) * k * np.ptp(pts[:, 1]) * k))

    out = {}
    for bid in sorted(scale):
        torso, legs = groups(bid)
        preset = data_cache["breeds"][bid]["preset"]
        same = [b for b in raw if groups(b) == (torso, legs)]
        kin = [b for b in raw if groups(b)[0] == torso]
        prior = {}
        for key in PLAUSIBLE:
            for members in (same, kin, list(raw)):
                v = median(key, members)
                if v is not None:
                    prior[key] = v
                    break
        prior["brisket"] = (prior.get("brisket", BRISKET[legs]) + BRISKET[legs]) / 2
        mine = raw.get(bid, {})
        blend = lambda k: (mine[k] + prior[k]) / 2 if k in mine else prior[k]
        r = research.get(bid, {})
        # The body's length from the standard; else the median of its group's standards (photographs overstate it).
        if bid in std:
            body_length, length_from = std[bid], "standard (interpreted)" if r.get("interpreted") else "standard"
        else:
            body_length = next((statistics.median(v) for v in (
                [std[b] for b in std if groups(b) == (torso, legs)], [std[b] for b in std if groups(b)[0] == torso],
                list(std.values())) if len(v) >= 3))
            length_from = "group"
        kind = r.get("tail_kind") if r.get("tail_kind") in TAIL else tail_kind(preset)
        ta, tl, tt = TAIL[kind]
        if kind in ("plume", "sabre", "whip", "sickle", "otter") and "tail_angle" in mine:
            ta = (mine["tail_angle"] + ta) / 2
        if "tail_length" in mine and kind != "bob":
            tl = (mine["tail_length"] + tl) / 2
        # The brisket's height from the standard's chest depth; else its leg group's standards; else the presets.
        # (Photographs do not show it: coats and poses hide the elbow.)
        if r.get("chest_depth_to_height"):
            brisket = 1 - r["chest_depth_to_height"]
        else:
            kin_b = [1 - research[b]["chest_depth_to_height"] for b in research
                     if research[b].get("chest_depth_to_height") and groups(b)[1] == legs]
            brisket = statistics.median(kin_b) if len(kin_b) >= 3 else BRISKET[legs]
        loin = max(brisket + TUCK.get(torso, 0.08), min(blend("loin"), brisket + 0.3))
        coat = preset["coat"]["length"]
        kin_seen = [seen[b] for b in seen if data_cache["breeds"][b]["preset"]["coat"]["length"] == coat]
        prior_seen = max(1.0, statistics.median(kin_seen) if len(kin_seen) >= 3 else statistics.median(seen.values()))
        head_seen = min(1.7, max(0.85, (seen[bid] + prior_seen) / 2)) if bid in seen else prior_seen
        r3 = lambda v: round(float(v), 3)
        out[bid] = {
            "measured": bid in raw, "photo": profiles.get(bid, {}).get("photo") and profiles[bid]["source"]["page"],
            "height_cm": scale[bid]["inputs"]["height_cm"], "torso": torso, "legs": legs,
            "build": preset["body"]["build"],
            "body_length": r3(body_length), "body_length_from": length_from, "croup": 0.97, "withers": 1.0,
            "brisket": r3(brisket), "loin": r3(loin), "leg_width": r3(blend("leg_width")),
            "hind_angulation": r3(blend("hind_angulation")),
            "nose": [r3(blend("nose_dx")), r3(blend("nose_y"))],
            "tail": {"kind": kind, "angle": r3(ta), "length": r3(tl), "thickness": tt},
            "ears": preset["ears"],
            "fore_foot": r3(blend("fore_foot")), "hind_foot": r3(blend("hind_foot")), "forechest": r3(blend("forechest")),
            "head_tilt": round(blend("head_tilt"), 1),
            "head_seen": r3(head_seen), "head_seen_from": "photograph" if bid in seen else "group"}
    return out


# ---------------------------------------------------------------- the primitives

def catmull(points: list, n: int = 12, closed: bool = True) -> list:
    """A smooth curve through the points (centripetal Catmull-Rom)."""
    P = [np.array(p, float) for p in points]
    if closed:
        P = [P[-1]] + P + [P[0], P[1]]
    else:
        P = [2 * P[0] - P[1]] + P + [2 * P[-1] - P[-2]]
    out = []
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
        t0 = 0.0
        t1 = t0 + max(np.linalg.norm(p1 - p0), 1e-6) ** 0.5
        t2 = t1 + max(np.linalg.norm(p2 - p1), 1e-6) ** 0.5
        t3 = t2 + max(np.linalg.norm(p3 - p2), 1e-6) ** 0.5
        for t in np.linspace(t1, t2, n, endpoint=False):
            a1 = (t1 - t) / (t1 - t0) * p0 + (t - t0) / (t1 - t0) * p1
            a2 = (t2 - t) / (t2 - t1) * p1 + (t - t1) / (t2 - t1) * p2
            a3 = (t3 - t) / (t3 - t2) * p2 + (t - t2) / (t3 - t2) * p3
            b1 = (t2 - t) / (t2 - t0) * a1 + (t - t0) / (t2 - t0) * a2
            b2 = (t3 - t) / (t3 - t1) * a2 + (t - t1) / (t3 - t1) * a3
            out.append(tuple((t2 - t) / (t2 - t1) * b1 + (t - t1) / (t2 - t1) * b2))
    if not closed:
        out.append(tuple(P[-2]))
    return out


def limb(a, b, w0: float, w1: float) -> list:
    """A tapered limb from a (w0 wide) to b (w1 wide), its ends rounded."""
    (x0, y0), (x1, y1) = a, b
    ang = math.atan2(y1 - y0, x1 - x0)
    half = [ang + math.pi / 2 - math.pi * i / 8 for i in range(9)]
    pts = [(x1 + w1 / 2 * math.cos(t), y1 + w1 / 2 * math.sin(t)) for t in half]
    pts += [(x0 + w0 / 2 * math.cos(t + math.pi), y0 + w0 / 2 * math.sin(t + math.pi)) for t in half]
    return pts


def sweep(points: list, w0: float, w1: float) -> list:
    """A band along a smooth curve through the points, w0 wide at the first, w1 at the last, its tip rounded."""
    c = catmull(points, n=10, closed=False)
    left, right = [], []
    for i, (x, y) in enumerate(c):
        j0, j1 = max(0, i - 1), min(len(c) - 1, i + 1)
        dx, dy = c[j1][0] - c[j0][0], c[j1][1] - c[j0][1]
        n = math.hypot(dx, dy) or 1.0
        w = (w0 + (w1 - w0) * i / (len(c) - 1)) / 2
        left.append((x - dy / n * w, y + dx / n * w))
        right.append((x + dy / n * w, y - dx / n * w))
    return left + right[::-1]


def bezier(p0, p1, p2, n: int = 16) -> list:
    """A quadratic Bezier from p0 to p2 that passes through p1 at its middle."""
    c = (2 * p1[0] - (p0[0] + p2[0]) / 2, 2 * p1[1] - (p0[1] + p2[1]) / 2)
    return [((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * c[0] + t * t * p2[0],
             (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * c[1] + t * t * p2[1]) for t in np.linspace(0, 1, n)]


def rounded_polygon(corners: list, through: list, radius: list, n: int = 12) -> list:
    """A triangle or oblong with bowed sides and rounded corners: side i runs from corner i to corner i + 1 through the point
    through[i]; corner i is rounded off as an arc of about radius[i], tangent to both sides (a cubic Bezier between the
    points where it leaves them)."""
    m = len(corners)
    sides = [np.array(bezier(corners[i], through[i], corners[(i + 1) % m], 64)) for i in range(m)]
    arc = [np.r_[0, np.cumsum(np.hypot(*np.diff(sd, axis=0).T))] for sd in sides]
    t_at = []
    for j in range(m):                                      # corner j: the end of side j - 1, the start of side j
        sin_, sout = sides[j - 1], sides[j]
        u, v = sin_[-4] - sin_[-1], sout[3] - sout[0]
        theta = math.acos(float(np.clip(u @ v / np.linalg.norm(u) / np.linalg.norm(v), -1, 1)))
        t_at.append(min(radius[j] / math.tan(theta / 2), 0.45 * arc[j - 1][-1], 0.45 * arc[j][-1]))

    def at(i: int, s: float) -> tuple[np.ndarray, np.ndarray]:
        """The point on side i at arc length s, and the unit direction along it there."""
        k = int(np.clip(np.searchsorted(arc[i], s), 1, len(arc[i]) - 1))
        d = sides[i][k] - sides[i][k - 1]
        return sides[i][k - 1] + d * (s - arc[i][k - 1]) / max(arc[i][k] - arc[i][k - 1], 1e-9), d / np.linalg.norm(d)

    pts = []
    for i in range(m):
        j = (i + 1) % m
        sel = sides[i][(arc[i] > t_at[i]) & (arc[i] < arc[i][-1] - t_at[j])]
        pts += [tuple(p) for p in sel]
        p0, d0 = at(i, arc[i][-1] - t_at[j])
        p3, d3 = at(j, t_at[j])
        turn = math.acos(float(np.clip(d0 @ d3, -1, 1)))
        h = 4 / 3 * math.tan(turn / 4) * float(np.linalg.norm(p3 - p0)) / (2 * max(math.sin(turn / 2), 1e-6))
        p1, p2 = p0 + d0 * h, p3 - d3 * h
        pts += [tuple((1 - t) ** 3 * p0 + 3 * (1 - t) ** 2 * t * p1 + 3 * (1 - t) * t * t * p2 + t ** 3 * p3)
                for t in np.linspace(0, 1, n)]
    return pts


def grounded(poly: list) -> list:
    """A leg stretched down from its top until its lowest point stands on the ground: whatever the measurements, a
    foot is not left in the air."""
    top, low = max(y for _, y in poly), min(y for _, y in poly)
    k = top / max(top - low, 1e-6)
    return [(x, top - (top - y) * k) for x, y in poly]


def trunk(torso: str, L: float, cr: float, wi: float, br: float, lo: float, poll: tuple, hd: float) -> list:
    """Trunk and neck in one primitive, by the breed's torso type: a rounded triangle for the deep-chested, standard
    and compact (rump, the neck drawn out from the upper front corner to under the back of the head, brisket); a
    rounded oblong for the heavy, the fluffy and the long-and-low, a fourth corner under the rump. Each side bows
    through a point: the back (level to the withers, then the crest), the throat to the point of shoulder, the
    underline (tucked up to the loin, or level, or full), and on an oblong the rump."""
    back = (0.45 * L, (cr + wi) / 2 - 0.02)
    shoulder = (1.0 * L, br + 0.6 * (wi - br))
    if torso == "deep_lean":            # a wedge: deep at the chest, tucked up hard under a small rump
        return rounded_polygon([(-0.03, cr - 0.06), poll, (0.88 * L, br - 0.04)],
                               [back, shoulder, (0.45 * L, br + 0.8 * (lo - br))], [0.03, 0.25 * hd, 0.1])
    if torso == "compact":              # short and round-cornered, a little tuck
        return rounded_polygon([(-0.05, cr - 0.12), poll, (0.93 * L, br - 0.03)],
                               [(0.45 * L, (cr + wi) / 2), shoulder, (0.45 * L, br + 0.45 * (lo - br))],
                               [0.08, 0.35 * hd, 0.16])
    if torso in ("broad_heavy", "fluffy_round", "long_low"):
        r = {"broad_heavy": (0.1, 0.4, 0.15, 0.15, 0.3, -0.06, 1.02),
             "fluffy_round": (0.2, 0.45, 0.22, 0.2, -0.15, -0.1, 1.0),
             "long_low": (0.08, 0.3, 0.1, 0.1, 0.25, -0.07, 1.0)}[torso]
        rump_r, neck_r, brisket_r, under_r, belly, bulge, fwd = r
        rump, brisket, under = (-0.04, cr - 0.03), (0.95 * L, br - 0.04), (0.06 * L, lo - 0.04)
        return rounded_polygon(
            [rump, poll, brisket, under],
            [back, (fwd * L, shoulder[1]), (0.5 * L, br + belly * (lo - br)), (bulge, (cr + lo) / 2)],
            [rump_r, neck_r * hd, brisket_r, under_r])
    return rounded_polygon([(-0.05, cr - 0.1), poll, (0.95 * L, br - 0.03)],     # standard
                           [back, shoulder, (0.42 * L, br + 0.55 * (lo - br))], [0.04, 0.3 * hd, 0.12])


def shapes(bid: str, fitted: dict, heads: dict, scale: dict) -> list[tuple[str, list]]:
    """The breed's side view as (part, polygon in cm) pairs, back to front: facing right, the ground at y = 0, the
    rump at x = 0. Parts: far (the far legs), body, head, ear, dark (nose and eye)."""
    f = fitted[bid]
    H, L = f["height_cm"], f["body_length"]
    br, lo, cr, wi = f["brisket"], f["loin"], f["croup"], f["withers"]
    lw, ha = f["leg_width"], f["hind_angulation"]
    S = lambda pts: [(x * H, y * H) for x, y in pts]
    out: list[tuple[str, list]] = []
    stocky = {"stocky": 1.25, "standard": 1.0, "slim": 0.85}[f["build"]]
    lw = lw * stocky

    # Tail, from the croup.
    t = f["tail"]
    root = (0.03, cr - 0.04)
    ang, tl, tt = math.radians(t["angle"]), t["length"], t["thickness"]
    if t["kind"] == "curled":                  # a ring over the back
        r = tl * 0.4
        c = (root[0] + r * 0.4, root[1] + r * 1.05)
        pts = [root] + [(c[0] + r * math.cos(a), c[1] + r * math.sin(a))
                        for a in np.linspace(math.pi * 1.25, math.pi * -0.15, 8)]
        out.append(("body", S(sweep(pts, tt, tt * 0.45))))
    elif t["kind"] == "bob":
        out.append(("body", S(limb(root, (root[0] - tl * math.cos(ang), root[1] + tl * math.sin(ang)), tt, tt * 0.8))))
    else:
        tip = (root[0] - tl * math.cos(ang), root[1] + tl * math.sin(ang))
        bend = 0.25 if t["kind"] in ("sickle", "plume") else -0.12
        mid = ((root[0] + tip[0]) / 2 - bend * tl * math.sin(ang) * 0.5, (root[1] + tip[1]) / 2 + bend * tl * 0.5)
        w_tip = tt * {"plume": 0.8, "otter": 0.3}.get(t["kind"], 0.35)
        out.append(("body", S(sweep([root, mid, tip], tt, w_tip))))

    # The legs: the fore leg an oblong from the elbow to the ground; the hind leg a rounded triangle, its top the
    # thigh from the buttock to the stifle, its point the foot, its back bowed through the hock. Far ones first,
    # set a little back.
    hock_h = max(min(0.32, max(0.08, 0.3 * br / 0.45)), lw * 0.6)
    behind = min(max(ha, 0.0), 0.25) * 0.6                     # the hock behind the buttock, by the angulation

    def fore(dx: float) -> list:
        return [grounded(limb((0.83 * L + dx, br + 0.15), (0.85 * L + dx, lw * 0.75), lw * 1.5, lw * 1.2))]

    def hind(dx: float) -> list:
        buttock = (-0.03 + dx, lo + 0.65 * (cr - lo))
        hip_y = (cr + lo) / 2 + 0.04
        stifle = (0.17 * L + 0.07 + dx, hock_h + 0.4 * (hip_y - hock_h))
        foot = (-behind + 0.04 + dx, -0.03)
        return [grounded(rounded_polygon(
            [buttock, stifle, foot],
            through=[(0.1 * L + dx, hip_y + 0.03),                                  # over the hip
                     ((stifle[0] + foot[0]) / 2 - lw * 0.15, (stifle[1] + foot[1]) / 2),  # the shank, hollow
                     (-behind - lw * 0.1 + dx, hock_h + 0.05)],                    # the hock
            radius=[0.1, 0.06, lw * 0.55]))]

    for poly in fore(-0.1 * L) + hind(0.06 * L):
        out.append(("far", S(poly)))

    # The head: its mesh at the researched length, its nose where the breed carries it.
    h, sc = heads[bid], scale[bid]
    k = sc["head_cm"]["length"] * f.get("head_seen", 1.0) / h["length"] / H   # mesh units to H, as the head looks
    nose = (L + f["nose"][0], f["nose"][1])
    tz, ty = h["nose_tip"]
    place = lambda poly: [(nose[0] + (z - tz) * k, nose[1] + (y - ty) * k) for z, y in poly]
    hd = h["depth"] * k
    back = nose[0] - (tz - h["back"]) * k
    eye_y = nose[1] + (h["eye"]["centre"][1] - ty) * k

    # Trunk and neck in one primitive, by torso type, the neck ending under the back of the head, which covers it.
    poll = (back + 0.22 * (nose[0] - back), eye_y - 0.12 * hd)
    body = trunk(f["torso"], L, cr, wi, br, lo, poll, hd)
    out.append(("body", S(body)))
    for poly in hind(0.0) + fore(0.0):
        out.append(("body", S(poly)))
    out.append(("head", S(place(h["outline"]))))
    out += [("ear", S(place(e))) for e in h["ears"]]
    out += [("dark", S(place(n))) for n in h["nose"]]
    (cz, cy), r = h["eye"]["centre"], h["eye"]["radius"]
    ec = place([(cz, cy)])[0]
    out.append(("dark", S([(ec[0] + r * k * math.cos(a), ec[1] + r * k * math.sin(a))
                           for a in np.linspace(0, 2 * math.pi, 20, endpoint=False)])))
    return out


def main() -> None:
    step = sys.argv[1] if len(sys.argv) > 1 else "measure"
    if step == "fit":
        doc = {"version": "body-proportions-1",
               "about": "Every breed's side-view body, in units of its height at the withers (scripts/breeds/"
                        "body_primitives.py): measured from its traced photograph where usable (measured: true), "
                        "blended with its group's median; else its group's median and the presets'.",
               "breeds": fit()}
        OUT.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
        print(OUT, sum(b["measured"] for b in doc["breeds"].values()), "measured of", len(doc["breeds"]))
        return
    if step == "sheets":
        from primitive_sheets import sheets
        sheets()
        return
    if step == "check":
        from primitive_sheets import check
        check()
        return
    if step == "pdf":
        from primitive_sheets import review_pdf
        review_pdf()
        return
    profiles = data("dog_side_profiles.json")["breeds"]
    for bid, p in sorted(profiles.items()):
        d = measure(p["outline"], p["height_cm"])
        if d is None:
            print(bid, None)
            continue
        t = d["tail"] or {}
        print(f"{bid:26s} L {d['body_length']:.2f} cr {d['croup']:.2f} wi {d['withers']:.2f} br {d['brisket']:.2f} "
              f"lo {d['loin']:.2f} lw {d['leg_width']:.2f} ha {d['hind_angulation']:+.2f} nose {d['nose']} "
              f"tail {t.get('angle')} {t.get('length')} {t.get('thickness')}")


if __name__ == "__main__":
    main()
