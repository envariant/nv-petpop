"""Face regions of a conditioned head (scripts/heads/group_head_regions.py and its Blender driver): the labelling runs on a
synthetic head without Blender (scipy and trimesh stand in for mathutils), and the grouped OBJ keeps the input."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pytest
import trimesh

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "heads"))
sys.path.insert(0, str(ROOT / "pipelines" / "blender"))

import group_head_regions as B  # noqa: E402
import head_face_regions as G  # noqa: E402


@pytest.fixture(autouse=True)
def no_blender_tidy(monkeypatch):
    """No Blender in the unit tests: a hand shape is not tidied unless a test says how."""
    monkeypatch.setattr(B, "TIDY_SHAPES", False)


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


def test_the_muzzle_grows_from_the_plane_but_never_onto_what_is_surely_face(labelled):
    m, _, found = labelled
    lab, _ = G.label(m, {"straighten": False})   # the rules' borders: straightening moves both by a ring or two
    plane, _ = G.label(m, {"muzzle_crease": False, "straighten": False})
    assert ((plane == G.MUZZLE) <= (lab == G.MUZZLE)).all()   # everything the plane gave stays muzzle
    eye, Re = np.array(found["landmarks"]["eye_R"]), found["eye_radius"]
    grown = m.fc[(lab == G.MUZZLE) & (plane != G.MUZZLE)]   # the plane leans back under the chin; what grew does not
    assert len(grown) > 0
    assert (grown[:, 2] >= eye[2] - G.PARAMS["muzzle_back"] * Re).all()            # not behind the eyes
    assert (np.abs(grown[:, 0]) <= abs(eye[0]) + G.PARAMS["muzzle_out"] * Re).all()   # nor out on the cheeks


def test_the_labels_are_mirrored(labelled):
    m, lab, _ = labelled
    mirror = G._nearest(m.fc, m.fc * [-1, 1, 1])
    assert (lab == lab[mirror]).all()


def test_a_breed_without_a_crest_can_say_so():
    m = synthetic_head()
    lab, found = G.label(m, {"crest": False})
    assert found["share"]["crest"] == 0 and not (lab == G.CREST).any()


def test_an_erect_ear_grows_from_its_tip_and_stays_behind_the_eyes_and_off_the_midline():
    m = synthetic_head(topknot=False)
    lab, found = G.label(m, {"ear_carriage": "erect", "ear_size": "medium", "ear_coat": "bare",
                             "head_coat": "smooth"})
    assert not [n for n in found["notes"] if n.startswith("ears")]
    ears = m.fc[lab == G.EARS]
    eye = np.array(found["landmarks"]["eye_R"])
    for side in (-1, 1):
        tip = np.array([side * 0.75, 0.6, -0.25]) / np.linalg.norm([0.75, 0.6, -0.25]) * 27
        assert (near(m, lab, tip, 2.0) == G.EARS).all()
    assert ears[:, 1].min() > eye[1] and ears[:, 2].max() < eye[2]   # above the eyes and behind them
    assert np.abs(ears[:, 0]).min() > 0.02 * 2 * 27                     # off the midline
    assert 0.03 < found["share"]["ears"] < 0.3


def test_a_bare_drop_ear_keeps_clear_of_the_eye():
    m = synthetic_head(topknot=False)
    lab, found = G.label(m, {"ear_carriage": "drop", "ear_size": "small", "ear_coat": "bare", "head_coat": "smooth",
                             "straighten": False})
    assert not [n for n in found["notes"] if n.startswith("ears")]
    for side in (-1, 1):
        lobe = np.array([side * 0.75, 0.6, -0.25]) / np.linalg.norm([0.75, 0.6, -0.25]) * 27
        assert (near(m, lab, lobe, 2.0) == G.EARS).all()
        eye = np.array(found["landmarks"]["eye_R"]) * [-side, 1, 1]
        assert not (near(m, lab, eye, G.PARAMS["ear_clear"] * found["eye_radius"]) == G.EARS).any()


def test_a_coat_lobe_ear_stays_off_the_top_of_the_skull_and_the_eye():
    m = synthetic_head()
    lab, found = G.label(m, {"ear_carriage": "drop", "ear_size": "medium", "ear_coat": "covered",
                             "head_coat": "smooth", "ear_rule": "lobe", "straighten": False})
    assert not [n for n in found["notes"] if n.startswith("ears")]
    E, Re = np.array(found["landmarks"]["eye_R"]), found["eye_radius"]
    ears = m.fc[lab == G.EARS]
    assert len(ears) and np.abs(ears[:, 0]).min() > 0.02 * m.S                  # off the midline
    assert (near(m, lab, (0, 25, -3.7), 2.0) == G.CREST).all()                 # the topknot is still the crest
    for side in (-1, 1):
        assert not (near(m, lab, E * [-side, 1, 1], G.PARAMS["ear_clear"] * Re) == G.EARS).any()


def test_a_lead_lets_a_flood_cross_a_shallow_groove_but_not_a_deep_one():
    # havanese's ear: a solid lobe of locks whose shallow grooves parted it before the face was kept out
    sphere = trimesh.creation.icosphere(subdivisions=3, radius=20.0)
    m = G.Faces(sphere.vertices, list(sphere.faces))
    up = m.fc[:, 1] / 20.0
    seed, far = [int(np.argmax(up))], [int(np.argmin(up))]
    for depth, lead, beyond in ((0.01, 0.0, G.FACE), (0.01, 0.02, G.EARS), (0.05, 0.02, G.FACE)):
        height = np.where(np.abs(up - 0.5) < 0.1, depth, 0.0)   # a groove round the cap the ear starts in
        lab = G.watershed(m, {G.EARS: np.array(seed), G.FACE: np.array(far)}, height, {G.EARS: lead})
        outside = (up < 0.2) & (np.arange(m.nf) != far[0])   # past the groove, but for the face's own marker
        assert (lab[up > 0.7] == G.EARS).all() and (lab[outside] == beyond).all()


def onehot(lab: np.ndarray) -> np.ndarray:
    return np.eye(len(G.REGIONS))[lab]


def test_votes_that_agree_with_the_rules_give_the_rules_regions_back(labelled):
    m, lab, _ = labelled
    again, _ = G.label(m, None, onehot(lab))
    assert (again == lab).mean() > 0.97   # straightening runs along the neighbours, so a few faces may move
    drawn, _ = G.label(m, {"straighten": False})
    again = G.label(m, {"straighten": False}, onehot(drawn))[0]
    moved = np.flatnonzero(again != drawn)   # the eyes' circles, made again from votes of circles, may shift a face,
    # and with it the ring of face round them (which takes brow and muzzle faces)
    assert len(moved) < 0.005 * m.nf and set(drawn[moved]) | set(again[moved]) <= {G.EYES, G.BROWS, G.MUZZLE, G.FACE}


def test_votes_move_the_ears_but_never_the_rules_eyes_and_nose(labelled):
    # the segmenter called the shadowed hair round a hidden eye "eye" (coton, dandie dinmont): the rules' eyes stay
    m = labelled[0]
    lab, _ = G.label(m, {"straighten": False})
    v = onehot(np.where(lab == G.EARS, G.FACE, lab))   # the votes see no ear where the rules do...
    v[lab == G.FACE] = onehot(np.array([G.EYES]))[0]   # ...and eye all over the face
    out, _ = G.label(m, {"straighten": False}, v)
    eyes, found = out == G.EYES, lab == G.EYES
    # tidying may join a sliver to them, and their circles, made again, may shift a face
    assert (eyes ^ found).sum() < 0.15 * found.sum()
    assert ((out == G.NOSE) == (lab == G.NOSE)).all()
    assert not (out == G.EARS).any()


def test_a_segmenter_trusted_with_the_eyes_decides_them_and_the_rules_only_keep_what_vote_keep_names(labelled):
    # Once the segmenter learns from hand-corrected eyes, step 05 can take its eyes over the rules'
    m = labelled[0]
    lab, _ = G.label(m, {"straighten": False})
    v = onehot(np.where(lab == G.EYES, G.FACE, lab))   # the votes see no eye where the rules found one
    out, _ = G.label(m, {"straighten": False, "vote_keep": ["nose"]}, v)
    assert not (out == G.EYES).any()
    assert ((out == G.NOSE) == (lab == G.NOSE)).all()
    with pytest.raises(ValueError, match="vote_keep"):
        G.label(m, {"straighten": False, "vote_keep": ["ears"]}, v)


def test_a_breed_can_keep_the_rules_whatever_the_votes_say(labelled):
    m, lab, _ = labelled
    out, _ = G.label(m, {"votes": False}, onehot(np.full(m.nf, G.EARS)))
    assert (out == lab).all()


def test_votes_are_read_by_region_name_and_a_face_no_view_shows_stays_unknown(tmp_path):
    share = np.array([[0.9, 0.1], [np.nan, np.nan], [0.0, 1.0]])
    np.savez(tmp_path / "votes.npz", regions=np.array(["ears", "face"]), share=share, pixels=np.array([3, 0, 2]))
    v = G.read_votes(tmp_path / "votes.npz", 3)
    assert v.shape == (3, len(G.REGIONS))
    assert v[0, G.EARS] == 0.9 and v[0, G.FACE] == 0.1 and v[0, G.EYES] == 0   # no eyes mask: no votes for eyes
    assert np.isnan(v[1]).all()
    with pytest.raises(ValueError):
        G.read_votes(tmp_path / "votes.npz", 4)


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


def obj_text(co, polys, groups=None) -> str:
    """An OBJ as Blender writes it: with groups, each group's faces after its g line and, as "Split by Group" makes
    them, each group with its own copy of the vertices it uses."""
    if groups is None:
        return ("mtllib h.mtl\no h\n" + "".join(f"v {x:.6f} {y:.6f} {z:.6f}\n" for x, y, z in co)
                + "usemtl skin\ns 1\n" + "".join("f " + " ".join(str(i + 1) for i in f) + "\n" for f in polys))
    lines, base = [], 0
    for name in dict.fromkeys(groups):
        mine = [f for f, g in zip(polys, groups) if g == name]
        used = sorted({i for f in mine for i in f})
        local = {v: base + k for k, v in enumerate(used)}
        lines += [f"o {name}"] + [f"v {co[v][0]:.6f} {co[v][1]:.6f} {co[v][2]:.6f}" for v in used]
        lines += [f"g {name}_{name}"] + ["f " + " ".join(str(local[i] + 1) for i in f) for f in mine]
        base += len(used)
    return "\n".join(lines) + "\n"


@pytest.fixture()
def grouped(tmp_path, labelled):
    """The synthetic head as a conditioned OBJ and its face-regions folder, as a labelling run leaves them."""
    m, lab, _ = labelled
    source = tmp_path / "source" / "toy"
    source.mkdir(parents=True)
    (source / "toy__head.obj").write_text(obj_text(m.co, [f.tolist() for f in m.fv]))
    (source / "toy__head.mtl").write_text("newmtl skin\n")
    folder = tmp_path / "out" / "toy"
    folder.mkdir(parents=True)
    text, order = B.with_groups((source / "toy__head.obj").read_text(), lab.tolist())
    (folder / "toy__head.obj").write_text(text)
    (folder / "regions.json").write_text(json.dumps(
        {"breed_id": "toy", "status": "labelled", "face_region": lab[order].tolist(), "source_face": order}))
    return m, lab, source / "toy__head.obj", folder


def test_an_edit_that_only_moves_faces_between_regions_regroups_the_conditioned_obj(grouped, tmp_path):
    m, lab, source, folder = grouped
    lab = lab.copy()
    lab[(m.fc[:, 1] > 15) & (lab == G.FACE)] = G.CREST   # a bigger crest, by hand
    (source.parent / "toy__head.mtl").write_text("newmtl skin\nmap_Kd toy__head_basecolor.jpg\n"
                                                 "norm toy__head_normal.png\nmap_Pm toy__head_metallic.jpg\n")
    for name in ("toy__head_basecolor.jpg", "toy__head_normal.png", "toy__head_metallic.jpg"):
        (source.parent / name).write_bytes(name.encode())
    (folder / "toy__front.png").write_bytes(b"old render")
    edited = tmp_path / "edited.obj"
    edited.write_text(obj_text(m.co, [f.tolist() for f in m.fv], [G.REGIONS[k] for k in lab]))
    regions = B.take_edit("toy", edited, source, folder)
    lab, circle = G.round_eyes(m, lab)   # each eye a circle where it is painted
    assert regions["eye_circle"] == circle
    assert regions["edited"]["changed"] == "regions" and regions["notes"] == []
    assert np.array_equal(np.asarray(regions["face_region"]), lab[regions["source_face"]])
    assert (folder / "toy__head.mtl").read_text() == "newmtl skin\nmap_Kd toy__head_basecolor.jpg\n"
    assert (folder / "toy__head_basecolor.jpg").is_file()   # the colour texture; no normal or metallic map
    assert not (folder / "toy__head_normal.png").exists() and not (folder / "toy__head_metallic.jpg").exists()
    assert not (folder / "toy__front.png").exists()
    expected, _ = B.with_groups(source.read_text(), lab.tolist())
    assert (folder / "toy__head.obj").read_text() == expected   # exactly what a labelling run writes


def test_a_changed_shape_is_welded_and_regrouped(grouped, tmp_path):
    m, lab, source, folder = grouped
    co = m.co.copy()
    co[co[:, 2] > 21, 2] += 1.0   # the nose pulled forward, both sides alike, every region's copy of a vertex too
    edited = tmp_path / "edited.obj"
    edited.write_text(obj_text(co, [f.tolist() for f in m.fv], [G.REGIONS[k] for k in lab]))
    regions = B.take_edit("toy", edited, source, folder)
    assert regions["edited"]["changed"] == "shape" and regions["source_face"] is None
    assert regions["notes"] == []   # welded back into one closed, mirrored surface
    out = B.read_obj((folder / "toy__head.obj").read_text())
    assert len(out["v"]) == len(m.co) and len(out["faces"]) == len([f.tolist() for f in m.fv])
    assert out["mtllib"] == "mtllib h.mtl" and out["usemtl"] == "usemtl skin"
    rounded = G.round_eyes(G.Faces(co, m.fv), lab)[0]
    assert np.bincount(regions["face_region"], minlength=7).tolist() == np.bincount(rounded, minlength=7).tolist()


def test_a_shape_edit_on_one_mesh_keeps_the_current_labels(grouped, tmp_path):
    m, lab, source, folder = grouped
    grouped_obj = B.read_obj((folder / "toy__head.obj").read_text())
    co = grouped_obj["v"].copy()
    co[co[:, 2] > 21, 2] += 1.0
    edited = tmp_path / "edited.obj"
    edited.write_text(obj_text(co, [[c[0] for c in f] for f in grouped_obj["faces"]]))
    before = json.loads((folder / "regions.json").read_text())
    regions = B.take_edit("toy", edited, source, folder)
    # the head's own vertices, only moved: every face keeps its identity
    rounded = G.round_eyes(G.Faces(co, [[c[0] for c in f] for f in grouped_obj["faces"]]),
                           np.asarray(before["face_region"]))[0]   # the eyes made circles again where they are
    by_source = dict(zip(regions["source_face"], regions["face_region"]))   # regrouped, the eyes' faces having moved
    assert regions["edited"]["changed"] == "vertices"
    assert [by_source[f] for f in before["source_face"]] == rounded.tolist()
    out = B.read_obj((folder / "toy__head.obj").read_text())
    assert np.allclose(out["v"], co, atol=1e-6) and out["usemtl"] == "usemtl skin"


@pytest.mark.parametrize("change, message", [
    (lambda co: co[:, [0, 2, 1]] * [1, -1, 1], "axes are turned"),
    (lambda co: co * 0.001, "Scale 1"),
    (lambda co: co + [8, 0, 0], "does not sit on the conditioned head"),
])
def test_an_edit_in_the_wrong_frame_is_refused_with_the_fix(grouped, tmp_path, change, message):
    m, lab, source, folder = grouped
    polys = [f.tolist() for f in m.fv]
    co = m.co * [0.8, 0.9, 1.4]   # a long head: a sphere turned would still sit on itself
    source.write_text(obj_text(co, polys))
    edited = tmp_path / "edited.obj"
    edited.write_text(obj_text(change(co), polys, [G.REGIONS[k] for k in lab]))
    with pytest.raises(ValueError, match=message):
        B.take_edit("toy", edited, source, folder)


def test_objects_are_read_by_their_region_name():
    names = ("ears", "ears_ears", "Ears.001", "crest.002_crest.002")
    assert [B.region_of(n) for n in names] == [G.EARS] * 3 + [G.CREST]
    with pytest.raises(ValueError, match="named for its region"):
        B.region_of("Cube")


def test_a_taken_edit_is_kept_and_a_refused_one_is_not(grouped, tmp_path, monkeypatch):
    m, lab, source, folder = grouped
    monkeypatch.setattr(B, "EDITS", tmp_path / "edits")
    bad = tmp_path / "bad.obj"
    bad.write_text(obj_text(m.co * 0.001, [f.tolist() for f in m.fv], [G.REGIONS[k] for k in lab]))
    [r] = B.take_edits([("toy", bad)], {"toy": source}, folder.parent, render=False)
    assert r["status"] == "failed" and not (tmp_path / "edits" / "toy.obj").exists()
    good = tmp_path / "good.obj"
    good.write_text(obj_text(m.co, [f.tolist() for f in m.fv], [G.REGIONS[k] for k in lab]))
    [r] = B.take_edits([("toy", good)], {"toy": source}, folder.parent, render=False)
    assert r["status"] == "labelled" and (tmp_path / "edits" / "toy.obj").read_text() == good.read_text()
    assert r["edited"]["file"] == str(tmp_path / "edits" / "toy.obj")


def painted(*faces: list) -> tuple[np.ndarray, np.ndarray]:
    """Corner colours and each corner's face, from one list of corner regions (or raw colours) per face."""
    rgb, face = [], []
    for f, corners in enumerate(faces):
        for c in corners:
            rgb.append(G.COLOURS[c] if isinstance(c, int) else c)
            face.append(f)
    return np.array(rgb, float), np.array(face)


def test_a_painted_face_takes_the_colour_most_of_its_corners_have_and_a_tie_keeps_its_region():
    E, F, B_ = G.EARS, G.FACE, G.BROWS
    rgb, face = painted([E, E, E, F], [E, E, F, F], [E, E, B_, B_], [F, F, F, F])
    lab, report = B.regions_from_paint(rgb, face, np.array([F, F, F, E]))
    assert lab.tolist() == [E, F, B_, F]   # 3 of 4; a tie with its own region; a tie without it (the first region
    #                                        in REGIONS' order); repainted whole
    assert report == {"faces_changed": 3, "corners_blended": 0, "faces_unread": 0}


def test_a_blended_corner_does_not_count_and_a_face_with_none_that_counts_keeps_its_region():
    # halfway between eyes and face is closest to brows: a soft brush's blend must not paint brows
    blend = tuple((np.array(G.COLOURS[G.EYES]) + G.COLOURS[G.FACE]) / 2)
    rgb, face = painted([blend, blend, G.EARS, blend], [blend] * 4)
    lab, report = B.regions_from_paint(rgb, face, np.array([G.FACE, G.MUZZLE]))
    assert lab.tolist() == [G.EARS, G.MUZZLE]
    assert report["corners_blended"] == 7 and report["faces_unread"] == 1


def test_bytes_as_blender_stores_them_still_read_as_their_region():
    rgb = np.round(np.array([G.COLOURS[k] for k in range(len(G.REGIONS))]) * 255) / 255
    lab, report = B.regions_from_paint(rgb, np.arange(len(G.REGIONS)), np.full(len(G.REGIONS), G.FACE))
    assert lab.tolist() == list(range(len(G.REGIONS))) and report["corners_blended"] == 0


def test_a_fix_made_on_one_side_reaches_the_other_and_the_midline_stays_on_it():
    old = np.array([[-1.0, 0, 0], [1.0, 0, 0], [0.0, 1, 0], [-2.0, 2, 0], [2.0, 2, 0], [0.5, 9, 9]])
    new = old.copy()
    new[0] += [0, 0, 0.3]                       # the left only
    new[2] += [0.2, 0, 0.1]                     # the midline, pushed sideways
    new[3] += [0, 0, 0.1]
    new[4] += [0.1, 0, 0.4]                     # both sides of a pair: the further move wins
    out, report = B.mirror_moves(old, new)
    assert np.allclose(out[1], [1, 0, 0.3]) and np.allclose(out[0], [-1, 0, 0.3])
    assert np.allclose(out[2], [0, 1, 0.1])
    assert np.allclose(out[3], [-2.1, 2, 0.4]) and np.allclose(out[4], [2.1, 2, 0.4])
    assert report["moved_on_one_side"] == 1 and report["unpaired"] == 1 and report["vertices_moved"] == 5


def test_positions_and_normals_are_replaced_in_place_and_the_rest_of_the_obj_is_kept():
    text = "mtllib h.mtl\nv 0 0 0\nv 1 0 0\nvt 0.5 0.5\nvn 0 0 1\nusemtl skin\nf 1/1/1 2/1/1\n"
    out = B.with_positions(text, np.array([[0, 0, 1.0], [1, 0, 1.0]]), [np.array([0, 1.0, 0])])
    assert out == ("mtllib h.mtl\nv 0.000000 0.000000 1.000000\nv 1.000000 0.000000 1.000000\nvt 0.5 0.5\n"
                   "vn 0.0000 1.0000 0.0000\nusemtl skin\nf 1/1/1 2/1/1\n")
    with pytest.raises(ValueError):
        B.with_positions(text, np.zeros((3, 3)), ["vn 0 0 1"])


def test_only_the_normals_round_a_moved_vertex_are_made_again():
    n = 4   # a flat grid, one normal per vertex, the middle vertex raised
    co = np.array([[i, j, 0.0] for j in range(n + 1) for i in range(n + 1)])
    faces = [[(a, "", str(a + 1)) for a in (j * (n + 1) + i, j * (n + 1) + i + 1, (j + 1) * (n + 1) + i + 1,
                                              (j + 1) * (n + 1) + i)] for j in range(n) for i in range(n)]
    vn = ["vn 0.0000 0.0000 1.0000"] * len(co)
    moved = co.copy()
    moved[12, 2] = 1.0
    out = B.smooth_normals(moved, faces, vn, np.linalg.norm(moved - co, axis=1) > 0)
    redone = [k for k, x in enumerate(out) if not isinstance(x, str)]
    assert sorted(redone) == [6, 7, 8, 11, 12, 13, 16, 17, 18]   # the raised vertex and its ring
    assert np.allclose(out[12], [0, 0, 1]) and out[7][1] < 0 and out[7][2] > 0   # its slopes tilt away from it
    assert all(np.isclose(np.linalg.norm(out[k]), 1) for k in redone)


def test_a_painting_not_yet_taken_in_is_given_back_as_it_was_left_never_overwritten(tmp_path):
    painting = tmp_path / "paint" / "pug.blend"
    painting.parent.mkdir()
    painting.write_bytes(b"half painted")
    assert B.prepare_paint("pug", tmp_path) == (painting, False)   # no head needed, no Blender run
    assert painting.read_bytes() == b"half painted"


def test_a_shadow_run_that_ignores_the_hand_edits_may_not_write_over_them():
    with pytest.raises(SystemExit):
        B.main(["--ignore-edits"])


def test_the_regions_rules_find_a_split_muzzle_and_eyes_joined_across_the_midline(labelled):
    m, lab, found = labelled
    assert G.rule_breaks(m, lab) == []
    split = lab.copy()
    far = np.flatnonzero((lab == G.FACE) & (m.fc[:, 2] < -15))[:1]           # a dab of muzzle on the back of the head
    split[far] = G.MUZZLE
    [muzzle] = G.rule_breaks(m, split)
    assert muzzle.startswith("muzzle is in 2 separate patches") and "Y " in muzzle
    E, Re = np.array(found["landmarks"]["eye_R"]), found["eye_radius"]
    joined = lab.copy()
    band = (np.abs(m.fc[:, 0]) <= abs(E[0])) & (np.abs(m.fc[:, 1] - E[1]) < 0.5 * Re) & (m.fc[:, 2] > 0)
    joined[band] = G.EYES                                                    # a strip from eye to eye
    breaks = G.rule_breaks(m, joined)
    assert any(b.startswith("eyes: one patch runs across the midline") for b in breaks)


def test_a_hand_edit_that_breaks_the_rules_is_refused_and_nothing_is_written(grouped, tmp_path):
    m, lab, source, folder = grouped
    lab = lab.copy()
    lab[np.flatnonzero((lab == G.FACE) & (m.fc[:, 2] < -15))[:1]] = G.MUZZLE   # a stray dab of muzzle
    edited = tmp_path / "edited.obj"
    edited.write_text(obj_text(m.co, [f.tolist() for f in m.fv], [G.REGIONS[k] for k in lab]))
    before = (folder / "regions.json").read_text()
    with pytest.raises(ValueError, match="muzzle is in 2 separate patches"):
        B.take_edit("toy", edited, source, folder)
    assert (folder / "regions.json").read_text() == before


def test_a_new_painting_names_the_rules_its_head_breaks_as_it_stands(grouped):
    m, lab, source, folder = grouped
    assert B.rules_to_fix(folder) == []
    regions = json.loads((folder / "regions.json").read_text())
    stray = int(np.flatnonzero(np.asarray(regions["face_region"]) == G.FACE)[0])
    regions["face_region"][stray] = G.NOSE
    (folder / "regions.json").write_text(json.dumps(regions))
    assert [b.split(":")[0] for b in B.rules_to_fix(folder)] == ["nose is in 2 separate patches, not one"]


def test_a_painting_whose_faces_no_longer_join_the_heads_vertices_as_they_did_is_found():
    obj_faces = [[(0, "", ""), (1, "", ""), (2, "", "")], [(2, "", ""), (1, "", ""), (3, "", "")]]
    face = np.array([0, 0, 0, 1, 1, 1])
    line, vertex = np.array([1, 0]), np.arange(4)        # painted face 0 is the OBJ's second line
    assert B.same_corners(face, np.array([2, 1, 3, 0, 1, 2]), line, vertex, obj_faces)
    assert not B.same_corners(face, np.array([0, 1, 2, 2, 1, 3]), line, vertex, obj_faces)   # faces swapped
    swapped = np.array([1, 0, 2, 3])                     # vertices 0 and 1 renumbered: mapped back, the same head
    assert B.same_corners(face, np.array([2, 0, 3, 1, 0, 2]), line, swapped, obj_faces)
    assert not B.same_corners(face, np.array([2, 0, 3, 1, 0, 2]), line, vertex, obj_faces)   # not mapped back


def test_the_rules_count_the_patches_one_muzzle_one_nose_at_most_one_crest_one_eye_each_side(labelled):
    m, lab, found = labelled
    E = np.array(found["landmarks"]["eye_R"])
    no_nose = lab.copy()
    no_nose[lab == G.NOSE] = G.MUZZLE
    assert "nose: there is none; paint one" in G.rule_breaks(m, no_nose)
    two_crests = lab.copy()
    two_crests[np.flatnonzero((lab == G.FACE) & (m.fc[:, 2] < -15))[:1]] = G.CREST
    assert G.rule_breaks(m, two_crests)[0].startswith("crest is in 2 separate patches")
    specks = lab.copy()                                   # a speck of eye on the cheek, mirrored: said once
    for side in (-1, 1):
        cheek = (lab == G.FACE) & (np.sign(m.fc[:, 0]) == side) & (m.fc[:, 2] > 5)
        specks[np.flatnonzero(cheek)[np.argmin(np.linalg.norm(m.fc[cheek] - E * [side * -1, 1, 1] - [0, -6, 0],
                                                                axis=1))]] = G.EYES
    [eyes] = G.rule_breaks(m, specks)
    assert eyes.startswith("eyes: 2 patches on each side, not one: besides the largest, ") and "at X ±" in eyes
    one_side = lab.copy()
    one_side[(lab == G.EYES) & (m.fc[:, 0] > 0)] = G.FACE  # an eye painted out
    assert G.rule_breaks(m, one_side) == ["eyes: none on the X > 0 side; paint one"]
    no_brows = lab.copy()
    no_brows[lab == G.BROWS] = G.FACE
    assert G.rule_breaks(m, no_brows) == ["brows: none on either side; paint one each side"]


def test_new_faces_take_the_label_most_of_their_neighbours_have_from_the_rim_inwards():
    # a strip of five quads in a row: labelled, new, new, new, labelled
    faces = [[2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2] for i in range(5)]
    lab = B.spread_labels(faces, np.array([G.EARS, -1, -1, -1, G.MUZZLE]))
    assert lab[0] == G.EARS and lab[1] == G.EARS and lab[3] == G.MUZZLE and lab[4] == G.MUZZLE
    assert lab[2] in (G.EARS, G.MUZZLE)
    assert B.spread_labels([[0, 1, 2]], np.array([-1])).tolist() == [G.FACE]   # nothing to take it from


def test_a_repair_carries_the_hand_labels_and_the_votes_over_to_the_repaired_faces(grouped, tmp_path, monkeypatch):
    m, lab, source, folder = grouped
    monkeypatch.setattr(B, "EDITS", tmp_path / "edits")
    B.EDITS.mkdir()
    r = json.loads((folder / "regions.json").read_text())
    (B.EDITS / "toy.obj").write_text("hand edit")
    r["edited"] = {"changed": "regions"}
    (folder / "regions.json").write_text(json.dumps(r))
    nf = m.nf
    # the repaired head: the same faces, but face 0 gone and the last one new (its own copy of face 0's corners)
    faces = [f.tolist() for f in m.fv]
    repaired = tmp_path / "repaired" / "toy__head.obj"
    repaired.parent.mkdir()
    repaired.write_text(obj_text(m.co, faces[1:] + [faces[0]]))
    face_from = list(range(1, nf)) + [-1]
    (repaired.parent / "repair.json").write_text(json.dumps({"faces": [nf, nf], "face_from": face_from}))
    votes = tmp_path / "views"
    (votes / "toy").mkdir(parents=True)
    share = np.arange(nf * len(G.REGIONS), dtype=float).reshape(nf, -1)
    np.savez_compressed(votes / "toy" / "votes.npz", regions=np.array(G.REGIONS), share=share,
                        pixels=np.arange(nf))
    did = B.follow_repair("toy", repaired, folder.parent, votes)
    assert len(did) == 2
    with np.load(votes / "toy" / "votes.npz") as z:
        assert np.array_equal(z["share"][:-1], share[1:]) and np.isnan(z["share"][-1]).all()
        assert z["pixels"][-1] == 0 and z["pixels"][0] == 1
    assert (B.EDITS / "before-repair" / "toy.obj").read_text() == "hand edit"
    edit = B.read_obj((B.EDITS / "toy.obj").read_text())
    by_group = np.array([G.REGIONS.index(g) for g in edit["group"]])
    corners = {frozenset(c[0] for c in f): k for f, k in zip(edit["faces"], by_group)}
    old = np.full(nf, -1)
    old[np.asarray(r["source_face"])] = r["face_region"]
    assert all(corners[frozenset(faces[i])] == old[i] for i in range(1, nf))   # every kept face keeps its label
    assert B.follow_repair("toy", repaired, folder.parent, votes) == []       # once only


def test_a_tidy_under_a_hand_edit_that_moved_vertices_keeps_the_hand_moves(grouped, tmp_path, monkeypatch):
    m, lab, source, folder = grouped
    monkeypatch.setattr(B, "EDITS", tmp_path / "edits")
    B.EDITS.mkdir()
    faces = [f.tolist() for f in m.fv]
    hand = m.co.copy()
    hand[1] += (0.0, 0.5, 0.0)                     # the hand moved vertex 1
    (B.EDITS / "toy.obj").write_text(B.with_groups(obj_text(hand, faces), lab.tolist())[0])
    r = json.loads((folder / "regions.json").read_text())
    r["edited"] = {"changed": "vertices"}
    (folder / "regions.json").write_text(json.dumps(r))
    tidy = m.co.copy()
    tidy[0] += (0.01, 0.0, 0.0)                    # the tidy moved vertices 0 and 1
    tidy[1] += (0.0, 0.0, 0.01)
    repaired = tmp_path / "repaired" / "toy__head.obj"
    repaired.parent.mkdir()
    repaired.write_text(obj_text(tidy, faces))
    moved_from = [[i, *map(float, m.co[i])] for i in (0, 1)]
    (repaired.parent / "repair.json").write_text(json.dumps(
        {"faces": [m.nf, m.nf], "face_from": list(range(m.nf)), "head_sha": "t",
         "tidied": {"moved_from": moved_from}}))
    did = B.follow_repair("toy", repaired, folder.parent, tmp_path / "views")
    assert did and "hand-moved shape kept" in did[0]
    v = B.read_obj((B.EDITS / "toy.obj").read_text())["v"]
    assert np.allclose(v[0], tidy[0], atol=1e-5)   # not moved by hand: the tidy's move
    assert np.allclose(v[1], hand[1], atol=1e-5)   # moved by hand: the hand's
    assert np.allclose(v[2:], m.co[2:], atol=1e-5)
    assert B.follow_repair("toy", repaired, folder.parent, tmp_path / "views") == []   # once only


def test_a_hand_shape_taken_in_is_tidied_and_the_kept_edit_holds_the_tidied_shape(grouped, tmp_path, monkeypatch):
    m, lab, source, folder = grouped
    monkeypatch.setattr(B, "EDITS", tmp_path / "edits")
    monkeypatch.setattr(B, "TIDY_SHAPES", True)

    def tidy(text):   # stands in for the Blender tidy: vertex 0 moved a little
        head = B.read_obj(text)
        pos = head["v"].copy()
        pos[0] += (0.0, 0.0, 0.02)
        return B.with_positions(text, pos, head["vn"]), {"crossing_faces": [2, 0], "degenerate": [0, 0]}
    monkeypatch.setattr(B, "tidy_shape", tidy)
    grouped_obj = B.read_obj((folder / "toy__head.obj").read_text())
    co = grouped_obj["v"].copy()
    co[co[:, 2] > 21, 2] += 1.0                    # the hand's move
    edited = tmp_path / "edited.obj"
    edited.write_text(obj_text(co, [[c[0] for c in f] for f in grouped_obj["faces"]]))
    [r] = B.take_edits([("toy", edited)], {"toy": source}, folder.parent, render=False)
    assert r["edited"]["tidied"]["crossing_faces"] == [2, 0]
    want = co.copy()
    want[0] += (0.0, 0.0, 0.02)
    assert np.allclose(B.read_obj((folder / "toy__head.obj").read_text())["v"], want, atol=1e-5)
    assert np.allclose(B.read_obj((B.EDITS / "toy.obj").read_text())["v"], want, atol=1e-5)


def obj_with_normals(co, polys, normal_of) -> str:
    """An OBJ with one normal per vertex, written in the order normal_of gives (vertex i uses vn normal_of[i])."""
    corners = [(f, i) for f in polys for i in f]
    face_n = np.zeros((len(co), 3))
    for f in polys:
        p = co[f]
        n = sum(np.cross(p[j] - p[0], p[j + 1] - p[0]) for j in range(1, len(f) - 1))
        face_n[f] += n
    face_n /= np.linalg.norm(face_n, axis=1, keepdims=True)
    lines = ["mtllib h.mtl", "o h"] + [f"v {x:.6f} {y:.6f} {z:.6f}" for x, y, z in co]
    by_line = np.empty_like(face_n)
    by_line[normal_of] = face_n
    lines += [f"vn {x:.4f} {y:.4f} {z:.4f}" for x, y, z in by_line] + ["usemtl skin", "s 1"]
    lines += ["f " + " ".join(f"{i + 1}//{normal_of[i] + 1}" for i in f) for f in polys]
    return "\n".join(lines) + "\n"


def corner_normals_agree(text: str) -> float:
    """The share of face corners whose stored normal is within 60 degrees of their face's normal."""
    head = B.read_obj(text)
    vn = np.array([[float(x) for x in ln.split()[1:4]] for ln in text.splitlines() if ln.startswith("vn ")])
    good = total = 0
    for f in head["faces"]:
        p = head["v"][[c[0] for c in f]]
        n = sum(np.cross(p[j] - p[0], p[j + 1] - p[0]) for j in range(1, len(f) - 1))
        n /= np.linalg.norm(n)
        for c in f:
            total += 1
            good += float(np.dot(n, vn[int(c[2]) - 1])) > 0.5
    return good / total


def test_a_hand_shape_from_an_editor_that_numbers_its_normals_its_own_way_keeps_true_normals(grouped, tmp_path,
                                                                                           monkeypatch):
    m, lab, source, folder = grouped
    monkeypatch.setattr(B, "EDITS", tmp_path / "edits")
    polys = [f.tolist() for f in m.fv]
    n = len(m.co)
    source.write_text(obj_with_normals(m.co, polys, np.arange(n)))          # the head: normal i for vertex i
    text, _ = B.with_groups(source.read_text(), lab.tolist())
    (folder / "toy__head.obj").write_text(text)
    in_groups = [[c[0] for c in f] for f in B.read_obj(text)["faces"]]      # the grouped head's faces, in its order
    co = m.co.copy()
    co[co[:, 2] > 21, 2] += 1.0                                              # the hand's move
    edited = tmp_path / "edited.obj"
    edited.write_text(obj_with_normals(co, in_groups, np.arange(n)[::-1]))  # as many normals, in another order
    [result] = B.take_edits([("toy", edited)], {"toy": source}, folder.parent, render=False)
    assert result["status"] == "labelled", result
    assert result["edited"]["changed"] == "vertices"
    assert corner_normals_agree((folder / "toy__head.obj").read_text()) > 0.99


def test_a_hand_shape_follows_a_repair_that_renumbers_its_vertices(grouped, tmp_path, monkeypatch):
    m, lab, source, folder = grouped
    monkeypatch.setattr(B, "EDITS", tmp_path / "edits")
    B.EDITS.mkdir()
    faces = [f.tolist() for f in m.fv]
    hand = m.co.copy()
    hand[1] += (0.0, 0.5, 0.0)                     # the hand moved vertex 1
    (B.EDITS / "toy.obj").write_text(B.with_groups(obj_text(hand, faces), lab.tolist())[0])
    r = json.loads((folder / "regions.json").read_text())
    r["edited"] = {"changed": "vertices"}
    (folder / "regions.json").write_text(json.dumps(r))
    # the repair (a doublet dissolved, the head mirrored again) renumbered vertices and faces
    order = np.arange(len(m.co))[::-1]             # new vertex j was old vertex order[j]
    new_of = np.argsort(order)
    repaired = tmp_path / "repaired" / "toy__head.obj"
    repaired.parent.mkdir()
    repaired.write_text(obj_text(m.co[order], [[int(new_of[c]) for c in f] for f in faces[::-1]]))
    (repaired.parent / "repair.json").write_text(json.dumps(
        {"faces": [m.nf, m.nf], "face_from": list(range(m.nf))[::-1], "head_sha": "r",
         "vertex_from": order.tolist()}))
    did = B.follow_repair("toy", repaired, folder.parent, tmp_path / "views")
    assert did and "the hand's moves kept on 1 vertices" in did[0]
    edit = B.read_obj((B.EDITS / "toy.obj").read_text())
    assert np.allclose(edit["v"][new_of[1]], hand[1], atol=1e-5)
    others = np.ones(len(m.co), bool)
    others[new_of[1]] = False
    assert np.allclose(edit["v"][others], m.co[order][others], atol=1e-5)


def flat_grid(n: int = 60, step: float = 0.5) -> G.Faces:
    """A flat sheet of quads facing +Z, centred on the origin."""
    xs = (np.arange(n + 1) - n / 2) * step
    co = np.array([[x, y, 0.0] for y in xs for x in xs])
    at = lambda i, j: j * (n + 1) + i   # noqa: E731
    return G.Faces(co, [[at(i, j), at(i + 1, j), at(i + 1, j + 1), at(i, j + 1)] for j in range(n) for i in range(n)])


def test_a_painted_eye_is_measured_by_the_largest_circle_inside_it_seen_along_its_axis():
    m = flat_grid()
    square = (np.abs(m.fc[:, 0] - 5) < 2) & (np.abs(m.fc[:, 1] - 1) < 2)   # 4 x 4 mm
    centre, axis, radius = G.eye_circle(m, square)
    assert np.allclose(axis, [0, 0, 1]) and np.allclose(centre[:2], [5, 1], atol=0.05)
    assert radius == pytest.approx(2, rel=0.02)
    pear = square | (np.hypot(m.fc[:, 0] - 5, m.fc[:, 1] - 5) < 1)   # a bump off its top: the circle stays put
    centre, _, radius = G.eye_circle(m, pear)
    assert np.allclose(centre[:2], [5, 1], atol=0.05) and radius == pytest.approx(2, rel=0.02)
    ring = (np.hypot(m.fc[:, 0] - 5, m.fc[:, 1] - 1) < 4) & (np.hypot(m.fc[:, 0] - 5, m.fc[:, 1] - 1) > 1.5)
    assert G.eye_circle(m, ring)[2] == pytest.approx(3.75, abs=0.3)   # a hole in it counts as eye


def test_each_eye_becomes_a_circle_of_the_size_below_its_painted_one_where_it_was_painted_ringed_by_face():
    m = flat_grid()   # 30 mm high: sizes 0.1, 0.2, 0.3 of it are 3, 6 and 9 mm
    sizes = {"small": 0.1, "medium": 0.2, "large": 0.3}
    lab = np.full(m.nf, G.FACE)
    for sx in (-1, 1):
        lab[(np.abs(m.fc[:, 0] - 7 * sx) < 4.5) & (np.abs(m.fc[:, 1]) < 3)] = G.EYES   # 9 x 6: radius 4.1, small
        lab[(np.abs(m.fc[:, 0] - 7 * sx) < 4) & (m.fc[:, 1] > 3) & (m.fc[:, 1] < 5)] = G.BROWS   # touching it
    lab[(np.abs(m.fc[:, 0]) < 2) & (m.fc[:, 1] < -10)] = G.MUZZLE
    out, circle = G.round_eyes(m, lab, sizes)
    assert circle["size"] == "small" and circle["radius"] == pytest.approx(3.0)
    assert np.allclose(circle["centre_R"][:2], [-7, 0], atol=0.05) and np.allclose(circle["axis_R"], [0, 0, 1])
    for sx in (-1, 1):
        r = np.hypot(m.fc[:, 0] - 7 * sx, m.fc[:, 1])
        assert ((out == G.EYES) & (np.sign(m.fc[:, 0]) == sx) == (r < 3)).all()   # the disc, every face in it
    eye_corners = np.unique(np.concatenate([m.fv[f] for f in np.flatnonzero(out == G.EYES)]))
    for k in (G.BROWS, G.MUZZLE):   # face rings the eyes; the brows give way, and stay one piece a side
        assert not any(np.isin(m.fv[f], eye_corners).any() for f in np.flatnonzero(out == k))
    assert (out == G.BROWS).any()
    assert not [b for b in G.rule_breaks(m, out) if b.startswith(("eyes", "brows", "muzzle"))]   # the sheet has no nose
    assert (out[lab == G.MUZZLE] == G.MUZZLE).all()
    r = np.hypot(np.abs(m.fc[:, 0]) - 7, m.fc[:, 1])
    _, circle = G.round_eyes(m, np.where(r < 5.5, G.EYES, G.FACE), sizes)   # 5.5 mm, nearer 6, snaps down to 3
    assert circle["size"] == "small"
    bigger, circle = G.round_eyes(m, np.where(r < 6.5, G.EYES, G.FACE), sizes)
    assert circle["size"] == "medium" and ((bigger == G.EYES) == (r < 6)).all()
    _, circle = G.round_eyes(m, np.where(r < 2, G.EYES, G.FACE), sizes)   # below the smallest: the smallest
    assert circle["size"] == "small"


def socketed(depth: float = 3.0, radius: float = 4.0, at: float = 8.0) -> tuple[G.Faces, np.ndarray]:
    """A face (z = 0, facing +z) with an eye socket each side: a bowl `depth` deep, painted eye."""
    xs, ys = np.arange(-20.0, 20.5, 0.5), np.arange(-15.0, 15.5, 0.5)
    gx, gy = np.meshgrid(xs, ys)
    d = np.sqrt((np.abs(gx) - at) ** 2 + gy ** 2)
    co = np.stack([gx, gy, -depth * np.clip(1 - (d / radius) ** 2, 0, None)], -1).reshape(-1, 3)
    n = len(xs)
    polys = [[j * n + i, j * n + i + 1, (j + 1) * n + i + 1, (j + 1) * n + i] for j in range(len(ys) - 1) for i in range(n - 1)]
    m = G.Faces(co, polys)
    lab = np.full(m.nf, G.FACE)
    lab[np.sqrt((np.abs(m.fc[:, 0]) - at) ** 2 + m.fc[:, 1] ** 2) < radius] = G.EYES
    return m, lab


def test_an_eyes_centre_is_recorded_at_its_sockets_rim_and_its_labels_do_not_depend_on_it():
    m, lab = socketed()
    out, circle = G.round_eyes(m, lab)
    centre, axis = np.array(circle["centre_L"]), np.array(circle["axis_L"])
    assert np.allclose(axis, [0, 0, 1], atol=1e-3)
    assert abs(centre[2]) < 0.2   # at the rim, not down in the socket where its faces' own centre is
    assert abs(abs(centre[0]) - 8.0) < 0.1 and abs(centre[1]) < 0.1
    assert np.allclose(G.off_axis(m, centre, axis), G.off_axis(m, centre - 2.0 * axis, axis))   # the labels' measure


def test_eye_rims_brings_a_filed_heads_eye_centres_to_the_rim_and_carries_them_to_the_later_steps(tmp_path, monkeypatch):
    m, lab = socketed()
    _, circle = G.round_eyes(m, lab)
    sunk = {**circle, "centre_L": [circle["centre_L"][0], circle["centre_L"][1], -1.5],
            "centre_R": [circle["centre_R"][0], circle["centre_R"][1], -1.5]}
    edits, out, later = tmp_path / "edits", tmp_path / "05", tmp_path / "07"
    for d in (edits, out / "toy", later / "toy"):
        d.mkdir(parents=True)
    (edits / "toy.obj").write_text(obj_text(m.co, [f.tolist() for f in m.fv], [G.REGIONS[k] for k in lab]))
    for d in (out, later):
        (d / "toy" / "regions.json").write_text(json.dumps({"breed_id": "toy", "eye_circle": sunk, "kept": 1}))
    monkeypatch.setattr(B, "EDITS", edits)
    monkeypatch.setattr(B.steps, "UNWRAPPED", tmp_path / "06")
    monkeypatch.setattr(B.steps, "VECTOR_MAPPED", later)
    [row] = B.eye_rims(["toy"], out)
    assert row["moved_mm"] == pytest.approx(1.5, abs=0.2) and row["carried_to"] == ["07"]
    for d in (out, later):
        doc = json.loads((d / "toy" / "regions.json").read_text())
        assert doc["kept"] == 1 and abs(doc["eye_circle"]["centre_L"][2]) < 0.2
        assert doc["eye_circle"]["radius"] == circle["radius"]
    assert B.eye_rims(["toy"], out)[0]["moved_mm"] == pytest.approx(0.0, abs=1e-3)   # once is enough
