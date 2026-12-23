"""The body shape model (packages/body-shape) and the body editor's server (apps/body-editor/server/body_editor.py)."""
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
sys.path.insert(0, str(REPO / "apps/body-editor/server"))

import body_editor  # noqa: E402

needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")


def run_shapes(breeds: list[dict]) -> dict:
    out = subprocess.run(["node", str(body_editor.SHAPE_CLI)], input=json.dumps({"breeds": breeds}),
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
    shape = {"schema": "body-shape-4", **{g: {"a": 1.0} for g in body_editor.GROUP_KEYS}}
    shape["tail"] = {"kind": "otter", "angle": -10}
    assert body_editor.check_shape(shape) is shape
    for bad in ({**shape, "schema": "x"}, {**shape, "tail": {"kind": "fan"}}, {**shape, "neck": {"angle": "steep"}},
                {k: v for k, v in shape.items() if k != "head"}, {**shape, "neck": {"angle": float("nan")}}, None):
        with pytest.raises(ValueError):
            body_editor.check_shape(bad)
    with pytest.raises(ValueError):
        body_editor.check_notes("x" * 5000)
    # a shape from before the height could change takes its breed's standard height; others pass as they are
    old = {"schema": "body-shape-1", **{g: {"a": 1.0} for g in body_editor.GROUP_KEYS - {"size"}}}
    old["tail"] = {"kind": "otter", "angle": -10}
    up = body_editor.upgrade(old, 57.2)
    assert up["schema"] == "body-shape-4" and up["size"] == {"height": 57.0} and "size" not in old
    assert up["head"] == {"a": 1.0, "pivot_x": 0.33, "pivot_y": -0.39} and "pivot_x" not in old["head"]
    assert body_editor.check_shape(up) is up and body_editor.upgrade(shape, 99) is shape
    # one from before the head had a pivot keeps its height and gains the pivot it always had
    two = {**shape, "schema": "body-shape-2", "size": {"height": 61.5}}
    up2 = body_editor.upgrade(two, 99)
    assert up2["size"] == {"height": 61.5} and up2["head"]["pivot_x"] == 0.33 and two["schema"] == "body-shape-2"
    # one from the first pivot keeps its own, moved to where the neck now meets the head (as the package does)
    three = {**shape, "schema": "body-shape-3", "head": {"a": 1.0, "pivot_x": 0.3, "pivot_y": -0.1}}
    assert body_editor.upgrade(three, 99)["head"] == {"a": 1.0, "pivot_x": 0.41, "pivot_y": -0.37}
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
    versions, state, dist = tmp_path / "dog_body_versions.json", tmp_path / "state", tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<title>Breed bodies</title>")
    (dist / "assets/app.js").write_text("export {}")
    body_editor.add_user(state, "nishant", "long password")
    b = next(x for x in body_editor.data()["breeds"] if x["id"] == "pug")
    start = run_shapes([{"id": "x", "fit": b["fit"], "ctx": b["ctx"]}])["x"]["shape"]
    httpd = body_editor.make_server(versions, 0, state=state, dist=dist)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    c = Client(f"http://127.0.0.1:{httpd.server_port}")
    try:
        assert "Breed bodies" in urllib.request.urlopen(c.base + "/").read().decode()             # the built app
        assert "Breed bodies" in urllib.request.urlopen(c.base + "/some/page").read().decode()    # any page: the app
        assert urllib.request.urlopen(c.base + "/assets/app.js").headers["Content-Type"] == "text/javascript"
        assert "Breed bodies" in urllib.request.urlopen(c.base + "/../../etc/passwd").read().decode()  # never outside
        assert c.call("GET", "/api/breeds")[0] == 401
        assert c.call("GET", "/api/versions")[0] == 401                     # signed out: nothing
        assert c.call("POST", "/api/versions/pug", {"shape": start, "verdict": "right"})[0] == 401
        assert c.call("POST", "/api/login", {"name": "nishant", "password": "wrong"})[0] == 401
        assert c.call("POST", "/api/login", {"name": "nishant", "password": "long password"}) == (200, {"user": "nishant"})
        assert c.call("GET", "/api/me") == (200, {"user": "nishant"})
        code, d = c.call("GET", "/api/breeds")
        assert code == 200 and len(d["breeds"]) == 129 and {d["smallest"], d["largest"]} == {"chihuahua", "great_dane"}

        code, e = c.call("POST", "/api/versions/pug", {"shape": start, "verdict": "right", "notes": "as it starts"})
        assert code == 200 and [v["version"] for v in e["versions"]] == [1]
        v1 = e["versions"][0]
        assert v1["user"] == "nishant" and v1["verdict"] == "right" and v1["notes"] == "as it starts"
        pose = v1["pose"]
        assert set(pose["legs"]["fore"]["joints"]) == {"shoulder", "elbow", "wrist", "foot"}
        assert set(pose["legs"]["hind"]["angles"]) == {"stifle", "hock"} and pose["short_cm"] == {}
        assert abs(pose["withers"][1] - b["height_cm"]) < 0.5               # the withers at the breed's height
        assert 0 < pose["legs"]["hind"]["joints"]["foot"][1] < 5             # the foot on the ground, in cm

        assert c.call("POST", "/api/versions/pug", {"shape": start, "verdict": "right"})[0] == 409  # the same again
        older = {k: v for k, v in start.items() if k != "size"} | {"schema": "body-shape-1",       # from an open old page
                 "head": {k: v for k, v in start["head"].items() if not k.startswith("pivot_")}}
        assert c.call("POST", "/api/versions/pug", {"shape": older, "verdict": "right"})[0] == 409  # the same, upgraded
        code, e = c.call("POST", "/api/versions/pug", {"shape": start, "verdict": "fix", "notes": "on second look"})
        assert code == 200 and e["versions"][-1]["version"] == 2                  # the other verdict, no change: kept
        assert e["versions"][-1]["shape"] == e["versions"][0]["shape"]
        assert c.call("POST", "/api/versions/pug", {"shape": start, "verdict": "fix"})[0] == 409   # and not twice
        changed = json.loads(json.dumps(start))
        changed["neck"]["angle"] += 5
        assert c.call("PUT", "/api/drafts/pug", {"shape": changed, "notes": "neck up"})[1]["draft"]["user"] == "nishant"
        code, e = c.call("POST", "/api/versions/pug", {"shape": changed, "verdict": "fix", "notes": "neck up"})
        assert code == 200 and [v["version"] for v in e["versions"]] == [1, 2, 3] and "draft" not in e
        assert c.call("POST", "/api/versions/pug", {"shape": start, "verdict": "fix"})[0] == 409    # v2's, as it was
        taller = json.loads(json.dumps(changed))
        taller["size"]["height"] += 10
        code, e = c.call("POST", "/api/versions/pug", {"shape": taller, "verdict": "fix", "notes": "taller"})
        assert code == 200 and abs(e["versions"][-1]["pose"]["withers"][1] - taller["size"]["height"]) < 0.5
        assert c.call("POST", "/api/versions/pug", {"shape": changed, "verdict": "maybe"})[0] == 400
        assert c.call("POST", "/api/versions/no_such_breed", {"shape": changed, "verdict": "fix"})[0] == 404

        kept = json.loads(versions.read_text())["breeds"]["pug"]
        assert [v["verdict"] for v in kept["versions"]] == ["right", "fix", "fix", "fix"]
        assert c.call("POST", "/api/logout")[0] == 200
        assert c.call("GET", "/api/versions")[0] == 401
    finally:
        httpd.shutdown()


def test_reference_photos_are_listed_and_served_only_when_signed_in(tmp_path):
    library, state = tmp_path / "library", tmp_path / "state"
    (library / "pug").mkdir(parents=True)
    (library / "pug/03.webp").write_bytes(b"RIFF....WEBP")
    entry = {"id": "03", "image": "03.webp", "px": [10, 8], "flipped": True, "box": {"x": 0, "y": 0, "w": 40, "h": 30},
             "front": 39, "back_cm": 30, "picked": True, "score": 1.0,
             "source": {"file": "File:Pug.jpg", "page": "https://example.org/Pug", "author": "A", "licence": "CC0"}}
    (library / "index.json").write_text(json.dumps({"breeds": {"pug": [entry]}}))
    body_editor.add_user(state, "nishant", "long password")
    httpd = body_editor.make_server(tmp_path / "v.json", 0, state=state, dist=tmp_path / "none", library=library)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    c = Client(f"http://127.0.0.1:{httpd.server_port}")
    try:
        assert c.call("GET", "/api/references/pug")[0] == 401
        assert c.call("GET", "/api/references/pug/03.webp")[0] == 401
        c.call("POST", "/api/login", {"name": "nishant", "password": "long password"})
        assert c.call("GET", "/api/references/pug") == (200, {"references": [entry], "library": True})
        assert c.call("GET", "/api/references/beagle") == (200, {"references": [], "library": True})  # none for it
        assert c.call("GET", "/api/references/no_such_breed")[0] == 404
        with c.open(c.base + "/api/references/pug/03.webp") as r:
            assert r.headers["Content-Type"] == "image/webp" and r.read() == b"RIFF....WEBP"
            assert "max-age" in r.headers["Cache-Control"]
        assert c.call("GET", "/api/references/pug/04.webp")[0] == 404
        assert c.call("GET", "/api/references/pug/..%2F..%2Fv.json")[0] == 404
    finally:
        httpd.shutdown()


def test_without_a_build_the_server_says_how_to_make_one(tmp_path):
    httpd = body_editor.make_server(tmp_path / "v.json", 0, state=tmp_path / "state", dist=tmp_path / "none")
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        with pytest.raises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(f"http://127.0.0.1:{httpd.server_port}/")
        assert e.value.code == 503 and "npm run" in e.value.read().decode()
    finally:
        httpd.shutdown()


def test_failed_sign_ins_are_throttled_per_client_and_per_name():
    now = [1000.0]
    t = body_editor.Throttle(per_client=3, per_name=5, window=60, clock=lambda: now[0])
    for _ in range(3):
        assert t.wait("1.1.1.1", "nishant") == 0
        t.failed("1.1.1.1", "nishant")
    assert t.wait("1.1.1.1", "nishant") == 60 and t.wait("1.1.1.1", "someone else") == 60   # this client: wait
    assert t.wait("2.2.2.2", "nishant") == 0                                               # another may still try
    t.failed("2.2.2.2", "nishant")
    t.failed("3.3.3.3", "nishant")
    assert t.wait("4.4.4.4", "nishant") == 60                                              # the name: 5 failures
    assert t.wait("4.4.4.4", "other") == 0
    now[0] += 61                                                                           # the window passes
    assert t.wait("1.1.1.1", "nishant") == 0
    t.failed("1.1.1.1", "nishant")
    t.passed("1.1.1.1", "nishant")                                                         # a success clears both
    assert not t.fails.get(("client", "1.1.1.1")) and not t.fails.get(("name", "nishant"))


def test_sign_in_through_a_tunnel_is_secure_and_throttled(tmp_path):
    state = tmp_path / "state"
    body_editor.add_user(state, "nishant", "long password")
    httpd = body_editor.make_server(tmp_path / "v.json", 0, state=state, dist=tmp_path / "none",
                                    throttle=body_editor.Throttle(per_client=2, per_name=4, window=600))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_port}"

    def login(password, **headers):
        req = urllib.request.Request(base + "/api/login", method="POST", data=json.dumps(
            {"name": "nishant", "password": password}).encode(), headers={"Content-Type": "application/json", **headers})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, r.headers
        except urllib.error.HTTPError as e:
            return e.code, e.headers

    try:
        code, h = login("long password")                                     # plain http on this computer
        assert code == 200 and "Secure" not in h["Set-Cookie"] and h["X-Frame-Options"] == "DENY"
        code, h = login("long password", **{"X-Forwarded-Proto": "https", "CF-Connecting-IP": "9.9.9.9"})
        assert code == 200 and "; Secure" in h["Set-Cookie"] and "HttpOnly" in h["Set-Cookie"]
        a, b = {"CF-Connecting-IP": "1.1.1.1"}, {"CF-Connecting-IP": "2.2.2.2"}
        assert login("wrong", **a)[0] == 401 and login("wrong", **a)[0] == 401
        code, h = login("long password", **a)                                # even the right password waits
        assert code == 429 and 0 < int(h["Retry-After"]) <= 600
        assert login("wrong", **b)[0] == 401 and login("wrong", **b)[0] == 401
        assert login("long password", **{"CF-Connecting-IP": "3.3.3.3"})[0] == 429   # the name's limit holds too
    finally:
        httpd.shutdown()


def test_a_reviewers_versions_and_drafts_can_be_taken_out(tmp_path):
    v = lambda n, user, verdict="fix": {"version": n, "user": user, "verdict": verdict, "notes": "", "shape": {"n": n}}
    doc = {"schema": "body-versions-1", "breeds": {
        "pug": {"versions": [v(1, "tester"), v(2, "nishant", "right"), v(3, "tester"), v(4, "nishant")],
                "draft": {"user": "tester", "shape": {}}},
        "beagle": {"versions": [v(1, "tester")]},
        "akita": {"versions": [v(1, "nishant")], "draft": {"user": "nishant", "shape": {}}},
        "boxer": {"versions": [], "draft": {"user": "tester", "shape": {}}},
    }}
    report = body_editor.reset_user(doc, "tester")
    assert report == {"pug": {"versions": 2, "drafts": 1, "left": 2}, "beagle": {"versions": 1, "drafts": 0, "left": 0},
                      "boxer": {"versions": 0, "drafts": 1, "left": 0}}
    pug = doc["breeds"]["pug"]
    assert [(x["version"], x["user"], x["verdict"]) for x in pug["versions"]] == [(1, "nishant", "right"), (2, "nishant", "fix")]
    assert "draft" not in pug and "beagle" not in doc["breeds"] and "boxer" not in doc["breeds"]
    assert doc["breeds"]["akita"]["draft"]["user"] == "nishant"                 # another reviewer's are kept
    assert body_editor.reset_user(doc, "tester") == {}
