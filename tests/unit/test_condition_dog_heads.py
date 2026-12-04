"""Batch symmetry conditioning of the breed heads (scripts/heads/condition_dog_heads.py): the parts that run without Blender."""
from __future__ import annotations

import json
import sys
from pathlib import Path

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
    (folder / "beagle__head.mtl").write_text("newmtl tripo_mat\nmap_Kd beagle__head_basecolor.jpg\n")
    (folder / "beagle__head_basecolor.jpg").write_bytes(b"jpg")
    return folder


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


def test_a_pass_is_filed_with_its_mtl_and_textures(tmp_path: Path):
    src = oriented(tmp_path)
    work = tmp_path / "work"
    work.mkdir()
    (work / "beagle__head.obj").write_text(BLENDER_OBJ)
    folder = C.file_result("beagle", tmp_path / "out", src, work, {"status": "passed", "chosen": attempt()})
    assert folder == tmp_path / "out" / "passed" / "beagle"
    assert sorted(p.name for p in folder.iterdir()) == ["beagle__head.mtl", "beagle__head.obj",
                                                         "beagle__head_basecolor.jpg", "report.json"]
    assert json.loads((folder / "report.json").read_text())["breed_id"] == "beagle"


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
