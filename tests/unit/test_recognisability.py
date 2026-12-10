"""scripts/recognisability.py: the manual half of gate 9 (BRIEF Section 16: 70 % breed recognisability). A sheet of
library figurines with four breed names each, the key kept apart, answers scored, the gate's check."""
import importlib.util
import json

from backend.core.paths import ROOT

spec = importlib.util.spec_from_file_location("recognisability", ROOT / "scripts/recognisability.py")
rec = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rec)


def test_sheet_record_and_check(tmp_path, monkeypatch):
    monkeypatch.setattr(rec, "OUT", tmp_path / "gate9")
    monkeypatch.setattr(rec, "RESULT", tmp_path / "docs" / "recognisability.json")
    assert rec.check() == 2  # nothing recorded: the gate prints SKIPPED
    assert rec.sheet([str(ROOT / "fixtures/library/release-dog-1.tar"), "--n", "5"]) == 0
    key = json.loads((tmp_path / "gate9/key.json").read_text())
    page = (tmp_path / "gate9/sheet.html").read_text()
    # the fixture's two kits: the labrador figure and the shiba inu bust (decision 150)
    assert sorted(x["breed_id"] for x in key["items"].values()) == ["labrador", "shiba_inu"]
    assert page.count('data-q="q01"') == 4 and "data:image/png;base64," in page
    assert "Labrador Retriever" in page and "breed_id" not in page  # the options, never the key
    names = {"labrador": "Labrador Retriever", "shiba_inu": "Shiba Inu"}
    right = {"sheet": key["sheet"], "who": "a", "answers": {q: names[x["breed_id"]] for q, x in key["items"].items()}}
    wrong = {"sheet": key["sheet"], "who": "b", "answers": {q: "Pug" for q in key["items"]}}
    files = []
    for i, a in enumerate([right, right, right, wrong]):
        f = tmp_path / f"answers-{i}.json"
        f.write_text(json.dumps(a))
        files.append(str(f))
    assert rec.record(files) == 0
    result = json.loads((tmp_path / "docs/recognisability.json").read_text())
    assert (result["right"], result["total"], result["pass"]) == (6, 8, True)
    assert rec.check() == 0
    assert rec.record(files[3:]) == 0 and rec.check() == 1  # 0 of 1: below 70 %
