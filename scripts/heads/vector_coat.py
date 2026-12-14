#!/usr/bin/env python3
"""A breed's coat as vectors (decision 197): its step 07 texture split into up to four colours, laid one on another.

The texture (on the breed's step 07 UVs, the vector map's frame) is read at PX a side inside the island. The eyes and
nose are left out (they are layers of their own over everything); once the colours are found, each eye's and the
nose's area takes the colour round it (most of its edge), so no layer has a hole or a notch there. The shading
baked into the texture is divided out first, twice over. The head's own shape (`geometry`, from its step 07 mesh: how
deep each texel lies below the surface round it at several scales, how much of the sky the surface near it hides, and
which way it faces) predicts the light the bake gave it: a robust fit of log luminance on those, with a level of its
own for each colour of a first pass so that a marking's darkness is not read as light (`unshaded`), is divided out.
Then Retinex: a step in log luminance under SHADE_STEP a texel is shading, a larger one an edge; the shading is rebuilt
from the small steps alone. Then FINE_K colours by k-means in Lab, merged
(see `merged`): a blend along the edge of two colours goes to them; neighbouring colours meeting at a soft edge are
one colour, as shading divides a colour gradually and a marking sharply; tiny colours join their neighbours; at most
MAX_COLOURS. A speck or a sliver of one colour (SPECK_PX, SLIVER_PX) takes the colour round it. A layer's colour is
its core's: its texels furthest from colour A (FAR). A piece of a layer hugging the island's rim (RIM, RIM_SHARE) is the head turning away, not a marking; a
narrow piece darker than colour A lying in deep occlusion (SHADOW_AO, SHADOW_PX) is a shadow (under an ear's edge).
That leaves colour A (the largest, the bottom layer, the whole head) and up to three layers over it, largest first
(coat_b, coat_c, coat_d). Each layer's
shape is its colour with its holes filled where they hold only colours above it, so a spot of a higher colour inside
it is not a hole in it; switch the spot off, or recolour it, and the colour round it shows. Its pieces are traced
(sub-pixel contours of the smoothed shape), resampled every NODE_PX and kept as closed splines through those points
in the map's frame, outline then holes: the `outline` features of petpop_library.artwork, drawn by the kiosk and the
print alike. Pieces under MIN_PIECE_PX or nowhere wider than twice THIN_PX (a crease), and holes under MIN_HOLE_PX,
are dropped.

Each piece overlapping one region of the map (ears, eyes, brows, muzzle, crest; not the nose) by at least MAJORITY of
its area belongs to it: the breed's own artwork for that region, its override (own_<region>), which on this breed
replaces the catalogue's options for the region. A piece with no clear majority is the breed's coat, unattached.

    python scripts/heads/vector_coat.py [--breed australian_shepherd ...]

Writes, under var/imports/dog-heads/08-kit/coat/: <breed>/coat.json (the layers, their colours and pieces),
<breed>/<breed>__coat.png (the texture, the vectors drawn back, and the pieces by region) and contact sheets, and
results.jsonl: colours, pieces, overrides, and how much of the head the drawing gets right (agreement).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
from scipy import ndimage

sys.path.insert(0, str(Path(__file__).resolve().parent))
import steps  # noqa: E402

sys.path.insert(0, str(steps.ROOT / "packages" / "library" / "python"))
from petpop_library import artwork as AW  # noqa: E402
from petpop_library import head_regions as H  # noqa: E402

PX = 512                 # analysis texels a side
MAX_COLOURS = 4
FINE_K = 8
SHADE_STEP = 0.04        # log luminance a texel: smaller steps are shading
SOFT_EDGE = 2.0          # L* a texel (the median along an edge, raw texture): softer is shading, one colour
SOFT_DE = 25.0           # but no two colours further apart than this are one
SAME_DE = 19.0           # colours this close, meeting at an edge under SAME_EDGE, are one (sculpted fur, light)
SAME_EDGE = 3.5
ALIKE_DE = 10.0          # colours this close are one whatever the edge between them (a cream muzzle on a white blaze)
FRAG = 0.25              # interleaved: the edge between two colours this long for each texel of the smaller one,
FRAG_EDGE = 4.0          # and not sharper than this (no further apart than SOFT_DE): fur clumps, one colour
THIN_PX = 2.5            # a piece nowhere wider than twice this is a crease
CAVITY_PX = (2.0, 4.0, 8.0, 16.0, 32.0)   # geometry: depth below the surface round a texel, at these blurs
AO_PX = (8, 24)          # and the sky the surface within this many texels hides (AO_DIRS directions, AO_STEPS out)
AO_DIRS, AO_STEPS = 16, 4
FIT_ROUNDS = 8           # robust (Tukey) reweightings of the shading fit
UNSHADE = 1.0            # 1: the light the head's shape predicts is divided out before the colours are found; a breed's
                         # tuning turns it off (0) where the fit takes a lit marking's colour for light (the russian toy's
                         # tan bridge, a ridge, went to the chocolate)
SHADOW_AO = 2.0          # a darker piece whose mean occlusion is this many deviations above the head's,
SHADOW_PX = 8.0          # and nowhere wider than twice this, is a shadow (a band); a folded ear is wider
FLECK_DL = 0.0           # L* below the texels round them: flecks in the coat's lightest colour, their own layer (a
                         # breed's tuning turns it on: the pointer's ticked muzzle); 0 is off
FLECK_SIGMA = 5.0        # at PX: the reach of the background a fleck is measured against
FLECK_MIN_PX = 3         # at PX: a fleck smaller than this is the texture's grain
BELOW = 1.0              # of the head's height, 0 its lowest point: the coat's layers lie below this (a breed's tuning
                         # lowers it where its texture's light reads as a marking higher up)
TUNING = steps.ROOT / "data" / "coat" / "tuning.json"
PALETTE = steps.ROOT / "data" / "coat" / "palette.json"   # the master palette every coat colour maps to   # per breed, reviewed: any of the settings below, lower case
TUNABLE = ("max_colours", "soft_edge", "soft_de", "same_de", "same_edge", "frag", "frag_edge", "min_share", "shadow_px",
           "speck_px", "sliver_px", "blend_share", "alike_de", "below", "fleck_dl", "unshade")
BLEND_SHARE = 0.2        # a colour between two others, and no more of the head than this, is their edge
MIN_SHARE = 0.01         # of the head
SPECK_PX = 120           # a patch of one colour smaller than this (at PX), or nowhere wider than twice SLIVER_PX,
SLIVER_PX = 4.5          # takes the colour round it: a speck or a sliver inside another colour is not a marking
FAR = 0.75               # a layer's colour: its texels furthest from colour A, past this quantile (a spot's core,
                         # not the blur round it: a dalmatian's spots are black, not grey)
MODE_PX = 5              # the label smoothing window
MIN_PIECE_PX = 24        # at PX: about 0.01% of the square
MIN_HOLE_PX = 24
NODE_PX = 4.0            # a node every this many texels along an outline, at most
MIN_NODES = 8
SIMPLE_PX = 1.0          # at PX: a piece's spline keeps within this of its traced outline, on the fewest nodes that do
SIMPLE_MIN = 5           # nodes: the fewest an outline's spline has
SPOT_PX = 1000           # at PX, texels: a piece without holes smaller than this and as round as SPOT_ROUND (4 pi area
SPOT_ROUND = 0.85        # over perimeter squared) is a spot, drawn as a circle of its area; a fleck is one always
SPOT_NODES = 6           # nodes round a spot's circle: its spline within 0.4% of round
PAIR_PX = 2.0            # at PX: a piece whose centre mirrors another's this closely, of much its area, is its mirror
MAJORITY = 2 / 3
RIM = 0.06               # map units: a piece touching the island's rim and lying almost all (RIM_SHARE) within
RIM_SHARE = 0.85         # this of it is the shading where the head turns away, not a marking
OVERRIDE_REGIONS = ("ears", "eyes", "brows", "muzzle", "crest")
LAYERS = ("coat_b", "coat_c", "coat_d")
GROW = {"min": -0.012, "max": 0.012}   # a layer's size slider: its pieces grow or shrink by up to this (map units)
OUT = steps.KIT / "coat"


def geometry(obj: Path, px: int = PX) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """The head's shape on its UVs, (px, px, F) features, where the mesh covers, and each texel's height on the head
    (0 its lowest point, 1 its highest; Y is up). The features: each CAVITY_PX depth below the blurred surface along
    the normal (per the head's size), each AO_PX occlusion, then the normal's three components."""
    from scipy.interpolate import griddata
    import vector_maps
    uv, faces, co = vector_maps.read_obj(obj)
    nrm = np.zeros_like(co)
    for f in faces:
        q = co[f]
        nrm[f] += sum(np.cross(q[j] - q[0], q[j + 1] - q[0]) for j in range(1, len(f) - 1))
    nrm /= np.linalg.norm(nrm, axis=1, keepdims=True) + 1e-12
    gx, gy = np.meshgrid((np.arange(px) + 0.5) / px, 1.0 - (np.arange(px) + 0.5) / px)
    pos = np.stack([griddata(uv, co[:, i], (gx, gy), method="linear") for i in range(3)], -1)
    nor = np.stack([griddata(uv, nrm[:, i], (gx, gy), method="linear") for i in range(3)], -1)
    ok = np.isfinite(pos).all(-1) & np.isfinite(nor).all(-1)
    pos, nor = np.where(ok[..., None], pos, 0.0), np.where(ok[..., None], nor, 0.0)
    scale = float(np.ptp(co, 0).max())
    feats = []
    for sig in CAVITY_PX:
        w = np.maximum(ndimage.gaussian_filter(ok.astype(float), sig), 1e-6)
        blur = np.stack([ndimage.gaussian_filter(pos[..., i], sig) for i in range(3)], -1) / w[..., None]
        feats.append(((blur - pos) * nor).sum(-1) / scale)
    for reach in AO_PX:
        occ = np.zeros((px, px))
        for a in np.linspace(0.0, 2 * np.pi, AO_DIRS, endpoint=False):
            best = np.zeros((px, px))
            for s in range(1, AO_STEPS + 1):
                r = reach * s / AO_STEPS
                shift = (int(round(r * np.sin(a))), int(round(r * np.cos(a))))
                d = np.roll(pos, shift, (0, 1)) - pos
                up = (d * nor).sum(-1) / (np.linalg.norm(d, axis=-1) + 1e-9)
                best = np.maximum(best, np.where(np.roll(ok, shift, (0, 1)), up, 0.0))
            occ += best
        feats.append(occ / AO_DIRS)
    feats += [nor[..., i] for i in range(3)]
    lo, hi = float(co[:, 1].min()), float(co[:, 1].max())
    height = np.where(ok, (pos[..., 1] - lo) / max(hi - lo, 1e-9), 1.0)
    return np.stack(feats, -1), ok, height


def unshaded(rgb: np.ndarray, use: np.ndarray, feats: np.ndarray, label: np.ndarray) -> np.ndarray:
    """The texture with the light the head's shape predicts divided out: log luminance fitted (Tukey, FIT_ROUNDS) on
    the features over `use`, with a level for each colour of `label`, so the fit learns light within a colour, not the
    step between a marking and the coat; one factor for all three channels (light is not a hue)."""
    z = (feats - feats[use].mean(0)) / (feats[use].std(0) + 1e-12)
    lv = label[use]
    levels = np.stack([(lv == k).astype(float) for k in np.unique(lv)], -1)
    x = np.c_[levels, z[use]]
    y = np.log(rgb[use].mean(-1) + 8.0)
    w = np.ones(len(y))
    for _ in range(FIT_ROUNDS):
        coef = np.linalg.lstsq(x * w[:, None], y * w, rcond=None)[0]
        r = np.abs(y - x @ coef)
        w = np.clip(1.0 - (r / (4.685 * 1.4826 * np.median(r) + 1e-9)) ** 2, 0.0, None)
    light = z @ coef[levels.shape[1]:]
    return np.where(use[..., None], np.clip((rgb + 8.0) * np.exp(-light)[..., None] - 8.0, 0.0, 255.0), rgb)


def fill_px(vm: dict[str, Any], rings: list, px: int = PX) -> np.ndarray:
    return AW.coverage(AW.fill(rings, px)) > 127


def to_map(rc: np.ndarray, px: int = PX) -> np.ndarray:
    """Sub-pixel (row, col) texel centres to the map's frame."""
    u = (rc[:, 1] + 0.5) / px
    v = 1.0 - (rc[:, 0] + 0.5) / px
    return (np.c_[u, v] - 0.5) * (2 * AW.EXT) / (1 - 2 * AW.MARGIN)


def mode_filter(label: np.ndarray, keep: np.ndarray, n: int, size: int = MODE_PX) -> np.ndarray:
    votes = np.stack([ndimage.uniform_filter(((label == i) & keep).astype(float), size) for i in range(n)])
    return np.where(keep, votes.argmax(0), label)


def fine_labels(lab: np.ndarray, use: np.ndarray, inside: np.ndarray) -> np.ndarray:
    """FINE_K colours by k-means in Lab over the texels in use; the eyes and nose take the colours round them."""
    x = lab[use]
    c, _ = H._kmeans(x[:: max(1, len(x) // 20000)], FINE_K)
    label = np.full(use.shape, -1)
    label[use] = np.argmin(((x[:, None] - c[None]) ** 2).sum(-1), 1)
    idx = ndimage.distance_transform_edt(label < 0, return_distances=False, return_indices=True)
    return mode_filter(label[tuple(idx)], inside, FINE_K)


def _boundaries(label: np.ndarray, inside: np.ndarray, grad: np.ndarray, ids: list[int]) -> dict[tuple[int, int], tuple[float, int]]:
    """Each pair of neighbouring colours: (the median steepness along the edge between them, its length)."""
    out = {}
    grown = {i: ndimage.binary_dilation((label == i) & inside) for i in ids}
    for i in ids:
        for j in ids:
            if j <= i:
                continue
            edge = ((label == i) & grown[j]) | ((label == j) & grown[i])
            if edge.sum() >= 30:
                out[(i, j)] = (float(np.median(grad[edge])), int(edge.sum()))
    return out


def settings(breed: str | None = None) -> dict[str, float]:
    """The merge settings, with the breed's reviewed tuning (data/coat/tuning.json) over the defaults."""
    out = {k: float(globals()[k.upper()]) for k in TUNABLE}
    tuned = json.loads(TUNING.read_text()).get(breed or "", {}) if TUNING.is_file() else {}
    unknown = set(tuned) - set(TUNABLE) - {"why", "masters", "regions"}
    if unknown:
        raise ValueError(f"{breed}: unknown coat settings {sorted(unknown)}; there are {list(TUNABLE)}, masters and regions")
    out.update({k: float(v) for k, v in tuned.items() if k not in ("why", "masters", "regions")})
    return out


def pinned_masters(breed: str | None) -> list[str]:
    """The breed's reviewed master names, colour A first (data/coat/tuning.json `masters`): a colour the measure puts
    between two masters takes the one review chose."""
    tuned = json.loads(TUNING.read_text()).get(breed or "", {}) if TUNING.is_file() else {}
    return list(tuned.get("masters", []))


def layer_regions(breed: str | None) -> list[str] | None:
    """The regions the breed's coat layers may lie in (data/coat/tuning.json `regions`, of OVERRIDE_REGIONS), or None
    for anywhere: a piece mostly in none of them is the texture's light, not a marking."""
    tuned = json.loads(TUNING.read_text()).get(breed or "", {}) if TUNING.is_file() else {}
    return list(tuned["regions"]) if "regions" in tuned else None


def merged(label: np.ndarray, lab: np.ndarray, use: np.ndarray, inside: np.ndarray, raw_l: np.ndarray,
           log: list | None = None, cfg: dict[str, float] | None = None) -> tuple[np.ndarray, int]:
    """The fine colours merged into the coat's colours, numbered by share, the largest 0; returns (label, count).
    A colour between two others (in Lab) and under BLEND_SHARE of the head is the blend along their edge: its texels
    go to the nearer. Then, while two neighbouring colours meet at a soft edge (under SOFT_EDGE) and are no further
    apart than SOFT_DE, or are close (under SAME_DE) and meet at an edge that is not sharp (under SAME_EDGE), or are
    interleaved (an edge FRAG long for each texel of the smaller) at an edge under FRAG_EDGE, the softest pair is one
    colour: shading divides a colour gradually (and sculpted fur into close tones), a marking
    sharply. A colour under MIN_SHARE joins the neighbour it shares the most edge with; past MAX_COLOURS the closest
    two merge. `cfg`: the settings (settings(breed))."""
    cfg = cfg or settings()
    sm = ndimage.gaussian_filter(raw_l, 1.5)   # the texture's own edges: deshading softens a marking's too
    grad = np.hypot(ndimage.sobel(sm, 0), ndimage.sobel(sm, 1)) / 8.0
    label = label.copy()

    def state():
        ids = [i for i in range(FINE_K) if ((label == i) & use).any()]
        cen = {i: lab[(label == i) & use].mean(0) for i in ids}
        share = {i: float(((label == i) & use).sum()) / use.sum() for i in ids}
        return ids, cen, share

    while True:
        ids, cen, share = state()
        if len(ids) <= 2:
            break
        c = np.array([cen[i] for i in ids])
        blends = [ids[k] for k in range(len(ids)) if share[ids[k]] < cfg["blend_share"] and H._is_blend(c, k)]
        if not blends:
            break
        i = min(blends, key=lambda q: share[q])
        if log is not None:
            log.append(("blend", i, np.round(cen[i]).tolist()))
        others = [q for q in ids if q != i]
        m = (label == i) & inside
        oc = np.array([cen[q] for q in others])
        label[m] = np.array(others)[np.argmin(((lab[m][:, None] - oc[None]) ** 2).sum(-1), 1)]
    while True:
        ids, cen, share = state()
        if len(ids) == 1:
            break
        edges = _boundaries(label, inside, grad, ids)
        de = lambda a, b: float(np.linalg.norm(cen[a] - cen[b]))  # noqa: E731
        area = {i: float(((label == i) & inside).sum()) for i in ids}
        soft = [(g, i, j) for (i, j), (g, n) in edges.items()
                if de(i, j) < cfg["alike_de"]
                or (g < cfg["soft_edge"] and de(i, j) < cfg["soft_de"])
                or (de(i, j) < cfg["same_de"] and g < cfg["same_edge"])
                or (n / max(min(area[i], area[j]), 1.0) >= cfg["frag"] and g < cfg["frag_edge"] and de(i, j) < cfg["soft_de"])]
        small = [i for i in ids if share[i] < cfg["min_share"]]
        if soft:
            _, i, j = min(soft)
        elif small:
            i = min(small, key=lambda q: share[q])
            touching = [(n, a if b == i else b) for (a, b), (_, n) in edges.items() if i in (a, b)]
            j = max(touching)[1] if touching else min((q for q in ids if q != i), key=lambda q: np.linalg.norm(cen[q] - cen[i]))
        elif len(ids) > cfg["max_colours"]:
            i, j = min(((a, b) for a in ids for b in ids if a < b), key=lambda ab: np.linalg.norm(cen[ab[0]] - cen[ab[1]]))
        else:
            break
        keep, gone = (i, j) if share[i] >= share[j] else (j, i)
        if log is not None:
            log.append(("merge", gone, keep, np.round(cen[gone]).tolist(), np.round(cen[keep]).tolist(),
                        round(edges.get((min(i, j), max(i, j)), (None,))[0] or -1, 2)))
        label[label == gone] = keep
    ids, _, share = state()
    order = sorted(ids, key=lambda q: -share[q])
    remap = np.zeros(FINE_K, int)
    for r, q in enumerate(order):
        remap[q] = r
    return remap[np.clip(label, 0, FINE_K - 1)], len(order)


def colour_hex(rgb: np.ndarray, lab: np.ndarray, centre: np.ndarray) -> str:
    """A colour's hex from the truest half of its texels (nearest its centre): edges blend towards their neighbours."""
    d = np.linalg.norm(lab - centre, axis=1)
    return H._hex(np.median(rgb[d <= np.median(d)], 0))


def _poisson(gx: np.ndarray, gy: np.ndarray) -> np.ndarray:
    """The field whose forward differences are closest to (gx, gy) (Neumann edges), by the discrete cosine transform."""
    from scipy import fft
    n, m = gx.shape
    div = np.zeros_like(gx)
    div[:, 1:] += gx[:, 1:] - gx[:, :-1]
    div[:, 0] += gx[:, 0]
    div[1:, :] += gy[1:, :] - gy[:-1, :]
    div[0, :] += gy[0, :]
    yy, xx = np.meshgrid(np.arange(n), np.arange(m), indexing="ij")
    den = (2 * np.cos(np.pi * xx / m) - 2) + (2 * np.cos(np.pi * yy / n) - 2)
    den[0, 0] = 1.0
    d = fft.dctn(div, norm="ortho") / den
    d[0, 0] = 0.0
    return fft.idctn(d, norm="ortho")


def deshade(rgb: np.ndarray, inside: np.ndarray) -> np.ndarray:
    """The texture with its baked shading divided out (Retinex): a step in log luminance under SHADE_STEP a texel is
    shading, a larger one a marking's edge; the shading is the field rebuilt from the small steps alone."""
    lin = np.where(rgb / 255.0 > 0.04045, ((rgb / 255.0 + 0.055) / 1.055) ** 2.4, rgb / 255.0 / 12.92)
    y = ndimage.gaussian_filter(np.log(np.maximum(lin @ np.array([0.2126, 0.7152, 0.0722]), 1e-3)), 0.8)
    gx, gy = np.zeros_like(y), np.zeros_like(y)
    gx[:, :-1] = y[:, 1:] - y[:, :-1]
    gy[:-1, :] = y[1:, :] - y[:-1, :]
    small = np.hypot(gx, gy) < SHADE_STEP
    okx = inside & np.roll(inside, -1, 1) & small
    oky = inside & np.roll(inside, -1, 0) & small
    shade = _poisson(np.where(okx, gx, 0.0), np.where(oky, gy, 0.0))
    shade -= np.median(shade[inside])
    out = np.clip(lin / np.exp(shade)[..., None], 0.0, 1.0)
    return np.where(out > 0.0031308, 1.055 * out ** (1 / 2.4) - 0.055, out * 12.92) * 255.0


def stacked(label: np.ndarray, k: int, inside: np.ndarray) -> np.ndarray:
    """Layer k's shape: its colour, with its holes filled where they hold only colours above it."""
    own = (label == k) & inside
    filled = ndimage.binary_fill_holes(own)
    holes, n = ndimage.label(filled & ~own)
    if n:
        lowest = ndimage.minimum(np.where(inside, label, 99), holes, index=np.arange(1, n + 1))
        own = own | np.isin(holes, 1 + np.flatnonzero(np.asarray(lowest) > k))
    return own


def _spline_gap(c: np.ndarray, nodes: np.ndarray) -> float:
    """The furthest the periodic spline through `nodes` strays from the closed outline `c` (densely sampled), or it
    from the spline, in texels: both ways, so a spline can neither cut a corner nor loop out past one."""
    from scipy.spatial import cKDTree
    curve = np.array(AW.Closed([tuple(q) for q in nodes]).ring(8))
    return max(float(cKDTree(curve).query(c)[0].max()), float(cKDTree(c).query(curve)[0].max()))


def fewest_nodes(c: np.ndarray, tol: float = SIMPLE_PX, least: int = SIMPLE_MIN) -> np.ndarray:
    """Nodes, evenly spaced along the closed outline `c` (texels), as few as keep its spline within `tol` of it (a
    search over the count, each tried at four starting points); at most one every NODE_PX, as the tracing had."""
    closed = np.vstack([c, c[:1]])
    seg = np.linalg.norm(np.diff(closed, axis=0), axis=1)
    s = np.r_[0, np.cumsum(seg)]
    length = float(s[-1])
    fine = np.linspace(0, length, max(8, int(length * 4)), endpoint=False)   # the outline every quarter texel
    dense = np.c_[np.interp(fine, s, closed[:, 0]), np.interp(fine, s, closed[:, 1])]

    def at(m: int, phase: float) -> np.ndarray:
        t = (np.arange(m) + phase) / m * length
        return np.c_[np.interp(t, s, closed[:, 0]), np.interp(t, s, closed[:, 1])]

    def best(m: int) -> tuple[float, np.ndarray]:
        return min(((_spline_gap(dense, nd), i, nd) for i, nd in enumerate(at(m, ph) for ph in (0.0, 0.25, 0.5, 0.75))),
                   key=lambda q: q[:2])[::2]

    most = max(least, MIN_NODES, int(round(length / NODE_PX)))
    gap, nodes = best(most)
    if gap > tol:
        return nodes
    lo, hi = least, most        # hi always fits
    while lo < hi:
        mid = (lo + hi) // 2
        g, nd = best(mid)
        if g <= tol:
            hi, nodes = mid, nd
        else:
            lo = mid + 1
    return nodes


def ring_of(mask: np.ndarray) -> np.ndarray | None:
    """The outline of a solid mask (one piece, no holes) as the fewest spline nodes in the map that keep within
    SIMPLE_PX of it, anticlockwise; None if too small."""
    from skimage import measure
    pad = np.pad(ndimage.gaussian_filter(mask.astype(float), 0.7), 2)
    cs = [c for c in measure.find_contours(pad, 0.5) if len(c) > 4 and np.allclose(c[0], c[-1])]
    if not cs:
        return None
    c = max(cs, key=len)[:-1] - 2
    p = to_map(fewest_nodes(c))
    if AW.signed_area([tuple(q) for q in p]) < 0:
        p = p[::-1]
    return np.round(p, 5)


def flecks(texture: np.ndarray, host: np.ndarray, dl: float) -> tuple[np.ndarray, str | None]:
    """The flecks in `host` (a colour's texels, at PX): texels of the source texture, at its own resolution, `dl` L*
    or more below the texels round them, each grown by a texel at PX so it survives its outline; and their colour,
    the median of those source texels (at PX a fleck is blurred into the colour round it)."""
    from PIL import Image
    n = texture.shape[0]
    big = np.asarray(Image.fromarray(ndimage.binary_erosion(host, iterations=3).astype(np.uint8) * 255)
                     .resize((n, n), Image.NEAREST)) > 127
    big = ndimage.binary_erosion(big, iterations=max(1, n // PX * 2))
    src = np.asarray(texture, float)[..., :3]
    lab_src = H.srgb_to_lab(src)
    light = lab_src[..., 0]
    sig = FLECK_SIGMA * n / PX
    bg = ndimage.gaussian_filter(np.where(big, light, 0.0), sig) / (ndimage.gaussian_filter(big.astype(float), sig) + 1e-6)
    found = ndimage.binary_opening(big & (light < bg - dl))
    small = np.asarray(Image.fromarray(found.astype(np.uint8) * 255).resize((PX, PX), Image.BOX)) > 80
    lab, k = ndimage.label(small)
    keep = np.isin(lab, 1 + np.flatnonzero(ndimage.sum(small, lab, np.arange(1, k + 1)) >= FLECK_MIN_PX)) if k else small
    if not found.any():
        return keep, None
    return ndimage.binary_dilation(keep) & host, colour_hex(src[found], lab_src[found], lab_src[found].mean(0))


def pieces(shape: np.ndarray, rim: np.ndarray | None = None, edge: np.ndarray | None = None,
           shadow: np.ndarray | None = None, shadow_px: float = SHADOW_PX, min_px: int = MIN_PIECE_PX,
           thin_px: float = THIN_PX) -> list[list[np.ndarray]]:
    """Each piece of a layer's shape: [outline, hole, ...], map points. With `rim` (the band along the island's
    edge) and `edge` (the texels on it), a piece touching the edge and lying almost all in the band is left out; with
    `shadow` (each texel's occlusion, in deviations from the head's), a band (under SHADOW_PX) whose mean is SHADOW_AO
    or more."""
    lab, n = ndimage.label(shape)
    out = []
    for i in range(1, n + 1):
        m = lab == i
        width = ndimage.distance_transform_edt(np.pad(m, 1)).max() if m.sum() >= min_px else 0.0
        if m.sum() < min_px or width < thin_px:
            continue
        if rim is not None and (m & edge).any() and (m & rim).sum() >= RIM_SHARE * m.sum():
            continue
        if shadow is not None and float(shadow[m].mean()) >= SHADOW_AO and width < shadow_px:
            continue
        solid = ndimage.binary_fill_holes(m)
        outer = ring_of(solid)
        if outer is None:
            continue
        rings = [outer]
        hl, hn = ndimage.label(solid & ~m)
        for j in range(1, hn + 1):
            h = hl == j
            if h.sum() >= MIN_HOLE_PX and (r := ring_of(h)) is not None:
                rings.append(r[::-1])
        out.append(rings)
    return out


TEXELS = PX * (1 - 2 * AW.MARGIN) / (2 * AW.EXT)   # texels at PX a map unit


def _shape(ring: np.ndarray) -> tuple[float, float, float, float]:
    """The drawn outline's (area, perimeter, centre x, centre y), in map units: the spline through the ring's nodes."""
    q = np.array(AW.Closed([tuple(map(float, r)) for r in ring]).ring())
    x, y = q[:, 0], q[:, 1]
    cross = x * np.roll(y, -1) - np.roll(x, -1) * y
    a = cross.sum() / 2
    per = float(np.linalg.norm(q - np.roll(q, -1, 0), axis=1).sum())
    return abs(float(a)), per, float(((x + np.roll(x, -1)) * cross).sum() / (6 * a)), float(((y + np.roll(y, -1)) * cross).sum() / (6 * a))


def spot_circle(rings: list[np.ndarray], always: bool = False) -> list[np.ndarray] | None:
    """A spot's outline as a circle of its area round its centre (SPOT_NODES nodes, their spline's area matched), or
    None if the piece is no spot: it has holes, or is SPOT_PX texels or more, or less round than SPOT_ROUND (a fleck,
    `always`, is a spot whatever its shape)."""
    if len(rings) != 1:
        return None
    area, per, cx, cy = _shape(rings[0])
    if not always and (area * TEXELS * TEXELS >= SPOT_PX or 4 * np.pi * area / (per * per) < SPOT_ROUND):
        return None
    k = np.arange(SPOT_NODES) * 2 * np.pi / SPOT_NODES
    unit = np.c_[np.cos(k), np.sin(k)]
    drawn = _shape(unit)[0]                       # a unit circle's spline through SPOT_NODES nodes: a hair under pi
    r = np.sqrt(area / drawn)
    return [np.round(np.c_[cx + r * unit[:, 0], cy + r * unit[:, 1]], 5)]


def mirror_pairs(ps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Each piece on the right (x > 0) that mirrors one on the left (centres within PAIR_PX; areas within 5%, or
    within a PAIR_PX band along the outline, which is more for a small piece) becomes that piece's exact mirror, so a
    symmetric head keeps a symmetric coat whatever each piece's fitting."""
    info = [_shape(p["rings"][0]) for p in ps]
    tol = PAIR_PX / TEXELS
    for i, (a, per, cx, cy) in enumerate(info):
        if cx <= tol:
            continue
        cand = [j for j, (b, _, dx, dy) in enumerate(info)
                if dx < -tol and abs(dx + cx) <= tol and abs(dy - cy) <= tol
                and abs(b - a) <= max(0.05 * max(a, b), tol * per)]
        if cand:
            j = min(cand, key=lambda j: abs(info[j][2] + cx) + abs(info[j][3] - cy))
            ps[i] = {**ps[i], "rings": [np.round(np.c_[-np.asarray(r)[::-1, 0], np.asarray(r)[::-1, 1]], 5)
                                        for r in ps[j]["rings"]]}
    return ps


def region_of(vm: dict[str, Any], rings: list[np.ndarray], regions: dict[str, np.ndarray]) -> tuple[str | None, float]:
    """The region a piece belongs to (MAJORITY of its area in it), and that share."""
    m = fill_px(vm, AW.outline_rings([r.tolist() for r in rings], 0.0))
    area = m.sum()
    if not area:
        return None, 0.0
    share = {r: float((m & rm).sum()) / area for r, rm in regions.items()}
    best = max(share, key=share.get) if share else None
    return (best, share[best]) if best and share[best] >= MAJORITY else (None, share.get(best, 0.0) if best else 0.0)


def vectorise(vm: dict[str, Any], texture: np.ndarray, log: list | None = None,
              shape: tuple[np.ndarray, np.ndarray, np.ndarray] | None = None) -> dict[str, Any]:
    """The breed's coat: {"colours": [hex, ...] bottom first, "layers": [{name, hex, pieces: [{rings, region}]}]}, the
    breed's tuning (data/coat/tuning.json) applied. `shape`: the head's geometry(), to divide its light out (and to
    keep the layers below a tuned height)."""
    breed = vm.get("breed")
    return _vectorise(vm, texture, log, settings(breed), shape, pinned_masters(breed), layer_regions(breed))


def _surround(label: np.ndarray, m: np.ndarray, inside: np.ndarray) -> int | None:
    """The colour most of a patch's edge meets (outside it, inside the island), or None."""
    ring = ndimage.binary_dilation(m, iterations=2) & ~m & inside
    return int(np.bincount(label[ring]).argmax()) if ring.any() else None


def features_filled(label: np.ndarray, skip: np.ndarray, inside: np.ndarray) -> np.ndarray:
    """Each eye's and the nose's area (the pieces of `skip`) in the colour round it."""
    label = label.copy()
    parts, n = ndimage.label(skip & inside)
    for i in range(1, n + 1):
        m = parts == i
        c = _surround(label, m, inside)
        if c is not None:
            label[m] = c
    return label


def despeckled(label: np.ndarray, inside: np.ndarray, speck_px: float = SPECK_PX, sliver_px: float = SLIVER_PX) -> np.ndarray:
    """Every patch of one colour under `speck_px`, or nowhere wider than twice `sliver_px`, in the colour round it,
    smallest first, until none is left (a patch inside a speck goes with it)."""
    label = label.copy()
    for _ in range(8):
        small = []
        for k in np.unique(label[inside]):
            parts, n = ndimage.label((label == k) & inside)
            if n < 2 and k == np.bincount(label[inside]).argmax():
                continue
            sizes = ndimage.sum(np.ones_like(parts), parts, index=np.arange(1, n + 1))
            for i in range(1, n + 1):
                if sizes[i - 1] > 40 * speck_px:
                    continue
                m = parts == i
                if sizes[i - 1] < speck_px or ndimage.distance_transform_edt(np.pad(m, 1)).max() < sliver_px:
                    small.append((sizes[i - 1], m))
        if not small:
            break
        for _, m in sorted(small, key=lambda q: q[0]):
            c = _surround(label, m, inside)
            if c is not None:
                label[m] = c
    return label


def _colours(rgb: np.ndarray, use: np.ndarray, inside: np.ndarray, raw_l: np.ndarray, log: list | None,
             cfg: dict[str, float]) -> tuple[np.ndarray, np.ndarray, int]:
    """(the Retinex-deshaded texture, its coat colours' label (on `inside`), their count): the eyes and nose in the
    colour round them, specks and slivers in the colour round them."""
    rgb = deshade(rgb, use)
    lab = H.srgb_to_lab(np.stack([ndimage.median_filter(rgb[..., i], 5) for i in range(3)], -1))
    label, n = merged(fine_labels(lab, use, inside), lab, use, inside, raw_l, log, cfg)
    label = features_filled(mode_filter(label, inside, n), ~use & inside, inside)
    return rgb, despeckled(label, inside, cfg["speck_px"], cfg["sliver_px"]), n


def master_palette(path: Path | None = None) -> list[dict[str, str]]:
    """The master palette every coat colour maps to (data/coat/palette.json: name, hex, family), or [] before one
    is made."""
    path = path or PALETTE
    return json.loads(path.read_text())["colours"] if path.is_file() else []


def _lab_of(h: str) -> np.ndarray:
    return H.srgb_to_lab(np.array([[int(h[i:i + 2], 16) for i in (1, 3, 5)]], float))[0]


def de2000(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """CIEDE2000 colour difference between Lab colours (broadcast over the last axis). Plain Lab distance (CIE76)
    counts a difference in chroma as much as one in hue, so a vivid colour lands nearer a duller one of another hue
    than a duller one of its own (the golden retriever's yellow nearer flame than golden); CIEDE2000 weighs them as
    the eye does."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    L1, a1, b1 = a[..., 0], a[..., 1], a[..., 2]
    L2, a2, b2 = b[..., 0], b[..., 1], b[..., 2]
    cbar = (np.hypot(a1, b1) + np.hypot(a2, b2)) / 2
    g = 0.5 * (1 - np.sqrt(cbar ** 7 / (cbar ** 7 + 25.0 ** 7)))
    a1p, a2p = (1 + g) * a1, (1 + g) * a2
    c1p, c2p = np.hypot(a1p, b1), np.hypot(a2p, b2)
    h1p = np.degrees(np.arctan2(b1, a1p)) % 360
    h2p = np.degrees(np.arctan2(b2, a2p)) % 360
    dL, dC = L2 - L1, c2p - c1p
    dh = h2p - h1p
    dh = np.where(dh > 180, dh - 360, np.where(dh < -180, dh + 360, dh))
    dh = np.where(c1p * c2p == 0, 0.0, dh)
    dH = 2 * np.sqrt(c1p * c2p) * np.sin(np.radians(dh) / 2)
    lbar, cbarp = (L1 + L2) / 2, (c1p + c2p) / 2
    hsum = h1p + h2p
    hbar = np.where(np.abs(h1p - h2p) > 180, np.where(hsum < 360, hsum + 360, hsum - 360), hsum) / 2
    hbar = np.where(c1p * c2p == 0, hsum, hbar)
    t = (1 - 0.17 * np.cos(np.radians(hbar - 30)) + 0.24 * np.cos(np.radians(2 * hbar))
         + 0.32 * np.cos(np.radians(3 * hbar + 6)) - 0.20 * np.cos(np.radians(4 * hbar - 63)))
    sl = 1 + 0.015 * (lbar - 50) ** 2 / np.sqrt(20 + (lbar - 50) ** 2)
    sc, sh = 1 + 0.045 * cbarp, 1 + 0.015 * cbarp * t
    rt = (-2 * np.sqrt(cbarp ** 7 / (cbarp ** 7 + 25.0 ** 7))
          * np.sin(np.radians(60 * np.exp(-(((hbar - 275) / 25) ** 2)))))
    return np.sqrt((dL / sl) ** 2 + (dC / sc) ** 2 + (dH / sh) ** 2 + rt * (dC / sc) * (dH / sh))


def snapped(label: np.ndarray, hexes: list[str], use: np.ndarray, palette: list[dict[str, Any]]
            ) -> tuple[np.ndarray, list[str], list[str], int]:
    """Each colour as its nearest master (CIEDE2000; a kiosk-only master is never a coat's), colours on the same
    master one colour, renumbered by share (the largest 0): (label, hexes, names, count)."""
    palette = [c for c in palette if not c.get("kiosk_only")]
    pal = np.array([_lab_of(c["hex"]) for c in palette])
    near = [int(np.argmin(de2000(_lab_of(h), pal))) for h in hexes]
    masters = list(dict.fromkeys(near))
    to = np.array([masters.index(m) for m in near])
    merged_label = to[label]
    share = [float((use & (merged_label == k)).sum()) for k in range(len(masters))]
    order = sorted(range(len(masters)), key=lambda k: -share[k])
    remap = np.zeros(len(masters), int)
    remap[order] = np.arange(len(masters))
    return (remap[merged_label], [palette[masters[k]]["hex"] for k in order], [palette[masters[k]]["name"] for k in order],
            len(masters))


def core_hex(rgb: np.ndarray, lab: np.ndarray, base: np.ndarray) -> str:
    """A layer's colour: the median of its texels furthest from colour A's centre `base` (past the FAR quantile along
    the way from it), its core and not the blend round its edge."""
    axis = lab.mean(0) - base
    d = (lab - base) @ (axis / (np.linalg.norm(axis) + 1e-9))
    return H._hex(np.median(rgb[d >= np.quantile(d, FAR)], 0))


def _vectorise(vm: dict[str, Any], texture: np.ndarray, log: list | None, cfg: dict[str, float],
               shape: tuple[np.ndarray, np.ndarray, np.ndarray] | None = None, pinned: list[str] | None = None,
               only: list[str] | None = None) -> dict[str, Any]:
    """vectorise, with these settings, the breed's reviewed master names (`pinned`) and the regions its layers may lie
    in (`only`, None for anywhere)."""
    pinned = pinned or []
    from PIL import Image
    rgb = np.asarray(Image.fromarray(texture).convert("RGB").resize((PX, PX), Image.LANCZOS), float)
    inside = fill_px(vm, [AW.Closed(AW.nodes_of(vm, "island")).ring()])
    regions = {r: fill_px(vm, AW.region_rings(vm, r)) for r in vm["regions"]}
    skip = np.zeros_like(inside)
    for r in ("eyes", "nose"):
        if r in vm["regions"]:
            skip |= fill_px(vm, AW.region_rings(vm, r, 0.012))
    use = inside & ~skip
    raw_l = H.srgb_to_lab(rgb)[..., 0]
    shadow = None
    if shape is not None:
        feats, ok, _ = shape
        if cfg["unshade"]:
            first = _colours(rgb, use, inside, raw_l, None, cfg)[1]
            rgb = unshaded(rgb, use & ok, feats, first)
        ao = feats[..., len(CAVITY_PX):len(CAVITY_PX) + len(AO_PX)]
        ao = ((ao - ao[use & ok].mean(0)) / (ao[use & ok].std(0) + 1e-12)).mean(-1)
        shadow = np.where(ok, ao, 0.0)
    rgb, label, n = _colours(rgb, use, inside, raw_l, log, cfg)
    if shape is not None and cfg["below"] < 1.0:   # above the tuned height the coat is colour A (reviewed: light)
        label = np.where(inside & (shape[2] > cfg["below"]), 0, label)
    lab = H.srgb_to_lab(np.stack([ndimage.median_filter(rgb[..., i], 5) for i in range(3)], -1))
    hexes = []
    base = lab[use & (label == 0)].mean(0)
    for k in range(n):
        m = use & (label == k)
        if not m.any():
            hexes.append(colour_hex(rgb[use], lab[use], lab[use].mean(0)))
        else:
            hexes.append(colour_hex(rgb[m], lab[m], lab[m].mean(0)) if k == 0 else core_hex(rgb[m], lab[m], base))
    fleck = None
    if cfg["fleck_dl"] > 0 and n:   # flecks in the lightest colour, a layer of their own above it (tuned per breed)
        light = [float(lab[use & (label == k)][:, 0].mean()) if (use & (label == k)).any() else -1.0 for k in range(n)]
        fleck, fleck_hex = flecks(texture, use & (label == int(np.argmax(light))), cfg["fleck_dl"])
        if fleck.any() and fleck_hex:
            label = np.where(fleck, n, label)
            hexes.append(fleck_hex)
            n += 1
        else:
            fleck = None
    names: list[str | None] = [None] * n
    if master_palette():
        label, hexes, names, n = snapped(label, hexes, use, master_palette())
        by_name = {c["name"]: c["hex"] for c in master_palette()}
        for k, name in enumerate(pinned[:n]):
            hexes[k], names[k] = by_name[name], name
    rim = inside & (ndimage.distance_transform_edt(inside) < RIM * PX * (1 - 2 * AW.MARGIN) / (2 * AW.EXT))
    edge = inside & ~ndimage.binary_erosion(inside, iterations=2)
    layers = []
    lum = [float(H.srgb_to_lab(np.array([[int(h[i:i + 2], 16) for i in (1, 3, 5)]], float))[0, 0]) for h in hexes]
    fk = int(np.bincount(label[fleck]).argmax()) if fleck is not None else None
    for k in range(1, n):
        if k == fk:   # flecks are small by nature: no opening, no shadow test, any piece of FLECK_MIN_PX
            found = pieces(stacked(label, k, inside), rim, edge, None, cfg["shadow_px"], FLECK_MIN_PX, 0.0)
        else:
            found = pieces(ndimage.binary_opening(stacked(label, k, inside), iterations=1), rim, edge,
                           shadow if lum[k] < lum[0] else None, cfg["shadow_px"])
        ps = []
        for rings in found:   # a piece's region is its traced shape's, a spot's too
            region, share = region_of(vm, rings, {r: regions[r] for r in OVERRIDE_REGIONS if r in regions})
            if only is not None and region not in only:
                continue
            rings = spot_circle(rings, always=k == fk) or rings
            ps.append({"rings": rings, "region": region, "share": round(share, 3)})
        ps = [{**p, "rings": [np.asarray(r).tolist() for r in p["rings"]]} for p in mirror_pairs(ps)]
        if ps:   # a colour all of whose pieces were dropped (shading, slivers) is no layer
            layers.append({"name": LAYERS[len(layers)], "hex": hexes[k], "label": k, "pieces": ps})
    return {"colours": [hexes[0]] + [ly["hex"] for ly in layers], "layers": layers,
            "names": [names[0]] + [names[ly["label"]] for ly in layers],
            "label": label, "inside": inside, "skip": skip}


def artworks(coat: dict[str, Any]) -> list[dict[str, Any]]:
    """The coat's layers as artworks (petpop_library.artwork): each piece an outline, a region's under its override."""
    out = []
    for ly in coat["layers"]:
        feats = []
        for p in ly["pieces"]:
            f: dict[str, Any] = {"kind": "outline", "rings": p["rings"], "grow": GROW}
            if p["region"]:
                f["when"] = f"own_{p['region']}"
            feats.append(f)
        if feats:
            out.append({"name": ly["name"], "colours": "coat", "about": f"The breed's own coat, layer {ly['name'][-1].upper()}.",
                        "default_colour": ly["hex"], "size": {"default": 0.5}, "features": feats})
    return out


def overrides(coat: dict[str, Any]) -> list[str]:
    return sorted({f"own_{p['region']}" for ly in coat["layers"] for p in ly["pieces"] if p["region"]})


def composite(vm: dict[str, Any], coat: dict[str, Any], px: int = PX) -> np.ndarray:
    """(px, px, 3): colour A, then each layer drawn back from its vectors, in its colour."""
    hexrgb = lambda h: np.array([int(h[i:i + 2], 16) for i in (1, 3, 5)], float)  # noqa: E731
    img = np.tile(hexrgb(coat["colours"][0]), (px, px, 1))
    for art in artworks(coat):
        a = AW.mask(vm, art, px)[..., None] / 255.0
        img = img * (1 - a) + hexrgb(art["default_colour"]) * a
    return img


def agreement(vm: dict[str, Any], coat: dict[str, Any]) -> float:
    """The share of the head (eyes and nose aside) whose drawn colour is the colour its texel was labelled."""
    drawn = np.zeros((PX, PX), int)
    label_of = {ly["name"]: ly["label"] for ly in coat["layers"]}
    for art in artworks(coat):
        drawn[AW.mask(vm, art, PX) > 127] = label_of[art["name"]]
    use = coat["inside"] & ~coat["skip"]
    return float((drawn[use] == coat["label"][use]).mean())


def preview(vm: dict[str, Any], texture: np.ndarray, coat: dict[str, Any]) -> np.ndarray:
    from PIL import Image, ImageDraw
    tex = np.asarray(Image.fromarray(texture).convert("RGB").resize((PX, PX)), float)
    comp = composite(vm, coat)
    tint = {"ears": (230, 60, 60), "eyes": (60, 160, 230), "brows": (240, 200, 40), "muzzle": (60, 200, 90), "crest": (190, 80, 220)}
    reg = tex * 0.35 + 255 * 0.65 * 0.4
    for ly in coat["layers"]:
        for p in ly["pieces"]:
            m = fill_px(vm, AW.outline_rings(p["rings"], 0.0))
            c = np.array(tint.get(p["region"], (120, 120, 120)), float)
            reg[m] = reg[m] * 0.3 + c * 0.7
    img = Image.fromarray(np.hstack([tex, comp, reg]).astype(np.uint8))
    d = ImageDraw.Draw(img)
    for ly in coat["layers"]:
        for p in ly["pieces"]:
            for r in p["rings"]:
                uv = 0.5 + np.asarray(r) / (2 * AW.EXT) * (1 - 2 * AW.MARGIN)
                pts = [(PX + u * PX, (1 - v) * PX) for u, v in uv]
                d.line(pts + pts[:1], fill=(255, 0, 255), width=1)
    return np.asarray(img)


def main(argv: list[str] | None = None) -> int:
    from PIL import Image
    import sheets
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--breed", action="append", default=[])
    ap.add_argument("--source", type=Path, default=steps.VECTOR_MAPPED)
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args(argv)
    breeds = args.breed or sorted(d.name for d in args.source.iterdir() if (d / "remap.json").is_file()
                                  and json.loads((d / "remap.json").read_text()).get("status") == "mapped")
    results = []
    for b in breeds:
        r: dict[str, Any] = {"breed_id": b}
        try:
            vm = json.loads((args.source / b / "vector_map.json").read_text())
            tex = np.asarray(Image.open(args.source / b / f"{b}__head_basecolor.png").convert("RGB"))
            obj = args.source / b / f"{b}__head.obj"
            coat = vectorise(vm, tex, shape=geometry(obj) if obj.is_file() else None)
            folder = args.out / b
            folder.mkdir(parents=True, exist_ok=True)
            doc = {"breed_id": b, "colours": coat["colours"], "names": coat["names"], "overrides": overrides(coat),
                   "layers": [{k: v for k, v in ly.items() if k != "label"} for ly in coat["layers"]]}
            (folder / "coat.json").write_text(json.dumps(doc) + "\n")
            Image.fromarray(preview(vm, tex, coat)).save(folder / f"{b}__coat.png")
            npieces = sum(len(ly["pieces"]) for ly in coat["layers"])
            r.update(status="vectorised", colours=coat["colours"], pieces=npieces, overrides=doc["overrides"],
                     agreement=round(agreement(vm, coat), 4))
        except (KeyError, ValueError) as exc:
            r.update(status="failed", error=str(exc))
        results.append(r)
        print(f"{b}: " + (f"{len(r['colours'])} colours, {r['pieces']} pieces, overrides {r['overrides']}, "
                          f"agreement {r['agreement']:.1%}" if r["status"] == "vectorised" else r["error"]))
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "results.jsonl").write_text("".join(json.dumps(r) + "\n" for r in results))
    sheets.write(args.out, results, ("coat",), "coat",
                 lambda r: f"{len(r['colours'])} colours, {r['pieces']} pieces, {r['agreement']:.0%}", "vectorised")
    return 0 if all(r["status"] == "vectorised" for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
