"""Face regions of a conditioned head (scripts/group_head_regions.py and its Blender driver): the labelling runs on a
synthetic head without Blender (scipy and trimesh stand in for mathutils), and the grouped OBJ keeps the input."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pytest
import trimesh

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "pipelines" / "blender"))

import group_head_regions as B  # noqa: E402
import head_face_regions as G  # noqa: E402


def synthetic_head(topknot: bool = True) -> G.Faces:
    """A 20 mm sphere in the head frame (Y up, Z front) with a nose pad, two eye sockets, two steep-sided ear lobes at
    the top of the sides and, optionally, a topknot: every feature mirrored about X = 0."""
    sphere = trimesh.creation.icosphere(subdivisions=5, radius=20.0)
    v = sphere.vertices
    n = v / np.linalg.norm(v, axis=1, keepdims=True)

    def bump(direction, amp, sigma, power=2):
        d = np.asarray(direction, float) / np.linalg.norm(direction)
        arc = np.arccos(np.clip(n @ d, -1, 1)) * 20.0
        return amp * np.exp(-(arc / sigma) ** power)
    r = 20.0 + bump((0, -0.35, 1), 4.0, 2.5)
    for side in (-1, 1):
        r = r + bump((side * 0.42, 0.25, 0.87), -2.5, 2.5) + bump((side * 0.75, 0.6, -0.25), 7.0, 5.0, 6)
    if topknot:
        r = r + bump((0, 1, -0.15), 5.0, 6.0, 6)
    return G.Faces(v * (r / 20.0)[:, None], list(sphere.faces))


@pytest.fixture(scope="module")
def labelled():
    m = synthetic_head()
    lab, found = G.label(m)
    return m, lab, found


def near(m: G.Faces, lab: np.ndarray, point, radius: float) -> np.ndarray:
    return lab[np.linalg.norm(m.fc - np.asarray(point), axis=1) < radius]


def test_every_region_is_found_where_the_feature_is(labelled):
    m, lab, found = labelled
    assert found["notes"] == []
    assert all(found["share"][name] > 0 for name in G.REGIONS)
    nose = np.array([0, -0.35, 1]) / np.linalg.norm([0, -0.35, 1]) * 24
    assert (near(m, lab, nose, 1.0) == G.NOSE).all()
    for side in (-1, 1):
        eye = np.array([side * 0.42, 0.25, 0.87]) / np.linalg.norm([0.42, 0.25, 0.87]) * 17.5
        assert (near(m, lab, eye, 1.0) == G.EYES).all()
        ear = np.array([side * 0.75, 0.6, -0.25]) / np.linalg.norm([0.75, 0.6, -0.25]) * 27
        assert (near(m, lab, ear, 2.0) == G.EARS).all()
    assert (near(m, lab, (0, 25, -3.7), 2.0) == G.CREST).all()
    assert np.allclose(found["landmarks"]["eye_L"], np.array(found["landmarks"]["eye_R"]) * [-1, 1, 1])
    assert found["landmarks"]["nose_tip"][2] > found["landmarks"]["eye_L"][2]   # the nose is in front of the eyes


def test_brows_sit_above_the_eyes_and_the_muzzle_around_the_nose(labelled):
    m, lab, found = labelled
    eye = np.array(found["landmarks"]["eye_R"])
    brows = m.fc[lab == G.BROWS]
    assert (brows[:, 1] > eye[1]).all()
    muzzle = m.fc[lab == G.MUZZLE]
    assert muzzle[:, 1].mean() < eye[1] and muzzle[:, 2].min() > 0   # below the eyes, in front of the ears
    assert found["share"]["face"] > 0.5


def test_the_labels_are_mirrored(labelled):
    m, lab, _ = labelled
    mirror = G._nearest(m.fc, m.fc * [-1, 1, 1])
    assert (lab == lab[mirror]).all()


def test_a_breed_without_a_crest_can_say_so():
    m = synthetic_head()
    lab, found = G.label(m, {"crest": False})
    assert found["share"]["crest"] == 0 and not (lab == G.CREST).any()


def test_a_smooth_skull_has_no_crest():
    lab, found = G.label(synthetic_head(topknot=False))
    assert found["share"]["crest"] == 0


def test_faces_are_gathered_by_region_and_nothing_else_changes():
    obj = ("mtllib h.mtl\no h\nv 0 0 0\nv 1 0 0\nv 1 1 0\nv 0 1 0\nvt 0 0\ng old\nusemtl m\ns 1\n"
           "f 1/1 2/1 3/1\nf 1/1 3/1 4/1\nf 1/1 2/1 4/1\n")
    text, order = B.with_groups(obj, [G.FACE, G.NOSE, G.FACE])
    lines = text.splitlines()
    assert lines[:9] == ["mtllib h.mtl", "o h", "v 0 0 0", "v 1 0 0", "v 1 1 0", "v 0 1 0", "vt 0 0", "usemtl m", "s 1"]
    assert lines[9:] == ["g nose", "f 1/1 3/1 4/1", "g face", "f 1/1 2/1 3/1", "f 1/1 2/1 4/1"]   # one block each
    assert order == [1, 0, 2]
    with pytest.raises(ValueError):
        B.with_groups(obj, [G.NOSE])
    with pytest.raises(ValueError):   # a material switch among the faces would follow the wrong faces
        B.with_groups(obj.replace("f 1/1 3/1 4/1\n", "usemtl n\nf 1/1 3/1 4/1\n"), [G.FACE, G.NOSE, G.FACE])


def test_overrides_name_known_parameters(monkeypatch):
    monkeypatch.setattr(B.I, "import_config", lambda: {"face_regions": {"pug": {"crest": False}}})
    assert B.overrides() == {"pug": {"crest": False}}
    monkeypatch.setattr(B.I, "import_config", lambda: {"face_regions": {"pug": {"cresst": False}}})
    with pytest.raises(ValueError):
        B.overrides()


def test_report_lines_give_each_regions_share_and_any_note():
    ok = {"breed_id": "pug", "status": "labelled", "share": {"eyes": 0.02, "face": 0.98}, "notes": ["ears: none found"]}
    assert B.line_for(ok) == "OK pug: eyes 2.0%  face 98.0%; ears: none found"
    assert B.line_for({"breed_id": "pug", "status": "failed", "error": "no eye socket found"}).startswith("FAIL pug")


def test_sheets_cover_every_head_on_disk_and_a_rerun_keeps_the_others(tmp_path):
    from PIL import Image
    (tmp_path / "results.jsonl").write_text(
        json.dumps({"breed_id": "akita", "status": "failed", "error": "no eye socket found"}) + "\n"
        + json.dumps({"breed_id": "pug", "status": "labelled", "share": {"face": 1.0}, "notes": []}) + "\n")
    for i in range(13):
        b = f"breed{i:02d}"
        (tmp_path / b).mkdir()
        (tmp_path / b / "regions.json").write_text(json.dumps(
            {"breed_id": b, "status": "labelled", "share": {"eyes": 0.02, "face": 0.98}, "notes": ["ears: none found"],
             "face_region": [6], "source_face": [0]}))
        for v in B.VIEWS:
            Image.new("RGB", (64, 64), "grey").save(tmp_path / b / f"{b}__{v}.png")
    every = B.everything(tmp_path)
    assert [r["breed_id"] for r in every] == ["akita"] + [f"breed{i:02d}" for i in range(13)] + ["pug"]
    assert "face_region" not in every[1]   # the review needs the shares, not the labels
    (tmp_path / "contact").mkdir()
    (tmp_path / "contact" / "face-regions-09.png").write_bytes(b"stale")
    pages = B.write_contact_sheets(tmp_path, every, per_page=12, cell=40)
    assert [p.name for p in pages] == ["face-regions-01.png", "face-regions-02.png"]
    assert sorted(p.name for p in (tmp_path / "contact").iterdir()) == [p.name for p in pages]
    assert Image.open(pages[1]).size[0] == 40 * 8
