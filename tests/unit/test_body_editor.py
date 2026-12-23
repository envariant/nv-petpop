"""The body shape model (scripts/breeds/body_shape.js) and the body editor's server (scripts/breeds/body_editor.py)."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts/breeds"))

import body_editor  # noqa: E402

needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")


def run_shapes(breeds: list[dict]) -> dict:
    out = subprocess.run(["node", str(body_editor.SHAPE_JS)], input=json.dumps({"breeds": breeds}),
                         capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


@needs_node
def test_every_breed_starts_valid_with_its_feet_on_the_ground():
    d = body_editor.data()
    out = run_shapes([{"id": b["id"], "fit": b["fit"], "ctx": b["ctx"]} for b in d["breeds"]])
    assert len(out) == len(d["breeds"]) == 129
    for bid, o in out.items():
        assert o["invalid"] == [], (bid, o["invalid"])
        assert o["problems"] == [], (bid, o["problems"])
        for leg in ("fore", "hind"):
            foot = o["joints"][leg][3]
            assert 0 < foot[1] < 0.2, (bid, leg, foot)               # the foot's centre just above the ground
        ys = [y for _, p in o["parts"] for _, y in p]
        assert min(ys) > -0.01 and 0.95 < max(ys) < 2.4, bid         # on y = 0; a long-backed dog holds its head high
        assert {part for part, _ in o["parts"]} == {"far", "body", "head", "ear", "dark"}, bid


@needs_node
def test_a_leg_too_short_says_so_and_fitting_it_brings_the_foot_down():
    b = next(x for x in body_editor.data()["breeds"] if x["id"] == "labrador")
    start = run_shapes([{"id": "x", "fit": b["fit"], "ctx": b["ctx"]}])["x"]["shape"]
    short = json.loads(json.dumps(start))
    short["fore"]["upper"] = 0.1
    short["fore"]["lower"] = 0.1
    o = run_shapes([{"id": "x", "shape": short, "ctx": b["ctx"]}])["x"]
    assert [p["leg"] for p in o["problems"]] == ["fore"] and o["problems"][0]["short"] > 0.1
    # lean on the trunk: the pivots move with it
    leaned = json.loads(json.dumps(start))
    leaned["trunk"]["lean"] = 10
    o2 = run_shapes([{"id": "x", "shape": leaned, "ctx": b["ctx"]}])["x"]
    o1 = run_shapes([{"id": "x", "shape": start, "ctx": b["ctx"]}])["x"]
    assert o2["joints"]["hind"][0][1] < o1["joints"]["hind"][0][1]      # the rump drops, the hip with it
    assert o2["joints"]["fore"][0][1] > o1["joints"]["fore"][0][1]      # the chest rises


def test_a_review_is_checked_before_it_is_kept():
    shape = {"schema": "body-shape-1", **{g: {"a": 1.0} for g in body_editor.GROUP_KEYS}}
    shape["tail"] = {"kind": "otter", "angle": -10}
    ok = body_editor.check_review({"shape": shape, "verdict": "fix", "notes": "neck", "reviewer": "N"})
    assert ok["verdict"] == "fix" and ok["shape"]["tail"]["kind"] == "otter"
    for bad in ({"verdict": "maybe"}, {"shape": {**shape, "schema": "x"}}, {"shape": {**shape, "tail": {"kind": "fan"}}},
                {"shape": {**shape, "neck": {"angle": "steep"}}}, {"shape": {k: v for k, v in shape.items() if k != "head"}},
                {"notes": "x" * 5000}):
        with pytest.raises(ValueError):
            body_editor.check_review(bad)


def test_the_server_keeps_reviews_in_its_file(tmp_path):
    path = tmp_path / "reviews.json"
    httpd = body_editor.make_server(path, 0)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_port}"
    post = lambda bid, body: urllib.request.urlopen(urllib.request.Request(
        f"{base}/reviews/{bid}", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}))
    try:
        page = urllib.request.urlopen(base + "/").read().decode()
        assert "Breed bodies" in page and "BodyShape" in page and '"labrador"' in page
        assert json.loads(post("pug", {"verdict": "right", "notes": "fine", "reviewer": "N"}).read())["verdict"] == "right"
        doc = json.loads(path.read_text())
        assert doc["breeds"]["pug"]["notes"] == "fine" and doc["breeds"]["pug"]["saved_at"]
        assert json.loads(urllib.request.urlopen(base + "/reviews").read())["breeds"]["pug"]["reviewer"] == "N"
        post("pug", {"verdict": "", "notes": ""})                     # nothing left: the breed's entry goes
        assert "pug" not in json.loads(path.read_text())["breeds"]
        with pytest.raises(urllib.error.HTTPError) as e:
            post("not_a_breed", {"verdict": "right"})
        assert e.value.code == 404
        with pytest.raises(urllib.error.HTTPError) as e:
            post("pug", {"verdict": "maybe"})
        assert e.value.code == 400
    finally:
        httpd.shutdown()
