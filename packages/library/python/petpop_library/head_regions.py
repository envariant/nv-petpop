"""Colour regions of a generated head, from its own base-colour texture (decision 151).

The kit painter ignores a part's own texture (decision 135): it paints colour A everywhere, then masks in the part's
template (decision 133). A generated head's texture is two or three flat colour areas, so its regions become masks:

- the surface colours are clustered in Lab; the largest cluster is the coat (colour A); up to two further colours, each
  at least MIN_REGION of the surface, clearly distinct (delta E >= MIN_DELTA_E) and not a blend of two others, become
  the masks `markings` (colour B) and `markings_c` (colour C), so the texture's pattern is named `markings`;
- the nose is the small, compact region at the muzzle tip (the frontmost surface);
- the eyes are a mirrored pair of small, compact, enclosed, front-facing regions above the nose.

Where the texture does not show eyes or a nose (a black nose on a black coat, eyes never painted) no mask is made.
Everything here is pure: positions in the kit frame (+Y up, +Z front, +X the pet's left), any scale.
"""
from __future__ import annotations

import warnings
from dataclasses import dataclass, field
from typing import Any

import numpy as np

PATTERN = "markings"
EYE, NOSE = "eye", "nose"
MIN_REGION = 0.04
MIN_DELTA_E = 26.0
FINE_K = 6
FINE_MERGE_DE = 18.0
MASK_PX = 1024


@dataclass
class Head:
    """A head mesh as triangles: positions (n, 3), UVs (m, 2), faces (f, 3, 2) of (position, uv) indices; and its
    base-colour texture (h, w, 3) uint8, image row 0 at v = 1."""
    v: np.ndarray
    vt: np.ndarray
    faces: np.ndarray
    texture: np.ndarray


@dataclass
class Regions:
    colours: list[str]                    # coat, then up to two marking colours, "#RRGGBB"
    fractions: list[float]                # of the surface, same order
    lab: np.ndarray                       # (k, 3) cluster centres, same order
    eye_faces: np.ndarray                 # face indices
    nose_faces: np.ndarray
    notes: list[str] = field(default_factory=list)
    candidates: list[dict[str, Any]] = field(default_factory=list)  # eye candidates considered, for review

    @property
    def masks(self) -> list[str]:
        names = [PATTERN, f"{PATTERN}_c"][: len(self.colours) - 1]
        return names + ([EYE] if len(self.eye_faces) else []) + ([NOSE] if len(self.nose_faces) else [])


def parse_obj(text: str) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Positions, UVs and fan-triangulated faces (f, 3, 2) of an OBJ whose faces all carry UV indices."""
    v, vt, faces = [], [], []
    for line in text.splitlines():
        if line.startswith("v "):
            v.append([float(x) for x in line.split()[1:4]])
        elif line.startswith("vt "):
            vt.append([float(x) for x in line.split()[1:3]])
        elif line.startswith("f "):
            corners = []
            for token in line.split()[1:]:
                parts = token.split("/")
                if len(parts) < 2 or not parts[1]:
                    raise ValueError("every face corner needs a UV index")
                corners.append((int(parts[0]), int(parts[1])))
            for i in range(1, len(corners) - 1):
                faces.append([corners[0], corners[i], corners[i + 1]])
    v_arr, vt_arr = np.asarray(v, float), np.asarray(vt, float)
    f = np.asarray(faces, np.int64)
    if not len(f):
        raise ValueError("the OBJ has no faces")
    f[..., 0] = np.where(f[..., 0] < 0, f[..., 0] + len(v_arr), f[..., 0] - 1)
    f[..., 1] = np.where(f[..., 1] < 0, f[..., 1] + len(vt_arr), f[..., 1] - 1)
    return v_arr, vt_arr, f


def srgb_to_lab(rgb: np.ndarray) -> np.ndarray:
    c = np.asarray(rgb, float) / 255.0
    c = np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)
    m = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]])
    xyz = c @ m.T / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def _hex(rgb: np.ndarray) -> str:
    r, g, b = (int(round(float(x))) for x in np.clip(rgb, 0, 255))
    return f"#{r:02X}{g:02X}{b:02X}"


def _sample(texture: np.ndarray, uv: np.ndarray) -> np.ndarray:
    h, w = texture.shape[:2]
    px = np.clip(np.floor(np.clip(uv[..., 0], 0, 1) * w), 0, w - 1).astype(int)
    py = np.clip(np.floor((1 - np.clip(uv[..., 1], 0, 1)) * h), 0, h - 1).astype(int)
    return texture[py, px].astype(float)


def _kmeans(x: np.ndarray, k: int, seed: int = 1, iters: int = 40) -> tuple[np.ndarray, np.ndarray]:
    """Deterministic k-means (k-means++ start) on (n, d) points."""
    rng = np.random.default_rng(seed)
    centres = [x[rng.integers(len(x))]]
    for _ in range(1, k):
        d = np.min(((x[:, None, :] - np.asarray(centres)[None]) ** 2).sum(-1), 1)
        if d.sum() <= 0:
            centres.append(x[rng.integers(len(x))])
            continue
        centres.append(x[rng.choice(len(x), p=d / d.sum())])
    c = np.asarray(centres, float)
    label = np.zeros(len(x), int)
    for _ in range(iters):
        label = np.argmin(((x[:, None, :] - c[None]) ** 2).sum(-1), 1)
        new = np.array([x[label == i].mean(0) if np.any(label == i) else c[i] for i in range(k)])
        if np.allclose(new, c):
            break
        c = new
    return c, label


def _is_blend(c: np.ndarray, i: int) -> bool:
    """Whether centre i sits on the segment between two others (an anti-aliased edge colour, not a region)."""
    others = [j for j in range(len(c)) if j != i]
    for a in others:
        for b in others:
            if a >= b:
                continue
            ab = c[b] - c[a]
            t = float(np.dot(c[i] - c[a], ab) / max(np.dot(ab, ab), 1e-9))
            if 0.15 < t < 0.85 and np.linalg.norm(c[a] + t * ab - c[i]) < 10.0:
                return True
    return False


def palette(lab: np.ndarray, weight: np.ndarray, rgb: np.ndarray) -> tuple[np.ndarray, np.ndarray, list[str]]:
    """Up to three distinct colours of the coat: (Lab centres, surface fractions, hex), the largest first."""
    best = (lab.mean(0, keepdims=True), np.array([1.0]), np.zeros(len(lab), int))
    for k in (2, 3):
        if len(lab) < k * 4:
            break
        c, label = _kmeans(lab, k)
        frac = np.array([weight[label == i].sum() for i in range(k)]) / weight.sum()
        if frac.min() < MIN_REGION:
            continue
        if min(np.linalg.norm(c[a] - c[b]) for a in range(k) for b in range(a + 1, k)) < MIN_DELTA_E:
            continue
        if k == 3 and any(_is_blend(c, i) for i in range(3)):
            continue
        best = (c, frac, label)
    c, frac, label = best
    order = np.argsort(-frac)
    colours = [_hex(np.median(rgb[label == order[0]], 0))]
    for i in order[1:]:
        # a marking's colour from its half least like the coat: soft edges blend towards the coat
        far = np.linalg.norm(lab[label == i] - c[order[0]], axis=1)
        core = rgb[label == i][far >= np.median(far)]
        colours.append(_hex(np.median(core, 0)))
    return c[order], frac[order], colours


def _components(v: np.ndarray, faces: np.ndarray, label: np.ndarray) -> tuple[np.ndarray, Any]:
    """Connected components of faces sharing a (welded) vertex and a colour label."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components

    key = np.round(v / max(float(np.ptp(v, 0).max()), 1e-9) * 1e5).astype(np.int64)
    _, weld = np.unique(key, axis=0, return_inverse=True)
    fv = weld.ravel()[faces[:, :, 0]]
    nf = len(faces)
    inc = coo_matrix((np.ones(3 * nf), (np.repeat(np.arange(nf), 3), fv.ravel())), shape=(nf, int(fv.max()) + 1)).tocsr()
    adj = (inc @ inc.T).tocoo()
    same = label[adj.row] == label[adj.col]
    g = coo_matrix((np.ones(int(same.sum())), (adj.row[same], adj.col[same])), shape=(nf, nf))
    return connected_components(g, directed=False)[1], adj


def fine_labels(lab: np.ndarray, area: np.ndarray, seed: int = 1) -> np.ndarray:
    """Per-face colour labels fine enough to separate eyes and a nose: FINE_K clusters of an area-weighted sample
    (scipy's k-means++, seeded), those closer than FINE_MERGE_DE merged."""
    from scipy.cluster.vq import kmeans2

    rng = np.random.default_rng(0)
    pick = rng.choice(len(lab), min(40000, len(lab)), p=area / area.sum())
    distinct = len(np.unique(np.round(lab[pick]), axis=0))
    k = max(1, min(FINE_K, distinct, len(pick) // 4))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # an empty cluster only means fewer colours: merging copes
        centres, _ = kmeans2(lab[pick], k, seed=seed, minit="++")
    label = np.argmin(((lab[:, None, :] - centres[None]) ** 2).sum(-1), 1)
    group = list(range(k))
    while True:
        best = None
        alive = sorted(set(group))
        for a in alive:
            for b in alive:
                if a < b:
                    d = float(np.linalg.norm(centres[a] - centres[b]))
                    if d < FINE_MERGE_DE and (best is None or d < best[0]):
                        best = (d, a, b)
        if best is None:
            break
        _, a, b = best
        wa, wb = area[label == a].sum(), area[label == b].sum()
        centres[a] = (centres[a] * wa + centres[b] * wb) / max(wa + wb, 1e-12)
        label[label == b] = a
        group = [a if g == b else g for g in group]
    return label


def detect(head: Head) -> Regions:
    """The head's coat and marking colours and its eye and nose faces."""
    v = head.v - (head.v.min(0) + head.v.max(0)) / 2
    v = v / max(float(np.ptp(v, 0).max()), 1e-9)
    faces = head.faces
    tri = v[faces[:, :, 0]]
    cross = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    area = 0.5 * np.linalg.norm(cross, axis=1)
    normal = cross / (np.linalg.norm(cross, axis=1, keepdims=True) + 1e-12)
    centre = tri.mean(1)
    bary = np.array([[1 / 3, 1 / 3, 1 / 3], [0.6, 0.2, 0.2], [0.2, 0.6, 0.2], [0.2, 0.2, 0.6]])
    rgb = _sample(head.texture, np.einsum("sk,fkj->fsj", bary, head.vt[faces[:, :, 1]])).mean(1)
    lab = srgb_to_lab(rgb)
    total = float(area.sum())
    rng = np.random.default_rng(0)
    pick = rng.choice(len(faces), min(20000, len(faces)), p=area / total)

    # fine colour regions, for finding the eyes and nose as components
    fine = fine_labels(lab, area)
    comp, adj = _components(v, faces, fine)
    n = int(comp.max()) + 1
    carea = np.bincount(comp, weights=area, minlength=n)
    ccen = np.stack([np.bincount(comp, weights=area * centre[:, i], minlength=n) for i in range(3)], 1) / carea[:, None]
    clab = np.stack([np.bincount(comp, weights=area * lab[:, i], minlength=n) for i in range(3)], 1) / carea[:, None]
    cnz = np.bincount(comp, weights=area * normal[:, 2], minlength=n) / carea
    border = comp[adj.row] != comp[adj.col]
    pairs = np.stack([comp[adj.row[border]], comp[adj.col[border]]], 1)

    def compact(i: int) -> float:
        m = comp == i
        if m.sum() < 6:
            return 0.0
        ev = np.sort(np.linalg.eigvalsh(np.cov((centre[m] - ccen[i]).T, aweights=area[m])))[::-1]
        return float(np.sqrt(max(ev[1], 1e-12) / max(ev[0], 1e-12)))

    def enclosure(i: int) -> float:
        nb = pairs[pairs[:, 0] == i, 1]
        return float(np.unique(nb, return_counts=True)[1].max() / len(nb)) if len(nb) else 0.0

    notes: list[str] = []
    tip = comp[int(np.argmax(centre[:, 2]))]
    nose = int(tip) if carea[tip] < 0.04 * total and compact(int(tip)) > 0.35 else None
    if nose is None:
        notes.append("no nose: the muzzle tip is not a separate colour")
    small = [i for i in range(n) if i != nose and 0.0008 < carea[i] / total < 0.03]
    looked = [{"component": int(i), "centre": [round(float(x), 3) for x in ccen[i]], "area": round(float(carea[i] / total), 4),
               "facing": round(float(cnz[i]), 2), "enclosed": round(enclosure(i), 2), "compact": round(compact(i), 2),
               "lab": [round(float(x), 1) for x in clab[i]]} for i in small]
    cand = [c["component"] for c in looked if c["facing"] > 0.15 and c["centre"][2] > -0.05 and c["enclosed"] >= 0.55
            and c["compact"] >= 0.4]
    pair, best = None, None
    for a in cand:
        for b in cand:
            if a < b and ccen[a, 0] * ccen[b, 0] < 0 and np.linalg.norm(clab[a] - clab[b]) < 15 and abs(ccen[a, 0]) > 0.04:
                if nose is not None and min(ccen[a, 1], ccen[b, 1]) < ccen[nose, 1]:
                    continue  # eyes sit above the nose
                d = float(np.linalg.norm(ccen[a] * [-1, 1, 1] - ccen[b]) + abs(np.log(carea[a] / carea[b])) * 0.05)
                if best is None or d < best:
                    best, pair = d, (a, b)
    if pair is None or best is None or best >= 0.06:
        pair = None
        notes.append("no eyes: no mirrored pair of small painted regions on the face")
    eye_faces = np.flatnonzero(np.isin(comp, pair)) if pair else np.zeros(0, int)
    nose_faces = np.flatnonzero(comp == nose) if nose is not None else np.zeros(0, int)

    rest = np.ones(len(faces), bool)
    rest[eye_faces] = rest[nose_faces] = False
    sample = pick[rest[pick]]
    c, frac, colours = palette(lab[sample], area[sample], rgb[sample])
    return Regions(colours=colours, fractions=[round(float(x), 4) for x in frac], lab=c,
                   eye_faces=eye_faces, nose_faces=nose_faces, notes=notes, candidates=looked)


def rasterise(vt: np.ndarray, faces: np.ndarray, size: int) -> np.ndarray:
    """(size, size) int: the face covering each texel (row 0 at v = 1), -1 where none does."""
    out = np.full((size, size), -1, np.int64)
    uv = vt[faces[:, :, 1]] * size
    uv[..., 1] = size - uv[..., 1]
    lo = np.clip(np.floor(uv.min(1)).astype(int), 0, size - 1)
    hi = np.clip(np.ceil(uv.max(1)).astype(int), 0, size - 1)
    for f in range(len(faces)):
        (x0, y0), (x1, y1) = lo[f], hi[f]
        xs, ys = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
        a, b, c = uv[f]
        den = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        if abs(den) < 1e-12:
            continue
        w0 = ((b[1] - c[1]) * (xs - c[0]) + (c[0] - b[0]) * (ys - c[1])) / den
        w1 = ((c[1] - a[1]) * (xs - c[0]) + (a[0] - c[0]) * (ys - c[1])) / den
        inside = (w0 >= -1e-6) & (w1 >= -1e-6) & (1 - w0 - w1 >= -1e-6)
        out[y0:y1 + 1, x0:x1 + 1][inside] = f
    return out


def masks(head: Head, regions: Regions, size: int = MASK_PX) -> dict[str, np.ndarray]:
    """Greyscale masks (size, size) uint8 by name, in the head's UVs: each texel takes the nearest region colour of the
    texture under it (smoothed by a 3x3 majority), the eyes and nose their faces; texels outside every UV island take
    their nearest island's value, so sampling at an island's edge never bleeds."""
    from PIL import Image
    from scipy.ndimage import distance_transform_edt, uniform_filter

    face_of = rasterise(head.vt, head.faces, size)
    covered = face_of >= 0
    small = np.asarray(Image.fromarray(head.texture).resize((size, size), Image.BOX), float)
    lab = srgb_to_lab(small)
    label = np.argmin(((lab[..., None, :] - regions.lab[None, None]) ** 2).sum(-1), -1)
    if len(regions.lab) > 1:
        votes = np.stack([uniform_filter((label == i).astype(float), 3) for i in range(len(regions.lab))], -1)
        label = votes.argmax(-1)
    _, (iy, ix) = distance_transform_edt(~covered, return_indices=True)
    label = label[iy, ix]
    face_of = face_of[iy, ix]
    out: dict[str, np.ndarray] = {}
    for i, name in enumerate([PATTERN, f"{PATTERN}_c"][: len(regions.colours) - 1], start=1):
        out[name] = np.where(label == i, 255, 0).astype(np.uint8)
    for name, fs in ((EYE, regions.eye_faces), (NOSE, regions.nose_faces)):
        if len(fs):
            out[name] = np.where(np.isin(face_of, fs), 255, 0).astype(np.uint8)
    return out


def named(h: str, names: dict[str, str]) -> dict[str, str]:
    """A colour ("#RRGGBB") as a texture colour, named after the nearest palette colour (in Lab)."""
    def lab(x: str) -> np.ndarray:
        return srgb_to_lab(np.array([int(x[i:i + 2], 16) for i in (1, 3, 5)], float))
    return {"name": min(names, key=lambda n: float(np.linalg.norm(lab(h) - lab(names[n])))), "hex": h}


def texture(regions: Regions, names: dict[str, str]) -> dict[str, Any]:
    """The kit's default texture (decision 132) for these regions: the detected colours, named after the nearest
    palette colour; the pattern `markings` when there is more than one colour."""
    def colour(h: str) -> dict[str, str]:
        return named(h, names)

    out: dict[str, Any] = {"base": colour(regions.colours[0]), "pattern": PATTERN if len(regions.colours) > 1 else "solid",
                           "markings": []}
    if len(regions.colours) > 1:
        out["secondary"] = colour(regions.colours[1])
    if len(regions.colours) > 2:
        out["tertiary"] = colour(regions.colours[2])
    return out
