"""A breed's coat as vectors (scripts/heads/vector_coat.py, decision 197): the clean-ups on its colour label, and the
colour a layer is given."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "heads"))

import vector_coat as V  # noqa: E402


def square(n: int = 120) -> tuple[np.ndarray, np.ndarray]:
    return np.zeros((n, n), int), np.ones((n, n), bool)


def test_an_eye_takes_the_colour_round_it():
    label, inside = square()
    label[30:90, 30:90] = 1                 # a patch of colour 1
    eye = np.zeros_like(inside)
    eye[50:62, 40:52] = True                # an eye inside it, found as colour 0 (the coat round the patch)
    label[eye] = 0
    out = V.features_filled(label, eye, inside)
    assert (out[eye] == 1).all() and (out[~eye] == label[~eye]).all()


def test_an_eye_on_an_edge_takes_the_colour_most_of_it_meets():
    label, inside = square()
    label[:, 60:] = 1
    eye = np.zeros_like(inside)
    eye[50:60, 52:72] = True                # more of its edge on colour 1's side
    assert (V.features_filled(label, eye, inside)[eye] == 1).all()


def test_specks_and_slivers_take_the_colour_round_them_and_spots_stay():
    label, inside = square(200)
    label[20:110, 20:110] = 1               # a dark area
    label[40:46, 40:46] = 0                 # a speck of the coat inside it (36 px)
    label[60:62, 50:100] = 0                # a sliver of the coat inside it (2 px wide)
    label[150:164, 150:164] = 1             # a spot on the coat (196 px): a marking, kept
    out = V.despeckled(label, inside)
    assert (out[20:110, 20:110] == 1).all()
    assert (out[150:164, 150:164] == 1).all() and (out == 1).sum() == 90 * 90 + 14 * 14


def test_a_layers_colour_is_its_core_not_the_blur_round_it():
    from petpop_library import head_regions as H
    white = np.array([235.0, 233.0, 229.0])
    # a spot: a black core inside a wider halo blending into the white
    rgb = np.vstack([np.tile([30.0, 30.0, 30.0], (30, 1))] + [np.tile(white * t + 30.0 * (1 - t), (10, 1)) for t in (0.2, 0.4, 0.6)])
    lab = H.srgb_to_lab(rgb)
    hexed = V.core_hex(rgb, lab, H.srgb_to_lab(white[None])[0])
    assert hexed == "#1E1E1E"               # black, not the grey a median of every texel gives
    assert H._hex(np.median(rgb, 0)) != hexed


def test_close_colours_are_one():
    assert V.ALIKE_DE == V.settings()["alike_de"] and V.ALIKE_DE < 12.0 <= V.settings("australian_shepherd")["same_de"]


def test_the_master_palette_is_three_rows_of_eight_light_to_dark():
    pal = V.master_palette()
    assert len(pal) == 24 and len({c["name"] for c in pal}) == 24
    for fam in ("neutrals", "golds", "reds"):
        row = [c for c in pal if c["family"] == fam]
        assert len(row) == 8
        light = [V._lab_of(c["hex"])[0] for c in row]
        assert light == sorted(light, reverse=True)


def test_colours_on_the_same_master_become_one():
    pal = [{"name": "white", "hex": "#EFE6D9"}, {"name": "black", "hex": "#292826"}]
    label = np.array([[0, 0, 1, 2]])
    use = np.ones_like(label, bool)
    out, hexes, names, n = V.snapped(label, ["#F4EFE6", "#1E1B1A", "#2E2A28"], use, pal)
    assert n == 2 and names == ["white", "black"] and hexes == ["#EFE6D9", "#292826"]
    assert out.tolist() == [[0, 0, 1, 1]]


def test_de2000_matches_sharmas_reference_pairs():
    pairs = [((50, 2.6772, -79.7751), (50, 0, -82.7485), 2.0425), ((50, 2.5, 0), (50, 0, -2.5), 4.3065),
             ((50, 2.5, 0), (73, 25, -18), 27.1492), ((60.2574, -34.0099, 36.2677), (60.4626, -34.1751, 39.4387), 1.2644),
             ((90.8027, -2.0831, 1.441), (91.1528, -1.6435, 0.0447), 1.4441)]
    for a, b, want in pairs:
        assert abs(float(V.de2000(np.array(a), np.array(b))) - want) < 1e-4


def test_a_golden_coat_is_golden_and_no_coat_is_kiosk_only():
    pal = V.master_palette()
    label = np.zeros((1, 4), int)
    _, hexes, names, _ = V.snapped(label, ["#FEAC01"], np.ones_like(label, bool), pal)   # the golden retriever
    assert names == ["gold"]
    for c in (c for c in pal if c.get("kiosk_only")):
        assert V.snapped(label, [c["hex"]], np.ones_like(label, bool), pal)[2] != [c["name"]]


def test_a_breeds_review_can_pin_its_masters():
    assert V.pinned_masters("poodle_miniature") == ["oatmeal"]
    assert V.settings("poodle_miniature")["max_colours"] == 1.0
    assert V.pinned_masters("beagle") == []
    names = {c["name"] for c in V.master_palette()}
    tuning = json.loads(V.TUNING.read_text())
    assert all(set(t.get("masters", [])) <= names for t in tuning.values())


def test_a_breeds_review_can_keep_its_layers_low(tmp_path):
    """`below` (decision 198): a coat layer lies under this share of the head's height; geometry gives each texel's."""
    assert V.settings("beagle")["below"] == 1.0
    assert V.settings("dandie_dinmont")["below"] < 1.0
    obj = tmp_path / "quad.obj"   # a square standing up: its UV v is its height
    obj.write_text("v 0 0 0\nv 1 0 0\nv 1 1 0\nv 0 1 0\nvt 0 0\nvt 1 0\nvt 1 1\nvt 0 1\nf 1/1 2/2 3/3 4/4\n")
    _, ok, height = V.geometry(obj, 16)
    column = height[:, 8][ok[:, 8]]
    assert ok.mean() > 0.8 and column.size > 12
    assert np.all(np.diff(column) < 0)                        # image rows run top to bottom
    assert height[ok].min() < 0.1 and height[ok].max() > 0.9


def test_the_kiosk_offers_the_master_palette():
    """vocab.json's fur palette, the PetSpec's colour names and the master palette are one list, in its rows' order."""
    root = Path(__file__).resolve().parents[2] / "data" / "schema"
    vocab = json.loads((root / "vocab.json").read_text())["palette"]
    enum = json.loads((root / "petspec.schema.json").read_text())["$defs"]["palette_name"]["enum"]
    pal = V.master_palette()
    assert list(vocab) == enum == [c["name"] for c in pal]
    assert all(vocab[c["name"]]["hex"] == c["hex"] for c in pal)
    synonyms = [s for e in vocab.values() for s in e["synonyms"]]
    assert len(synonyms) == len(set(synonyms))
