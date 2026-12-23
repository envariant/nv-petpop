"""The breed head-size scale: researched inputs, a fit that holds, and the committed file is what the script makes."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("make_head_scale", ROOT / "scripts/make_head_scale.py")
H = importlib.util.module_from_spec(spec)
spec.loader.exec_module(H)

RESEARCH = json.loads((ROOT / "data/breeds/dog_head_research.json").read_text())
SCALE = json.loads((ROOT / "data/breeds/dog_head_scale.json").read_text())


def test_every_breed_with_a_head_is_researched_and_scaled():
    breeds = [b["id"] for b in json.loads((ROOT / "data/breeds/dog.json").read_text())["breeds"] if b["id"] != "mixed"]
    assert [b["breed_id"] for b in RESEARCH["breeds"]] == breeds
    assert sorted(SCALE["breeds"]) == sorted(breeds)
    for b in RESEARCH["breeds"]:
        assert b["sources"], b["breed_id"]
        assert b["head_to_body_judgement"] in H.JUDGEMENTS, b["breed_id"]
        assert H.mean_of(b["weight_kg"]) > 0 and H.mean_of(b["height_cm"]) > 0, b["breed_id"]


def test_the_committed_scale_is_what_the_script_makes():
    doc = H.document(RESEARCH, H.build(RESEARCH))
    assert json.loads(json.dumps(doc)) == SCALE


def test_the_fit_holds_and_agrees_with_measured_skulls():
    model = SCALE["model"]
    assert model["cranium"]["r2"] > 0.9 and 0.2 < model["cranium"]["b"] < 1 / 3  # small dogs' heads: relatively bigger
    assert model["cephalic_index_line"]["r2"] > 0.7 and model["cephalic_index_line"]["slope"] < 0
    for row in SCALE["check"]["rows"]:
        assert abs(row["scale_ratio"] / row["measured_ratio"] - 1) < 0.2, row


def test_the_scale_orders_heads_as_size_and_proportion_do():
    s = {k: e["scale"] for k, e in SCALE["breeds"].items()}
    p = {k: e["head_to_body"] for k, e in SCALE["breeds"].items()}
    assert s["labrador"] == 1 and p["labrador"] == 1
    assert s["chihuahua"] < s["beagle"] < s["labrador"] < s["mastiff"]
    assert p["chihuahua"] > p["greyhound"] and p["shar_pei"] > p["great_pyrenees"]  # proportion, not size
    assert s["bulldog"] > s["whippet"]  # a short, broad head outweighs a long, narrow one
