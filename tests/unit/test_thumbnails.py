"""Each breed's thumbnail, rendered when a release is packed."""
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
    assert manifest["release_schema"] == "3.4" and release.release_errors(manifest) == []
    for kit in manifest["kits"]:
        assert kit["thumbnail"].startswith(f"thumbs/kits/{kit['breed_id']}-") and files[kit["thumbnail"]][:4] == b"\x89PNG"
    broken = {**manifest, "kits": [{**manifest["kits"][0], "thumbnail": "thumbs/kits/missing.png"}, *manifest["kits"][1:]]}
    assert any("missing.png is not in the release" in e for e in release.release_errors(broken))


FRONT = np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]], float)   # the camera straight in front (print frame: -y front)


def test_an_eye_is_an_iris_with_a_black_pupil_under_a_glossy_dome(monkeypatch):
    monkeypatch.setattr(T, "view", lambda azimuth=0.0, elevation=0.0: FRONT)
    co, tris, corner_uv = grid()
    atlas = np.full((8, 8, 3), 200, np.uint8)   # a pale sheet
    eye = {"centre": np.array([0.0, -0.01, 0.0]), "axis": np.array([0.0, -1.0, 0.0]), "radius": 0.5}
    plain = T.render(co, tris, corner_uv, atlas, size=128)
    img = T.render(co, tris, corner_uv, atlas, size=128, eyes=[eye], eye_colour="#3070C0")
    c = 64   # the eye's centre on the image
    lum = img[..., :3].astype(int).sum(-1)
    assert lum[c - 3:c + 3, c - 3:c + 3].mean() < 150             # the pupil, black, at its centre
    ring = img[c, c + 20, :3].astype(int)                           # between the pupil and the rim: the eye's colour
    assert ring[2] > ring[0] + 40
    assert (lum[c - 32:c + 32, c - 32:c + 32] > 700).any()          # the dome's highlight
    assert (np.abs(plain[:, :20].astype(int) - img[:, :20].astype(int)) <= 1).all()   # away from the eye, nothing


def test_the_nose_is_glossy_where_the_coat_is_matte(monkeypatch):
    monkeypatch.setattr(T, "view", lambda azimuth=0.0, elevation=0.0: FRONT)
    from petpop_library.thumbnails import dome
    co, tris, _ = dome({"centre": np.zeros(3), "axis": np.array([0.0, -1.0, 0.0]), "radius": 1.0}, n=96, rings=48)
    corner_uv = np.full((len(tris), 3, 2), 0.5)
    atlas = np.full((4, 4, 3), 30, np.uint8)   # a dark surface, as a nose is
    matte = T.render(co, tris, corner_uv, atlas, size=96, gloss=np.zeros((4, 4)))
    glossy = T.render(co, tris, corner_uv, atlas, size=96, gloss=np.ones((4, 4)))
    assert glossy[..., :3].max() > matte[..., :3].max() + 60     # a sharp bright highlight
    assert (glossy[..., 3] == matte[..., 3]).all()


def test_a_heads_eyes_follow_its_upload_and_its_placement():
    from petpop_library import parts as P
    circle = {"radius": 2.0, "centre_L": [5.0, 1.0, 6.0], "axis_L": [0.4, 0.0, 0.9], "centre_R": [-5.0, 1.0, 6.0], "axis_R": [-0.4, 0.0, 0.9]}
    M = np.diag([2.0, 2.0, 2.0, 1.0])
    M[:3, 3] = [0.0, 10.0, 0.0]
    eyes = P.place_eyes(circle, M.tolist())
    assert eyes["radius"] == 4.0 and eyes["L"]["centre"] == [10.0, 12.0, 12.0]
    assert np.isclose(np.linalg.norm(eyes["R"]["axis"]), 1.0) and eyes["R"]["axis"][0] < 0
    assert P.place_eyes(circle)["L"]["centre"] == [5.0, 1.0, 6.0]


def test_the_fixture_busts_eyes_reach_its_thumbnail_as_domes():
    manifest, files = release.read(FIXTURE.read_bytes())
    kit = next(k for k in manifest["kits"] if k["breed_id"] == "shiba_inu")
    head = next(p for p in kit["parts"] if p["kind"] == "head")
    assert set(head["eyes"]) == {"radius", "L", "R"} and head["eyes"]["L"]["centre"][0] > 0
    from petpop_library import kit_figure
    from petpop_library.composition import sample_kit
    rel = release.Release(manifest, None)  # type: ignore[arg-type]
    rel.file = files.__getitem__  # type: ignore[method-assign]
    extra: dict = {}
    kit_figure.build("dog", kit, sample_kit(manifest, "shiba_inu"), rel.file, rel.mask_file, tile=256, draw=rel.artwork_mask, extra=extra)
    assert len(extra["eyes"]) == 2 and extra["gloss"].max() > 0.9    # both eyes placed; the nose glossy
    left = next(e for e in extra["eyes"] if e["centre"][0] > 0)
    assert left["axis"][1] < 0   # the print frame's front is -y: the eye looks forwards
