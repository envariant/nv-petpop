"""Region borders straightened along a quad mesh's edge loops (pipelines/blender/quad_borders.py), on flat quad grids:
a grid has no poles, so a closed outline needs exactly four corners and an outline reaching the open border none."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipelines" / "blender"))

import quad_borders as Q  # noqa: E402

N = 40


def grid(n: int = N) -> Q.Quads:
    co = np.array([[i, j, 0.0] for j in range(n + 1) for i in range(n + 1)])
    vid = lambda i, j: j * (n + 1) + i  # noqa: E731
    faces = [np.array([vid(i, j), vid(i + 1, j), vid(i + 1, j + 1), vid(i, j + 1)]) for j in range(n) for i in range(n)]
    return Q.Quads(co, faces)


def centres(q: Q.Quads) -> np.ndarray:
    return np.array([q.co[f].mean(0) for f in q.fv])


def test_a_ragged_disc_becomes_a_loop_with_four_corners_and_at_most_one_step():
    q = grid()
    c = centres(q)
    disc = np.linalg.norm(c[:, :2] - [20, 20], axis=1) < 8
    lab = np.where(disc, 1, 0)
    (before, _), = Q.outline_paths(q, disc)
    assert Q.turns(q, before, True) > 20   # a staircase all round

    out, report = Q.straighten(q, lab, [1])
    (path, closed), = Q.outline_paths(q, out == 1)
    p = path + path[:2]
    assert closed and abs(sum(q.signed_turn(v, u, w) for u, v, w in zip(p, p[1:], p[2:]))) == 4   # no poles inside
    assert Q.excess(q, path, True) <= 2 and Q.turns(q, path, True) <= 6
    assert report[1]["after"] == [Q.excess(q, path, True)] and report[1]["skipped"] == []
    assert 0.7 < (out == 1).sum() / disc.sum() < 1.3   # still the disc's size, where it was
    assert out[np.argmin(np.linalg.norm(c[:, :2] - [20, 20], axis=1))] == 1


def test_a_diagonal_staircase_to_the_border_keeps_at_most_one_step_and_meets_it_square():
    q = grid()
    c = centres(q)
    corner = c[:, 0] + c[:, 1] < 24   # a triangle in the corner: its outline a staircase from one side to the other
    (before, closed), = Q.outline_paths(q, corner)
    assert not closed and Q.excess(q, before, False) > 20

    out, report = Q.straighten(q, np.where(corner, 1, 0), [1])
    (path, closed), = Q.outline_paths(q, out == 1)
    assert not closed and Q.excess(q, path, False) <= 2
    assert q.border[path[0]] and q.border[path[-1]]
    assert Q.Quads.end_turn(q, path[0], path[1]) == 0 and Q.Quads.end_turn(q, path[-1], path[-2]) == 0


def test_a_later_region_runs_along_a_fixed_one_and_never_moves_it():
    q = grid()
    c = centres(q)
    d = np.linalg.norm(c[:, :2] - [20, 20], axis=1)
    lab = np.where(d < 6, 1, np.where((d < 11) & (c[:, 1] > 20), 2, 0))   # an eye with a ragged brow above it
    alone, _ = Q.straighten(q, lab, [1])
    out, report = Q.straighten(q, lab, [1, 2])
    assert ((out == 1) == (alone == 1)).all()   # the brow's straightening left the eye as its own made it
    assert report[2]["after"][0] < report[2]["before"][0] / 2   # a U over a square eye keeps its inner corners
    eye_edges = {e for e, fs in q.edge_faces.items() if len(fs) == 2 and (out[fs[0]] == 1) != (out[fs[1]] == 1)}
    brow_eye = {e for e in eye_edges if 2 in (out[q.edge_faces[e][0]], out[q.edge_faces[e][1]])}
    assert brow_eye   # the brow still sits on the eye: no gap of face between them


def test_a_quarter_turn_is_counted_from_the_faces_either_side():
    q = grid(3)
    v = 1 * 4 + 1   # the inner vertex (1, 1): valence 4
    left, right, up = 1 * 4 + 0, 1 * 4 + 2, 2 * 4 + 1
    assert q.turn(v, left, right) == 0                       # straight on
    assert q.turn(v, left, up) == 1                          # a corner
    assert q.signed_turn(v, left, up) == -q.signed_turn(v, up, left)


def test_a_search_past_its_state_cap_leaves_the_outline_as_drawn():
    q = grid()
    c = centres(q)
    lab = np.where(np.linalg.norm(c[:, :2] - [20, 20], axis=1) < 8, 1, 0)
    out, report = Q.straighten(q, lab, [1], {"max_states": 50})
    assert (out == lab).all()
    assert report[1]["skipped"] == ["closed outline of 64 edges: the path search passed 50 states"]


def test_an_outline_whose_straightening_would_take_most_of_its_region_stays_as_drawn():
    # wire fox terrier's folded ear: its outline did not part it from the head, and straightened it lost 96 % of it
    q = grid()
    c = centres(q)
    lab = np.where(np.linalg.norm(c[:, :2] - [20, 20], axis=1) < 8, 1, 0)
    out, report = Q.straighten(q, lab, [1], {"max_loss": 0.0})
    assert (out == lab).all()
    assert report[1]["skipped"][0].startswith("closed outline of 64 edges: the region would lose")


def test_the_guard_can_be_kept_for_some_regions_only():
    # step 05 keeps it for ears; an eye's first mask takes in its socket, and straightening it to the eyeball is right
    q = grid()
    c = centres(q)
    lab = np.where(np.linalg.norm(c[:, :2] - [20, 20], axis=1) < 8, 1, 0)
    kept, _ = Q.straighten(q, lab, [1], {"max_loss": {1: 0.0}})
    free, _ = Q.straighten(q, lab, [1], {"max_loss": {2: 0.0}})
    assert (kept == lab).all() and (free != lab).any()


def test_a_face_wound_the_wrong_way_marks_its_vertices_odd_instead_of_looping():
    # vizsla's head has such vertices; walking round one never got back to its start and filled the memory
    q0 = grid(12)
    faces = [np.array(f) for f in q0.fv]
    faces[5 * 12 + 5] = faces[5 * 12 + 5][::-1]
    q = Q.Quads(q0.co, faces)
    assert q.odd.any() and not q.border[q.odd].any()
    c = centres(q)
    out, _ = Q.straighten(q, np.where(np.linalg.norm(c[:, :2] - [6, 6], axis=1) < 4, 1, 0), [1])
    assert (out == 1).sum() > 0


def test_a_gate_stops_at_a_vertex_that_is_not_one_fan_of_faces():
    # lakeland terrier: a walk across the band from the outline reached such a vertex, whose turns cannot be counted
    for centre, radius in (((10, 10), 3.5), ((10, 10), 4.5), ((10.5, 10.5), 5)):
        q0 = grid(20)
        faces = [np.array(f) for f in q0.fv]
        faces[10 * 20 + 10] = faces[10 * 20 + 10][::-1]   # its four vertices odd, inside the region
        q = Q.Quads(q0.co, faces)
        c = centres(q)
        lab = np.where(np.linalg.norm(c[:, :2] - centre, axis=1) < radius, 1, 0)
        out, _ = Q.straighten(q, lab, [1])
        assert (out == 1).sum() > 0
