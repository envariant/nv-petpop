from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "heads"))
import uv_template_groups as G  # noqa: E402


def test_a_square_layout_is_measured_about_its_centre_with_paired_regions_mirrored():
    # four unit squares side by side: ear | eye | eye | ear, so the paired regions mirror onto one another
    uv = np.array([[x, y] for y in (0.0, 1.0) for x in range(5)], float)
    faces = [[i, i + 1, i + 6, i + 5] for i in range(4)]
    f = G.measure(uv, faces, np.array([1, 0, 0, 1]), ["eyes", "ears"])
    assert np.isclose(f["eyes_share"], 0.5) and np.isclose(f["ears_share"], 0.5)
    assert np.isclose(f["eyes_x"], 0.25) and np.isclose(f["ears_x"], 0.75)   # in units of sqrt(area) = 2
    assert np.isclose(f["eyes_y"], 0.0) and np.isclose(f["ears_y"], 0.0)


def test_heads_group_within_k_and_a_crest_only_with_a_crest():
    feats = {f"h{i}": {"a": float(v)} for i, v in enumerate([0, 0.1, 0.2, 5, 5.1])}
    feats["h5"] = {"a": 0.1, "crest_y": 1.0}
    names, D = G.distances(feats, ["a"])
    groups = {names[r]: sorted(names[h] for h in hs) for r, hs in G.cover(D, 0.5).items()}
    assert sorted(map(sorted, groups.values())) == [["h0", "h1", "h2"], ["h3", "h4"], ["h5"]]
    assert all(r in hs for r, hs in groups.items())


def test_topology_reads_contacts_edges_and_breaks():
    # a 4 x 1 strip of quads: ears | face | muzzle | nose; every region on the strip's edge
    faces = [[i, i + 1, i + 6, i + 5] for i in range(4)]
    names = ["face", "ears", "muzzle", "nose"]
    t = G.topology(faces, np.array([1, 0, 2, 3]), names)
    assert t["variant"] == "no crest"
    assert t["touch"] == {}                                   # one shared edge each: under MIN_EDGES
    # a taller strip, so the contacts count: ears touching the muzzle is a break, and so is a muzzle on the edge
    n = 6
    faces = [[r * 5 + c, r * 5 + c + 1, (r + 1) * 5 + c + 1, (r + 1) * 5 + c] for r in range(n) for c in range(4)]
    lab = np.array([[1, 0, 2, 2], [1, 1, 2, 2], [1, 1, 2, 2], [1, 1, 2, 2], [1, 1, 2, 2], [1, 0, 2, 2]]).ravel()
    t = G.topology(faces, lab, names)
    assert "ears-muzzle" in t["touch"] and any(b.startswith("ears-muzzle") for b in t["breaks"])
    assert any(b.startswith("muzzle on the edge") for b in t["breaks"])


def test_the_cover_is_the_fewest_where_a_greedy_pick_would_need_more():
    # r1 reaches the most heads (r2, u1..u4), so a greedy cover takes it first and then needs two more for u5 and r3,
    # u6; r2 (r1, u1, u2, u5) with r3 (u3, u4, u6) covers everyone with two
    heads = ["r1", "r2", "r3", "u1", "u2", "u3", "u4", "u5", "u6"]
    near = {("r1", "r2"), ("r1", "u1"), ("r1", "u2"), ("r1", "u3"), ("r1", "u4"), ("r2", "u1"), ("r2", "u2"),
            ("r2", "u5"), ("r3", "u3"), ("r3", "u4"), ("r3", "u6")}
    D = np.full((9, 9), 5.0)
    np.fill_diagonal(D, 0.0)
    for a, b in near:
        D[heads.index(a), heads.index(b)] = D[heads.index(b), heads.index(a)] = 0.5
    groups = G.cover(D, 1.0)
    assert sorted(heads[r] for r in groups) == ["r2", "r3"]
    assert sorted(h for hs in groups.values() for h in hs) == list(range(9))
    assert all(hs[0] == r for r, hs in groups.items())


def test_a_crest_ringed_by_face_is_its_own_variant():
    # a 6 x 6 grid of quads, face all round; a 2 x 2 crest in the middle floats, one along the top reaches the edge
    n = 6
    faces = [[r * 7 + c, r * 7 + c + 1, (r + 1) * 7 + c + 1, (r + 1) * 7 + c] for r in range(n) for c in range(n)]
    lab = np.zeros((n, n), int)
    lab[2:4, 2:4] = 1
    assert G.topology(faces, lab.ravel(), ["face", "crest"])["variant"] == "floating crest, ears apart"
    lab = np.zeros((n, n), int)
    lab[0:2, 1:5] = 1
    assert G.topology(faces, lab.ravel(), ["face", "crest"])["variant"] == "crest, ears apart"
