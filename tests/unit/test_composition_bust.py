"""Composition 3.1 (decision 150): a form, figure or bust; a bust is a head and a texture, nothing else."""
from __future__ import annotations

from petpop_core.schemas import composition_errors

TEXTURE = {"base": {"name": None, "hex": "#C8763A"}, "secondary": None, "tertiary": None, "pattern": None, "markings": []}
BUST = {"composition_version": "3.1", "form": "bust", "species": "dog", "release_version": "release-dog-1",
        "breed_id": "basenji", "kit_version": 1, "variants": {"head": "default"}, "pet_name": "Bo", "texture": TEXTURE,
        "eye_colour": "#3B2412", "nose_colour": "#1E1B1A"}
FIVE = {"head": "a", "torso": "a", "front_leg": "a", "hind_leg": "a", "tail": "a"}


def test_a_bust_is_valid():
    assert composition_errors(BUST) == []


def test_a_bust_has_only_a_head_and_no_pose_shape_or_extras():
    assert composition_errors({**BUST, "variants": FIVE})
    assert composition_errors({**BUST, "pose_id": "standing"})
    assert composition_errors({**BUST, "preset_id": "default"})
    assert composition_errors({**BUST, "shells": [{"part_id": "collar_1", "colour": "#DD3333"}]})


def test_3_1_names_its_form_and_3_0_does_not():
    assert composition_errors({k: v for k, v in BUST.items() if k != "form"})
    assert composition_errors({**BUST, "composition_version": "3.0"})


def test_a_3_1_figure_needs_its_pose_shape_and_every_variant():
    figure = {**BUST, "form": "figure", "variants": FIVE, "preset_id": "default", "pose_id": "standing"}
    assert composition_errors(figure) == []
    assert composition_errors({**figure, "variants": {"head": "a"}})
    assert composition_errors({k: v for k, v in figure.items() if k != "pose_id"})
    old = {k: v for k, v in figure.items() if k != "form"}
    assert composition_errors({**old, "composition_version": "3.0"}) == []
