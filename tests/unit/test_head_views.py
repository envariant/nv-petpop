"""Views of a head and labels taken back from them onto its faces (scripts/heads/head_views.py and its Blender driver,
decision 166), on small arrays: no Blender, no segmenter."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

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
