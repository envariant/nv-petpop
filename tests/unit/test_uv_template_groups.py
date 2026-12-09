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
