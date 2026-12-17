"""Each breed's thumbnail, rendered when a release is packed: its kit in its default design, composed and
painted as the print is (kit_figure.build, the texture the kiosk paints, gate 7), at a three-quarter view from a
little above, on a transparent ground. The kiosk's breed index shows it in place of a generic dog.

The render is a z-buffer over every triangle at once: at a thumbnail's size a head's triangles cover a few pixels
each, so each pixel of a triangle's small bounding box is tested for all triangles in one pass, and the few larger
triangles one at a time. Each pixel samples the painted texture at its own UV, lit by its interpolated normal; the
image is drawn at SUPERSAMPLE times the size and scaled down, so its edges are smooth.

Two things are drawn as they look, not as they print. The nose is glossy: its texels (the gloss atlas, the nose's
mask) take a sharp highlight and a reflection of the sky, where the rest of the coat takes a faint broad one. Each
eye is a flat iris, a disc in the eye's colour with a black pupil at its centre, in the plane of the eye's circle,
under a glossy clear hemisphere of the circle's radius: the dome lets the iris through, tints it a little more at its
edge (Fresnel) and carries the light's highlight."""
from __future__ import annotations

import hashlib
import io
import json
import math
from typing import Any, Callable

import numpy as np

RENDERER = "kit-thumb-2"   # part of a thumbnail's cache key: a change to the render below changes it
SIZE = 256                 # pixels a side
SUPERSAMPLE = 2
TILE = 1024                # texels a side the head's texture is painted at
AZIMUTH = 28.0             # degrees round from the front, towards the pet's left
ELEVATION = 12.0           # degrees above the head's centre
MARGIN = 0.06              # of the image on each side
SMALL = 6                  # pixels: a triangle whose box is within this a side is drawn in the vectorised pass
LIGHT = np.array([-0.45, 0.55, 0.70])   # camera space (x right, y up, z towards the camera): from upper left, in front
AMBIENT = 0.42
PUPIL = 0.5                # the pupil's radius, of the iris's
EYE_SEGMENTS = 48          # round an iris and a dome
DOME_RINGS = 12            # from a dome's rim to its apex
DOME_CLEAR = 0.06          # how much of the sky a dome reflects looking straight in; towards its edge, all of it
GLOSS_POWER, GLOSS_PEAK = 160.0, 0.9    # a glossy surface's highlight: its sharpness and its height
COAT_POWER, COAT_PEAK = 24.0, 0.12      # the coat's: broad and faint


def view(azimuth: float = AZIMUTH, elevation: float = ELEVATION) -> np.ndarray:
    """World (print frame: Z up, the pet facing -Y) to camera (x right, y up, z towards the camera)."""
    a, e = math.radians(azimuth), math.radians(elevation)
    rz = np.array([[math.cos(a), math.sin(a), 0], [-math.sin(a), math.cos(a), 0], [0, 0, 1]])
    to_cam = np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]])
    tilt = np.array([[1, 0, 0], [0, math.cos(e), -math.sin(e)], [0, math.sin(e), math.cos(e)]])
    return tilt @ to_cam @ rz


def vertex_normals(co: np.ndarray, tris: np.ndarray) -> np.ndarray:
    fn = np.cross(co[tris[:, 1]] - co[tris[:, 0]], co[tris[:, 2]] - co[tris[:, 0]])   # area weighted
    n = np.zeros_like(co)
    for k in range(3):
        np.add.at(n, tris[:, k], fn)
    return n / (np.linalg.norm(n, axis=1, keepdims=True) + 1e-12)


def rasterise(xy: np.ndarray, z: np.ndarray, tris: np.ndarray, size: int) -> tuple[np.ndarray, np.ndarray]:
    """(tri (size, size) int, -1 empty; barycentrics (size, size, 3)): the nearest triangle at each pixel centre.
    `xy` in pixels (x right, y down), `z` larger nearer."""
    x, y = xy[tris, 0], xy[tris, 1]   # (t, 3)
    x0, y0 = np.floor(x.min(1) - 0.5).astype(int) + 1, np.floor(y.min(1) - 0.5).astype(int) + 1
    x1, y1 = np.floor(x.max(1) - 0.5).astype(int), np.floor(y.max(1) - 0.5).astype(int)
    den = (y[:, 1] - y[:, 2]) * (x[:, 0] - x[:, 2]) + (x[:, 2] - x[:, 1]) * (y[:, 0] - y[:, 2])
    live = (np.abs(den) > 1e-12) & (x1 >= x0) & (y1 >= y0) & (x1 >= 0) & (y1 >= 0) & (x0 < size) & (y0 < size)
    small = live & (x1 - x0 < SMALL) & (y1 - y0 < SMALL)
    pix, depth, tri, bar = [], [], [], []

    def test(ids: np.ndarray, px: np.ndarray, py: np.ndarray) -> None:
        cx, cy = px + 0.5, py + 0.5
        xs, ys, d = x[ids], y[ids], den[ids]
        a = ((ys[:, 1] - ys[:, 2]) * (cx - xs[:, 2]) + (xs[:, 2] - xs[:, 1]) * (cy - ys[:, 2])) / d
        b = ((ys[:, 2] - ys[:, 0]) * (cx - xs[:, 2]) + (xs[:, 0] - xs[:, 2]) * (cy - ys[:, 2])) / d
        c = 1.0 - a - b
        ok = (a >= -1e-9) & (b >= -1e-9) & (c >= -1e-9) & (px >= 0) & (py >= 0) & (px < size) & (py < size)
        bc = np.stack([a, b, c], -1)[ok]
        pix.append(py[ok] * size + px[ok])
        depth.append((bc * z[tris[ids[ok]]]).sum(1))
        tri.append(ids[ok])
        bar.append(bc)

    ids = np.nonzero(small)[0]
    for dy in range(SMALL):
        for dx in range(SMALL):
            keep = (x0[ids] + dx <= x1[ids]) & (y0[ids] + dy <= y1[ids])
            k = ids[keep]
            test(k, x0[k] + dx, y0[k] + dy)
    for i in np.nonzero(live & ~small)[0]:   # the few larger triangles, one at a time
        gx, gy = np.meshgrid(np.arange(max(x0[i], 0), min(x1[i], size - 1) + 1), np.arange(max(y0[i], 0), min(y1[i], size - 1) + 1))
        test(np.full(gx.size, i), gx.ravel(), gy.ravel())
    out_tri = np.full(size * size, -1, np.int64)
    out_bar = np.zeros((size * size, 3))
    if pix:
        p, d, t, b = (np.concatenate(v) for v in (pix, depth, tri, bar))
        order = np.lexsort((-d, p))   # by pixel, nearest first
        first = order[np.r_[True, p[order][1:] != p[order][:-1]]]
        out_tri[p[first]], out_bar[p[first]] = t[first], b[first]
    return out_tri.reshape(size, size), out_bar.reshape(size, size, 3)


def _basis(axis: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Two unit vectors at right angles to `axis` and to each other."""
    a = axis / np.linalg.norm(axis)
    u = np.cross(a, [0.0, 0.0, 1.0] if abs(a[2]) < 0.9 else [1.0, 0.0, 0.0])
    u /= np.linalg.norm(u)
    return u, np.cross(a, u)


def iris(eye: dict[str, Any], n: int = EYE_SEGMENTS) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(vertices, triangles, each vertex's place on the disc in radii): the eye's iris, a fan in its circle's plane."""
    u, w = _basis(np.asarray(eye["axis"], np.float64))
    phi = np.linspace(0, 2 * math.pi, n, endpoint=False)
    local = np.vstack([[0.0, 0.0], np.stack([np.cos(phi), np.sin(phi)], 1)])
    co = np.asarray(eye["centre"], np.float64) + eye["radius"] * (local[:, :1] * u + local[:, 1:] * w)
    tris = np.stack([np.zeros(n, int), 1 + np.arange(n), 1 + (np.arange(n) + 1) % n], 1)
    return co, tris, local


def dome(eye: dict[str, Any], n: int = EYE_SEGMENTS, rings: int = DOME_RINGS) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(vertices, triangles, normals): the hemisphere over the eye's iris, its rim the eye's circle, bulging the way
    the eye looks."""
    a = np.asarray(eye["axis"], np.float64)
    a = a / np.linalg.norm(a)
    u, w = _basis(a)
    theta = np.linspace(math.pi / 2, 0, rings + 1)[:-1]   # from the rim towards the apex
    phi = np.linspace(0, 2 * math.pi, n, endpoint=False)
    t, f = np.meshgrid(theta, phi, indexing="ij")
    dirs = (np.sin(t)[..., None] * (np.cos(f)[..., None] * u + np.sin(f)[..., None] * w) + np.cos(t)[..., None] * a).reshape(-1, 3)
    dirs = np.vstack([dirs, a])
    apex = len(dirs) - 1
    tris = []
    for i in range(rings):
        for j in range(n):
            p, q = i * n + j, i * n + (j + 1) % n
            if i + 1 < rings:
                tris += [[p, q, p + n], [q, q + n, p + n]]
            else:
                tris.append([p, q, apex])
    return np.asarray(eye["centre"], np.float64) + eye["radius"] * dirs, np.asarray(tris), dirs


def _sample(img: np.ndarray, uv: np.ndarray) -> np.ndarray:
    """img ((h, w) or (h, w, c)) sampled bilinearly at each uv (v up, image rows top down)."""
    h, w = img.shape[:2]
    u = np.clip(uv[:, 0] * w - 0.5, 0, w - 1)
    v = np.clip((1 - uv[:, 1]) * h - 0.5, 0, h - 1)
    i0, j0 = np.floor(v).astype(int), np.floor(u).astype(int)
    i1, j1 = np.minimum(i0 + 1, h - 1), np.minimum(j0 + 1, w - 1)
    fv, fu = v - i0, u - j0
    if img.ndim == 3:
        fv, fu = fv[:, None], fu[:, None]
    a = img.astype(np.float64)
    return a[i0, j0] * (1 - fu) * (1 - fv) + a[i0, j1] * fu * (1 - fv) + a[i1, j0] * (1 - fu) * fv + a[i1, j1] * fu * fv


def _depth(z: np.ndarray, tris: np.ndarray, tri: np.ndarray, bar: np.ndarray) -> np.ndarray:
    d = np.full(tri.shape, -np.inf)
    hit = tri >= 0
    d[hit] = (bar[hit] * z[tris[tri[hit]]]).sum(1)
    return d


def render(co: np.ndarray, tris: np.ndarray, corner_uv: np.ndarray, atlas: np.ndarray, size: int = SIZE,
           gloss: np.ndarray | None = None, eyes: list[dict[str, Any]] | None = None, eye_colour: str = "#3B2412") -> np.ndarray:
    """(size, size, 4) uint8 RGBA: the mesh (print frame) with its texture (`corner_uv` (t, 3, 2), image rows top
    down), glossy where `gloss` (the atlas's (h, w) in [0, 1]) is, and each of `eyes` ({centre, axis, radius}, the
    print frame) an iris in `eye_colour` under a clear dome; framed to fill the image within MARGIN."""
    from PIL import Image

    eyes = eyes or []
    V = view()
    big = size * SUPERSAMPLE
    irises = [iris(e) for e in eyes]
    domes = [dome(e) for e in eyes]
    # the opaque surfaces: the mesh, then each iris
    all_co, all_tris, kind, n0 = [co], [tris], [np.full(len(tris), -1)], len(co)
    disc_local = [np.zeros((len(co), 2))]
    normals = [vertex_normals(co, tris)]
    for k, (ico, itr, loc) in enumerate(irises):
        all_co.append(ico)
        all_tris.append(itr + n0)
        kind.append(np.full(len(itr), k))
        disc_local.append(loc)
        normals.append(np.tile(np.asarray(eyes[k]["axis"], np.float64), (len(ico), 1)))
        n0 += len(ico)
    oco, otris, okind = np.vstack(all_co), np.vstack(all_tris), np.concatenate(kind)
    olocal, onorm = np.vstack(disc_local), np.vstack(normals) @ V.T
    cam = oco @ V.T
    frame = np.vstack([cam] + [d[0] @ V.T for d in domes])
    lo, hi = frame[:, :2].min(0), frame[:, :2].max(0)
    scale = big * (1 - 2 * MARGIN) / max(float((hi - lo).max()), 1e-9)
    mid = (lo + hi) / 2

    def to_px(c: np.ndarray) -> np.ndarray:
        return np.stack([(c[:, 0] - mid[0]) * scale + big / 2, big / 2 - (c[:, 1] - mid[1]) * scale], -1)

    tri, bar = rasterise(to_px(cam), cam[:, 2], otris, big)
    depth = _depth(cam[:, 2], otris, tri, bar)
    hit = tri >= 0
    t, b = tri[hit], bar[hit]
    k = okind[t]
    on_mesh = k < 0
    colour = np.zeros((len(t), 3))
    shine = np.zeros(len(t))
    uv = (corner_uv[t[on_mesh]] * b[on_mesh][..., None]).sum(1)
    colour[on_mesh] = _sample(atlas, uv) / 255.0
    if gloss is not None:
        shine[on_mesh] = np.clip(_sample(gloss, uv), 0, 1)
    if (~on_mesh).any():
        loc = (olocal[otris[t[~on_mesh]]] * b[~on_mesh][..., None]).sum(1)
        rho = np.linalg.norm(loc, axis=1)
        edge = 1.5 / max(scale * min(e["radius"] for e in eyes), 1e-9)   # a pixel and a half, in radii
        pupil = np.clip((PUPIL + edge / 2 - rho) / edge, 0, 1)[:, None]
        from .kit_figure import hex_rgb
        colour[~on_mesh] = hex_rgb(eye_colour) / 255.0 * (1 - pupil)
    n = (onorm[otris[t]] * b[..., None]).sum(1)
    n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-12
    n[n[:, 2] < 0] *= -1   # a back face seen through a gap: lit as its front
    ld = LIGHT / np.linalg.norm(LIGHT)
    half = (ld + [0, 0, 1]) / np.linalg.norm(ld + [0, 0, 1])
    diffuse = np.clip(n @ ld, 0, 1)
    nh = np.clip(n @ half, 0, 1)
    spec = (1 - shine) * nh ** COAT_POWER * COAT_PEAK + shine * (nh ** GLOSS_POWER * GLOSS_PEAK + _sky(n) * _fresnel(n[:, 2], 0.04) * 0.5)
    lit = np.clip(colour * (AMBIENT + (1 - AMBIENT) * diffuse)[:, None] + spec[:, None], 0, 1)
    img = np.zeros((big, big, 4))
    img[hit, :3] = lit
    img[hit, 3] = 1.0
    if domes:   # the clear domes over what is drawn, where nothing opaque is in front of them
        dco = np.vstack([d[0] for d in domes])
        offs = np.cumsum([0] + [len(d[0]) for d in domes])
        dtris = np.vstack([d[1] + o for d, o in zip(domes, offs)])
        dnorm = np.vstack([d[2] for d in domes]) @ V.T
        dcam = dco @ V.T
        dtri, dbar = rasterise(to_px(dcam), dcam[:, 2], dtris, big)
        front = (dtri >= 0) & (_depth(dcam[:, 2], dtris, dtri, dbar) > depth)
        dn = (dnorm[dtris[dtri[front]]] * dbar[front][..., None]).sum(1)
        dn /= np.linalg.norm(dn, axis=1, keepdims=True) + 1e-12
        dn[dn[:, 2] < 0] *= -1
        reflect = np.clip(DOME_CLEAR + _fresnel(dn[:, 2], DOME_CLEAR) * (1 - DOME_CLEAR), 0, 1)
        high = np.clip(dn @ half, 0, 1) ** (GLOSS_POWER * 2) * 1.2 + np.clip(dn @ half, 0, 1) ** 30 * 0.08
        under = img[front, :3]
        a_under = img[front, 3]
        sky = _sky(dn)[:, None]
        alpha = np.clip(a_under + (1 - a_under) * np.clip(reflect + high, 0, 1), 1e-6, 1)
        pre = under * a_under[:, None] * (1 - reflect[:, None]) + sky * reflect[:, None] + high[:, None]
        img[front, :3] = np.clip(pre / alpha[:, None], 0, 1)
        img[front, 3] = alpha
    rgba = Image.fromarray((img * 255 + 0.5).astype(np.uint8), "RGBA")
    # scale premultiplied, so the transparent ground's black does not darken the edge
    pre = np.asarray(rgba).astype(np.float64)
    pre[..., :3] *= pre[..., 3:4] / 255.0
    chans = [np.asarray(Image.fromarray(pre[..., k].astype(np.float32), "F").resize((size, size), Image.BOX)) for k in range(4)]
    alpha = chans[3]
    rgb = np.stack(chans[:3], -1) / np.maximum(alpha[..., None] / 255.0, 1e-6)
    out = np.dstack([np.clip(rgb, 0, 255), alpha])
    return (out + 0.5).astype(np.uint8)


def _fresnel(cos: np.ndarray, f0: float) -> np.ndarray:
    """Schlick's: the share of light a clear surface reflects, seen at this cosine from its normal."""
    return f0 + (1 - f0) * (1 - np.clip(cos, 0, 1)) ** 5


def _sky(n: np.ndarray) -> np.ndarray:
    """The brightness of what a mirror of normal n (camera space) reflects towards the camera: a sky, bright above
    and dim below."""
    r = 2 * n[:, 2:3] * n - [0.0, 0.0, 1.0]   # the view ray (0, 0, -1) reflected
    return 0.25 + 0.65 * np.clip(r[:, 1] * 0.5 + 0.5, 0, 1)


def png(rgba: np.ndarray) -> bytes:
    from PIL import Image

    buf = io.BytesIO()
    Image.fromarray(rgba, "RGBA").save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def kit_thumbnail(manifest: dict[str, Any], read: Callable[[str], bytes], kit: dict[str, Any], size: int = SIZE) -> bytes:
    """A breed's thumbnail (PNG): its kit's default design, composed and painted as the print is."""
    from . import kit_figure
    from .composition import sample_kit
    from .release import Release

    class Files(Release):   # the release being packed, read from its files
        def file(self, path: str) -> bytes:
            return read(path)

    rel = Files(manifest, None)  # type: ignore[arg-type]
    comp = sample_kit(manifest, kit["breed_id"])
    extra: dict[str, Any] = {}
    mesh, co, atlas = kit_figure.build(manifest["species"], kit, comp, rel.file, rel.mask_file, tile=TILE, draw=rel.artwork_mask,
                                       extra=extra)
    corner_uv = np.asarray(mesh.uv, np.float64).reshape(len(mesh.tri_verts), 3, 2)
    return png(render(np.asarray(co, np.float64), np.asarray(mesh.tri_verts, np.int64), corner_uv, atlas, size,
                      gloss=extra["gloss"], eyes=extra["eyes"], eye_colour=comp.get("eye_colour") or "#3B2412"))


def kit_key(manifest: dict[str, Any], read: Callable[[str], bytes], kit: dict[str, Any]) -> str:
    """A hash of everything a kit's thumbnail is drawn from: the renderer, the kit, its part files, the masks and
    vector maps of its parts' templates and the artworks drawn on them. Equal keys, equal thumbnails."""
    h = hashlib.sha256(RENDERER.encode())
    h.update(json.dumps({k: v for k, v in kit.items() if k not in ("committed_at", "committed_by", "label")}, sort_keys=True).encode())
    layouts = {p.get("uv_layout") for p in kit.get("parts", [])}
    paths = sorted({p["mesh"]["file"] for p in kit.get("parts", [])}
                   | {mk["file"] for mk in manifest.get("masks") or [] if mk.get("uv_layout") in layouts}
                   | {mp["file"] for mp in manifest.get("maps") or [] if mp.get("uv_layout") in layouts})
    for p in paths:
        h.update(p.encode())
        h.update(hashlib.sha256(read(p)).digest())
    h.update(json.dumps(manifest.get("artworks") or [], sort_keys=True).encode())
    return h.hexdigest()


def kit_thumbnails(manifest: dict[str, Any], read: Callable[[str], bytes], cache_get: Callable[[str], bytes | None] | None = None,
                   cache_put: Callable[[str, bytes], None] | None = None, log: Callable[[str], None] | None = None) -> dict[str, bytes]:
    """breed_id -> thumbnail for every kit in a release being packed; a kit whose key the cache has is not drawn
    again (a publish redraws only the kits that changed)."""
    out = {}
    for kit in manifest.get("kits") or []:
        key = f"thumbs/kits/{kit_key(manifest, read, kit)}.png"
        got = cache_get(key) if cache_get else None
        if got is None:
            got = kit_thumbnail(manifest, read, kit)
            if cache_put:
                cache_put(key, got)
            if log:
                log(f"thumbnail drawn: {kit['breed_id']}")
        out[kit["breed_id"]] = got
    return out
