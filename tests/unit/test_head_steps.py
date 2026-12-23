"""The dog-head preparation steps (scripts/heads/): numbers and names, ranges, the runner and the status report."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "heads"))

import run as R  # noqa: E402
import steps as S  # noqa: E402


def test_steps_are_numbered_in_order_each_with_its_script_and_folder():
    assert [s.number for s in S.STEPS] == list(range(1, len(S.STEPS) + 1))
    for s in S.STEPS:
        assert s.path.is_file() and s.script.startswith(f"{s.number:02d}_")
        assert s.writes.parent == S.WORK and s.writes.name.startswith(f"{s.number:02d}-")


@pytest.mark.parametrize("key", ["4", "04", 4, "condition", "Condition", "04-condition", "04_condition"])
def test_a_step_is_found_by_number_or_name(key):
    assert S.step(key).name == "condition"


def test_ranges_and_lists_of_steps():
    names = lambda spec: [s.name for s in S.steps(spec)]  # noqa: E731
    assert names("3-5") == ["orient", "condition", "face-regions"]
    assert names("orient-face-regions") == names("3-5") == names("03-05")
    assert names("face-regions") == ["face-regions"]   # a name with a hyphen is not a range
    assert names("1,4") == ["audit", "condition"]
    assert names("all") == [s.name for s in S.STEPS]
    for bad in ("5-3", "9", "polish", "3-9"):
        with pytest.raises(KeyError):
            S.steps(bad)


def test_every_step_script_answers_help():
    for s in S.STEPS:
        done = subprocess.run([sys.executable, str(s.path), "--help"], capture_output=True, text=True,
                              env={**os.environ, "PYTHONPATH": os.pathsep.join(sys.path)})
        assert done.returncode == 0, (s.script, done.stderr[-500:])
        assert "usage" in done.stdout.lower()


def test_a_range_passes_on_only_what_each_step_understands(monkeypatch):
    calls = []
    monkeypatch.setattr(R.subprocess, "run", lambda command: calls.append(command) or subprocess.CompletedProcess(
        command, 1 if "04_condition.py" in command[1] else 0))
    code = R.run(S.steps("2-5"), ["--breed", "pug", "--force", "--no-render", "--breed", "akita"])
    assert code == 1   # step 04 failed for a head; the range still ran step 05
    args = {Path(c[1]).name: c[2:] for c in calls}
    assert list(args) == ["02_inspect.py", "03_orient.py", "04_condition.py", "05_face_regions.py"]
    assert args["02_inspect.py"] == ["--breed", "pug", "--no-render", "--breed", "akita"]
    assert args["03_orient.py"] == ["--breed", "pug", "--breed", "akita"]
    assert args["04_condition.py"] == ["--breed", "pug", "--force", "--breed", "akita"]
    assert args["05_face_regions.py"] == ["--breed", "pug", "--no-render", "--breed", "akita"]
    with pytest.raises(SystemExit, match="cannot go to a range"):
        R.run(S.steps("3-5"), ["--jobs", "2"])
    calls.clear()
    R.run(S.steps("condition"), ["--jobs", "2", "--retry-failed"])   # one step: every option of its own
    assert calls[0][2:] == ["--jobs", "2", "--retry-failed"]


def test_status_reads_each_steps_folder(tmp_path, monkeypatch):
    for name in ("AUDIT", "INSPECT", "ORIENTED", "CONDITIONED", "FACE_REGIONS", "UNWRAPPED", "VECTOR_MAPPED"):
        monkeypatch.setattr(S, name, tmp_path / getattr(S, name).name)
    monkeypatch.setattr(S, "FACE_REGION_EDITS", S.FACE_REGIONS / "edits")
    monkeypatch.setattr(S, "CONFIG", tmp_path / "dog_head_import.json")
    S.CONFIG.write_text(json.dumps({"face_regions": {"b": {"crest": False}}}))

    def put(path: Path, text: str = "x", age: float = 0.0) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        t = 1_700_000_000 - age
        os.utime(path, (t, t))
    put(S.AUDIT / "audit.json", json.dumps({"rows": [{"breed_id": "a"}, {"breed_id": "z", "error": "bad zip"}]}))
    for b in "abcd":
        put(S.ORIENTED / b / f"{b}__head.obj", age=100)
    put(S.CONDITIONED / "passed" / "a" / "report.json")
    put(S.CONDITIONED / "passed" / "a" / "a__head.obj", age=50)
    put(S.CONDITIONED / "passed" / "b" / "report.json", age=200)   # older than its oriented head
    put(S.CONDITIONED / "passed" / "b" / "b__head.obj", age=200)
    put(S.CONDITIONED / "failed" / "c" / "report.json")
    put(S.FACE_REGIONS / "a" / "regions.json", json.dumps({"status": "labelled", "notes": ["ears: none found"]}))
    put(S.FACE_REGIONS / "b" / "regions.json", json.dumps({"status": "labelled", "notes": []}), age=300)
    put(S.FACE_REGIONS / "edits" / "a.obj")
    report = R.status(set())
    assert report["01 audit"]["failed"] == ["z"] and report["02 inspect"] == {"run": "never"}
    assert report["03 orient"] == {"heads": 4}
    c = report["04 condition"]
    assert (c["passed"], c["failed"], c["not_run"], c["out_of_date"]) == (2, ["c"], ["d"], ["b"])
    f = report["05 face-regions"]
    assert f["labelled"] == 2 and f["edited_by_hand"] == ["a"] and f["not_run"] == []
    assert f["with_notes"] == {"a": ["ears: none found"]} and f["out_of_date"] == ["b"]
    assert f["settings_changed"] == ["b"]   # b's crest override came after it was labelled; a is a hand edit
    put(S.UNWRAPPED / "a" / "unwrap.json", json.dumps({"status": "unwrapped", "notes": ["unwrap folds over"]}))
    u = report_after = R.status(set())["06 unwrap"]
    assert (u["unwrapped"], u["not_run"], u["with_notes"]) == (1, ["b"], {"a": ["unwrap folds over"]})
    assert report_after["out_of_date"] == []
    m = R.status(set())["07 vector-map"]
    assert (m["mapped"], m["not_run"], m["does_not_comply"]) == (0, ["a"], [])
    put(S.VECTOR_MAPPED / "a" / "remap.json", json.dumps({"status": "does not comply", "error": "ears off"}))
    m = R.status(set())["07 vector-map"]
    assert (m["mapped"], m["not_run"], m["does_not_comply"]) == (0, [], ["a"])
    assert R.status({"a"})["04 condition"]["passed"] == 1


def test_step_04_reads_step_03_and_says_so_when_a_head_is_missing(tmp_path):
    import condition_dog_heads as C
    (tmp_path / "pug").mkdir()
    (tmp_path / "pug" / "pug__head.obj").write_text("v 0 0 0\n")
    (tmp_path / "notes").mkdir()
    assert list(C.oriented_heads(tmp_path)) == ["pug"]
    with pytest.raises(SystemExit, match="run step 03 first"):
        C.main(["--source", str(tmp_path), "--out", str(tmp_path / "out"), "--breed", "akita"])
