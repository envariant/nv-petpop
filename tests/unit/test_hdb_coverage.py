"""scripts/hdb_coverage.py and data/breeds/sg_hdb_approved_dogs.json (decision 146): every breed it names is in the
breed list, and every approved breed has a breed of its own or is a resized one."""
import importlib.util
import json

from backend.core.paths import ROOT

spec = importlib.util.spec_from_file_location("hdb_coverage", ROOT / "scripts/hdb_coverage.py")
cov = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cov)


def test_every_named_breed_is_in_the_breed_list():
    hdb = json.loads((ROOT / "data/breeds/sg_hdb_approved_dogs.json").read_text())
    breeds = {b["id"]: b for b in json.loads((ROOT / "data/breeds/dog.json").read_text())["breeds"]}
    assert len(hdb["approved"]) == 62
    lines, _ = cov.report(hdb, breeds)
    assert not any("not in the breed list" in ln for ln in lines), lines
    assert all(r["breeds"] or r.get("scaled_from") for r in hdb["approved"])  # none simply missing
    assert lines[0].startswith("HDB-approved dog breeds: 58/62")
