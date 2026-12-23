"""The breeds' side-view silhouettes and head outlines (scripts/breeds/)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts/breeds"))

import side_profiles  # noqa: E402
from body_primitives import shapes  # noqa: E402
from profile_trace import judge, legs  # noqa: E402

data = lambda name: json.loads((REPO / "data/breeds" / name).read_text())


def test_every_breed_has_its_head_outline():
    scale, heads = data("dog_head_scale.json")["breeds"], data("dog_head_profiles.json")["breeds"]
    assert set(scale) <= set(heads)
    for bid in scale:
        h = heads[bid]
        assert len(h["outline"]) >= 10 and h["length"] > 0 and h["width"] > 0, bid
        assert h["nose_tip"][0] > h["back"], bid                      # the nose ahead of the skull's back


def test_silhouettes_credit_a_free_photograph_and_stand_on_the_ground():
    scale, profiles = data("dog_head_scale.json")["breeds"], data("dog_side_profiles.json")["breeds"]
    assert set(profiles) <= set(scale)
    for bid, p in profiles.items():
        s = p["source"]
        assert side_profiles.FREE.match(s["licence"]), (bid, s["licence"])
        assert s["page"].startswith("https://"), bid
        ys = [y for _, y in p["outline"]]
        xs = [x for x, _ in p["outline"]]
        assert abs(min(ys)) < 1.0, bid                                   # the ground at y = 0
        assert 0.9 * p["height_cm"] < max(ys) < 2.2 * p["height_cm"], bid
        assert min(xs) > -1.0 and max(xs) > p["height_cm"] * 0.6, bid    # facing right, rump at x = 0


def test_sources_name_only_known_breeds():
    ids = {b["id"] for b in data("dog.json")["breeds"]}
    assert set(data("side_profile_sources.json")["breeds"]) <= ids


def standing_dog(w=600, h=400):
    """A drawn dog seen side-on: a body, four legs apart, a head at the right."""
    m = np.zeros((h, w), bool)
    m[120:240, 100:460] = True                    # body
    for x in (110, 170, 380, 430):
        m[240:350, x:x + 25] = True               # legs
    m[60:170, 440:540] = True                     # head
    return m


def test_a_side_view_scores_and_a_frontal_one_does_not():
    meta = {"dog": {"box": [0, 0, 600, 400], "score": 0.9}, "other_dogs": 0, "sam_iou": 0.95,
            "head": {"box": [440, 60, 540, 170], "score": 0.5}}
    side = judge(meta, standing_dog())
    assert side["why"] is None and side["head_end"] == "right" and side["legs"] >= 2
    front = np.zeros((400, 600), bool)
    front[40:360, 200:420] = True                 # taller than wide
    assert judge(meta | {"head": None}, front)["why"].startswith("not side-on")
    assert judge(meta | {"other_dogs": 1}, standing_dog())["why"] == "more than one dog"
    cut = standing_dog()
    cut[120:240, :110] = True                     # the body runs out of the frame
    assert judge(meta, cut)["why"] == "cut off by the frame"


def test_legs_close_narrow_gaps():
    assert legs(np.array([1, 1, 0, 1, 1, 0, 0, 0, 0, 1], bool), gap=2) == 2


def test_every_breed_is_drawn_in_primitives_standing_on_the_ground():
    scale, heads = data("dog_head_scale.json")["breeds"], data("dog_head_profiles.json")["breeds"]
    fitted = data("dog_body_proportions.json")["breeds"]
    assert set(scale) == set(fitted)
    for bid in scale:
        parts = shapes(bid, fitted, heads, scale)
        ys = [y for _, poly in parts for _, y in poly]
        H = fitted[bid]["height_cm"]
        assert all(np.isfinite(ys)), bid
        assert -0.02 * H <= min(ys) <= 0.08 * H, bid                    # feet on the ground
        assert H < max(ys) < 2.4 * H, bid                                  # the head above the withers
        f = fitted[bid]
        assert f["brisket"] < f["loin"] < f["croup"], bid                  # chest below the tuck below the back


def test_every_breed_has_its_body_researched_from_its_standard():
    scale = data("dog_head_scale.json")["breeds"]
    research = {r["breed_id"]: r for r in data("dog_body_research.json")["breeds"]}
    assert set(scale) == set(research)
    kinds = {"bob", "curled", "sickle", "plume", "sabre", "whip", "otter"}
    for bid, r in research.items():
        assert r["tail_kind"] in kinds, bid
        v = r["body_length_to_height"]
        assert v is None or 0.85 <= v <= 2.0, bid
        assert v is None or r["body_quote"], bid                       # a number comes with its words
    fitted = data("dog_body_proportions.json")["breeds"]
    assert sum(f["body_length_from"].startswith("standard") for f in fitted.values()) >= 0.9 * len(fitted)
