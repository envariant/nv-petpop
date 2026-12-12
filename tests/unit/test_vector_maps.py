"""Step 07, vector-map (scripts/heads/vector_maps.py, uv_remap.py, vector_map_heads.py): the map's structure, the
ordered placement of borders, and a small synthetic head taken through the whole step."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "heads"))

import uv_remap as U  # noqa: E402
import vector_map_heads as H  # noqa: E402
import vector_maps as V  # noqa: E402


def ring(cx, cy, rx, ry, k=200, wobble=0.0):
    """A closed anticlockwise loop (first point repeated last)."""
    t = np.linspace(0, 2 * np.pi, k, endpoint=False)
    r = 1 + wobble * np.sin(7 * t)
    p = np.c_[cx + rx * r * np.cos(t), cy + ry * r * np.sin(t)]
    return np.vstack([p, p[:1]])


def test_a_central_region_has_its_two_anchors_on_the_axis_and_is_symmetric():
    nodes = V.central(ring(0.03, -0.2, 0.15, 0.1, wobble=0.05), 20)   # a little off the axis, a little lopsided
    assert nodes.shape == (20, 2)
    assert nodes[0, 0] == 0 and nodes[10, 0] == 0 and nodes[0, 1] > nodes[10, 1]   # node 0 on top, node N/2 below
    assert np.allclose(nodes[1:10], (nodes[11:][::-1]) * [-1, 1])                 # the right half mirrors the left
    assert (nodes[1:10, 0] < 0).all()                                               # down the left first


def test_a_central_region_needs_an_even_count():
    with pytest.raises(ValueError, match="even"):
        V.central(ring(0, 0, 0.1, 0.1), 7)


def test_a_pair_starts_at_its_anatomical_point_on_the_left_and_runs_clockwise():
    left, right = ring(-0.3, 0.2, 0.08, 0.12), ring(0.3, 0.2, 0.08, 0.12)
    flat = np.zeros((len(left), 3))
    sides = []
    for loop, mirror in ((left, False), (right, True)):
        ids = list(range(len(loop) - 1)) + [0]
        sides.append((*V.left_outline(loop, flat, ids, mirror)[:2], None))
    nodes = V.paired("eyes", sides, 8)
    assert nodes.shape == (8, 2) and (nodes[:, 0] < 0).all()
    c = nodes.mean(0)
    assert nodes[0, 0] == pytest.approx(-0.22, abs=1e-3) and abs(nodes[0, 1] - c[1]) < 0.01   # the inner corner
    assert nodes[2, 1] < c[1]                                                       # then clockwise: down
    assert V.signed_area(np.vstack([nodes, nodes[:1]])) < 0


def test_the_island_superellipse_is_found_again_from_its_own_rim():
    se = {"a": 0.62, "bt": 0.42, "bb": 0.55, "c": 0.05, "n": 2.6}
    fit = V.superellipse_fit(V.superellipse(se, 300))
    for k, v in se.items():
        assert fit[k] == pytest.approx(v, abs=0.01)
    assert V.se_size(V.superellipse(se, 50) - [0, se["c"]], se) == pytest.approx(np.ones(50))


def test_snapping_keeps_the_order_and_lands_near():
    t = np.linspace(0, np.pi, 400)
    path = np.c_[np.cos(t), np.sin(t)]                                              # a smooth half circle
    s = np.linspace(0.02, np.pi - 0.02, 120)
    steps = 1 + 0.03 * np.sign(np.sin(40 * s))                                      # a stair-stepped border beside it
    P = np.c_[np.cos(s), np.sin(s)] * steps[:, None]
    out = U.snap(path, P)
    ang = np.unwrap(np.arctan2(out[:, 1], out[:, 0]))
    assert (np.diff(ang) > 0).all()                                                 # in order, none on one place
    assert np.abs(np.linalg.norm(out, axis=1) - 1).max() < 1e-3                     # on the path
    assert np.linalg.norm(out - P / steps[:, None], axis=1).max() < 0.02            # near each point's own place


def test_the_new_uvs_replace_the_vt_lines_and_nothing_else():
    obj = "v 0 0 0\nv 1 0 0\nv 0 1 0\nvt 0 0\nvt 1 0\nvt 0 1\nvn 0 0 1\ng face\nf 1/1/1 2/2/1 3/3/1\n"
    out = U.with_uvs(obj, np.array([[0.1, 0.2], [0.3, 0.4], [0.5, 0.6]]))
    assert out.splitlines()[3:6] == ["vt 0.100000 0.200000", "vt 0.300000 0.400000", "vt 0.500000 0.600000"]
    assert [ln for ln in out.splitlines() if not ln.startswith("vt")] == \
        [ln for ln in obj.splitlines() if not ln.startswith("vt")]
    with pytest.raises(ValueError, match="UVs"):
        U.with_uvs(obj, np.zeros((2, 2)))


# a synthetic head: a grid of quads cut to a rounded island, its regions round blobs, mirrored across the axis

NAMES = ["eyes", "nose", "brows", "muzzle", "ears", "crest", "face"]
BLOBS = [("eyes", (-0.17, 0.02), 0.045), ("eyes", (0.17, 0.02), 0.045), ("nose", (0, -0.15), 0.05),
         ("muzzle", (0, -0.17), 0.12), ("ears", (-0.33, 0.25), 0.09), ("ears", (0.33, 0.25), 0.09),
         ("brows", (-0.17, 0.12), 0.035), ("brows", (0.17, 0.12), 0.035)]


def synthetic_head(folder: Path, breed: str = "testdog", n: int = 160) -> Path:
    g = np.linspace(-0.5, 0.5, n + 1)
    vid = {}
    verts, faces, labels = [], [], []
    for i in range(n):
        for j in range(n):
            c = np.array([(g[i] + g[i + 1]) / 2, (g[j] + g[j + 1]) / 2])
            if (abs(c[0]) / 0.46) ** 2.5 + (abs(c[1] + 0.03) / 0.42) ** 2.5 > 1:
                continue
            lab = "face"
            for name, centre, r in BLOBS:   # later blobs win: the nose over the muzzle
                if np.linalg.norm(c - centre) < r and not (lab == "nose" and name == "muzzle"):
                    lab = name
            quad = []
            for a, b in ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)):
                if (a, b) not in vid:
                    vid[(a, b)] = len(verts)
                    verts.append((g[a], g[b]))
                quad.append(vid[(a, b)] + 1)
            faces.append(quad)
            labels.append(NAMES.index(lab))
    d = folder / breed
    d.mkdir(parents=True)
    uv = np.array(verts) * 0.9 + 0.5
    # a domed front (Z to the front), so the 3D rules (an ear's front corner, its tip) have a shape to read
    lines = ["mtllib testdog__head.mtl"] + [f"v {x:.6f} {y:.6f} {0.5 - x * x - y * y:.6f}" for x, y in verts]
    lines += [f"vt {u:.6f} {v:.6f}" for u, v in uv] + ["vn 0 0 1", "usemtl skin"]
    lines += ["f " + " ".join(f"{k}/{k}/1" for k in q) for q in faces]
    (d / f"{breed}__head.obj").write_text("\n".join(lines) + "\n")
    (d / f"{breed}__head.mtl").write_text("newmtl skin\nmap_Kd testdog__head_basecolor.png\n")
    (d / "regions.json").write_text(json.dumps({"status": "labelled", "regions": NAMES, "face_region": labels}))
    from PIL import Image
    yy, xx = np.mgrid[0:256, 0:256]
    Image.fromarray(np.dstack([xx, yy, (xx + yy) // 2]).astype(np.uint8)).save(d / f"{breed}__head_basecolor.png")
    return d


def test_a_synthetic_head_gets_a_symmetric_map_with_the_fixed_counts(tmp_path):
    lay = V.layout(synthetic_head(tmp_path), "testdog")
    vm = V.vector_map(lay, "testdog")
    assert vm["complies"], vm["breaches"]
    assert {r: len(n) for r, n in vm["regions"].items()} == {r: V.NODES[r] for r in vm["regions"]}
    assert set(vm["regions"]) == {"eyes", "nose", "brows", "muzzle", "ears"}
    assert vm["frame"]["tilt_deg"] == pytest.approx(0, abs=1e-6)
    eyes = np.array(vm["regions"]["eyes"])
    assert eyes.mean(0)[1] == pytest.approx(V.EYE_Y, abs=0.01)                    # the eyes on the eye-line
    muzzle = np.array(vm["regions"]["muzzle"])
    assert muzzle[0, 0] == 0 and muzzle[10, 0] == 0


def test_a_border_its_spline_cannot_follow_is_loose_and_the_head_is_still_mapped(tmp_path, monkeypatch):
    lay = V.layout(synthetic_head(tmp_path), "testdog")
    monkeypatch.setitem(V.LIMITS, "ears", 1e-6)   # decision 200: the spline stands, simpler than the paint
    vm = V.vector_map(lay, "testdog")
    assert vm["complies"] and not vm["breaches"] and vm["loose"][0].startswith("ears lies off its spline")
    assert {r: len(n) for r, n in vm["regions"].items()} == {r: V.NODES[r] for r in vm["regions"]}


def test_a_head_whose_rim_bends_too_far_fails_and_is_not_remapped(tmp_path, monkeypatch):
    lay = V.layout(synthetic_head(tmp_path), "testdog")
    monkeypatch.setattr(V, "RIM_BEND_LIMIT", -1.0)
    vm = V.vector_map(lay, "testdog")
    assert not vm["complies"] and vm["breaches"][0].startswith("its regions bend")
    with pytest.raises(ValueError, match="does not comply"):
        U.remap(lay, vm)


def test_the_step_maps_a_head_and_writes_its_files(tmp_path):
    synthetic_head(tmp_path / "06")
    out = tmp_path / "07"
    assert H.main(["--source", str(tmp_path / "06"), "--out", str(out), "--jobs", "1"]) == 0
    r = json.loads((out / "testdog" / "remap.json").read_text())
    assert r["status"] == "mapped" and r["flipped"] == 0 and r["off_map_most"] < 0.02
    for f in ("vector_map.json", "testdog__head.obj", "testdog__head.mtl", "testdog__head_basecolor.png",
              "regions.json", "testdog__layout.png", "testdog__vector.png", "testdog__mapped.png"):
        assert (out / "testdog" / f).is_file(), f
    uv, faces = V.read_layout(out / "testdog" / "testdog__head.obj")
    old_uv, old_faces = V.read_layout(tmp_path / "06" / "testdog" / "testdog__head.obj")
    assert faces == old_faces and uv.shape == old_uv.shape and (uv > 0).all() and (uv < 1).all()
    summary = json.loads((out / "summary.json").read_text())
    assert summary["mapped"] == 1 and summary["failed"] == [] and summary["contact_sheets"] == 1


def test_a_drop_ears_tip_is_its_lowest_point_and_any_others_the_farthest_from_its_base(tmp_path):
    """A long-coated drop ear (a shih tzu's) joins the head down the whole of its outline, so the farthest point from
    the outline's middle can be its root; a hanging ear ends at its lowest point (map version 4)."""
    lay = V.layout(synthetic_head(tmp_path), "testdog")
    assert lay.ear_carriage is None
    ks = lay.by["earsL"]
    vs = sorted({v for k in ks for v in lay.faces[k]})
    drop = V.ear_tip(lay._replace(ear_carriage="drop"), ks, False)
    assert drop == pytest.approx(lay.xy[vs[int(np.argmin(lay.co[vs, 1]))]])
    base = lay.co[V.outer_ids(lay.xy, lay.faces, ks)[:-1]].mean(0)
    far = vs[int(np.argmax(np.linalg.norm(lay.co[vs] - base, axis=1)))]
    assert V.ear_tip(lay._replace(ear_carriage="erect"), ks, False) == pytest.approx(lay.xy[far])
    assert V.ear_tip(lay._replace(ear_carriage="drop"), lay.by["earsR"], True)[0] < 0   # the right ear, mirrored
