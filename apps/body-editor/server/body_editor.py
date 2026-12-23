#!/usr/bin/env python3
"""The body editor's server: sign-in, each breed's versions and draft, the breeds' data, and the built app.

    npm run dev -w @petpop/body-editor          # this on :8766 and the app with hot reload on :5176 (make body-editor)
    npm run start -w @petpop/body-editor        # the app built, served by this alone on :8766 (make body-editor-start)
    .venv/bin/python apps/body-editor/server/body_editor.py adduser NAME    # a reviewer (asks for a password)

Each breed is drawn in primitives from a few parameters (schema body-shape-4, packages/body-shape, the one geometry
the app draws with and this runs through node). A breed starts from its fitted proportions (dog_body_proportions.json)
and head (dog_head_profiles.json, dog_head_scale.json).

Reviewers sign in. Marking a breed "looks right" or "needs work" records a new version of it: the shape, the verdict,
the notes, who and when, and the pose that shape resolves to (each joint in cm, and the angles at the elbow, wrist,
stifle and hock), so the pose can be read without running the geometry. A breed's versions are one line, numbered
from 1, no branches. A shape already in a breed's versions can be recorded again only with the other verdict than its
newest version's, which promotes it (or sends it back) without a change; otherwise change a parameter first. Edits
between versions are kept as the breed's draft (one per breed, whoever made it), so a refresh loses nothing.

Everything is kept in one committable file, data/breeds/dog_body_versions.json (--versions to put it elsewhere). The
reviewers and their password hashes, and the key that signs sign-ins, stay out of the repo, in var/body-editor/. The
server listens on this computer only (127.0.0.1) unless --host says otherwise.
"""
from __future__ import annotations

import argparse
import base64
import getpass
import hashlib
import hmac
import json
import math
import os
import re
import secrets
import subprocess
import tempfile
import threading
import time
from collections import deque
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
BREEDS = REPO / "data/breeds"
SHAPE_CLI = REPO / "packages/body-shape/src/cli.js"
DIST = Path(__file__).resolve().parents[1] / "dist"     # the built app (npm run build -w @petpop/body-editor)
VERSIONS = BREEDS / "dog_body_versions.json"
STATE = REPO / "var/body-editor"                    # users.json and secret.key: never committed
# the reference cut-outs of each breed's side-view photographs (scripts/breeds/reference_library.py); not committed
LIBRARY = REPO / "var/imports/breed-profiles/library"
SHAPE_SCHEMA = "body-shape-4"
# 1: no size (its height was the breed's standard); 2: no head pivot; 3: the pivot on the neck's top corner
OLD_SHAPE_SCHEMAS = ("body-shape-1", "body-shape-2", "body-shape-3")
HEAD_PIVOT = {"pivot_x": 0.33, "pivot_y": -0.39}       # the pivot that puts a 1 or 2 shape's head where it sat
PIVOT_3_TO_4 = {"pivot_x": 0.11, "pivot_y": -0.27}     # a 3 shape's pivot, moved to where the neck now meets the head
PIVOT_RANGE = {"pivot_x": (0.0, 0.8), "pivot_y": (-1.0, 0.6)}
TAILS = {"bob", "curled", "sickle", "plume", "sabre", "whip", "otter"}
GROUP_KEYS = {"size", "trunk", "neck", "head", "fore", "hind", "tail"}
VERDICTS = {"right", "fix"}
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9 ._-]{0,39}")
COOKIE = "body_editor"
SESSION_S = 30 * 24 * 3600
# Failed sign-ins allowed in a window, per client and per name: past either, sign-in is refused until the oldest
# failure leaves the window. The name's limit holds even when the guesses come from many addresses.
THROTTLE_WINDOW_S = 15 * 60
THROTTLE_PER_CLIENT = 5
THROTTLE_PER_NAME = 10


def read(name: str) -> dict:
    return json.loads((BREEDS / name).read_text())


def data() -> dict:
    """Every breed the app shows: its facts, its fitted proportions and what its head is drawn from."""
    fit = read("dog_body_proportions.json")["breeds"]
    heads = read("dog_head_profiles.json")["breeds"]
    scale = read("dog_head_scale.json")["breeds"]
    names = {b["id"]: b.get("short_label") or b["label"] for b in read("dog.json")["breeds"]}
    ids = sorted(fit)
    breeds = []
    for n, bid in enumerate(ids, 1):
        f, sc = fit[bid], scale[bid]
        breeds.append({
            "id": bid, "n": n, "label": names.get(bid, bid.replace("_", " ").title()),
            "height_cm": f["height_cm"], "weight_kg": sc["inputs"]["weight_kg"], "head_scale": sc["scale"],
            "measured": bool(f.get("measured")), "fit": f,
            "ctx": {"head": heads[bid], "headLengthCm": sc["head_cm"]["length"], "headSeen": f.get("head_seen", 1.0),
                    "heightCm": f["height_cm"]},
        })
    height = {b: fit[b]["height_cm"] for b in ids}
    return {"species": "dog", "breeds": breeds, "smallest": min(height, key=height.get),
            "largest": max(height, key=height.get)}


TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml",
         ".json": "application/json", ".png": "image/png", ".woff2": "font/woff2", ".ico": "image/x-icon"}


def static(dist: Path, path: str) -> tuple[bytes, str] | None:
    """A file of the built app, or its index.html for any other page path; None when the app is not built."""
    index = dist / "index.html"
    if not index.exists():
        return None
    f = (dist / path.lstrip("/")).resolve()
    if not f.is_file() or not f.is_relative_to(dist.resolve()):
        f = index
    return f.read_bytes(), TYPES.get(f.suffix, "application/octet-stream")


def write_json(path: Path, doc: dict, mode: int = 0o644) -> None:
    """All of it to a temporary file beside the target, then moved over it: a crash never leaves half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.stem}-", suffix=".json")
    with os.fdopen(fd, "w") as fh:
        fh.write(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
    os.chmod(tmp, mode)
    os.replace(tmp, path)


# ---------------------------------------------------------------- reviewers and sign-in

def read_users(state: Path) -> dict:
    p = state / "users.json"
    return json.loads(p.read_text())["users"] if p.exists() else {}


def hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 240_000)
    return f"pbkdf2_sha256$240000${salt.hex()}${dk.hex()}"


def check_password(password: str, stored: str) -> bool:
    try:
        _, rounds, salt, want = stored.split("$")
        got = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(rounds)).hex()
    except ValueError:
        return False
    return hmac.compare_digest(got, want)


def add_user(state: Path, name: str, password: str) -> None:
    if not NAME.fullmatch(name):
        raise ValueError("a name is 1 to 40 letters, digits, spaces, dots, dashes or underscores")
    if len(password) < 8:
        raise ValueError("a password has at least 8 characters")
    users = read_users(state)
    users[name] = {"password": hash_password(password), "created_at": datetime.now(UTC).isoformat(timespec="seconds")}
    write_json(state / "users.json", {"users": users}, 0o600)


def secret_key(state: Path) -> bytes:
    p = state / "secret.key"
    if not p.exists():
        state.mkdir(parents=True, exist_ok=True)
        fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as fh:
            fh.write(secrets.token_hex(32))
    return bytes.fromhex(p.read_text().strip())


def make_token(key: bytes, name: str, ttl: int = SESSION_S) -> str:
    body = f"{base64.urlsafe_b64encode(name.encode()).decode().rstrip('=')}.{int(time.time()) + ttl}"
    return f"{body}.{hmac.new(key, body.encode(), hashlib.sha256).hexdigest()}"


def read_token(key: bytes, token: str | None) -> str | None:
    try:
        b64, exp, sig = (token or "").split(".")
        if not hmac.compare_digest(sig, hmac.new(key, f"{b64}.{exp}".encode(), hashlib.sha256).hexdigest()):
            return None
        if int(exp) < time.time():
            return None
        return base64.urlsafe_b64decode(b64 + "=" * (-len(b64) % 4)).decode()
    except (ValueError, UnicodeDecodeError):
        return None


class Throttle:
    """Failed sign-ins over a sliding window, counted per client and per name (in memory: a restart forgets them)."""

    def __init__(self, per_client: int = THROTTLE_PER_CLIENT, per_name: int = THROTTLE_PER_NAME,
                 window: float = THROTTLE_WINDOW_S, clock=time.monotonic):
        self.limits = {"client": per_client, "name": per_name}
        self.window, self.clock = window, clock
        self.fails: dict[tuple[str, str], deque] = {}
        self.lock = threading.Lock()

    def _recent(self, key: tuple[str, str]) -> deque:
        q = self.fails.setdefault(key, deque())
        while q and q[0] <= self.clock() - self.window:
            q.popleft()
        return q

    def wait(self, client: str, name: str) -> int:
        """Seconds until this client may try this name again; 0 when it may now."""
        with self.lock:
            out = 0.0
            for key in (("client", client), ("name", name)):
                q = self._recent(key)
                if len(q) >= self.limits[key[0]]:
                    out = max(out, q[0] + self.window - self.clock())
            return math.ceil(out)

    def failed(self, client: str, name: str) -> None:
        with self.lock:
            for key in (("client", client), ("name", name)):
                self._recent(key).append(self.clock())
            if len(self.fails) > 10_000:          # many made-up names: drop every count that has aged out
                for k in [k for k in self.fails if not self._recent(k)]:
                    del self.fails[k]

    def passed(self, client: str, name: str) -> None:
        with self.lock:
            self.fails.pop(("client", client), None)
            self.fails.pop(("name", name), None)


# ---------------------------------------------------------------- versions

def canon(o):
    """A shape as compared and kept: every number to 4 places, keys sorted."""
    if isinstance(o, bool) or o is None or isinstance(o, str):
        return o
    if isinstance(o, (int, float)):
        return round(float(o), 4) + 0.0
    if isinstance(o, list):
        return [canon(x) for x in o]
    return {k: canon(o[k]) for k in sorted(o)}


def same_shape(a: dict, b: dict) -> bool:
    return json.dumps(canon(a), sort_keys=True) == json.dumps(canon(b), sort_keys=True)


def upgrade(shape, height_cm: float):
    """An older shape in the current schema, as the package's upgrade() makes it: a body-shape-1 shape (from before
    the height could change) at the breed's standard height; a 1 or 2 shape (from before the head had a pivot) with
    the pivot that puts its head where it sat; a 3 shape's own pivot moved to where the neck now meets the head. A
    copy; anything else is returned as it is."""
    if not isinstance(shape, dict) or shape.get("schema") not in OLD_SHAPE_SCHEMAS:
        return shape
    size = shape.get("size")
    if shape["schema"] == "body-shape-1":
        size = {"height": round(min(110.0, max(10.0, height_cm)) * 2) / 2}
    head = shape.get("head")
    if isinstance(head, dict):
        if shape["schema"] == "body-shape-3":
            head = {**head, **{k: round(min(PIVOT_RANGE[k][1], max(PIVOT_RANGE[k][0], head[k] + d)), 4)
                               for k, d in PIVOT_3_TO_4.items() if isinstance(head.get(k), (int, float))}}
        else:
            head = {**head, **HEAD_PIVOT}
    return {**shape, "schema": SHAPE_SCHEMA, "size": size, "head": head}


def check_shape(shape) -> dict:
    """A shape of the right structure (the page holds the ranges), or ValueError."""
    if not isinstance(shape, dict) or shape.get("schema") != SHAPE_SCHEMA:
        raise ValueError(f"shape: not a {SHAPE_SCHEMA} shape")
    if set(shape) - {"schema"} != GROUP_KEYS:
        raise ValueError(f"shape: groups must be {sorted(GROUP_KEYS)}")
    for g in GROUP_KEYS:
        if not isinstance(shape[g], dict):
            raise ValueError(f"shape.{g}: not an object")
        for k, v in shape[g].items():
            if g == "tail" and k == "kind":
                if v not in TAILS:
                    raise ValueError(f"shape.tail.kind: {v!r} is not one of {sorted(TAILS)}")
            elif not isinstance(v, (int, float)) or isinstance(v, bool) or not math.isfinite(v):
                raise ValueError(f"shape.{g}.{k}: not a number")
    return shape


def check_notes(notes) -> str:
    notes = str(notes or "")
    if len(notes) > 4000:
        raise ValueError("notes: at most 4000 characters")
    return notes


def pose(shape: dict) -> dict:
    """The pose the shape resolves to, in cm (the ground at y = 0, the rump at x = 0): each leg's joints, the nape and
    the withers; the angle at each joint (180 is straight) and each section's slope from the vertical (above 0, its
    lower end further forward); and how far any leg falls short of the ground. Run through body_shape.js, the
    geometry the app draws with."""
    out = subprocess.run(["node", str(SHAPE_CLI)], input=json.dumps({"breeds": [{"id": "x", "shape": shape, "ctx": None}]}),
                         capture_output=True, text=True, check=True, timeout=30)
    b = json.loads(out.stdout)["x"]
    height_cm = shape["size"]["height"]
    cm = lambda p: [round(p[0] * height_cm, 2), round(p[1] * height_cm, 2)]

    def angle(a, m, c) -> float:
        v1, v2 = (a[0] - m[0], a[1] - m[1]), (c[0] - m[0], c[1] - m[1])
        cos = (v1[0] * v2[0] + v1[1] * v2[1]) / max(math.hypot(*v1) * math.hypot(*v2), 1e-9)
        return round(math.degrees(math.acos(max(-1.0, min(1.0, cos)))), 1)

    legs = {}
    names = {"fore": ("shoulder", "elbow", "wrist", "foot"), "hind": ("hip", "stifle", "hock", "foot")}
    for leg, n in names.items():
        p = b["joints"][leg]
        legs[leg] = {
            "joints": {n[i]: cm(p[i]) for i in range(4)},
            "angles": {n[1]: angle(p[0], p[1], p[2]), n[2]: angle(p[1], p[2], p[3])},
            "slopes": {f"{n[i]}_{n[i + 1]}": round(math.degrees(math.atan2(p[i + 1][0] - p[i][0], p[i][1] - p[i + 1][1])), 1)
                       for i in range(3)},
        }
    return {"units": "cm", "legs": legs, "nape": cm(b["nape"]), "withers": cm(b["withers"]),
            "short_cm": {p["leg"]: round(p["short"] * height_cm, 1) for p in b["problems"]}}


def read_versions(path: Path) -> dict:
    if path.exists():
        return json.loads(path.read_text())
    return {"schema": "body-versions-1", "shape_schema": SHAPE_SCHEMA, "breeds": {}}


def reset_user(doc: dict, name: str) -> dict[str, dict[str, int]]:
    """Every version and draft by one reviewer taken out of doc, in place. The versions left are numbered again from 1
    in their order, so each breed stays one line with no gaps; a breed left with nothing is dropped. Returns, per breed
    touched, how many versions and drafts went and how many versions stay."""
    out = {}
    for bid in list(doc["breeds"]):
        e = doc["breeds"][bid]
        keep = [v for v in e["versions"] if v.get("user") != name]
        gone, draft = len(e["versions"]) - len(keep), int((e.get("draft") or {}).get("user") == name)
        if not gone and not draft:
            continue
        for i, v in enumerate(keep, 1):
            v["version"] = i
        e["versions"] = keep
        if draft:
            e.pop("draft")
        if not keep and "draft" not in e:
            del doc["breeds"][bid]
        out[bid] = {"versions": gone, "drafts": draft, "left": len(keep)}
    return out


# ---------------------------------------------------------------- the server

def make_server(versions: Path, port: int, state: Path = STATE, host: str = "127.0.0.1",
                dist: Path = DIST, throttle: Throttle | None = None, library: Path = LIBRARY) -> ThreadingHTTPServer:
    """Sign-in at /api/login, /api/logout and /api/me; the breeds at /api/breeds; their versions and drafts at
    /api/versions (GET), /api/versions/<breed> (POST: record a version) and /api/drafts/<breed> (PUT); a breed's
    reference photographs, cut out, at /api/references/<breed> (the list, with credits) and
    /api/references/<breed>/<id>.webp; the built app at every other path.

    Safe behind a tunnel (Cloudflare's, say) to the public internet: the sign-in cookie is marked Secure when the
    request reached the tunnel over HTTPS, and failed sign-ins are throttled per client (Cloudflare's
    CF-Connecting-IP, else X-Forwarded-For, else the socket's address) and per name."""
    lock = threading.Lock()
    heights = {b["id"]: b["height_cm"] for b in data()["breeds"]}
    key = secret_key(state)
    throttle = throttle or Throttle()
    nobody = hash_password(secrets.token_hex(16))    # checked for an unknown name, so it takes as long as a known one

    class Handler(BaseHTTPRequestHandler):
        def send(self, code: int, body: bytes, kind: str = "application/json", headers: dict | None = None) -> None:
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Cache-Control", (headers or {}).pop("Cache-Control", "no-store"))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "same-origin")
            self.send_header("Content-Length", str(len(body)))
            for k, v in (headers or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def text(self, code: int, msg: str, headers: dict | None = None) -> None:
            self.send(code, msg.encode(), "text/plain; charset=utf-8", headers)

        def client(self) -> str:
            """Who is asking: behind a tunnel every request comes from 127.0.0.1, so the tunnel's header says."""
            fwd = self.headers.get("CF-Connecting-IP") or (self.headers.get("X-Forwarded-For") or "").split(",")[0]
            return fwd.strip() or self.client_address[0]

        def cookie(self, value: str, max_age: int) -> dict:
            """The sign-in cookie; Secure when the browser reached us over HTTPS (through the tunnel), so it is never
            sent in the clear. Plain http on this computer keeps working."""
            https = self.headers.get("X-Forwarded-Proto", "").lower() == "https" or \
                '"scheme":"https"' in (self.headers.get("Cf-Visitor") or "").replace(" ", "")
            secure = "; Secure" if https else ""
            return {"Set-Cookie": f"{COOKIE}={value}; HttpOnly; SameSite=Strict; Path=/; Max-Age={max_age}{secure}"}

        def user(self) -> str | None:
            for part in (self.headers.get("Cookie") or "").split(";"):
                k, _, v = part.strip().partition("=")
                if k == COOKIE:
                    name = read_token(key, v)
                    return name if name and name in read_users(state) else None
            return None

        def body(self) -> dict:
            got = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 1 << 20)) or b"{}")
            if not isinstance(got, dict):
                raise ValueError("expected an object")
            return got

        def breed(self, pattern: str) -> str | None:
            """The breed the path names, for a signed-in reviewer; else the answer is sent and None returned."""
            m = re.fullmatch(pattern, self.path.split("?")[0])
            if not m:
                self.text(404, "not found")
                return None
            if not self.user():
                self.text(401, "sign in")
                return None
            if m.group(1) not in heights:
                self.text(404, f"no breed {m.group(1)}")
                return None
            return m.group(1)

        def do_GET(self) -> None:  # noqa: N802
            p = self.path.split("?")[0]
            if not p.startswith("/api/"):
                got = static(dist, p)
                if got is None:
                    return self.text(503, "The app is not built: npm run build -w @petpop/body-editor, or run it with "
                                          "npm run dev -w @petpop/body-editor and open http://127.0.0.1:5176/")
                return self.send(200, *got)
            if p == "/api/breeds":
                return self.send(200, json.dumps(data()).encode()) if self.user() else self.text(401, "sign in")
            if p == "/api/me":
                u = self.user()
                return self.send(200, json.dumps({"user": u}).encode()) if u else self.text(401, "sign in")
            if p == "/api/versions":
                if not self.user():
                    return self.text(401, "sign in")
                with lock:
                    return self.send(200, json.dumps(read_versions(versions)).encode())
            m = re.fullmatch(r"/api/references/([a-z0-9_]{1,48})/(\d{2,3})\.webp", p)
            if m:
                if not self.user():
                    return self.text(401, "sign in")
                f = library / m.group(1) / f"{m.group(2)}.webp"
                if m.group(1) not in heights or not f.is_file():
                    return self.text(404, "no such reference")
                return self.send(200, f.read_bytes(), "image/webp", headers={"Cache-Control": "private, max-age=86400"})
            if p.startswith("/api/references/"):
                bid = self.breed(r"/api/references/([a-z0-9_]{1,48})")
                if not bid:
                    return
                index = library / "index.json"
                refs = json.loads(index.read_text())["breeds"].get(bid, []) if index.is_file() else []
                return self.send(200, json.dumps({"references": refs, "library": index.is_file()}).encode())
            self.text(404, "not found")

        def do_POST(self) -> None:  # noqa: N802
            p = self.path.split("?")[0]
            if p == "/api/login":
                try:
                    b = self.body()
                except (ValueError, json.JSONDecodeError) as exc:
                    return self.text(400, str(exc))
                name, password = str(b.get("name") or "")[:64], str(b.get("password") or "")[:256]
                users = read_users(state)
                if not users:
                    return self.text(401, "No reviewers yet: add one with  make body-editor-user NAME=yourname")
                client = self.client()
                wait = throttle.wait(client, name)
                if wait:
                    mins = math.ceil(wait / 60)
                    return self.text(429, f"Too many failed sign-ins. Try again in {mins} minute{'s' * (mins != 1)}.",
                                     headers={"Retry-After": str(wait)})
                ok = check_password(password, users[name]["password"] if name in users else nobody) and name in users
                if not ok:
                    throttle.failed(client, name)
                    return self.text(401, "Wrong name or password.")
                throttle.passed(client, name)
                return self.send(200, json.dumps({"user": name}).encode(),
                                 headers=self.cookie(make_token(key, name), SESSION_S))
            if p == "/api/logout":
                return self.send(200, b"{}", headers=self.cookie("", 0))
            bid = self.breed(r"/api/versions/([a-z0-9_]{1,48})")
            if not bid:
                return
            try:
                b = self.body()
                shape, notes = check_shape(upgrade(b.get("shape"), heights[bid])), check_notes(b.get("notes"))
                if b.get("verdict") not in VERDICTS:
                    raise ValueError("verdict: right or fix")
                with lock:
                    doc = read_versions(versions)
                    e = doc["breeds"].setdefault(bid, {"versions": []})
                    dup = next((v for v in reversed(e["versions"])
                                if same_shape(upgrade(v["shape"], heights[bid]), shape)), None)
                    if dup and dup["verdict"] == b["verdict"]:
                        said = "looks right" if dup["verdict"] == "right" else "needs work"
                        return self.text(409, f"This shape is already version {dup['version']}, marked {said}: "
                                              "change a parameter first.")
                    e["versions"].append({"version": len(e["versions"]) + 1, "verdict": b["verdict"], "notes": notes,
                                          "user": self.user(), "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
                                          "shape": canon(shape), "pose": pose(shape)})
                    e.pop("draft", None)
                    doc["breeds"] = dict(sorted(doc["breeds"].items()))
                    write_json(versions, doc)
                return self.send(200, json.dumps(e).encode())
            except (ValueError, json.JSONDecodeError) as exc:
                return self.text(400, str(exc))
            except (subprocess.SubprocessError, OSError) as exc:
                return self.text(500, f"could not resolve the pose: {exc}")

        def do_PUT(self) -> None:  # noqa: N802
            bid = self.breed(r"/api/drafts/([a-z0-9_]{1,48})")
            if not bid:
                return
            try:
                b = self.body()
                shape = None if b.get("shape") is None else check_shape(upgrade(b["shape"], heights[bid]))
                notes = check_notes(b.get("notes"))
            except (ValueError, json.JSONDecodeError) as exc:
                return self.text(400, str(exc))
            with lock:
                doc = read_versions(versions)
                e = doc["breeds"].setdefault(bid, {"versions": []})
                if shape is None and not notes:
                    e.pop("draft", None)
                else:
                    e["draft"] = {"shape": shape, "notes": notes, "user": self.user(),
                                  "saved_at": datetime.now(UTC).isoformat(timespec="seconds")}
                if not e["versions"] and "draft" not in e:
                    doc["breeds"].pop(bid)
                doc["breeds"] = dict(sorted(doc["breeds"].items()))
                write_json(versions, doc)
            self.send(200, json.dumps(e).encode())

        def log_message(self, fmt: str, *args) -> None:  # quiet: one line per draft is noise
            pass

    return ThreadingHTTPServer((host, port), Handler)


def serve(versions: Path, port: int, host: str, state: Path = STATE, library: Path = LIBRARY) -> None:
    httpd = make_server(versions, port, state=state, host=host, library=library)
    if not (library / "index.json").is_file():
        print(f"No reference library at {library}: make one with  .venv/bin/python scripts/breeds/reference_library.py",
              flush=True)
    shown = versions.relative_to(REPO) if versions.is_relative_to(REPO) else versions
    if not read_users(state):
        print("No reviewers yet: add one with  make body-editor-user NAME=yourname", flush=True)
    print(f"body editor API: http://{host}:{httpd.server_port}/api/  (versions in {shown}; Ctrl-C to stop)", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("command", nargs="?", choices=["serve", "adduser", "users", "reset-user"], default="serve")
    ap.add_argument("name", nargs="?", help="adduser, reset-user: the reviewer's name")
    ap.add_argument("--yes", action="store_true", help="reset-user: do it without asking")
    ap.add_argument("--library", type=Path, default=LIBRARY, help="the reference cut-outs (default: "
                    "var/imports/breed-profiles/library)")
    ap.add_argument("--port", type=int, default=8766)
    ap.add_argument("--host", default="127.0.0.1", help="the address to listen on (default: this computer only)")
    ap.add_argument("--versions", type=Path, default=VERSIONS,
                    help="the versions file (default: data/breeds/dog_body_versions.json)")
    ap.add_argument("--state", type=Path, default=STATE, help="where the reviewers and the signing key are kept "
                    "(default: var/body-editor)")
    a = ap.parse_args()
    state = a.state.resolve()
    if a.command == "users":
        for name, u in sorted(read_users(state).items()):
            print(name, u["created_at"])
        return
    if a.command == "adduser":
        if not a.name:
            raise SystemExit("adduser NAME")
        pw = getpass.getpass(f"Password for {a.name}: ")
        if pw != getpass.getpass("Again: "):
            raise SystemExit("the passwords differ")
        try:
            add_user(state, a.name, pw)
        except ValueError as exc:
            raise SystemExit(str(exc)) from None
        print(f"{a.name} can sign in (kept in {state}/users.json)")
        return
    if a.command == "reset-user":
        if not a.name:
            raise SystemExit("reset-user NAME")
        path = a.versions.resolve()
        doc = read_versions(path)
        before = json.dumps(doc)
        report = reset_user(doc, a.name)
        if not report:
            raise SystemExit(f"{a.name} has no versions or drafts in {path}")
        for bid, r in sorted(report.items()):
            print(f"  {bid}: {r['versions']} version(s), {r['drafts']} draft(s) go; {r['left']} version(s) stay")
        n, d = sum(r["versions"] for r in report.values()), sum(r["drafts"] for r in report.values())
        print(f"{a.name}: {n} version(s) and {d} draft(s) in {len(report)} breed(s)")
        if not a.yes and input(f"Type {a.name} to take them out: ").strip() != a.name:
            raise SystemExit("nothing changed")
        backup = state / "backups" / f"{path.stem}-{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}.json"
        backup.parent.mkdir(parents=True, exist_ok=True)
        backup.write_text(before)
        write_json(path, doc)
        print(f"done; the file as it was is kept in {backup}")
        return
    serve(a.versions.resolve(), a.port, a.host, state, a.library.resolve())


if __name__ == "__main__":
    main()
