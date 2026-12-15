"""Each breed's thumbnail, rendered when a release is packed (decision 210)."""
import io
from pathlib import Path

import numpy as np
from PIL import Image

import backend  # noqa: F401  (puts packages/*/python on sys.path)
from petpop_library import release
from petpop_library import thumbnails as T

FIXTURE = Path(__file__).resolve().parents[2] / "fixtures" / "library" / "release-dog-1.tar"


def grid(n: int = 24):
    """A square sheet facing the camera at azimuth 0 (print frame: x across, z up, the front at -y), in n x n quads."""
    g = np.linspace(-1, 1, n + 1)
    xs, zs = np.meshgrid(g, g)
    co = np.stack([xs.ravel(), np.zeros(xs.size), zs.ravel()], 1)
    uv = np.stack([(xs.ravel() + 1) / 2, (zs.ravel() + 1) / 2], 1)
    idx = np.arange((n + 1) ** 2).reshape(n + 1, n + 1)
    a, b, c, d = idx[:-1, :-1].ravel(), idx[:-1, 1:].ravel(), idx[1:, 1:].ravel(), idx[1:, :-1].ravel()
    tris = np.concatenate([np.stack([a, b, c], 1), np.stack([a, c, d], 1)])
    return co, tris, uv[tris]


def test_every_pixel_of_a_sheet_is_covered_once_and_takes_its_texture(monkeypatch):
    monkeypatch.setattr(T, "AZIMUTH", 0.0)
    monkeypatch.setattr(T, "ELEVATION", 0.0)
    monkeypatch.setattr(T, "view", lambda azimuth=0.0, elevation=0.0: np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]], float))
    co, tris, corner_uv = grid()
    atlas = np.zeros((64, 64, 3), np.uint8)
    atlas[:, :32] = (255, 0, 0)    # the left half of the texture red, the right blue (image rows top down)
    atlas[:, 32:] = (0, 0, 255)
    img = T.render(co, tris, corner_uv, atlas, size=64)
    a = img[..., 3]
    inner = a[8:-8, 8:-8]
    assert inner.min() == 255                         # no holes between triangles
    assert a[:2].max() == 0 and a[:, :2].max() == 0   # the margin is clear
    left, right = img[32, 12, :3].astype(int), img[32, 52, :3].astype(int)
    assert left[0] > 3 * left[2] and right[2] > 3 * right[0]


def test_the_nearest_triangle_wins():
    xy = np.array([[0, 0], [10, 0], [0, 10], [0, 0], [10, 0], [0, 10]], float)
    tris = np.array([[0, 1, 2], [3, 4, 5]])
    z = np.array([1.0, 1.0, 1.0, 2.0, 2.0, 2.0])   # the second is nearer
    tri, bar = T.rasterise(xy, z, tris, 12)
    assert (tri[tri >= 0] == 1).all() and np.allclose(bar[tri >= 0].sum(-1), 1)


def test_a_kits_thumbnail_is_drawn_once_and_again_only_when_it_changes():
    manifest, files = release.read(FIXTURE.read_bytes())
    kit = next(k for k in manifest["kits"] if k["breed_id"] == "shiba_inu")
    store: dict[str, bytes] = {}
    drawn: list[str] = []
    first = T.kit_thumbnails(manifest, files.__getitem__, store.get, store.__setitem__, drawn.append)
    assert set(first) == {"labrador", "shiba_inu"} and len(drawn) == 2
    img = Image.open(io.BytesIO(first["shiba_inu"]))
    assert img.size == (T.SIZE, T.SIZE) and img.mode == "RGBA"
    alpha = np.asarray(img)[..., 3]
    assert 0.2 < (alpha > 0).mean() < 0.9                # the head, on a transparent ground
    again = T.kit_thumbnails(manifest, files.__getitem__, store.get, store.__setitem__, drawn.append)
    assert again == first and len(drawn) == 2            # nothing changed: nothing drawn
    mask = next(mk["file"] for mk in manifest["masks"] if mk["uv_layout"] == kit["parts"][0]["uv_layout"])
    changed = {**files, mask: files[mask] + b"\0"}
    T.kit_thumbnails(manifest, changed.__getitem__, store.get, store.__setitem__, drawn.append)
    assert drawn[2:] == ["thumbnail drawn: shiba_inu"]   # only the kit whose mask changed


def test_the_release_carries_each_kits_thumbnail():
    manifest, files = release.read(FIXTURE.read_bytes())
    assert manifest["release_schema"] == "3.3" and release.release_errors(manifest) == []
    for kit in manifest["kits"]:
        assert kit["thumbnail"].startswith(f"thumbs/kits/{kit['breed_id']}-") and files[kit["thumbnail"]][:4] == b"\x89PNG"
    broken = {**manifest, "kits": [{**manifest["kits"][0], "thumbnail": "thumbs/kits/missing.png"}, *manifest["kits"][1:]]}
    assert any("missing.png is not in the release" in e for e in release.release_errors(broken))
