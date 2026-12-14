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


def test_a_breeds_review_can_turn_the_shading_fit_off():
    """`unshade` (decision 208): on by default; off where the fit takes a lit marking's colour for light."""
    assert V.settings("beagle")["unshade"] == 1.0
    assert V.settings("russian_toy")["unshade"] == 0.0
    assert V.settings("russian_toy")["max_colours"] == 2.0


def test_flecks_in_a_light_colour_are_found_in_the_source_texture():
    """`fleck_dl` (decision 198): darker flecks inside the lightest colour, at the texture's own resolution."""
    from scipy import ndimage
    f = 4
    n = f * V.PX                                       # a 2048 texture for a 512 coat
    tex = np.full((n, n, 3), 225, np.uint8)            # a white coat
    spots = [(n // 4 + 3 * n // 20 * i, n // 4 + n // 8 * j) for i in range(4) for j in range(3)]
    for y, x in spots:
        tex[y - 2 * f:y + 2 * f, x - 2 * f:x + 2 * f] = (150, 140, 130)   # flecks 4 texels wide at PX
    g = 7 * n // 8
    tex[g:g + 2, g:g + 2] = (150, 140, 130)            # a grain: under a texel at PX
    host = np.zeros((V.PX, V.PX), bool)
    host[V.PX // 20:-V.PX // 20, V.PX // 20:-V.PX // 20] = True
    found, hexed = V.flecks(tex, host, 7.0)
    assert ndimage.label(found)[1] == len(spots)
    assert all(found[y // f, x // f] for y, x in spots) and not found[g // f, g // f]
    assert hexed is not None and int(hexed[1:3], 16) < 180   # their own colour, not the white's
    assert V.flecks(np.full((n, n, 3), 225, np.uint8), host, 7.0)[1] is None


def test_a_breeds_review_can_name_its_layers_regions_and_loosen_its_clean_up():
    assert V.layer_regions("dachshund") == ["muzzle"] and V.layer_regions("beagle") is None
    assert V.settings("beagle")["fleck_dl"] == 0.0 and V.settings("german_shorthaired_pointer")["fleck_dl"] > 0
    assert V.settings("beagle")["blend_share"] == V.BLEND_SHARE and V.settings("beagle")["sliver_px"] == V.SLIVER_PX
    tuning = json.loads(V.TUNING.read_text())
    assert all(set(t.get("regions", [])) <= set(V.OVERRIDE_REGIONS) for t in tuning.values())
    label, inside = square(200)
    label[50:56, 20:180] = 1                            # a 6 px band: a sliver by default, kept when sliver_px is lower
    assert (V.despeckled(label, inside)[50:56, 20:180] == 0).all()
    assert (V.despeckled(label, inside, V.SPECK_PX, 2.0)[50:56, 20:180] == 1).all()


def test_an_outline_takes_the_fewest_nodes_that_keep_its_shape():
    """Decision 198: a piece's spline keeps within SIMPLE_PX of its traced outline, on as few nodes as do."""
    yy, xx = np.mgrid[:200, :200]
    blob = ((yy - 100) / 60.0) ** 2 + ((xx - 100) / 35.0) ** 2 <= 1     # an ellipse: a long outline, a simple shape
    traced = V.ring_of(blob)
    assert traced is not None and V.SIMPLE_MIN <= len(traced) <= 24  # one every NODE_PX would be 77
    from skimage import measure
    c = max(measure.find_contours(np.pad(blob.astype(float), 2), 0.5), key=len)[:-1] - 2
    assert V._spline_gap(c, V.fewest_nodes(c)) <= V.SIMPLE_PX
    star = np.zeros((200, 200), bool)                                   # a wiggly one keeps more nodes
    ang = np.arctan2(yy - 100, xx - 100)
    star[np.hypot(yy - 100, xx - 100) <= 60 + 15 * np.cos(9 * ang)] = True
    assert len(V.ring_of(star)) > len(traced)


def test_a_spot_is_a_circle_of_its_area_and_a_pair_is_mirrored():
    from petpop_library import artwork as AW
    k = np.linspace(0, 2 * np.pi, 40, endpoint=False)
    blob = np.c_[0.30 + 0.03 * np.cos(k), 0.10 + 0.022 * np.sin(k)]   # a small ellipse: round enough
    area = V._shape(blob)[0]
    circ = V.spot_circle([blob])
    assert circ is not None and len(circ[0]) == V.SPOT_NODES
    a, _, cx, cy = V._shape(circ[0])
    assert abs(a - area) / area < 1e-3 and abs(cx - 0.30) < 1e-4 and abs(cy - 0.10) < 1e-4
    long_ = np.c_[0.30 + 0.06 * np.cos(k), 0.10 + 0.008 * np.sin(k)]  # a streak is no spot, a fleck is one always
    assert V.spot_circle([long_]) is None and V.spot_circle([long_], always=True) is not None
    big = np.c_[0.3 * np.cos(k), 0.3 * np.sin(k)]
    assert V.spot_circle([big]) is None and V.spot_circle([blob, blob[::-1] * 0.5]) is None
    left = {"rings": [np.c_[-blob[:, 0], blob[:, 1]][::-1]], "region": None}
    right = {"rings": [blob + 0.001], "region": None}                   # traced a hair apart
    out = V.mirror_pairs([left, right])
    assert np.allclose(np.asarray(out[1]["rings"][0]), np.c_[-np.asarray(left["rings"][0])[::-1, 0], np.asarray(left["rings"][0])[::-1, 1]], atol=1e-5)
    assert AW.signed_area([tuple(q) for q in out[1]["rings"][0]]) > 0     # still anticlockwise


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
