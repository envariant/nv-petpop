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


def test_a_shape_is_checked_before_it_is_kept():
    shape = {"schema": "body-shape-1", **{g: {"a": 1.0} for g in body_editor.GROUP_KEYS}}
    shape["tail"] = {"kind": "otter", "angle": -10}
    assert body_editor.check_shape(shape) is shape
    for bad in ({**shape, "schema": "x"}, {**shape, "tail": {"kind": "fan"}}, {**shape, "neck": {"angle": "steep"}},
                {k: v for k, v in shape.items() if k != "head"}, {**shape, "neck": {"angle": float("nan")}}, None):
        with pytest.raises(ValueError):
            body_editor.check_shape(bad)
    with pytest.raises(ValueError):
        body_editor.check_notes("x" * 5000)
    # the same shape to 4 places is the same version
    a = json.loads(json.dumps(shape))
    a["neck"]["a"] = 1.00001
    assert body_editor.same_shape(shape, a)
    a["neck"]["a"] = 1.001
    assert not body_editor.same_shape(shape, a)


def test_sign_in_tokens_are_signed_and_expire(tmp_path):
    key = body_editor.secret_key(tmp_path)
    assert body_editor.secret_key(tmp_path) == key and oct((tmp_path / "secret.key").stat().st_mode)[-3:] == "600"
    t = body_editor.make_token(key, "Nishant V")
    assert body_editor.read_token(key, t) == "Nishant V"
    assert body_editor.read_token(key, t[:-1] + ("0" if t[-1] != "0" else "1")) is None
    assert body_editor.read_token(b"other" * 8, t) is None
    assert body_editor.read_token(key, body_editor.make_token(key, "N", ttl=-1)) is None
    body_editor.add_user(tmp_path, "Nishant V", "correct horse")
    stored = body_editor.read_users(tmp_path)["Nishant V"]["password"]
    assert "correct" not in stored and body_editor.check_password("correct horse", stored)
    assert not body_editor.check_password("wrong horse", stored)
    for name, pw in (("", "long enough"), ("x/y", "long enough"), ("ok", "short")):
        with pytest.raises(ValueError):
            body_editor.add_user(tmp_path, name, pw)


class Client:
    """A signed-in browser: it keeps the cookie."""

    def __init__(self, base: str):
        import http.cookiejar
        self.base = base
        self.open = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())).open

    def call(self, method: str, path: str, body=None):
        req = urllib.request.Request(self.base + path, method=method, data=None if body is None else json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        try:
            with self.open(req) as r:
                return r.status, json.loads(r.read() or b"null")
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode()


@needs_node
def test_versions_are_signed_in_numbered_and_never_repeat_a_shape(tmp_path):
    versions, state = tmp_path / "dog_body_versions.json", tmp_path / "state"
    body_editor.add_user(state, "nishant", "long password")
    b = next(x for x in body_editor.data()["breeds"] if x["id"] == "pug")
    start = run_shapes([{"id": "x", "fit": b["fit"], "ctx": b["ctx"]}])["x"]["shape"]
    httpd = body_editor.make_server(versions, 0, state=state)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    c = Client(f"http://127.0.0.1:{httpd.server_port}")
    try:
        assert "Breed bodies" in urllib.request.urlopen(c.base + "/").read().decode()
        assert c.call("GET", "/api/versions")[0] == 401                     # signed out: nothing
        assert c.call("POST", "/api/versions/pug", {"shape": start, "verdict": "right"})[0] == 401
        assert c.call("POST", "/api/login", {"name": "nishant", "password": "wrong"})[0] == 401
        assert c.call("POST", "/api/login", {"name": "nishant", "password": "long password"}) == (200, {"user": "nishant"})
        assert c.call("GET", "/api/me") == (200, {"user": "nishant"})

        code, e = c.call("POST", "/api/versions/pug", {"shape": start, "verdict": "right", "notes": "as it starts"})
        assert code == 200 and [v["version"] for v in e["versions"]] == [1]
        v1 = e["versions"][0]
        assert v1["user"] == "nishant" and v1["verdict"] == "right" and v1["notes"] == "as it starts"
        pose = v1["pose"]
        assert set(pose["legs"]["fore"]["joints"]) == {"shoulder", "elbow", "wrist", "foot"}
        assert set(pose["legs"]["hind"]["angles"]) == {"stifle", "hock"} and pose["short_cm"] == {}
        assert abs(pose["withers"][1] - b["height_cm"]) < 0.5               # the withers at the breed's height
        assert 0 < pose["legs"]["hind"]["joints"]["foot"][1] < 5             # the foot on the ground, in cm

        assert c.call("POST", "/api/versions/pug", {"shape": start, "verdict": "fix"})[0] == 409   # the same shape
        changed = json.loads(json.dumps(start))
        changed["neck"]["angle"] += 5
        assert c.call("PUT", "/api/drafts/pug", {"shape": changed, "notes": "neck up"})[1]["draft"]["user"] == "nishant"
        code, e = c.call("POST", "/api/versions/pug", {"shape": changed, "verdict": "fix", "notes": "neck up"})
        assert code == 200 and [v["version"] for v in e["versions"]] == [1, 2] and "draft" not in e
        assert c.call("POST", "/api/versions/pug", {"shape": start, "verdict": "fix"})[0] == 409    # back to v1: no
        assert c.call("POST", "/api/versions/pug", {"shape": changed, "verdict": "maybe"})[0] == 400
        assert c.call("POST", "/api/versions/no_such_breed", {"shape": changed, "verdict": "fix"})[0] == 404

        kept = json.loads(versions.read_text())["breeds"]["pug"]
        assert [v["verdict"] for v in kept["versions"]] == ["right", "fix"]
        assert c.call("POST", "/api/logout")[0] == 200
        assert c.call("GET", "/api/versions")[0] == 401
    finally:
        httpd.shutdown()


@needs_node
def test_reviews_from_before_versions_are_folded_in(tmp_path):
    b = next(x for x in body_editor.data()["breeds"] if x["id"] == "beagle")
    shape = run_shapes([{"id": "x", "fit": b["fit"], "ctx": b["ctx"]}])["x"]["shape"]
    legacy = tmp_path / "dog_body_reviews.json"
    legacy.write_text(json.dumps({"breeds": {
        "beagle": {"shape": shape, "verdict": "fix", "notes": "legs", "reviewer": "N", "saved_at": "2026-12-23T01:00:00+00:00"},
        "pug": {"shape": shape, "verdict": "", "notes": "", "reviewer": "", "saved_at": "2026-12-23T01:00:00+00:00"}}}))
    versions = tmp_path / "dog_body_versions.json"
    heights = {x["id"]: x["height_cm"] for x in body_editor.data()["breeds"]}
    assert body_editor.fold_legacy(versions, legacy, heights) == 2
    doc = json.loads(versions.read_text())["breeds"]
    assert doc["beagle"]["versions"][0]["version"] == 1 and doc["beagle"]["versions"][0]["user"] == "N"
    assert doc["pug"]["versions"] == [] and doc["pug"]["draft"]["shape"]["schema"] == "body-shape-1"
    assert not legacy.exists()
