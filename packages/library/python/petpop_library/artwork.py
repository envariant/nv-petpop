"""Artwork drawn from a head's vector map (decisions 189 to 196): the reference the kiosk's copy follows bit for bit.

A head's vector map (step 07) gives its regions as closed splines with a fixed number of nodes, node k the same place
on every breed, in the map's frame (the eyes' midpoint at the origin, y up, the island about unit area). An artwork
(data/artwork/<name>.json) is a colouring option for one region (`colours`): features placed by the map's anchors,
with numbers that may follow a size slider. The kiosk draws the customer's artwork from the map, the artwork and the
size, and the print draws it again from the same composition: packages/scene/src/artwork.ts is this module line for
line, and both give the same mask bytes. So everything here uses only + - * / and sqrt (both exactly rounded in
IEEE doubles, in Python and in JavaScript), in the same order: splines solved by hand, a circle from a rotation by
literal constants, no library curve, trigonometry or powers; numpy only element by element.

Features, in order, each adding to the mask or cutting from it ("op": "cut"):
    region  a region's own shape, its outline moved out (in, if negative) by "grow" along its normals; pairs both sides
    band    a stroke through anchors (a natural spline through them), "width" one number or one per anchor
    shape   a closed shape through anchors (a periodic spline)
    disc    a disc round "at", "radius" times the anchor region's size
    outline closed splines through literal points of the map ("rings": the outline first, then its holes), its outline
            moved out by "grow" and its holes in by as much: a breed's own coat, vectorised from its texture (step 08)
"when": a feature is drawn only while the marking it names is on, at that marking's size (a breed's region override,
own_<region>, switching its objects in each coat layer); otherwise at the artwork's own size.
"within": a region keeps a feature inside it (both of a pair); "mirror": true adds a feature's mirror across the axis;
"optional": true leaves out a feature on a region the breed lacks, which otherwise fails the breed. Everything is kept
inside the island. An anchor is [region, node] or [region, node, out] (a fractional node lies on the spline between
two; "R" after the node takes the mirror; out is along the outward normal, times the region's size, the square root
of its node polygon's area); a landmark names a point (["ears", "tip"]) or a node on an outline (["muzzle",
"nose_level+1", 0.2]). Any of a feature's numbers (grow, width, radius, an anchor's out) may be {"min": a, "max": b}:
a + size * (b - a), size from 0 to 1 (the artwork's "size" gives its default).

The mask: the UV square at `px` texels a side (row 0 at v = 1), each texel the share of its SUB x SUB sub-samples
inside, 0 to 255; map coordinates reach UVs as step 07 lays them out, 0.5 + p / (2 EXT) * (1 - 2 MARGIN).
"""
from __future__ import annotations

import json
import math
import re
from typing import Any

import numpy as np

EXT = 0.74                 # the map's half-width that fills the UV square (uv_remap.EXT)
MARGIN = 16 / 2048         # the UV square's margin (uv_remap.MARGIN)
SUB = 4                    # sub-samples a texel side
PER = 16                   # points a spline span
CIRCLE = 64                # points round a disc
COS, SIN = 0.9951847266721969, 0.0980171403295606   # cos and sin of 2 pi / 64, as literals
KINDS = ("region", "band", "shape", "disc", "outline")
PAIRED = ("ears", "eyes", "brows")
LANDMARKS = {("ears", "tip"): "ears_tip"}   # points inside a region; those on an outline are the map's landmark_nodes
Ring = list[tuple[float, float]]


# ---------------------------------------------------------------------------------------------------- splines
def _cyclic_second(y: list[float]) -> list[float]:
    """Second derivatives of the periodic cubic spline through y at knots 0, 1, ..., n - 1 (and back to 0):
    m[i-1] + 4 m[i] + m[i+1] = 6 (y[i+1] - 2 y[i] + y[i-1]), solved by Sherman-Morrison over the Thomas algorithm."""
    n = len(y)
    if n < 3:
        return [0.0] * n
    d = [6.0 * (y[(i + 1) % n] - 2.0 * y[i] + y[(i - 1) % n]) for i in range(n)]
    gamma = -4.0
    diag = [4.0] * n
    diag[0] = 4.0 - gamma
    diag[n - 1] = 4.0 - 1.0 / gamma

    def thomas(rhs: list[float]) -> list[float]:
        c = [0.0] * n
        x = [0.0] * n
        c[0] = 1.0 / diag[0]
        x[0] = rhs[0] / diag[0]
        for i in range(1, n):
            den = diag[i] - c[i - 1]
            c[i] = 1.0 / den
            x[i] = (rhs[i] - x[i - 1]) / den
        for i in range(n - 2, -1, -1):
            x[i] = x[i] - c[i] * x[i + 1]
        return x

    u = [0.0] * n
    u[0] = gamma
    u[n - 1] = 1.0
    xs = thomas(d)
    zs = thomas(u)
    fac = (xs[0] + xs[n - 1] / gamma) / (1.0 + zs[0] + zs[n - 1] / gamma)
    return [xs[i] - fac * zs[i] for i in range(n)]


class Closed:
    """The periodic cubic spline through a closed polygon's nodes, by node index."""

    def __init__(self, nodes: list[tuple[float, float]]):
        self.p = [(float(x), float(y)) for x, y in nodes]
        self.n = len(self.p)
        self.mx = _cyclic_second([p[0] for p in self.p])
        self.my = _cyclic_second([p[1] for p in self.p])

    def at(self, t: float) -> tuple[float, float, float, float]:
        """(x, y, dx/dt, dy/dt) at node t (fractional between nodes, any real: it wraps)."""
        n = self.n
        t = t - math.floor(t / n) * n
        i = int(math.floor(t))
        if i >= n:
            i = n - 1
        u = t - i
        j = (i + 1) % n
        a = 1.0 - u
        out = []
        for k, m in ((0, self.mx), (1, self.my)):
            y0, y1, m0, m1 = self.p[i][k], self.p[j][k], m[i], m[j]
            out.append(a * y0 + u * y1 + ((a * a * a - a) * m0 + (u * u * u - u) * m1) / 6.0)
        for k, m in ((0, self.mx), (1, self.my)):
            y0, y1, m0, m1 = self.p[i][k], self.p[j][k], m[i], m[j]
            out.append(y1 - y0 + ((1.0 - 3.0 * a * a) * m0 + (3.0 * u * u - 1.0) * m1) / 6.0)
        return out[0], out[1], out[2], out[3]

    def ring(self, per: int = PER) -> Ring:
        return [self.at(k / per)[:2] for k in range(self.n * per)]


def signed_area(ring: Ring) -> float:
    s = 0.0
    n = len(ring)
    for i in range(n):
        x0, y0 = ring[i]
        x1, y1 = ring[(i + 1) % n]
        s += x0 * y1 - x1 * y0
    return 0.5 * s


def _unit(dx: float, dy: float) -> tuple[float, float]:
    d = math.sqrt(dx * dx + dy * dy)
    if d < 1e-12:
        d = 1e-12
    return dx / d, dy / d


def outward(spline: Closed, t: float) -> tuple[float, float, float, float]:
    """(x, y, nx, ny): the point at node t and the unit normal pointing out of the shape."""
    x, y, dx, dy = spline.at(t)
    tx, ty = _unit(dx, dy)
    if signed_area(spline.p) < 0:   # clockwise: out is to the left of the way round
        return x, y, -ty, tx
    return x, y, ty, -tx


def _natural(knots: list[float], y: list[float]) -> list[float]:
    """Second derivatives of the natural cubic spline through y at the knots (ends zero), by the Thomas algorithm."""
    n = len(y)
    m = [0.0] * n
    if n < 3:
        return m
    a = [0.0] * n
    b = [0.0] * n
    c = [0.0] * n
    d = [0.0] * n
    for i in range(1, n - 1):
        h0 = knots[i] - knots[i - 1]
        h1 = knots[i + 1] - knots[i]
        a[i] = h0
        b[i] = 2.0 * (h0 + h1)
        c[i] = h1
        d[i] = 6.0 * ((y[i + 1] - y[i]) / h1 - (y[i] - y[i - 1]) / h0)
    cp = [0.0] * n
    dp = [0.0] * n
    for i in range(1, n - 1):
        den = b[i] - a[i] * cp[i - 1]
        cp[i] = c[i] / den
        dp[i] = (d[i] - a[i] * dp[i - 1]) / den
    for i in range(n - 2, 0, -1):
        m[i] = dp[i] - cp[i] * m[i + 1]
    return m


def open_curve(points: list[tuple[float, float]], per: int = 24) -> Ring:
    """A smooth open curve through the points: a natural cubic spline by chord length, per points a span."""
    n = len(points)
    if n == 2:
        (x0, y0), (x1, y1) = points
        return [(x0 + (x1 - x0) * (k / (per - 1)), y0 + (y1 - y0) * (k / (per - 1))) for k in range(per)]
    knots = [0.0]
    for i in range(1, n):
        dx, dy = points[i][0] - points[i - 1][0], points[i][1] - points[i - 1][1]
        knots.append(knots[-1] + math.sqrt(dx * dx + dy * dy))
    mx = _natural(knots, [p[0] for p in points])
    my = _natural(knots, [p[1] for p in points])
    total = per * (n - 1)
    out = []
    i = 0
    for k in range(total + 1):
        s = knots[n - 1] * (k / total)
        while i < n - 2 and s > knots[i + 1]:
            i += 1
        h = knots[i + 1] - knots[i]
        u = (s - knots[i]) / h
        a = 1.0 - u
        xy = []
        for p, m in ((0, mx), (1, my)):
            xy.append(a * points[i][p] + u * points[i + 1][p] + ((a * a * a - a) * m[i] + (u * u * u - u) * m[i + 1]) * (h * h) / 6.0)
        out.append((xy[0], xy[1]))
    return out


# ---------------------------------------------------------------------------------------------------- anchors
def sized(v: Any, size: float) -> Any:
    """A number, or {"min": a, "max": b} at this size; lists element by element."""
    if isinstance(v, dict):
        return float(v["min"]) + size * (float(v["max"]) - float(v["min"]))
    if isinstance(v, list):
        return [sized(x, size) for x in v]
    return float(v)


def nodes_of(vm: dict[str, Any], region: str) -> list[tuple[float, float]]:
    if region == "island":
        return [tuple(p) for p in vm["island_nodes"]]
    if region not in vm["regions"]:
        raise KeyError(f"no {region} in {vm.get('breed', 'this')} map")
    return [tuple(p) for p in vm["regions"][region]]


def size_of(vm: dict[str, Any], region: str) -> float:
    """A region's size: the square root of its node polygon's area (one side of a pair)."""
    return math.sqrt(abs(signed_area(nodes_of(vm, region))))


def landmark_node(vm: dict[str, Any], region: str, name: str) -> float:
    """A landmark on a region's outline as its fractional node: "nose_level", "nose_level+1.5", "nose_level-1"."""
    m = re.fullmatch(r"\s*([a-z_]+)\s*(?:([+-])\s*([0-9.]+))?\s*", name)
    marks = vm["landmark_nodes"][region]
    if not m or m.group(1) not in marks:
        raise ValueError(f"no landmark {name!r} on {region}; there are {sorted(marks)}")
    k = float(marks[m.group(1)])
    if m.group(2):
        k = k + float(m.group(3)) * (1.0 if m.group(2) == "+" else -1.0)
    return k


def anchor(vm: dict[str, Any], a: list, size: float = 0.5) -> tuple[float, float]:
    """An anchor's place in the map's frame."""
    if not isinstance(a, (list, tuple)) or len(a) < 2:
        raise ValueError(f"an anchor is [region, node] or [region, node, out], not {a!r}")
    region, node, rest = a[0], a[1], list(a[2:])
    side = 1.0
    if rest and rest[0] in ("L", "R"):
        side = -1.0 if rest.pop(0) == "R" else 1.0
    if len(rest) > 1:
        raise ValueError(f"an anchor is [region, node] or [region, node, out], not {a!r}")
    if isinstance(node, str) and region in (vm.get("landmark_nodes") or {}):
        node = landmark_node(vm, region, node)
    elif isinstance(node, str) and LANDMARKS.get((region, node)) is None and region not in vm["regions"]:
        raise KeyError(f"no {region} in {vm.get('breed', 'this')} map")
    if isinstance(node, str):
        key = LANDMARKS.get((region, node))
        if key is None:
            raise ValueError(f"no landmark {node!r} on {region}; there are {sorted(LANDMARKS)}")
        if rest:
            raise ValueError(f"a landmark has no outward direction: {a!r}")
        if key not in (vm.get("landmarks") or {}):
            raise KeyError(f"no {region} in {vm.get('breed', 'this')} map")
        x, y = vm["landmarks"][key]
        return float(x) * side, float(y)
    x, y, nx, ny = outward(Closed(nodes_of(vm, region)), float(node))
    out = sized(rest[0], size) if rest else 0.0
    s = size_of(vm, region)
    return (x + out * s * nx) * side, y + out * s * ny


# ---------------------------------------------------------------------------------------------------- features
def grown(spline: Closed, g: float, per: int = PER) -> Ring:
    """The closed spline's outline moved out by g along its normals (in, if negative)."""
    out = []
    for k in range(spline.n * per):
        x, y, nx, ny = outward(spline, k / per)
        out.append((x + g * nx, y + g * ny))
    return out


def band(points: list[tuple[float, float]], width: Any) -> Ring:
    """A stroke round the open curve through the points, its width given at each point (or one for all)."""
    c = open_curve(points)
    w = [float(width)] * len(points) if not isinstance(width, list) else [float(x) for x in width]
    if len(w) != len(points):
        raise ValueError(f"a band's width is one number or one per anchor ({len(points)}), not {len(w)}")
    d = [0.0]
    for i in range(1, len(points)):
        dx, dy = points[i][0] - points[i - 1][0], points[i][1] - points[i - 1][1]
        d.append(d[-1] + math.sqrt(dx * dx + dy * dy))
    s = [0.0]
    for i in range(1, len(c)):
        dx, dy = c[i][0] - c[i - 1][0], c[i][1] - c[i - 1][1]
        s.append(s[-1] + math.sqrt(dx * dx + dy * dy))
    left, right = [], []
    j = 0
    for i in range(len(c)):
        at = s[i] / s[-1] * d[-1]   # where this point falls between the anchors, by arc length
        while j < len(d) - 2 and at > d[j + 1]:
            j += 1
        f = (at - d[j]) / (d[j + 1] - d[j])
        if f < 0.0:
            f = 0.0
        if f > 1.0:
            f = 1.0
        half = (w[j] + f * (w[j + 1] - w[j])) / 2.0
        a, b = (i - 1 if i > 0 else 0), (i + 1 if i < len(c) - 1 else i)
        tx, ty = _unit(c[b][0] - c[a][0], c[b][1] - c[a][1])
        left.append((c[i][0] - ty * half, c[i][1] + tx * half))
        right.append((c[i][0] + ty * half, c[i][1] - tx * half))
    return left + right[::-1]


def circle(cx: float, cy: float, r: float) -> Ring:
    out = []
    x, y = 1.0, 0.0
    for _ in range(CIRCLE):
        out.append((cx + r * x, cy + r * y))
        x, y = x * COS - y * SIN, x * SIN + y * COS
    return out


def mirrored(rings: list[Ring]) -> list[Ring]:
    return [[(-x, y) for x, y in ring[::-1]] for ring in rings]


def region_rings(vm: dict[str, Any], region: str, g: float = 0.0) -> list[Ring]:
    """A region's outline (both of a pair), grown by g."""
    ring = grown(Closed(nodes_of(vm, region)), g)
    return [ring] + (mirrored([ring]) if region in PAIRED else [])


def outline_rings(rings: list, g: float) -> list[Ring]:
    """An outline (ring 0, turned anticlockwise) and its holes (clockwise), the outline grown by g, the holes by -g."""
    out = []
    for i, r in enumerate(rings):
        pts = [(float(x), float(y)) for x, y in r]
        if len(pts) < 3:
            raise ValueError(f"an outline's ring needs 3 points or more, not {len(pts)}")
        if (signed_area(pts) > 0.0) != (i == 0):
            pts = pts[::-1]
        out.append(grown(Closed(pts), g if i == 0 else -g) if g != 0.0 else Closed(pts).ring())
    return out


def feature_rings(vm: dict[str, Any], f: dict[str, Any], size: float = 0.5) -> list[Ring]:
    kind = f.get("kind")
    if kind not in KINDS:
        raise ValueError(f"a feature's kind is one of {', '.join(KINDS)}, not {kind!r}")
    if kind == "outline":
        rings = outline_rings(f["rings"], sized(f.get("grow", 0.0), size))
    elif kind == "region":
        if f["region"] not in vm["regions"]:
            raise KeyError(f"no {f['region']} in {vm.get('breed', 'this')} map")
        rings = region_rings(vm, f["region"], sized(f.get("grow", 0.0), size))
    elif kind == "disc":
        cx, cy = anchor(vm, f["at"], size)
        rings = [circle(cx, cy, sized(f["radius"], size) * size_of(vm, f["at"][0]))]
    else:
        pts = [anchor(vm, a, size) for a in f["through"]]
        if kind == "band":
            rings = [band(pts, sized(f.get("width", 0.03), size))]
        else:
            rings = [Closed(pts).ring() if len(pts) >= 3 else pts]
    if f.get("mirror"):
        rings = rings + mirrored(rings)
    return rings


# ---------------------------------------------------------------------------------------------------- the mask
def fill(rings: list[Ring], px: int, sub: int = SUB) -> np.ndarray:
    """(px * sub, px * sub) bool: the sub-samples inside the rings (nonzero winding), row 0 at v = 1. A sub-sample is
    at its centre; a crossing x = x0 + (y - y0) * (x1 - x0) / (y1 - y0), the crossings of a row sorted by x, then by
    direction; a span [xa, xb) covers the samples whose centre is in it."""
    n = px * sub
    scale = (1.0 - 2.0 * MARGIN) / (2.0 * EXT) * n
    x0s, y0s, x1s, y1s = [], [], [], []
    for ring in rings:
        m = len(ring)
        for i in range(m):
            ax, ay = ring[i]
            bx, by = ring[(i + 1) % m]
            x0s.append(0.5 * n + ax * scale)
            y0s.append(0.5 * n - ay * scale)
            x1s.append(0.5 * n + bx * scale)
            y1s.append(0.5 * n - by * scale)
    out = np.zeros((n, n), bool)
    if not x0s:
        return out
    X0, Y0, X1, Y1 = (np.array(v, np.float64) for v in (x0s, y0s, x1s, y1s))
    up = Y1 > Y0
    lo = np.where(up, Y0, Y1)
    hi = np.where(up, Y1, Y0)
    first = np.maximum(np.ceil(lo - 0.5), 0).astype(np.int64)
    last = np.minimum(np.ceil(hi - 0.5) - 1, n - 1).astype(np.int64)   # rows whose centre y is in [lo, hi)
    keep = (Y1 != Y0) & (last >= first)
    rows: dict[int, list[tuple[float, int]]] = {}
    for e in np.flatnonzero(keep):
        r = np.arange(first[e], last[e] + 1)
        yc = r + 0.5
        xs = X0[e] + (yc - Y0[e]) * (X1[e] - X0[e]) / (Y1[e] - Y0[e])
        w = 1 if up[e] else -1
        for rr, xx in zip(r.tolist(), xs.tolist()):
            rows.setdefault(rr, []).append((xx, w))
    for r, cs in rows.items():
        cs.sort()
        wind = 0
        for k in range(len(cs) - 1):
            wind += cs[k][1]
            if wind != 0:
                a = max(int(math.ceil(cs[k][0] - 0.5)), 0)
                b = min(int(math.ceil(cs[k + 1][0] - 0.5)), n)
                if b > a:
                    out[r, a:b] = True
    return out


def coverage(bits: np.ndarray, sub: int = SUB) -> np.ndarray:
    """(px, px) uint8: each texel's share of sub-samples inside, (count * 255 + sub^2 / 2) // sub^2."""
    n = bits.shape[0] // sub
    count = bits.reshape(n, sub, n, sub).sum(axis=(1, 3), dtype=np.int64)
    return ((count * 255 + (sub * sub) // 2) // (sub * sub)).astype(np.uint8)


def default_size(art: dict[str, Any]) -> float:
    return float((art.get("size") or {}).get("default", 0.5))


def _clamp(size: float | None, default: float) -> float:
    return default if size is None else min(max(float(size), 0.0), 1.0)


def bits(vm: dict[str, Any], art: dict[str, Any], px: int, size: float | None = None,
         on: list[str] | None = None, sizes: dict[str, float] | None = None) -> np.ndarray:
    """The artwork's sub-samples, its features added and cut in order, each "within" its region, inside the island.
    `on`: the markings on (a feature "when" one of them is drawn; None: every feature); `sizes`: their sizes."""
    own = _clamp(size, default_size(art))
    out = np.zeros((px * SUB, px * SUB), bool)
    for f in art["features"]:
        when = f.get("when")
        if when is not None and on is not None and when not in on:
            continue
        fsize = _clamp((sizes or {}).get(when), 0.5) if when is not None else own
        try:
            m = fill(feature_rings(vm, f, fsize), px)
        except KeyError:
            if not f.get("optional"):   # on a region the breed lacks
                raise
            continue
        if f.get("within"):
            m &= fill(region_rings(vm, f["within"]), px)
        out = (out & ~m) if f.get("op") == "cut" else (out | m)
    return out & fill([Closed(nodes_of(vm, "island")).ring()], px)


def mask(vm: dict[str, Any], art: dict[str, Any], px: int = 1024, size: float | None = None,
         on: list[str] | None = None, sizes: dict[str, float] | None = None) -> np.ndarray:
    """(px, px) uint8: the artwork on this head at this size (row 0 at v = 1), with these markings on."""
    return coverage(bits(vm, art, px, size, on, sizes))


# ---------------------------------------------------------------------------------------------------- releases
MASK_PX = 1024   # a kit mask's size; a kit's artwork is drawn at the size of the tile it paints (decision 203)
MAP_KEYS = ("breed", "version", "regions", "island_nodes", "landmarks", "landmark_nodes", "artworks")
COAT = ("coat_b", "coat_c", "coat_d")   # a breed's own coat layers (decision 197), painted in this order over colour A
OWN = "own_"                           # own_<region>: a breed's own artwork for a region, a switch that paints nothing
EYE = "eye"                            # a head's eyes, its own artwork: their circles traced into its map (decision 205)
NOSE = "nose"                          # its nose, its own artwork: its painted faces' outline as a spline (decision 206)
FEATURES = (EYE, NOSE)                 # the head's own artworks that are not its coat: outlines, never switched


def is_switch(name: str | None) -> bool:
    """A marking that only switches a breed's own artwork for a region on (own_<region>, decision 197)."""
    return bool(name) and name.startswith(OWN)


def paint_order(names: list[str | None]) -> list[str]:
    """Markings in the order they are painted: the coat's layers first, bottom up, then the rest as given; switches
    and blanks left out."""
    names = [n for n in dict.fromkeys(names) if n and not is_switch(n)]
    return [n for n in COAT if n in names] + [n for n in names if n not in COAT]


def release_map(vm: dict[str, Any]) -> dict[str, Any]:
    """What a release carries of a head's vector map (step 07): what its artwork is drawn from, the breed's own
    coat (decision 197): its layers as artworks of outlines, each named for its layer, each feature `when` one of the
    breed's switches; and its eyes and nose (decisions 205, 206): artworks named `eye` and `nose` of outlines, never
    switched."""
    missing = [k for k in ("regions", "island_nodes") if k not in vm]
    if missing:
        raise ValueError(f"a vector map needs {', '.join(missing)}")
    for art in vm.get("artworks") or []:
        if art.get("name") not in (*COAT, *FEATURES):
            raise ValueError(f"a map's own artwork is a coat layer ({', '.join(COAT)}), its {EYE} or its {NOSE}, "
                             f"not {art.get('name')!r}")
        for f in art.get("features") or []:
            if art["name"] in FEATURES and (f.get("kind") != "outline" or f.get("when") is not None):
                raise ValueError(f"{art['name']}: its features are outlines, never switched")
            if f.get("kind") != "outline" or (f.get("when") is not None and not is_switch(f["when"])):
                raise ValueError(f"{art['name']}: a coat layer's features are outlines, `when` an {OWN}<region> switch")
            outline_rings(f["rings"], 0.0)
    return {k: vm[k] for k in MAP_KEYS if k in vm}


def own_artwork(vm: dict[str, Any], name: str) -> dict[str, Any] | None:
    """The map's own artwork (a breed's coat layer) of this name, or None."""
    return next((a for a in vm.get("artworks") or [] if a["name"] == name), None)


def catalogue() -> list[dict[str, Any]]:
    """The artworks (data/artwork/*.json), by name: what a release offers to draw on its heads' maps."""
    from petpop_core.paths import DATA

    return [json.loads(f.read_text()) for f in sorted((DATA / "artwork").glob("*.json"))]
