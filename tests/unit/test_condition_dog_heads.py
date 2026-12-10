"""Batch symmetry conditioning of the breed heads (scripts/heads/condition_dog_heads.py): the parts that run without Blender."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "heads"))

import condition_dog_heads as C  # noqa: E402

SOURCE_OBJ = "mtllib beagle__head.mtl\ng tripo_mesh\nusemtl tripo_mat\nv 0 0 0\nv 1 0 0\nv 1 1 0\nv 0 1 0\nf 1 2 3 4\n"
BLENDER_OBJ = "# Blender\no beagle\nv 0 0 0\nv 1 0 0\nv 1 1 0\nv 0 1 0\nvn 0 0 1\ns 1\nf 1//1 2//1 3//1 4//1\n"


def attempt(keep="NEGATIVE", blend=2, ok=True, reasons=()):
    return {"keep_side": keep, "blend_rings": blend, "pass": ok, "reasons": list(reasons),
            "before": {"crease_p95": 14.5, "slope_p95": 7.0},
            "after": {"crease_p95": 3.0, "crease_limit": 7.2, "failing_seam_vertices": 4}}


def oriented(tmp_path: Path) -> Path:
    folder = tmp_path / "out" / "oriented" / "beagle"
    folder.mkdir(parents=True)
    (folder / "beagle__head.obj").write_text(SOURCE_OBJ)
    (folder / "beagle__head.mtl").write_text(SOURCE_MTL)
    for role, ext in (("basecolor", "jpg"), ("normal", "png"), ("metallic", "jpg"), ("roughness", "jpg")):
        (folder / f"beagle__head_{role}.{ext}").write_bytes(ext.encode())
    return folder


SOURCE_MTL = """# File produced by Tripo
newmtl tripo_mat
Kd 0.8 0.8 0.8
illum 2
map_Kd beagle__head_basecolor.jpg
map_Kn beagle__head_normal.png
norm beagle__head_normal.png
map_Bump -bm 1.000000 beagle__head_normal.png
bump -bm 1.000000 beagle__head_normal.png
map_Pr beagle__head_roughness.jpg
map_Pm beagle__head_metallic.jpg
"""


def test_a_heads_material_keeps_only_its_colour_texture():
    text, textures = C.colour_only_mtl(SOURCE_MTL)
    assert textures == ["beagle__head_basecolor.jpg"]
    assert text.splitlines() == ["# File produced by Tripo", "newmtl tripo_mat", "Kd 0.8 0.8 0.8", "illum 2",
                                 "map_Kd beagle__head_basecolor.jpg"]


def test_attempts_parse_in_order_and_refuse_nonsense():
    assert C.parse_attempts("negative:2, POSITIVE:4") == [("NEGATIVE", 2), ("POSITIVE", 4)]
    assert C.parse_attempts(C.DEFAULT_ATTEMPTS)[0] == ("NEGATIVE", 2)  # the spec's two rings first
    for bad in ("LEFT:2", "NEGATIVE:0", "NEGATIVE:x", "NEGATIVE"):
        with pytest.raises(ValueError):
            C.parse_attempts(bad)


def test_the_source_material_is_put_back_on_blenders_obj():
    text = C.with_material(BLENDER_OBJ, SOURCE_OBJ, "beagle__head.mtl")
    lines = text.splitlines()
    assert lines[0] == "mtllib beagle__head.mtl"
    assert lines.index("usemtl tripo_mat") < next(i for i, ln in enumerate(lines) if ln.startswith("f "))
    assert "f 1//1 2//1 3//1 4//1" in lines  # the quad, untouched


def test_a_pass_is_filed_with_its_mtl_and_colour_texture_only(tmp_path: Path):
    src = oriented(tmp_path)
    work = tmp_path / "work"
    work.mkdir()
    (work / "beagle__head.obj").write_text(BLENDER_OBJ)
    folder = C.file_result("beagle", tmp_path / "out", src, work, {"status": "passed", "chosen": attempt()})
    assert folder == tmp_path / "out" / "passed" / "beagle"
    assert sorted(p.name for p in folder.iterdir()) == ["beagle__head.mtl", "beagle__head.obj",
                                                         "beagle__head_basecolor.jpg", "report.json"]
    assert json.loads((folder / "report.json").read_text())["breed_id"] == "beagle"
    assert (folder / "beagle__head.mtl").read_text() == C.colour_only_mtl(SOURCE_MTL)[0]


def test_a_failure_is_filed_with_the_best_attempt_and_the_untreated_head(tmp_path: Path):
    src = oriented(tmp_path)
    work = tmp_path / "work"
    work.mkdir()
    (work / "beagle__head_best.obj").write_text(BLENDER_OBJ)
    (work / "beagle__head_best.blend").write_bytes(b"BLENDER")
    (work / "blender.log").write_text("log")
    best = attempt(ok=False, reasons=["seam crease"])
    folder = C.file_result("beagle", tmp_path / "out", src, work, {"status": "failed", "best": best, "attempts": [best]})
    names = {p.name for p in folder.iterdir()}
    assert {"beagle__head_best.obj", "beagle__head_best.blend", "beagle__head_oriented.obj", "beagle__head.mtl",
            "beagle__head_basecolor.jpg", "blender.log", "report.json"} <= names
    assert (folder / "beagle__head_oriented.obj").read_text() == SOURCE_OBJ
    assert (folder / "beagle__head_best.obj").read_text().startswith("mtllib beagle__head.mtl")


def test_report_lines_say_what_failed_and_where(tmp_path: Path):
    out = tmp_path / "out"
    passed = {"breed_id": "beagle", "status": "passed", "folder": str(out / "passed" / "beagle"), "chosen": attempt()}
    assert C.line_for(passed, out).startswith("PASS beagle: negative side, blend 2")
    failed = {"breed_id": "pug", "status": "failed", "folder": str(out / "failed" / "pug"),
              "best": attempt("POSITIVE", 6, False, ["seam crease"])}
    line = C.line_for(failed, out)
    assert line.startswith("FAIL pug: seam crease; best positive side, blend 6") and line.endswith("failed/pug")
    crashed = {"breed_id": "pug", "status": "failed", "stage": "blender", "error": "Blender timed out after 900 s"}
    assert "timed out" in C.line_for(crashed, out)
    assert C.compact(failed)["attempt"]["reasons"] == ["seam crease"]


def test_a_head_accepted_by_eye_is_filed_as_passed_with_its_failed_checks(tmp_path: Path):
    src = oriented(tmp_path)
    work = tmp_path / "work"
    work.mkdir()
    (work / "beagle__head_best.obj").write_text(BLENDER_OBJ)
    best = attempt("POSITIVE", 6, False, ["seam crease"])
    entry = {"accept": "POSITIVE:6", "reason": "looks right"}
    result = C.accept({"status": "failed", "best": best, "attempts": [best]}, entry)
    assert result["status"] == "passed" and result["chosen"] == best and "best" not in result
    assert result["accepted"] == {"attempt": "POSITIVE:6", "reason": "looks right", "failed_checks": ["seam crease"]}
    folder = C.file_result("beagle", tmp_path / "out", src, work, result)
    assert folder == tmp_path / "out" / "passed" / "beagle"
    assert (folder / "beagle__head.obj").read_text().startswith("mtllib beagle__head.mtl")
    line = C.line_for({"breed_id": "beagle", "folder": str(folder), **result}, tmp_path / "out")
    assert line.startswith("ACCEPTED beagle: fails seam crease but accepted by eye; positive side, blend 6")
    crashed = {"status": "failed", "stage": "blender", "error": "Blender timed out after 900 s"}
    assert C.accept(crashed, entry) is crashed   # only a finished attempt can be accepted


def test_accepted_heads_name_one_attempt_and_a_reason(monkeypatch):
    monkeypatch.setattr(C.I, "import_config", lambda: {"conditioning": {"pug": {"accept": "NEGATIVE:4", "reason": "r"}}})
    assert C.accepted_by_hand() == {"pug": {"accept": "NEGATIVE:4", "reason": "r"}}
    for bad in ({"accept": "NEGATIVE:4,POSITIVE:4", "reason": "r"}, {"accept": "NEGATIVE:4"}):
        monkeypatch.setattr(C.I, "import_config", lambda bad=bad: {"conditioning": {"pug": bad}})
        with pytest.raises(ValueError):
            C.accepted_by_hand()


def test_the_fu_quan_is_accepted_by_eye_in_the_import_config():
    assert C.accepted_by_hand()["fu_quan"]["accept"] == "POSITIVE:6"


def test_report_lines_say_when_faces_at_the_seam_are_not_quads(tmp_path: Path):
    out = tmp_path / "out"
    chosen = {**attempt(), "quads_at_seam": {"left": 2, "left_because": {"no good split": 2}}}
    line = C.line_for({"breed_id": "pug", "status": "passed", "folder": str(out / "passed" / "pug"), "chosen": chosen}, out)
    assert "2 face(s) at the seam not made quads" in line
    assert "not made quads" not in C.line_for({"breed_id": "pug", "status": "passed",
                                              "folder": str(out / "passed" / "pug"), "chosen": attempt()}, out)


def cube(extra: str = "", drop: int | None = None) -> str:
    """A closed cube (8 vertices, 6 quads); drop opens it by leaving out a face; extra adds lines."""
    v = "".join(f"v {x} {y} {z}\n" for x in (0, 1) for y in (0, 1) for z in (0, 1))
    faces = [(1, 2, 4, 3), (5, 7, 8, 6), (1, 5, 6, 2), (3, 4, 8, 7), (1, 3, 7, 5), (2, 6, 8, 4)]
    return v + extra + "".join("f " + " ".join(map(str, f)) + "\n" for i, f in enumerate(faces) if i != drop)


def test_a_closed_head_is_sound_and_a_crack_or_a_loose_sliver_is_found():
    assert C.defects(cube()) == {"open_edges": 0, "non_manifold_edges": 0, "pieces": 1}
    assert C.healthy(C.defects(cube()))
    assert C.defects(cube(drop=0))["open_edges"] == 4
    sliver = "v 5 5 5\nv 5.01 5 5\nv 5 5.01 5\nf 9 10 11\n"
    found = C.defects(cube(extra=sliver))
    assert found["pieces"] == 2 and found["open_edges"] == 3 and not C.healthy(found)
    # coincident vertices are one: a cube whose faces each have their own copies is still closed
    split = "".join(f"v {x} {y} {z}\n" for x in (0, 1) for y in (0, 1) for z in (0, 1)) * 2
    assert C.defects(split + "f 1 2 4 3\nf 13 15 16 14\nf 1 5 6 2\nf 11 12 16 15\nf 1 3 7 5\nf 10 14 16 12\n") \
        == {"open_edges": 0, "non_manifold_edges": 0, "pieces": 1}


def test_each_repaired_face_is_traced_to_the_face_it_was_and_a_new_one_to_none():
    before = cube(extra="v 5 5 5\nv 5.01 5 5\nv 5 5.01 5\nf 9 10 11\n")
    # repaired: the sliver gone, the vertices renumbered (reversed), one face split in two triangles
    v = [f"v {x} {y} {z}" for x in (0, 1) for y in (0, 1) for z in (0, 1)][::-1]
    n = lambda k: 9 - k   # noqa: E731  the old vertex k's new number
    after = "\n".join(v) + "\n" + "".join("f " + " ".join(str(n(k)) for k in f) + "\n" for f in
                                          [(5, 7, 8, 6), (1, 2, 4, 3), (1, 5, 6, 2), (3, 4, 8, 7), (1, 3, 7),
                                           (1, 7, 5), (2, 6, 8, 4)])
    assert C.face_map(before, after) == [2, 1, 3, 4, -1, -1, 6]   # face 0 is the sliver, listed first


def test_each_repaired_vertex_is_traced_to_the_vertex_it_was_and_doublets_are_counted():
    before = cube()
    v = [f"v {x} {y} {z}" for x in (0, 1) for y in (0, 1) for z in (0, 1)][::-1] + ["v 9 9 9"]
    after = "\n".join(v) + "\nf 1 2 3\n"
    assert C.vertex_map(before, after) == [7, 6, 5, 4, 3, 2, 1, 0, -1]
    assert C.doublets(cube()) == 0
    pleat = "".join(f"v {x} {y} {z}\n" for x in (0, 1) for y in (0, 1) for z in (0, 1)) + "v 0 0 0.5\n"
    faces = [(1, 9, 2, 4, 3), (5, 7, 8, 6), (1, 5, 6, 2, 9), (3, 4, 8, 7), (1, 3, 7, 5), (2, 6, 8, 4)]
    assert C.doublets(pleat + "".join("f " + " ".join(map(str, f)) + "\n" for f in faces)) == 1


def test_a_tidy_that_only_moves_vertices_keeps_every_face():
    before = cube()
    moved = before.replace("v 1 1 1", "v 1.02 0.98 1.01")   # the same faces, one corner moved (decision 180)
    assert moved != before and C.face_map(before, moved) == list(range(6))


def torus(axis: str, nu: int = 24, nw: int = 12, big: float = 3.0, small: float = 1.0) -> str:
    """A quad torus, symmetric about X = 0. axis "x": its hole runs along X, through the midline (a passage, like
    eye sockets open from one side to the other); axis "y": its ring crosses the midline (a solid bridge)."""
    v = []
    for i in range(nu):
        u = 2 * np.pi * i / nu
        for j in range(nw):
            w = 2 * np.pi * j / nw
            ring, across = big + small * np.cos(w), small * np.sin(w)
            p = (across, ring * np.cos(u), ring * np.sin(u)) if axis == "x" else \
                (ring * np.cos(u), across, ring * np.sin(u))
            v.append("v " + " ".join(f"{c:.6f}" for c in p))
    k = lambda i, j: (i % nu) * nw + (j % nw) + 1   # noqa: E731
    f = [f"f {k(i, j)} {k(i + 1, j)} {k(i + 1, j + 1)} {k(i, j + 1)}" for i in range(nu) for j in range(nw)]
    return "\n".join(v + f) + "\n"


def test_tunnels_are_counted():
    assert C.genus(cube()) == 0
    assert C.genus(torus("x")) == 1


def test_a_passage_through_the_midline_is_found_and_a_solid_bridge_is_not():
    v, faces = C._faces(torus("x"))
    lining = C.passage(torus("x"))
    assert lining, "the hole along X is a passage"
    centres = np.array([v[faces[i]].mean(0) for i in lining])
    # the lining is the hole's wall (nearer the axis than the tube's centre line) and spans the midline
    assert (np.hypot(centres[:, 1], centres[:, 2]) < 3.0).all()
    assert centres[:, 0].min() < 0 < centres[:, 0].max()
    assert C.passage(torus("y")) == []   # its loops cut off pieces of solid, not a passage's wall
    assert C.passage(cube()) == []


def test_a_tunnel_that_is_no_passage_gets_a_symmetric_band_to_cut_out():
    text = torus("y")   # a ring across the midline: genus 1, no passage
    cuts = list(C.tunnel_bands(text, (0.3, 0.6)))
    assert cuts, "the ring's tunnel can be cut out"
    v, faces = C._faces(text)
    for cut in cuts:
        assert cut["openings"] == 2 and cut["kind"] in ("bridge", "hole") and cut["width_mm"] in (0.3, 0.6)
        centres = np.round([v[faces[i]].mean(0) for i in cut["faces"]], 4)
        mirrored = {tuple(c) for c in centres * [-1, 1, 1]}
        assert mirrored == {tuple(c) for c in centres}, "the band is its own mirror image: the head stays symmetric"
        left = [f for i, f in enumerate(faces) if i not in set(cut["faces"])]
        assert len(left) < len(faces)
    assert [c["width_mm"] for c in cuts[:2]] == [0.3, 0.6]   # one loop at each width before the next loop
    assert C.tunnel_band(text, 0.3)["faces"] == cuts[0]["faces"]
    assert list(C.tunnel_bands(cube())) == []
