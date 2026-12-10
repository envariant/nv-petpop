"""Artwork on the vector maps (petpop_library.artwork, scripts/heads/artwork.py): anchors by node, features, a mask per
breed, and a size slider."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "heads"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import artwork as A  # noqa: E402
import vector_maps as V  # noqa: E402
from petpop_library import artwork as AW  # noqa: E402
from test_vector_maps import synthetic_head  # noqa: E402


@pytest.fixture(scope="module")
def vm(tmp_path_factory):
    folder = tmp_path_factory.mktemp("06")
    return V.vector_map(V.layout(synthetic_head(folder), "testdog"), "testdog")


def at(vm, a, size=0.5) -> np.ndarray:
    return np.array(AW.anchor(vm, a, size))


def test_an_anchor_is_a_node_between_nodes_on_the_spline_moved_out_by_the_regions_size(vm):
    eyes = np.array(vm["regions"]["eyes"])
    size = AW.size_of(vm, "eyes")
    assert at(vm, ["eyes", 3]) == pytest.approx(eyes[3])
    assert at(vm, ["eyes", 3, "R"]) == pytest.approx(eyes[3] * [-1, 1])
    centre = eyes.mean(0)
    out = at(vm, ["eyes", 3, 0.5])
    assert np.linalg.norm(out - eyes[3]) == pytest.approx(0.5 * size)                  # out by half the eye's size
    assert np.linalg.norm(out - centre) > np.linalg.norm(eyes[3] - centre)             # and outward
    assert np.linalg.norm(at(vm, ["eyes", 3, -0.2]) - centre) < np.linalg.norm(eyes[3] - centre)
    assert at(vm, ["eyes", 3, "R", 0.5]) == pytest.approx(out * [-1, 1])
    mid = at(vm, ["eyes", 3.5])
    assert np.linalg.norm(mid - eyes[3]) < np.linalg.norm(eyes[4] - eyes[3])
    assert at(vm, ["island", 0])[0] == pytest.approx(0, abs=1e-9)
    assert at(vm, ["eyes", 0])[0] > centre[0]                                     # node 0: the inner corner
    tip = at(vm, ["ears", "tip"])
    assert tip == pytest.approx(vm["landmarks"]["ears_tip"]) and tip[0] < 0
    with pytest.raises(KeyError, match="crest"):
        AW.anchor(vm, ["crest", 0])
    with pytest.raises(ValueError, match="landmark"):
        AW.anchor(vm, ["eyes", "tip"])


def test_a_landmark_on_an_outline_stands_for_its_node_and_takes_offsets(vm):
    marks = vm["landmark_nodes"]["muzzle"]
    assert set(marks) == {"nose_level", "widest"} and all(0 < k < 10 for k in marks.values())
    k = marks["nose_level"]
    assert at(vm, ["muzzle", "nose_level"]) == pytest.approx(at(vm, ["muzzle", k]))
    assert at(vm, ["muzzle", "nose_level+1.5", 0.2]) == pytest.approx(at(vm, ["muzzle", k + 1.5, 0.2]))
    assert at(vm, ["muzzle", "nose_level-1"]) == pytest.approx(at(vm, ["muzzle", k - 1]))
    left = at(vm, ["muzzle", "widest"])
    assert left[0] < 0 and at(vm, ["muzzle", "widest", "R"]) == pytest.approx(left * [-1, 1])
    with pytest.raises(ValueError, match="landmark"):
        AW.anchor(vm, ["muzzle", "mouth_corner"])


def test_a_disc_round_the_ear_tip_stays_on_the_ear(vm):
    tips = A.render(vm, {"features": [{"kind": "disc", "at": ["ears", "tip"], "radius": 0.45, "within": "ears",
                                       "mirror": True}]}, 512)
    ears = A.render(vm, {"features": [{"kind": "region", "region": "ears"}]}, 512)
    assert tips.any() and (tips <= ears).all() and (tips == np.fliplr(tips)).all()


def test_a_band_has_its_width_at_each_anchor():
    outline = np.array(AW.band([(0.0, 0.0), (0.0, 1.0)], [0.2, 0.4]))
    assert outline[:, 0].min() == pytest.approx(-0.2) and outline[:, 0].max() == pytest.approx(0.2)
    assert np.abs(outline[outline[:, 1] < 0.01, 0]).max() == pytest.approx(0.1)
    with pytest.raises(ValueError, match="one per anchor"):
        AW.band([(0.0, 0.0), (0.0, 1.0)], [0.1, 0.2, 0.3])


def test_an_artwork_on_the_axis_or_mirrored_is_symmetric_and_a_cut_takes_away(vm):
    blaze = {"features": [{"kind": "band", "through": [["island", 0], ["muzzle", 0]], "width": 0.05},
                          {"kind": "region", "region": "muzzle", "grow": 0.01}]}
    m = A.render(vm, blaze, 512)
    assert m.any() and (m == np.fliplr(m)).mean() > 0.998
    whole = AW.bits(vm, blaze, 128)   # the sub-samples, before the edges are shaded
    cut = AW.bits(vm, {"features": blaze["features"] + [{"kind": "region", "region": "nose", "op": "cut"}]}, 128)
    nose = AW.bits(vm, {"features": [{"kind": "region", "region": "nose"}]}, 128)
    assert not (cut & nose).any() and ((cut | nose) >= whole).all()
    patch = {"features": [{"kind": "shape", "mirror": True,
                           "through": [["eyes", 0, 0.4], ["eyes", 2, 0.6], ["eyes", 4, 1.0], ["eyes", 6, 0.6]]}]}
    p = A.render(vm, patch, 512)
    assert (p == np.fliplr(p)).all() and p[:, :256].any()


def test_a_feature_on_a_region_the_breed_lacks_fails_it_unless_optional(vm):
    on_crest = {"kind": "band", "through": [["crest", 0], ["muzzle", 0]], "width": 0.05}
    with pytest.raises(KeyError):
        A.render(vm, {"features": [on_crest]}, 256)
    assert not A.render(vm, {"features": [{**on_crest, "optional": True}]}, 256).any()
    with pytest.raises(KeyError):
        A.render(vm, {"features": [{"kind": "region", "region": "crest"}]}, 256)
    assert not A.render(vm, {"features": [{"kind": "region", "region": "crest", "optional": True}]}, 256).any()


def test_the_artworks_in_data_are_valid_for_a_head(vm):
    for path in sorted((ROOT / "data" / "artwork").glob("*.json")):
        art = json.loads(path.read_text())
        assert art["name"] == path.stem
        assert art["colours"] in A.COLOURABLE, path.name   # every artwork colours a region (decision 193)
        assert re.fullmatch(r"#[0-9A-F]{6}", art["default_colour"]), path.name   # its kit's starting colour (decision 194)
        drawn = A.render(vm, art, 256).any()
        assert drawn or art["colours"] not in vm["regions"], path.name   # the test head has no crest
    with pytest.raises(ValueError, match="colours"):
        A.render(vm, {"colours": "cheeks", "features": []}, 256)
