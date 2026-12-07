"""Views of a head and labels taken back from them onto its faces (scripts/heads/head_views.py and its Blender driver,
decision 166), on small arrays: no Blender, no segmenter."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipelines" / "blender"))
sys.path.insert(0, str(ROOT / "scripts" / "heads"))

import head_views as H  # noqa: E402
import render_head_views as R  # noqa: E402


def test_each_face_gets_the_mean_mask_over_every_pixel_that_shows_it_in_every_view():
    a = np.array([[0, 0], [1, -1]])
    b = np.array([[1, 1], [-1, -1]])
    masks = [{"ears": np.array([[1.0, 0.5], [0.0, 1.0]])}, {"ears": np.array([[1.0, 1.0], [0.0, 0.0]])}]
    share, pixels = H.back_project([a, b], masks, 3, ["ears", "eyes"])
    assert pixels.tolist() == [2, 3, 0]
    assert share[0].tolist() == [0.75, 0.0]                        # (1 + 0.5) / 2; no eyes mask counts as 0
    assert np.isclose(share[1, 0], 2 / 3)                          # 0 in view a, 1 and 1 in view b
    assert np.isnan(share[2]).all()                                # face 2 is in no view: unknown, not "not ears"


def test_masks_drawn_from_labels_give_every_face_its_label_back():
    rng = np.random.default_rng(0)
    labels = rng.integers(0, 7, 50)
    maps = [np.where(rng.random((16, 16)) < 0.2, -1, rng.integers(0, 50, (16, 16))) for _ in range(3)]
    share, pixels = H.back_project(maps, [H.label_masks(f, labels) for f in maps], 50, list(H.G.REGIONS))
    seen = pixels > 0
    assert (np.argmax(share[seen], 1) == labels[seen]).all() and (share[seen].max(1) == 1).all()


def test_a_pixels_ray_runs_through_its_centre_and_row_0_is_the_top():
    frame = np.array([[1, 1, -2], [1, -1, -2], [-1, -1, -2], [-1, 1, -2]], float)   # top-right, bottom-right, ...
    rays = R.pixel_rays(frame, 4)
    assert rays.shape == (4, 4, 3)
    assert np.allclose(rays[0, 0], [-0.75, 0.75, -2]) and np.allclose(rays[3, 3], [0.75, -0.75, -2])
    assert np.allclose(rays[1:3, 1:3].mean((0, 1)), [0, 0, -2])


def test_step_05s_labels_are_read_back_into_the_conditioned_order(tmp_path):
    (tmp_path / "pug").mkdir()
    (tmp_path / "pug" / "regions.json").write_text(json.dumps({"face_region": [4, 6, 0], "source_face": [2, 0, 1]}))
    assert H.step05_labels("pug", tmp_path).tolist() == [6, 0, 4]


def test_every_view_has_its_own_camera_and_the_ring_goes_all_round():
    assert len(set(R.VIEWS)) == len(R.VIEWS) == 16
    assert {a for a, e in R.VIEWS if e == 15} == set(range(0, 360, 45))
    assert any(e > 0 for _, e in R.VIEWS) and any(e < 0 for _, e in R.VIEWS)


def test_a_view_for_the_segmenter_keeps_the_labels_exact_and_marks_what_is_off_the_head(tmp_path):
    from PIL import Image
    faces = np.full((4, 4), -1, np.int32)
    faces[1, 1], faces[1, 3] = 0, 2                                 # the two of the sampled pixels on the head
    geom = np.zeros((4, 4, 4), np.float16)
    geom[1, 1] = [0, 0, 1, 1.0]                                     # face 0 faces the camera, nearest
    geom[1, 3] = [1, 0, 0, 2.0]                                     # face 2 faces right, further
    np.save(tmp_path / "f.npy", faces)
    np.save(tmp_path / "g.npy", geom)
    Image.fromarray(np.full((4, 4, 4), 255, np.uint8)).save(tmp_path / "v.png")
    v = {"faces": "f.npy", "geom": "g.npy", "image": "v.png"}
    x, y = H.view_sample({"size": 4}, tmp_path, v, np.array([4, 6, 0]), 2)   # pixels (1, 1), (1, 3), (3, 1), (3, 3)
    assert x.shape == (7, 2, 2) and y.shape == (2, 2)
    assert y.tolist() == [[4, 0], [255, 255]]                       # an ear, face (region 0, eyes), off the head
    assert x[6].tolist() == [[255, 1], [0, 0]]                      # nearest 255, furthest 1, off the head 0
    assert x[5, 0, 0] == 255 and x[3, 0, 1] == 255                  # the normals, (n + 1) * 127.5
    assert x[3:6, 1, 0].tolist() == [127, 127, 127]                 # off the head: no normal


def test_a_face_no_view_shows_takes_its_neighbours_region():
    q = trimesh_grid(4)
    share = np.full((q.nf, 2), np.nan)
    share[:8] = [0.9, 0.1]                                          # the bottom half seen as ears
    share[8:12] = [0.2, 0.8]                                        # the third row as face
    lab = H.votes_to_labels(q, share, ["ears", "face"])
    assert (lab[:8] == H.G.EARS).all() and (lab[8:] == H.G.FACE).all()   # the unseen top row, from the row below


def trimesh_grid(n: int) -> "H.G.Faces":
    co = np.array([[i, j, 0.0] for j in range(n + 1) for i in range(n + 1)])
    return H.G.Faces(co, [[j * (n + 1) + i, j * (n + 1) + i + 1, (j + 1) * (n + 1) + i + 1, (j + 1) * (n + 1) + i]
                          for j in range(n) for i in range(n)])


def test_the_segmenter_labels_every_pixel_and_a_mirrored_view_turns_its_normals_over():
    torch = pytest.importorskip("torch")   # runs where torch is (the GenAI host's venv), skipped elsewhere
    import face_segmenter as S
    model = S.UNet(width=4)
    x = torch.rand(2, S.CHANNELS, 32, 32)
    assert model(x).shape == (2, len(S.REGIONS), 32, 32)
    m = S._mirror(x)
    assert torch.allclose(m[:, 3], 1 - x[:, 3].flip(-1)) and torch.allclose(m[:, 4:], x[:, 4:].flip(-1))


def views_folder(tmp_path: Path, breed: str) -> Path:
    """One 4 x 4 view of a three-face head, every pixel on face 1."""
    from PIL import Image
    folder = tmp_path / "views" / breed
    folder.mkdir(parents=True)
    np.save(folder / "f.npy", np.ones((4, 4), np.int32))
    np.save(folder / "g.npy", np.zeros((4, 4, 4), np.float16))
    Image.fromarray(np.full((4, 4, 4), 255, np.uint8)).save(folder / "v.png")
    (folder / "views.json").write_text(json.dumps({"size": 4, "views": [{"faces": "f.npy", "geom": "g.npy",
                                                                           "image": "v.png"}]}))
    return folder


def regions(tmp_path: Path, breed: str, **extra) -> None:
    (tmp_path / "fr" / breed).mkdir(parents=True, exist_ok=True)
    (tmp_path / "fr" / breed / "regions.json").write_text(json.dumps(
        {"face_region": [6, 4, 0], "source_face": [0, 1, 2], **extra}))


def test_a_sample_says_whether_a_person_drew_its_labels_and_a_reshaped_head_teaches_nothing(tmp_path):
    for b in ("pug", "beagle", "akita"):
        views_folder(tmp_path, b)
    regions(tmp_path, "pug")
    regions(tmp_path, "beagle", edited={"file": "x.obj", "changed": "regions"})
    regions(tmp_path, "akita", edited={"file": "x.obj", "changed": "shape"}, source_face=None)
    (tmp_path / "views" / "dataset").mkdir()
    np.savez(tmp_path / "views" / "dataset" / "akita.npz", x=np.zeros(1))   # its sample from before the edit
    H.dataset(["pug", "beagle", "akita"], tmp_path / "views", 2, tmp_path / "fr")
    data = tmp_path / "views" / "dataset"
    assert not (data / "akita.npz").exists()                               # its old labels do not teach either
    with np.load(data / "beagle.npz") as z:
        assert bool(z["edited"]) and (z["y"][0] == 4).all()                # every pixel shows face 1: an ear
    assert not np.load(data / "pug.npz")["edited"]
    with pytest.raises(ValueError, match="shape"):
        H.step05_labels("akita", tmp_path / "fr")


def test_a_sample_older_than_its_labels_is_made_again(tmp_path):
    import os
    for b in ("pug", "beagle"):
        views_folder(tmp_path, b)
        regions(tmp_path, b)
    H.dataset(["pug", "beagle"], tmp_path / "views", 2, tmp_path / "fr")
    assert H.stale(["pug", "beagle", "akita"], tmp_path / "views", tmp_path / "fr") == []   # akita: no labels
    later = (tmp_path / "views" / "dataset" / "pug.npz").stat().st_mtime + 10
    os.utime(tmp_path / "fr" / "pug" / "regions.json", (later, later))       # an edit taken in since
    assert H.stale(["pug", "beagle"], tmp_path / "views", tmp_path / "fr") == ["pug"]


def test_a_head_labelled_by_hand_teaches_even_if_excluded_and_more_often_but_a_held_out_one_only_measures():
    import segmenter_data as D
    config = {"exclude": ["shih_tzu", "maltipoo"], "holdout": ["pug", "beagle"]}
    every = ["akita", "beagle", "maltipoo", "pug", "shih_tzu"]
    learn, holdout = D.split(every, config, {"shih_tzu", "pug"})
    assert learn == ["akita", "shih_tzu"] and holdout == ["beagle", "pug"]
    of = np.array([0, 0, 1, 1])                                               # two views of each head that teaches
    assert D.draws(of, learn, {"shih_tzu"}, 3).tolist() == [0, 1, 2, 2, 2, 3, 3, 3]


def test_samples_are_read_with_the_head_each_view_is_of(tmp_path):
    import segmenter_data as D
    np.savez(tmp_path / "a.npz", x=np.zeros((2, 7, 2, 2)), y=np.zeros((2, 2, 2)), edited=True)
    np.savez(tmp_path / "b.npz", x=np.ones((3, 7, 2, 2)), y=np.ones((3, 2, 2)))
    x, y, of = D.load(tmp_path, ["a", "b"])
    assert x.shape == (5, 7, 2, 2) and of.tolist() == [0, 0, 1, 1, 1]
    assert D.by_hand(tmp_path, "a") and not D.by_hand(tmp_path, "b")      # a sample from before says nothing: not


def test_a_head_fixed_by_hand_is_seen_as_fixed_in_the_conditioned_heads_face_order(tmp_path, monkeypatch):
    import group_head_regions as B
    import os
    source = tmp_path / "04" / "pug"
    source.mkdir(parents=True)
    co = np.array([[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0], [2, 0, 0], [2, 1, 0.0]])
    text = ("mtllib pug__head.mtl\n" + "".join(f"v {x} {y} {z}\n" for x, y, z in co) + "vn 0 0 1\nusemtl skin\n"
            "f 1//1 2//1 3//1 4//1\nf 2//1 5//1 6//1 3//1\n")
    (source / "pug__head.obj").write_text(text)
    (source / "pug__head.mtl").write_text("newmtl skin\n")
    (source / "pug__head_basecolor.jpg").write_bytes(b"jpg")
    monkeypatch.setattr(H, "SOURCE", tmp_path / "04")
    fixed = co.copy()
    fixed[4, 2] = 0.5                                                      # a blemish pulled out
    regions(tmp_path, "pug", edited={"file": "x.obj", "changed": "vertices"})
    grouped, _ = B.with_groups(B.with_positions(text, fixed, ["vn 0.0000 0.6000 0.8000"]), [4, 6])   # faces reordered
    (tmp_path / "fr" / "pug" / "pug__head.obj").write_text(grouped)
    path = H.head_obj("pug", tmp_path / "views", tmp_path / "fr")
    seen = B.read_obj(path.read_text())
    assert np.allclose(seen["v"], fixed) and seen["vn"] == ["vn 0.0000 0.6000 0.8000"]
    assert [[c[0] for c in f] for f in seen["faces"]] == [[0, 1, 2, 3], [1, 4, 5, 2]]   # the conditioned order
    assert (path.parent / "pug__head_basecolor.jpg").read_bytes() == b"jpg"
    assert H.unseen_fixes(["pug"], tmp_path / "views", tmp_path / "fr") == ["pug"]   # no views yet
    (tmp_path / "views" / "pug" / "views.json").write_text("{}")
    later = (tmp_path / "fr" / "pug" / "regions.json").stat().st_mtime + 10
    os.utime(tmp_path / "views" / "pug" / "views.json", (later, later))
    assert H.unseen_fixes(["pug"], tmp_path / "views", tmp_path / "fr") == []
    regions(tmp_path, "akita")                                             # not edited: the conditioned head itself
    assert H.head_obj("akita", tmp_path / "views", tmp_path / "fr") == tmp_path / "04" / "akita" / "akita__head.obj"


def test_cross_validation_measures_every_hand_labelled_head_once_by_a_model_that_did_not_learn_from_it():
    import segmenter_data as D
    hand = {"a", "b", "c", "d", "e", "f", "g"}
    every = sorted(hand | {"x", "y"})                                       # x, y: not by hand; y excluded
    config = {"exclude": ["y", "g"], "holdout": ["a", "x"]}
    measured = []
    for k in range(3):
        learn, measure = D.split_fold(every, config, hand, 3, k)
        assert not set(learn) & set(measure) and "y" not in learn and "x" in learn   # the holdout plays no part
        assert "g" in learn or "g" in measure                               # by hand: never excluded
        measured += measure
    assert sorted(measured) == sorted(hand)
    assert D.folds_of(hand, 3) == D.folds_of(sorted(hand, reverse=True), 3)   # the same deal on every run


def test_the_hand_labels_are_the_truth_the_segmenter_and_the_vote_run_are_scored_against(tmp_path, monkeypatch):
    source = tmp_path / "04"
    for b in ("pug", "akita"):
        (source / b).mkdir(parents=True)
        (source / b / f"{b}__head.obj").write_text(
            "v 0 0 0\nv 1 0 0\nv 1 1 0\nv 0 1 0\nv 2 0 0\nv 2 1 0\nv 3 0 0\nv 3 2 0\n"
            "f 1 2 3 4\nf 2 5 6 3\nf 5 7 8 6\n")
        (tmp_path / "views" / b).mkdir(parents=True)
    monkeypatch.setattr(H, "SOURCE", source)
    regions(tmp_path, "pug", edited={"file": "x.obj", "changed": "regions"})   # by hand: face, ears, eyes
    regions(tmp_path, "akita")                                               # by the rules: not the truth
    share = np.array([[0.1, 0.9], [0.8, 0.2], [0.7, 0.3]])                   # ears, face: the eyes face called ears
    np.savez(tmp_path / "views" / "pug" / "votes.npz", regions=np.array(["ears", "face"]), share=share,
             pixels=np.ones(3))
    shadow = tmp_path / "shadow" / "pug"
    shadow.mkdir(parents=True)
    (shadow / "regions.json").write_text(json.dumps({"face_region": [6, 4, 0], "source_face": [0, 1, 2]}))
    assert H.score(["akita", "pug"], tmp_path / "views", tmp_path / "shadow", tmp_path / "fr") == 0
    rows = [json.loads(ln) for ln in (tmp_path / "views" / "eval" / "score.jsonl").read_text().splitlines()]
    assert [r["breed_id"] for r in rows] == ["pug"]
    assert rows[0]["votes"]["agree"] == 1.0
    assert rows[0]["segmenter"]["agree"] == round(2 / 3.5, 4) and rows[0]["segmenter"]["iou"]["eyes"] == 0.0   # areas 1, 1, 1.5
