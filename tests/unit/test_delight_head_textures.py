"""Conservative colour de-lighting before the step 06 bake (decision 187)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from skimage.color import hsv2rgb

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "heads"))
import delight_head_textures as D  # noqa: E402


def test_a_constant_colour_is_left_exactly_alone():
    image = np.full((48, 48, 3), [0.3, 0.5, 0.7])
    out, report = D.delight_image(image, analysis=32)
    assert np.array_equal(out, image)
    assert report["changed"] is False


def test_a_broad_coloured_shading_gradient_is_reduced():
    hsv = np.zeros((96, 96, 3))
    hsv[..., 0], hsv[..., 1] = 0.08, 0.7
    hsv[..., 2] = 0.35 + 0.5 * np.linspace(0, 1, 96)[None, :]
    image = hsv2rgb(hsv)
    out, report = D.delight_image(image, region=np.full((64, 64), 6), coverage=np.ones((64, 64), bool), analysis=64)
    before = np.mean(np.abs(np.diff(image.mean(axis=2), axis=1)))
    after = np.mean(np.abs(np.diff(out.mean(axis=2), axis=1)))
    assert after < before * 0.8
    assert report["value_ratio_max"] <= 2.0


def test_neutral_dark_and_white_markings_keep_their_separation():
    image = np.empty((96, 96, 3))
    image[:, :48] = 0.2
    image[:, 48:] = 0.9
    out, _ = D.delight_image(image, region=np.full((64, 64), 6), coverage=np.ones((64, 64), bool), analysis=64)
    assert out[:, 8:40].mean() < 0.4
    assert out[:, 56:88].mean() > 0.75


def test_eyes_and_noses_get_less_correction_than_the_coat():
    hsv = np.zeros((64, 64, 3))
    hsv[..., 0], hsv[..., 1] = 0.08, 0.7
    hsv[..., 2] = 0.25 + 0.6 * np.linspace(0, 1, 64)[None, :]
    image = hsv2rgb(hsv)
    coat, _ = D.delight_image(image, region=np.full((64, 64), 6), coverage=np.ones((64, 64), bool), analysis=64)
    nose, _ = D.delight_image(image, region=np.full((64, 64), 1), coverage=np.ones((64, 64), bool), analysis=64)
    assert np.abs(nose - image).mean() < np.abs(coat - image).mean() * 0.35


def test_staging_copies_the_obj_and_regions_but_not_the_source_texture(tmp_path):
    breed = "toy"
    source = tmp_path / "source" / breed
    source.mkdir(parents=True)
    (source / "toy__head.obj").write_text(
        "mtllib toy__head.mtl\no toy\nv 0 0 0\nv 1 0 0\nv 1 1 0\nv 0 1 0\n"
        "vt 0 0\nvt 1 0\nvt 1 1\nvt 0 1\nf 1/1 2/2 3/3 4/4\n")
    (source / "toy__head.mtl").write_text("newmtl skin\nmap_Kd toy__head_basecolor.png\n")
    (source / "regions.json").write_text(json.dumps({"face_region": [6]}))
    Image.new("RGB", (32, 32), (100, 120, 140)).save(source / "toy__head_basecolor.png")
    original = (source / "toy__head_basecolor.png").read_bytes()
    staged, report = D.stage_head(breed, source / "toy__head.obj", tmp_path / "staged")
    assert staged.is_file() and (staged.parent / "regions.json").is_file()
    assert (staged.parent / "toy__head.mtl").is_file()
    assert (staged.parent / "toy__head_basecolor.png").is_file()
    assert (source / "toy__head_basecolor.png").read_bytes() == original
    assert report["changed"] is False
