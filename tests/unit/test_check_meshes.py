"""scripts/heads/check_meshes.py: what counts as a hole, a flipped or degenerate face, and how problems are grouped."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "heads"))

import check_meshes as M  # noqa: E402

CUBE_V = "".join(f"v {x} {y} {z}\n" for x in (0, 1) for y in (0, 1) for z in (0, 1))
CUBE_F = [(1, 2, 4, 3), (5, 7, 8, 6), (1, 5, 6, 2), (3, 4, 8, 7), (1, 3, 7, 5), (2, 6, 8, 4)]


def obj(v: str, faces) -> str:
    return v + "".join("f " + " ".join(map(str, f)) + "\n" for f in faces)


def test_a_closed_cube_has_nothing_wrong():
    r = M.check(obj(CUBE_V, CUBE_F))
    assert (r["open_edges"], r["non_manifold_edges"], r["pieces"], r["genus"]) == (0, 0, 1, 0)
    assert all(not r["_faces"][k] for k in ("flipped", "degenerate", "creases", "flat_corner"))


def test_a_face_wound_the_wrong_way_and_an_open_face_are_found():
    flipped = [CUBE_F[0][::-1]] + CUBE_F[1:]
    r = M.check(obj(CUBE_V, flipped))
    assert 0 in r["_faces"]["flipped"] and len(r["_faces"]["flipped"]) == 5   # it and its four neighbours
    r = M.check(obj(CUBE_V, CUBE_F[1:]))
    assert r["open_edges"] == 4 and r["genus"] is None


def test_needles_and_slivers_are_degenerate_but_a_small_square_is_not():
    v = "v 0 0 0\nv 1 0 0\nv 1 0.01 0\nv 0 0.01 0\n"   # a quad 100 times longer than wide
    v += "v 5 0 0\nv 6 0 0\nv 6 0.05 0\n"              # a triangle with a corner of under 3 degrees
    v += "v 9 0 0\nv 9.01 0 0\nv 9.01 0.01 0\nv 9 0.01 0\n"   # a tiny square: small, well shaped
    r = M.check(obj(v, [(1, 2, 3, 4), (5, 6, 7), (8, 9, 10, 11)]))
    assert r["_faces"]["needle"] == [1] and 0 in r["_faces"]["sliver"]   # a needle triangle is a sliver too
    assert r["_faces"]["degenerate"] == [0, 1]
    assert 2 in r["_faces"]["small"] and 2 not in r["_faces"]["degenerate"]


def test_problem_faces_near_each_other_make_one_spot():
    centre = np.array([[0, 0, 0], [0.5, 0, 0], [10, 0, 0]], float)
    found = M.spots(centre, {"degenerate": [0, 1, 2], "needle": [0, 1, 2], "flipped": [2]},
                    np.array([3, 3, 4]))
    assert [s["faces"] for s in found] == [2, 1]
    assert found[0]["region"] == "muzzle" and found[1]["kinds"] == {"needle": 1, "flipped": 1}


def test_a_doublet_and_a_face_folded_over_are_degenerate():
    assert not M.check(obj(CUBE_V, CUBE_F))["_faces"]["doublet"]
    # a vertex (9) put in the middle of the edge 1-2, in both faces on it: on two edges only, a doublet
    faces = [(1, 9, 2, 4, 3), (5, 7, 8, 6), (1, 5, 6, 2, 9), (3, 4, 8, 7), (1, 3, 7, 5), (2, 6, 8, 4)]
    r = M.check(obj(CUBE_V + "v 0 0 0.5\n", faces))
    assert r["genus"] == 0 and r["_faces"]["doublet"] == [0, 2] and {0, 2} <= set(r["_faces"]["degenerate"])
    # a Z fold: the middle quad laid back over the first, the third laid back over it
    z = "v 0 0 0\nv 1 0 0\nv 1 1 0\nv 0 1 0\nv 0 1 0.01\nv 0 0 0.01\nv 1 0 0.02\nv 1 1 0.02\n"
    r = M.check(obj(z, [(1, 2, 3, 4), (3, 2, 6, 5), (5, 6, 7, 8)]))
    assert r["_faces"]["folded"] == [1]
