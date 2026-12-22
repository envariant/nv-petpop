"""Side-view silhouettes of every breed, traced from freely licensed photographs.

    .venv/bin/python scripts/breeds/side_profiles.py fetch   [--breed ID ...]   # candidate photos, into var/
    .venv/bin/python scripts/breeds/side_profiles.py segment [--breed ID ...]   # the dog and its head in each
    .venv/bin/python scripts/breeds/side_profiles.py pick    [--breed ID ...]   # the best side view, traced
    .venv/bin/python scripts/breeds/side_profiles.py review                     # the picks drawn over their photos

fetch finds each breed's English Wikipedia article (data/breeds/side_profile_sources.json may name it) and downloads
the photographs on it whose Commons licence is free (with --more, further ones from the breed's Commons category,
found through Wikidata, for the breeds still without a side view; with --openverse, up to 20 openly licensed
photographs from Openverse, which gathers Flickr's and others': anonymous, ten searches a day, or with a registered
client's OPENVERSE_CLIENT_ID and OPENVERSE_CLIENT_SECRET, many more) (public domain, CC0, CC BY, CC BY-SA), with their author and
licence, into var/imports/breed-profiles/photos/<breed>/. The photographs stay in var/, never in the repo.

segment runs scripts/breeds/segment_dogs.py with the torch interpreter (PETPOP_TORCH_PYTHON, by default the GenAI
host's shape venv), offline: OWLv2 finds the dogs and the dog's head in each photograph, SAM cuts the dog out inside
its box. Masks go to var/imports/breed-profiles/masks/<breed>/.

pick scores every candidate as a side view (one dog, the whole of it in frame, wider than tall, legs apart at the
ground, its head at one end) and traces the best (or the one side_profile_sources.json names) to a vector outline:
facing right, the ground at y = 0, scaled so its back stands at the breed standard's height at the withers
(data/breeds/dog_head_scale.json). It writes data/breeds/dog_side_profiles.json, with each outline's source, author
and licence: the silhouettes are derived from those photographs, so the attribution stays with them.
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
WORK = REPO / "var/imports/breed-profiles"
PHOTOS, MASKS = WORK / "photos", WORK / "masks"
SOURCES = REPO / "data/breeds/side_profile_sources.json"
PROFILES = REPO / "data/breeds/dog_side_profiles.json"
UA = "PetPop-breed-profiles/0.1 (breed silhouette research)"
FREE = re.compile(r"^(cc0|public domain|pd\b|pd-|cc by(-sa)?\b|cc-by)", re.I)
MAX_CANDIDATES = 24
MORE = 40


def breeds() -> list[dict]:
    return [b for b in json.loads((REPO / "data/breeds/dog.json").read_text())["breeds"] if b["id"] != "mixed"]


def sources() -> dict:
    return json.loads(SOURCES.read_text())["breeds"] if SOURCES.exists() else {}


def get(url: str, pause: float = 1.0) -> bytes:
    """One request, politely: a pause after each, and a minute or more whenever the server says 429."""
    for attempt in range(10):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=120) as r:
                body = r.read()
            time.sleep(pause)
            return body
        except urllib.error.HTTPError as e:
            if e.code != 429:
                raise
            print(f"  429, waiting {60 * (attempt + 1)} s", file=sys.stderr, flush=True)
            time.sleep(max(float(e.headers.get("Retry-After") or 0), 60 * (attempt + 1)))
    raise RuntimeError(f"still rate-limited: {url}")


def api(host: str, **params) -> dict:
    params |= {"format": "json", "formatversion": "2"}
    url = f"https://{host}/w/api.php?" + urllib.parse.urlencode(params)
    for attempt in range(5):
        data = json.loads(get(url, pause=3.0))
        if "error" not in data:
            return data
        time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"{host}: {data['error']}")


def articles(todo: list[dict]) -> dict[str, str]:
    """Each breed's English Wikipedia article: the one side_profile_sources.json names, else the first of
    "<label> (dog)", "<label> (dog breed)", "<label>", "<label> dog" that exists and whose short description
    speaks of a dog or a breed, else the first search hit. Titles are asked fifty at a time."""
    src, cache = sources(), WORK / "articles.json"
    known = json.loads(cache.read_text()) if cache.exists() else {}
    found = {b["id"]: known[b["id"]] for b in todo if b["id"] in known}
    for b in todo:
        if src.get(b["id"], {}).get("article"):
            found[b["id"]] = src[b["id"]]["article"]
    for pattern in ("{} (dog)", "{} (dog breed)", "{}", "{} dog"):
        left = [b for b in todo if b["id"] not in found]
        for i in range(0, len(left), 50):
            ask = {pattern.format(b["label"]): b["id"] for b in left[i:i + 50]}
            q = api("en.wikipedia.org", action="query", titles="|".join(ask), redirects=1, prop="description")["query"]
            hop = {n["from"]: n["to"] for n in q.get("normalized", []) + q.get("redirects", [])}
            pages = {p["title"]: p for p in q.get("pages", [])}
            for t, bid in ask.items():
                final = hop.get(hop.get(t, t), hop.get(t, t))
                page = pages.get(final, {})
                desc = page.get("description", "").lower()
                if not page.get("missing") and ("dog" in desc or "breed" in desc):
                    found[bid] = page["title"]
    for b in todo:
        if b["id"] not in found:
            hits = api("en.wikipedia.org", action="query", list="search", srsearch=f"{b['label']} dog breed", srlimit=1)
            found[b["id"]] = hits["query"]["search"][0]["title"] + " (searched)"
    cache.write_text(json.dumps(known | found, indent=1))
    return found


def download(url: str, to: Path) -> None:
    to.write_bytes(get(url))


def text(meta: dict, key: str) -> str:
    raw = meta.get(key, {}).get("value", "")
    return html.unescape(re.sub(r"<[^>]+>", "", raw)).strip()


def commons_category(title: str) -> str | None:
    """The article's Commons category, from its Wikidata item (P373)."""
    q = api("en.wikipedia.org", action="query", titles=title, redirects=1, prop="pageprops", ppprop="wikibase_item")
    item = q["query"]["pages"][0].get("pageprops", {}).get("wikibase_item")
    if not item:
        return None
    claims = api("www.wikidata.org", action="wbgetclaims", entity=item, property="P373").get("claims", {})
    for c in claims.get("P373", []):
        return "Category:" + c["mainsnak"]["datavalue"]["value"]
    return None


def fetch(b: dict, title: str, more: bool = False) -> list[dict]:
    """The free photographs on the breed's article, or in the Commons category side_profile_sources.json names;
    with more, up to MORE further ones from the article's own Commons category, added to those already fetched."""
    info = dict(prop="imageinfo", iiprop="url|extmetadata|size|mime", iiurlwidth=960,
                iiextmetadatafilter="LicenseShortName|Artist")
    category = sources().get(b["id"], {}).get("commons")
    out_dir = PHOTOS / b["id"]
    had = json.loads((out_dir / "candidates.json").read_text()) if more else {"candidates": []}
    if more:
        category = commons_category(title)
        if not category:
            return had["candidates"]
    if category:
        title = category
        data = api("commons.wikimedia.org", action="query", generator="categorymembers", gcmtitle=category,
                   gcmtype="file", gcmlimit=MORE + 40 if more else 60, **info)
    else:
        data = api("en.wikipedia.org", action="query", titles=title, redirects=1, generator="images", gimlimit=100,
                   **info)
    out_dir.mkdir(parents=True, exist_ok=True)
    cands, seen = list(had["candidates"]), {c["file"] for c in had["candidates"]}
    limit = len(cands) + (MORE if more else MAX_CANDIDATES)
    for p in sorted(data.get("query", {}).get("pages", []), key=lambda p: p["title"]):
        if p["title"] in seen:
            continue
        ii = (p.get("imageinfo") or [{}])[0]
        meta = ii.get("extmetadata", {})
        licence = text(meta, "LicenseShortName")
        if ii.get("mime") not in ("image/jpeg", "image/png", "image/webp") or not FREE.match(licence):
            continue
        if min(ii.get("width", 0), ii.get("height", 0)) < 300:
            continue
        local = out_dir / f"{len(cands):02d}.jpg"
        if not local.exists():
            download(ii.get("thumburl") or ii["url"], local)
        cands.append({"file": p["title"], "page": ii.get("descriptionurl"), "licence": licence,
                      "author": text(meta, "Artist")[:200], "photo": local.name})
        if len(cands) >= limit:
            break
    doc = {"article": had.get("article", title), "candidates": cands}
    if more:
        doc["commons"] = category
    (out_dir / "candidates.json").write_text(json.dumps(doc, indent=1))
    return cands


OV_LICENCE = {"cc0": "CC0", "pdm": "Public domain", "by": "CC BY", "by-sa": "CC BY-SA"}


def keychain_openverse() -> dict:
    """The client kept in the macOS Keychain, service "openverse" (account: the client id, password: its secret)."""
    try:
        attrs = subprocess.run(["security", "find-generic-password", "-s", "openverse"], capture_output=True,
                               text=True, timeout=10)
        cid = re.search(r'"acct"<blob>="([^"]+)"', attrs.stdout)
        secret = subprocess.run(["security", "find-generic-password", "-s", "openverse", "-w"], capture_output=True,
                                text=True, timeout=10).stdout.strip()
        return {"OPENVERSE_CLIENT_ID": cid.group(1), "OPENVERSE_CLIENT_SECRET": secret} if cid and secret else {}
    except (OSError, subprocess.SubprocessError):
        return {}


def openverse_token() -> str | None:
    """A bearer token from OPENVERSE_CLIENT_ID and OPENVERSE_CLIENT_SECRET: the environment's, else the macOS
    Keychain's (service "openverse"), else those openverse_register.py saved; else anonymous (10 searches a day)."""
    saved = Path.home() / ".config/petpop/openverse.env"           # written by openverse_register.py
    env = dict(line.split("=", 1) for line in saved.read_text().split() if "=" in line) if saved.exists() else {}
    env |= keychain_openverse()
    env |= {k: v for k, v in os.environ.items() if k.startswith("OPENVERSE_")}
    cid, secret = env.get("OPENVERSE_CLIENT_ID"), env.get("OPENVERSE_CLIENT_SECRET")
    if not (cid and secret):
        return None
    body = urllib.parse.urlencode({"client_id": cid, "client_secret": secret, "grant_type": "client_credentials"})
    req = urllib.request.Request("https://api.openverse.org/v1/auth_tokens/token/", data=body.encode(),
                                 headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)["access_token"]


def openverse(b: dict, token: str | None, page: int = 1, query: str | None = None) -> list[dict]:
    """Openly licensed photographs (Openverse: Flickr and others) of "<label> dog", or the query named, added to the
    breed's: 20 a page, 40 with a registered client. Wikimedia's own are left to fetch; no "photograph" category asked,
    since Flickr's images carry none and it would leave out nearly all of them."""
    q = urllib.parse.urlencode({"q": query or f"{b['label']} dog", "license": "cc0,pdm,by,by-sa",
                                "excluded_source": "wikimedia", "page_size": 40 if token else 20, "mature": "false",
                                "page": page})
    headers = {"User-Agent": UA} | ({"Authorization": f"Bearer {token}"} if token else {})
    req = urllib.request.Request(f"https://api.openverse.org/v1/images/?{q}", headers=headers)
    with urllib.request.urlopen(req, timeout=60) as r:
        results = json.load(r)["results"]
    out_dir = PHOTOS / b["id"]
    out_dir.mkdir(parents=True, exist_ok=True)
    cf = out_dir / "candidates.json"
    doc = json.loads(cf.read_text()) if cf.exists() else {"article": None, "candidates": []}
    seen = {c["page"] for c in doc["candidates"]}
    for r in results:
        if r.get("source") == "wikimedia":     # fetch's own ground, and Wikimedia's rate limit
            continue
        if r["foreign_landing_url"] in seen or min(r.get("width") or 0, r.get("height") or 0) < 300:
            continue
        licence = f"{OV_LICENCE[r['license']]} {r['license_version'] or ''}".strip()
        local = out_dir / f"{len(doc['candidates']):02d}.jpg"
        try:
            local.write_bytes(get(r["url"], pause=0.5))
        except Exception:  # a host that will not serve the file: the next one
            continue
        doc["candidates"].append({"file": f"{r['title']} ({r['source']})", "page": r["foreign_landing_url"],
                                  "licence": licence, "author": (r.get("creator") or "")[:200], "photo": local.name})
    doc["openverse"] = True
    cf.write_text(json.dumps(doc, indent=1))
    return doc["candidates"]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("step", choices=["articles", "fetch", "segment", "pick", "review"])
    ap.add_argument("--breed", nargs="*")
    ap.add_argument("--openverse", action="store_true",
                    help="fetch: photographs from Openverse too, for every breed already fetched (or those named)")
    ap.add_argument("--more", action="store_true",
                    help="fetch: more photographs from each breed's Commons category, for the breeds without a side "
                         "view in dog_side_profiles.json (or those named)")
    a = ap.parse_args()
    todo = [b for b in breeds() if not a.breed or b["id"] in a.breed]
    if a.step == "articles":
        for bid, t in articles(todo).items():
            print(f"{bid:28s} -> {t}", flush=True)
    elif a.step == "fetch":
        if a.openverse and a.more:      # more of Openverse, for the breeds still without a side view
            token = openverse_token()
            have = json.loads(PROFILES.read_text())["breeds"] if PROFILES.exists() else {}
            for b in todo:
                cf = PHOTOS / b["id"] / "candidates.json"
                if b["id"] in have and not a.breed or not cf.exists():
                    continue
                asked = json.loads(cf.read_text()).get("openverse_queries", [])
                for query in (f"{b['label']} dog show", f"{b['label']} dog"):   # a show stacks the dog side-on
                    if query in asked:
                        continue
                    try:
                        print(f"{b['id']:28s} {len(openverse(b, token, 1, query)):3d} photos (Openverse: {query})", flush=True)
                    except urllib.error.HTTPError as e:
                        print(f"{b['id']:28s} Openverse said {e.code} to {query!r}")
                        continue
                    doc = json.loads(cf.read_text())
                    doc["openverse_queries"] = [*doc.get("openverse_queries", []), query]
                    cf.write_text(json.dumps(doc, indent=1))
            return
        if a.openverse:
            token = openverse_token()
            for b in todo:
                if not a.breed and not (PHOTOS / b["id"] / "candidates.json").exists():
                    continue                    # fetch has not reached it: they would write over each other
                if json.loads((PHOTOS / b["id"] / "candidates.json").read_text() or "{}").get("openverse") \
                        if (PHOTOS / b["id"] / "candidates.json").exists() else False:
                    continue
                try:
                    print(f"{b['id']:28s} {len(openverse(b, token)):3d} photos (with Openverse)", flush=True)
                except urllib.error.HTTPError as e:
                    print(f"{b['id']:28s} Openverse said {e.code}: {'the day' + chr(39) + 's searches are spent' if e.code == 429 else e.reason}")
                    if e.code == 429:
                        break
            return
        if a.more and not a.breed:
            have = json.loads(PROFILES.read_text())["breeds"] if PROFILES.exists() else {}
            todo = [b for b in todo if b["id"] not in have]
        titles = articles(todo)
        for b in todo:
            done = (PHOTOS / b["id"] / "candidates.json").exists()
            if a.more and not done or not a.more and done and not a.breed:
                continue
            try:
                c = fetch(b, titles[b["id"]].removesuffix(" (searched)"), more=a.more)
                print(f"{b['id']:28s} {len(c):3d} photos", flush=True)
            except Exception as e:  # one breed's failure is reported, not fatal
                print(f"{b['id']:28s} FAILED {e}", flush=True)
    elif a.step == "segment":
        from_ = os.environ.get("PETPOP_GENAI", str(Path.home() / "petpop-genai"))
        python = os.environ.get("PETPOP_TORCH_PYTHON") or f"{from_}/venvs/shape/bin/python"
        env = os.environ | {"HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1"}
        sys.exit(subprocess.call([python, str(Path(__file__).with_name("segment_dogs.py")), str(PHOTOS), str(MASKS),
                                  *[b["id"] for b in todo]], env=env))
    elif a.step == "pick":
        from profile_trace import pick_all
        pick_all(todo)
    else:
        from profile_trace import review
        review(todo)


if __name__ == "__main__":
    main()
