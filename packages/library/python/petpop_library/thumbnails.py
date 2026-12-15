"""Each breed's thumbnail, rendered when a release is packed (decision 210): its kit in its default design, composed and
painted as the print is (kit_figure.build, the texture the kiosk paints, gate 7), at a three-quarter view from a
little above, on a transparent ground. The kiosk's breed index shows it in place of a generic dog.

The render is a z-buffer over every triangle at once: at a thumbnail's size a head's triangles cover a few pixels
each, so each pixel of a triangle's small bounding box is tested for all triangles in one pass, and the few larger
triangles one at a time. Each pixel samples the painted texture at its own UV, lit by its interpolated normal; the
image is drawn at SUPERSAMPLE times the size and scaled down, so its edges are smooth."""
from __future__ import annotations

import hashlib
import io
import json
import math
from typing import Any, Callable

import numpy as np

RENDERER = "kit-thumb-1"   # part of a thumbnail's cache key: a change to the render below changes it
SIZE = 256                 # pixels a side
SUPERSAMPLE = 2
TILE = 1024                # texels a side the head's texture is painted at
AZIMUTH = 28.0             # degrees round from the front, towards the pet's left
ELEVATION = 12.0           # degrees above the head's centre
MARGIN = 0.06              # of the image on each side
SMALL = 6                  # pixels: a triangle whose box is within this a side is drawn in the vectorised pass
LIGHT = np.array([-0.45, 0.55, 0.70])   # camera space (x right, y up, z towards the camera): from upper left, in front
AMBIENT = 0.42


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


def render(co: np.ndarray, tris: np.ndarray, corner_uv: np.ndarray, atlas: np.ndarray, size: int = SIZE) -> np.ndarray:
    """(size, size, 4) uint8 RGBA: the mesh (print frame) with its texture (`corner_uv` (t, 3, 2), image rows top
    down), framed to fill the image within MARGIN."""
    from PIL import Image

    big = size * SUPERSAMPLE
    cam = co @ view().T
    lo, hi = cam[:, :2].min(0), cam[:, :2].max(0)
    scale = big * (1 - 2 * MARGIN) / max(float((hi - lo).max()), 1e-9)
    mid = (lo + hi) / 2
    xy = np.stack([(cam[:, 0] - mid[0]) * scale + big / 2, big / 2 - (cam[:, 1] - mid[1]) * scale], -1)
    tri, bar = rasterise(xy, cam[:, 2], tris, big)
    hit = tri >= 0
    t, b = tri[hit], bar[hit]
    uv = (corner_uv[t] * b[..., None]).sum(1)
    h, w, _ = atlas.shape
    u = np.clip(uv[:, 0] * w - 0.5, 0, w - 1)
    v = np.clip((1 - uv[:, 1]) * h - 0.5, 0, h - 1)
    i0, j0 = np.floor(v).astype(int), np.floor(u).astype(int)
    i1, j1 = np.minimum(i0 + 1, h - 1), np.minimum(j0 + 1, w - 1)
    fv, fu = (v - i0)[:, None], (u - j0)[:, None]
    a = atlas.astype(np.float64)
    albedo = (a[i0, j0] * (1 - fu) * (1 - fv) + a[i0, j1] * fu * (1 - fv) + a[i1, j0] * (1 - fu) * fv + a[i1, j1] * fu * fv) / 255.0
    n = (vertex_normals(co, tris) @ view().T)[tris[t]]
    n = (n * b[..., None]).sum(1)
    n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-12
    n[n[:, 2] < 0] *= -1   # a back face seen through a gap: lit as its front
    ld = LIGHT / np.linalg.norm(LIGHT)
    diffuse = np.clip(n @ ld, 0, 1)
    spec = np.clip((n @ ((ld + [0, 0, 1]) / np.linalg.norm(ld + [0, 0, 1]))), 0, 1) ** 24 * 0.12
    lit = np.clip(albedo * (AMBIENT + (1 - AMBIENT) * diffuse)[:, None] + spec[:, None], 0, 1)
    img = np.zeros((big, big, 4))
    img[hit, :3] = lit
    img[hit, 3] = 1.0
    rgba = Image.fromarray((img * 255 + 0.5).astype(np.uint8), "RGBA")
    # scale premultiplied, so the transparent ground's black does not darken the edge
    pre = np.asarray(rgba).astype(np.float64)
    pre[..., :3] *= pre[..., 3:4] / 255.0
    chans = [np.asarray(Image.fromarray(pre[..., k].astype(np.float32), "F").resize((size, size), Image.BOX)) for k in range(4)]
    alpha = chans[3]
    rgb = np.stack(chans[:3], -1) / np.maximum(alpha[..., None] / 255.0, 1e-6)
    out = np.dstack([np.clip(rgb, 0, 255), alpha])
    return (out + 0.5).astype(np.uint8)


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
    mesh, co, atlas = kit_figure.build(manifest["species"], kit, comp, rel.file, rel.mask_file, tile=TILE, draw=rel.artwork_mask)
    corner_uv = np.asarray(mesh.uv, np.float64).reshape(len(mesh.tri_verts), 3, 2)
    return png(render(np.asarray(co, np.float64), np.asarray(mesh.tri_verts, np.int64), corner_uv, atlas, size))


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
