"""A head's colour regions from its own texture (decision 151, petpop_library.head_regions)."""
from __future__ import annotations

import numpy as np
import pytest

from petpop_library import head_regions as H

ORANGE, WHITE, BROWN, BLACK = (232, 130, 40), (245, 240, 230), (70, 40, 20), (25, 22, 20)
EYES = ((0.35, 0.3), (-0.35, 0.3))  # (x, y) on the unit sphere, front-facing


def _direction(u: np.ndarray, v: np.ndarray) -> np.ndarray:
    lon = (u - 0.5) * 2 * np.pi
    lat = (v - 0.5) * np.pi
    return np.stack([np.cos(lat) * np.sin(lon), np.sin(lat), np.cos(lat) * np.cos(lon)], -1)


def sphere_head(size: int = 256, nlat: int = 64, nlon: int = 128, marking: bool = True, eyes: bool = True,
                nose: bool = True) -> H.Head:
    """A unit sphere facing +Z, UV-mapped by longitude/latitude (a seam at the back), its texture painted with an
    orange coat, a white cap above y = 0.5, brown eyes and a black nose at the front."""
    us, vs = np.linspace(0, 1, nlon + 1), np.linspace(0, 1, nlat + 1)
    uu, vv = np.meshgrid(us, vs)
    pos = _direction(uu, vv).reshape(-1, 3)
    uv = np.stack([uu, vv], -1).reshape(-1, 2)
    faces = []
    for i in range(nlat):
        for j in range(nlon):
            a, b, c, d = i * (nlon + 1) + j, i * (nlon + 1) + j + 1, (i + 1) * (nlon + 1) + j + 1, (i + 1) * (nlon + 1) + j
            for tri in ((a, b, c), (a, c, d)):
                p = pos[list(tri)]
                n = np.cross(p[1] - p[0], p[2] - p[0])
                if np.dot(n, p.mean(0)) < 0:
                    tri = (tri[0], tri[2], tri[1])
                faces.append([(k, k) for k in tri])
    py, px = np.mgrid[0:size, 0:size]
    d = _direction((px + 0.5) / size, 1 - (py + 0.5) / size)
    tex = np.empty((size, size, 3), np.uint8)
    tex[:] = ORANGE
    if marking:
        tex[d[..., 1] > 0.5] = WHITE
    if eyes:
        for x, y in EYES:
            e = np.array([x, y, np.sqrt(1 - x * x - y * y)])
            tex[(d @ e) > np.cos(0.12)] = BROWN
    if nose:
        tex[(d @ np.array([0, 0, 1.0])) > np.cos(0.2)] = BLACK
    return H.Head(v=pos, vt=uv, faces=np.asarray(faces), texture=tex)


def _hex_rgb(h: str) -> np.ndarray:
    return np.array([int(h[i:i + 2], 16) for i in (1, 3, 5)], float)


def test_coat_marking_eyes_and_nose_are_found():
    head = sphere_head()
    r = H.detect(head)
    assert len(r.colours) == 2
    assert np.abs(_hex_rgb(r.colours[0]) - ORANGE).max() <= 6
    assert np.abs(_hex_rgb(r.colours[1]) - WHITE).max() <= 6
    assert r.fractions[0] > r.fractions[1] > 0.2
    centres = head.v[head.faces[:, :, 0]].mean(1)
    assert len(r.nose_faces) and centres[r.nose_faces, 2].min() > 0.95
    eyes = centres[r.eye_faces]
    assert len(eyes) and set(np.sign(eyes[:, 0]).astype(int)) == {-1, 1}
    assert np.allclose(np.abs(eyes[:, 0]).mean(), 0.35, atol=0.05)
    assert r.masks == ["markings", "eye", "nose"]
    assert r.notes == []


def test_unpainted_eyes_and_nose_make_no_masks():
    r = H.detect(sphere_head(eyes=False, nose=False))
    assert len(r.eye_faces) == len(r.nose_faces) == 0
    assert r.masks == ["markings"]
    assert any("no eyes" in n for n in r.notes) and any("no nose" in n for n in r.notes)


def test_a_solid_coat_has_no_marking_mask_and_a_solid_texture():
    head = sphere_head(marking=False)
    r = H.detect(head)
    assert len(r.colours) == 1
    tex = H.texture(r, {"red": "#C8763A", "white": "#F4EFE6"})
    assert tex["pattern"] == "solid" and "secondary" not in tex and tex["markings"] == []
    assert tex["base"] == {"name": "red", "hex": r.colours[0]}


def test_masks_follow_the_texture_and_fill_the_gutters():
    head = sphere_head()
    r = H.detect(head)
    out = H.masks(head, r, size=128)
    assert set(out) == {"markings", "eye", "nose"}
    py, px = np.mgrid[0:128, 0:128]
    d = _direction((px + 0.5) / 128, 1 - (py + 0.5) / 128)
    cap = d[..., 1] > 0.55
    assert (out["markings"][cap] == 255).mean() > 0.97
    assert (out["markings"][d[..., 1] < 0.45] == 0).mean() > 0.97
    front = (d @ np.array([0, 0, 1.0])) > np.cos(0.15)
    assert (out["nose"][front] == 255).mean() > 0.9
    assert out["eye"].max() == 255 and out["eye"].mean() < 255 * 0.05


def test_texture_names_colours_by_the_nearest_palette_colour():
    r = H.detect(sphere_head())
    tex = H.texture(r, {"red": "#C8763A", "white": "#F4EFE6", "black": "#1E1B1A"})
    assert tex["base"]["name"] == "red" and tex["secondary"]["name"] == "white"
    assert tex["pattern"] == "markings" and tex["base"]["hex"] == r.colours[0]


def test_parse_obj_triangulates_quads_and_requires_uvs():
    v, vt, f = H.parse_obj("v 0 0 0\nv 1 0 0\nv 1 1 0\nv 0 1 0\nvt 0 0\nvt 1 0\nvt 1 1\nvt 0 1\nf 1/1 2/2 3/3 4/4\n")
    assert f.shape == (2, 3, 2) and f[0, 0].tolist() == [0, 0] and f[1, 2].tolist() == [3, 3]
    _, _, g = H.parse_obj("v 0 0 0\nv 1 0 0\nv 1 1 0\nvt 0 0\nvt 1 0\nvt 1 1\nf -3/-3 -2/-2 -1/-1\n")
    assert g[0].tolist() == [[0, 0], [1, 1], [2, 2]]
    with pytest.raises(ValueError, match="UV"):
        H.parse_obj("v 0 0 0\nv 1 0 0\nv 1 1 0\nf 1 2 3\n")


def test_a_blend_colour_is_not_a_third_region():
    c = np.array([[90.0, 0, 0], [20.0, 0, 0], [55.0, 0, 0]])
    assert H._is_blend(c, 2) and not H._is_blend(c, 0)


def test_apply_uploads_masks_sets_the_texture_and_spares_committed_kits(tmp_path, monkeypatch):
    import sys
    from pathlib import Path

    from PIL import Image

    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "heads"))
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
    import derive_head_regions as D
    import import_dog_heads as I

    from backend.api.db import KitRow, MaskRow, session_factory
    from backend.api.part_library import PartLibrary
    from backend.api.store import LocalStore
    from tests.unit.test_import_dog_heads import archive

    lib = PartLibrary(session_factory(f"sqlite:///{tmp_path / 'r.db'}"), LocalStore(tmp_path / "store"), "test")
    for breed in ("corgi_pembroke", "beagle"):
        row = I.normalise_archive(archive(tmp_path / f"{breed}__head.zip", breed))
        lib.upload("dog", row["files"], "test", breed_id=breed)
    lib.upload("dog", [("dog-corgi_pembroke-head-1__markings_c.png", _png(Image))], "test")  # stale: no third colour now
    with lib.db() as db:
        kit = db.get(KitRow, ("dog", "beagle"))
        kit.version, kit.committed_key = 1, "kits/dog/beagle/kit-1.json"
        db.commit()
    monkeypatch.setattr(I, "_library", lambda: (None, lib))
    (tmp_path / "masks").mkdir()
    rows = []
    for breed in ("corgi_pembroke", "beagle"):
        layout = f"dog-{breed}-head-1"
        masks = {n: f"{layout}__{n}.png" for n in ("markings", "nose")}
        for f in masks.values():
            (tmp_path / "masks" / f).write_bytes(_png(Image))
        rows.append({"breed_id": breed, "uv_layout": layout, "masks": masks, "texture": {
            "base": {"name": "red", "hex": "#F58806"}, "secondary": {"name": "white", "hex": "#FFF3D3"},
            "pattern": "markings", "markings": []}})
    result = D.apply(tmp_path, {"rows": rows})
    assert result["applied"] == 1
    assert result["skipped"] == [{"breed_id": "beagle", "reason": "kit version 1 is committed"}]
    kit = lib.kit("dog", "corgi_pembroke")
    assert kit.texture.base.hex == "#F58806" and kit.texture.pattern == "markings" and kit.texture.markings == []
    assert kit.masks == {"dog-corgi_pembroke-head-1": ["markings", "nose"]}
    with lib.db() as db:
        assert db.get(MaskRow, ("dog", "dog-beagle-head-1", "markings")) is None


def _png(Image) -> bytes:
    import io

    buf = io.BytesIO()
    Image.new("L", (64, 64), 255).save(buf, format="PNG")
    return buf.getvalue()
