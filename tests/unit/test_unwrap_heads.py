"""Step 06, unwrap (scripts/heads/unwrap_heads.py): what is written around Blender's unwrap and bake."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "heads"))

import unwrap_heads as U  # noqa: E402

OBJ = ("mtllib h.mtl\no h\nv 0 0 0\nv 1 0 0\nv 1 1 0\nv 0 1 0\nv 2 0 0\nvt 0 0\nvt 1 0\nvt 1 1\nvt 0 1\nvt 2 0\n"
       "vn 0 0 1\nusemtl skin\ns 1\ng nose\nf 1/1/1 2/2/1 3/3/1 4/4/1\ng face\nf 2/2/1 5/5/1 3/3/1\n")


def unwrap():
    vertex = np.array([0, 1, 2, 3, 1, 4, 2])
    uv = np.array([[.1, .1], [.5, .1], [.5, .5], [.1, .5], [.6, .1], [.9, .1], [.5, .5]], np.float32)
    return uv, vertex, np.array([4, 3])


def test_the_new_uvs_replace_the_old_and_nothing_else_changes():
    text = U.with_uvs(OBJ, *unwrap())
    lines = text.splitlines()
    assert [ln for ln in lines if ln.startswith(("v ", "vn ", "g ", "usemtl", "mtllib", "s "))] == \
        [ln for ln in OBJ.splitlines() if ln.startswith(("v ", "vn ", "g ", "usemtl", "mtllib", "s "))]
    vt = [ln for ln in lines if ln.startswith("vt ")]
    assert len(vt) == 6   # (0.5, 0.5) is shared; (0.5, 0.1) and (0.6, 0.1) are one vertex on both sides of a seam
    faces = [ln for ln in lines if ln.startswith("f ")]
    coords = {i + 1: tuple(map(float, ln.split()[1:])) for i, ln in enumerate(vt)}
    corners = [c.split("/") for f in faces for c in f.split()[1:]]
    assert np.allclose([coords[int(c[1])] for c in corners], unwrap()[0], atol=1e-6)
    assert [c[0] for c in corners] == ["1", "2", "3", "4", "2", "5", "3"] and all(c[2] == "1" for c in corners)
    assert lines.index(vt[0]) < next(i for i, ln in enumerate(lines) if ln.startswith("vn "))


def test_a_face_order_that_does_not_match_is_refused():
    uv, vertex, totals = unwrap()
    with pytest.raises(ValueError, match="vertex"):
        U.with_uvs(OBJ, uv, vertex[::-1].copy(), totals)
    with pytest.raises(ValueError, match="faces"):
        U.with_uvs(OBJ, uv, vertex, np.array([7]))


def test_the_material_keeps_only_the_baked_diffuse_colour():
    mtl = U.material(OBJ, "pug")
    assert "newmtl skin" in mtl and "map_Kd pug__head_basecolor.png" in mtl
    assert not any(k in mtl for k in ("map_Bump", "map_Kn", "norm ", "map_Pr", "map_Pm", "bump "))


def result(**stretch):
    st = {"angle_stretch": {"p50": 1.5}, "area_outside_half_to_double": 0.1, "flipped_faces": 0, **stretch}
    return {"breed_id": "pug", "status": "unwrapped", "notes": [], "stretch": st,
            "seam": {"length_mm": 70.0}, "plane": {"z_cut": -2.3}, "bake": {"check": {"p95": 3.0}}}


def test_notes_flag_a_fold_much_stretch_or_a_bad_bake():
    assert U.verdict(result()) == []
    assert "3 flipped faces" in U.verdict(result(flipped_faces=3))[0]
    old = result()
    old["stretch"] = {k: v for k, v in old["stretch"].items() if k != "flipped_faces"} | {"flipped_triangles": 6}
    assert "3 flipped faces" in U.verdict(old)[0]   # a report from before faces were counted
    assert "texel density" in U.verdict(result(area_outside_half_to_double=0.6))[0]
    bad = result()
    bad["bake"]["check"]["p95"] = 40
    assert "bake" in U.verdict(bad)[0]
    assert "collapsed" in U.verdict(result(collapsed_area=0.4))[0]
    fallback = {**result(), "unwrap": {"method": "ANGLE_BASED"}}
    assert "angle based" in U.verdict(fallback)[0]
    again = {**fallback, "notes": ["seam_shape: 3 ends"] + U.verdict(fallback)}
    assert U.verdict(again) == ["seam_shape: 3 ends"] + U.verdict(fallback)   # applying it twice adds nothing


def test_review_and_sheets_cover_every_head(tmp_path):
    from PIL import Image
    for b in ("akita", "pug"):
        (tmp_path / b).mkdir()
        (tmp_path / b / "unwrap.json").write_text(json.dumps({**result(), "breed_id": b}))
        for v in U.SHEET_VIEWS:
            Image.new("RGB", (32, 32), "grey").save(tmp_path / b / f"{b}__{v}.png")
    (tmp_path / "results.jsonl").write_text(json.dumps({"breed_id": "beagle", "status": "failed", "error": "x"}) + "\n")
    every = U.everything(tmp_path)
    assert [r["breed_id"] for r in every] == ["akita", "beagle", "pug"]
    pages = U.write_review(tmp_path, every)
    assert [p.name for p in pages] == ["unwrap-01.png"] and (tmp_path / "review.html").is_file()


sys.path.insert(0, str(ROOT / "pipelines" / "blender"))
import unwrap_head as H  # noqa: E402

NAMES = ["eyes", "nose", "brows", "muzzle", "ears", "crest", "face"]


def grid(n: int):
    """An n x n grid of quads, face (i, j) at index i * n + j, as the driver's loop arrays."""
    faces = [[i * (n + 1) + j, i * (n + 1) + j + 1, (i + 1) * (n + 1) + j + 1, (i + 1) * (n + 1) + j]
             for i in range(n) for j in range(n)]
    edge = {}
    loop_e = [edge.setdefault((min(a, b), max(a, b)), len(edge)) for f in faces for a, b in zip(f, f[1:] + f[:1])]
    loops = {"face": np.repeat(np.arange(n * n), 4), "vertex": np.array(faces).ravel(), "edge": np.array(loop_e)}
    return loops, H.face_adjacency_of(loops)[0]


def test_the_ear_border_loses_its_notches_spikes_strays_and_holes_and_never_takes_an_eye():
    n, ears, face, eyes = 24, NAMES.index("ears"), NAMES.index("face"), NAMES.index("eyes")
    loops, neighbours = grid(n)
    label = np.full((n, n), face)
    label[4:16, 4:16] = ears          # the ear
    label[9, 4] = face                # a notch in its border
    label[10, 16] = ears              # a spike out of it
    label[10, 10] = face              # a hole in it
    label[21:23, 21:23] = ears        # a stray bit of ear far off
    label[9, 17] = eyes               # an eye against the ear: it stays an eye
    out, stats = H.clean_ears(label.ravel(), NAMES, loops, neighbours)
    out = out.reshape(n, n)
    assert out[9, 4] == ears and out[10, 16] == face and out[10, 10] == ears
    assert (out[21:23, 21:23] == face).all() and out[9, 17] == eyes
    assert (out[5:15, 5:15] == ears).all() and (out[:3] == face).all()   # the ear itself and the rest stay
    assert stats["added"] >= 2 and stats["removed"] >= 5
    assert np.array_equal(H.clean_ears(out.ravel(), NAMES, loops, neighbours)[0], out.ravel())   # clean stays clean


def test_without_ears_nothing_changes():
    loops, neighbours = grid(6)
    label = np.full(36, NAMES.index("face"))
    out, stats = H.clean_ears(label, NAMES, loops, neighbours)
    assert np.array_equal(out, label) and stats["added"] == stats["removed"] == 0


def test_a_blur_counts_only_the_faces_it_is_told_to():
    loops, _ = grid(5)
    x = np.zeros(25)
    x[12] = 1.0
    blurred = H.blur(x, loops, steps=1)
    assert blurred[12] == blurred.max() and blurred[0] == 0 and abs(blurred.sum() - 1) < 0.2
    loops, _ = grid(9)
    weight = np.zeros(81, bool)
    weight[[39, 40, 41]] = True       # three faces in the middle row
    inside = H.blur(np.where(weight, -1.0, 5.0), loops, weight, steps=2)
    assert np.allclose(inside[weight], -1)   # the faces outside do not count
    assert inside[0] == 5                     # and one out of reach of them keeps its own value


def triangle_grid(n: int):
    """An n x n grid of vertices split into triangles, laid out flat with UVs equal to positions over n: the driver's
    arrays for untangle_uv, one loop per triangle corner."""
    co = np.array([[x, y, 0.0] for y in range(n) for x in range(n)])
    tris = [t for y in range(n - 1) for x in range(n - 1) for a in [y * n + x]
            for t in ((a, a + 1, a + n + 1), (a, a + n + 1, a + n))]
    loop_v = np.array(tris).ravel()
    return co, loop_v, co[loop_v, :2] / n, np.arange(len(loop_v)).reshape(-1, 3)


def flipped_count(uv, tri) -> int:
    q = uv[tri]
    a = (q[:, 1, 0] - q[:, 0, 0]) * (q[:, 2, 1] - q[:, 0, 1]) - (q[:, 1, 1] - q[:, 0, 1]) * (q[:, 2, 0] - q[:, 0, 0])
    return int((a < 0).sum())


def test_a_fold_in_the_layout_is_unfolded_and_the_islands_edge_and_the_rest_stay_put():
    n = 12
    co, loop_v, uv, tri = triangle_grid(n)
    dragged = {3 * n + 3: (2.5, 1.6), 7 * n + 8: (-1.7, -2.2)}
    for v, d in dragged.items():
        uv[loop_v == v] += np.array(d) / n
    assert flipped_count(uv, tri) > 0
    new, report = H.untangle_uv(co, loop_v, uv, tri)
    assert flipped_count(new, tri) == 0 and report["flipped_triangles_after"] == 0
    edge = np.isin(loop_v, [v for v in range(n * n) if v % n in (0, n - 1) or v // n in (0, n - 1)])
    assert np.array_equal(new[edge], uv[edge])                       # the island's edge never moves
    far = np.isin(loop_v, [v for v in range(n * n) if abs(v % n - 9) + abs(v // n - 1) <= 1])
    assert np.array_equal(new[far], uv[far])                          # nor does anything away from the folds
    assert np.allclose(new[loop_v == 3 * n + 3][0], [3 / n, 3 / n], atol=1e-6)   # flat grid: back where it was


def test_a_layout_with_no_fold_is_returned_as_it_is():
    co, loop_v, uv, tri = triangle_grid(5)
    new, report = H.untangle_uv(co, loop_v, uv, tri)
    assert new is uv and report["flipped_triangles_before"] == report["flipped_triangles_after"] == 0


def test_a_uv_outside_its_kernel_is_moved_into_it():
    pos = np.array([[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0], [3.0, 3.0]])   # 4: the centre, dragged far out
    tris = np.array([[0, 1, 4], [1, 2, 4], [2, 3, 4], [3, 0, 4]])
    spot = H.kernel_middle(pos, tris, 4, 1.0)
    assert spot is not None and np.allclose(spot, [0.5, 0.5], atol=1e-6)
    pos[4] = spot
    assert flipped_count(pos, tris) == 0
    # two triangles that want it on opposite sides of the same line: nowhere to go, so it stays
    assert H.kernel_middle(pos, np.array([[0, 1, 4], [1, 0, 4]]), 4, 1.0) is None


def test_new_labels_are_carried_onto_an_unwrap_without_unwrapping_again(tmp_path):
    from PIL import Image
    source, folder = tmp_path / "05" / "toy", tmp_path / "06" / "toy"
    source.mkdir(parents=True)
    folder.mkdir(parents=True)
    head = "v 0 0 0\nv 1 0 0\nv 1 1 0\nv 0 1 0\nv 2 0 0\nv 2 1 0\n"
    # step 06's: face A (eyes) then face B (face), each with its unwrapped UVs
    (folder / "toy__head.obj").write_text(head + "vt 0.1 0.1\nvt 0.4 0.1\nvt 0.4 0.4\nvt 0.1 0.4\nvt 0.7 0.1\n"
                                          "vt 0.7 0.4\ng eyes\nf 1/1 2/2 3/3 4/4\ng face\nf 2/2 5/5 6/6 3/3\n")
    (folder / "regions.json").write_text(json.dumps({"regions": ["eyes", "face"], "face_region": [0, 1],
                                                     "ear_border": {"from": "step 05's labels"}}))
    (folder / "unwrap.json").write_text(json.dumps({"breed_id": "toy", "status": "unwrapped"}))
    Image.new("RGB", (8, 8)).save(folder / "toy__head_basecolor.png")
    # step 05 now calls both faces face: regrouped, B first (old UVs gone, as step 05 writes its own)
    (source / "toy__head.obj").write_text(head + "vt 0 0\ng face\nf 2/1 5/1 6/1 3/1\nf 1/1 2/1 3/1 4/1\n")
    (source / "regions.json").write_text(json.dumps({"regions": ["eyes", "face"], "face_region": [1, 1]}))
    U.carry_labels("toy", source / "toy__head.obj", folder)
    text = (folder / "toy__head.obj").read_text()
    assert "g face\nf 2/2 5/5 6/6 3/3\nf 1/1 2/2 3/3 4/4" in text and "g eyes" not in text
    assert text.count("vt ") == 6 and "vt 0 0" not in text
    assert json.loads((folder / "regions.json").read_text())["face_region"] == [1, 1]
    assert (folder / "toy__uv.png").is_file()
    (source / "toy__head.obj").write_text(head.replace("v 2 1 0", "v 2 1 0.5") + "g face\nf 2 5 6 3\nf 1 2 3 4\n")
    with pytest.raises(ValueError, match="vertices moved"):
        U.carry_labels("toy", source / "toy__head.obj", folder)
