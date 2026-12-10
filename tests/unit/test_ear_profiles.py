"""Each breed's ear profile (scripts/heads/ear_profiles.py, decision 165), read from the breed data and corrected by the
import config."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "heads"))

import ear_profiles as E  # noqa: E402


def test_every_head_breed_has_a_profile_from_the_breed_data():
    table = E.profiles()
    heads = {p.name.removesuffix("__head.zip") for p in (ROOT / "var/artefacts/parts/dogs/heads").glob("*__head.zip")}
    assert "mixed" not in table and (not heads or heads <= set(table))
    for p in table.values():
        assert p["ear_carriage"] in E.CARRIAGES and p["ear_size"] in ("small", "medium", "large")
        assert p["ear_coat"] in ("bare", "fringed", "covered") and p["head_coat"] in ("smooth", "ruff", "shaggy")


def test_the_profiles_read_carriage_and_both_coats():
    table = E.profiles()
    assert table["beagle"] == {"ear_carriage": "drop", "ear_size": "large", "ear_coat": "bare", "head_coat": "smooth"}
    assert table["poodle_standard"]["ear_coat"] == "covered"        # "framed by coated ears"
    assert table["phalene"]["ear_coat"] == "fringed"                # "trailing a long, swept-down fringe of feathering"
    assert table["cocker_spaniel"]["ear_coat"] == "covered"         # corrected in the import config: a lobe of coat
    assert table["scottish_terrier"]["ear_carriage"] == "drop"      # corrected: the sculpt's ears hang
    assert table["pomeranian"]["head_coat"] == "ruff"               # "set in a round ball of ruff"
    assert table["cairn_terrier"]["head_coat"] == "shaggy"          # a medium wiry coat


def test_a_correction_in_the_import_config_wins(monkeypatch):
    real = E._load
    monkeypatch.setattr(E, "_load", lambda name: {"face_regions": {"papillon": {"ear_coat": "fringed"}}}
                        if name == "dog_head_import.json" else real(name))
    assert E.profiles()["papillon"]["ear_coat"] == "fringed"
