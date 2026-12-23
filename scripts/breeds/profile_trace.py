"""Picks each breed's best side-view photograph and traces it; side_profiles.py pick and review call this.

A candidate is a side view when Florence-2's caption does not say the dog lies, sits, runs, carries something or is
a puppy (or the picture an artwork), OWLv2 saw one dog, SAM cut it out cleanly, none of it touches the frame, it is
wider than tall, its legs stand apart at the ground with a gap under the belly, and its head is at one end; a
caption that says it stands counts for it. The best scores most on those;
side_profile_sources.json may name another ("photo": "NN") or turn one away ("skip": ["NN", ...]).
The outline faces right, the ground at y = 0, in cm: the back (the top line midway between the rump and the head)
stands at the breed standard's height at the withers.
"""
from __future__ import annotations

import json
import math
import re
from collections import Counter

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from skimage.measure import approximate_polygon, find_contours

from side_profiles import MASKS, PHOTOS, PROFILES, REPO, WORK, breeds, sources

SCALE = REPO / "data/breeds/dog_head_scale.json"


def load(bid: str, nn: str):
    meta = json.loads((MASKS / bid / f"{nn}.json").read_text())
    png = MASKS / bid / f"{nn}.png"
    return meta, (np.asarray(Image.open(png)) > 127 if png.exists() else None)


ARTWORK = re.compile(r"painting|engraving|etching|drawing|illustr|lithograph|poster|propaganda|cartoon|sketch|"
                     r"stamp|coin|statue|sculpture|skull|skeleton|muster|hunde-buch|schwein|plate \d|woodcut|"
                     r"\bafter\b|\bby\b.*\b1[5-8]\d\d\b", re.I)
LIFE = re.compile(r"\(\s*1[5-9]\d\d\s*[-–]\s*1[5-9]\d\d\s*\)")


# What Florence-2's caption says the dog is doing, or what the picture is, that rules it out as a standing side view.
NOT_STANDING = re.compile(r"\b(lying|laying|lies|lays|lain|sitting|sits|seated|sleep\w*|resting|crouch\w*|wheel\w*|"
                          r"in (its|his|her) mouth|holding|carrying|puppy|puppies|jumping|running|leaping|swimming|"
                          r"playing|two dogs|three dogs|several dogs|dogs|painting|drawing|illustration|sketch|"
                          r"engraving|cartoon|statue|figurine|stuffed|toy dog|ornament|card|postcard|print|framed|"
                          r"frame|museum|bus|sniff\w*|smelling|grazing|bowing|stretching|"
                          r"on top of (a|the) (car|truck|vehicle|roof)|wearing a (coat|jacket|sweater|vest|shirt|"
                          r"costume|raincoat|life jacket|dress))\b", re.I)


def shared_files() -> Counter:
    """How many breeds' candidates each file is among: a file on many articles is a template's, of some other dog."""
    n = Counter()
    for f in PHOTOS.glob("*/candidates.json"):
        n.update({c["file"] for c in json.loads(f.read_text())["candidates"]})
    return n


def not_this_breed(cand: dict, b: dict, shared: Counter) -> str | None:
    words = [w for w in re.split(r"\W+", b["label"].lower()) if len(w) > 3]
    if shared[cand["file"]] >= 3 and not any(w in cand["file"].lower() for w in words):
        return "on many breeds' articles: another breed"
    if ARTWORK.search(cand["file"]) or LIFE.search(cand["author"]):
        return "an artwork, not a photograph"
    return None


# Names Florence-2 gives in its captions beyond the breeds' own labels, and other names for those breeds.
OTHER_NAMES = ["tibetan mastiff", "borzoi", "saluki", "afghan hound", "english mastiff", "american bulldog",
               "pit bull", "labrador", "husky", "doberman", "collie", "dachshund"]
ALIASES = {"labrador": ["labrador"], "husky": ["husky"], "bulldog": ["bulldog"], "doberman": ["doberman"],
           "pitbull": ["pit bull"], "rough_collie": ["collie"], "mastiff": ["english mastiff"]}


def names(b: dict) -> list[str]:
    return [re.sub(r"\s*\(.*\)", "", b["label"]).lower(), *ALIASES.get(b["id"], [])]


def named_otherwise(caption: str, b: dict, everyone: list[dict]) -> str | None:
    """Another breed the caption names, when it does not name this one: Florence-2 often names the breed it sees."""
    cap, own = caption.lower(), names(b)
    others = {n for o in everyone if o["id"] != b["id"] for n in names(o)} | set(OTHER_NAMES)
    found = sorted((n for n in others if n not in own and not any(n in o for o in own)
                    and re.search(rf"\b{re.escape(n)}\b", cap)), key=len, reverse=True)
    for n in found:
        cap = cap.replace(n, " ")
    if found and not any(re.search(rf"\b{re.escape(o)}\b", cap) for o in own):
        return found[0]
    return None


def monochrome(photo) -> bool:
    im = np.asarray(Image.open(photo).convert("RGB").resize((128, 128)), dtype=float)
    return float((im.max(2) - im.min(2)).mean()) < 12


def judge(meta: dict, mask) -> dict:
    """The candidate's measures and score; "why" names the first reason it is not a side view."""
    if mask is None or not meta.get("dog"):
        return {"why": "no dog found", "score": -1}
    said = NOT_STANDING.search(meta.get("caption", ""))
    if said:
        return {"why": f"described as {said.group(0).lower()}", "score": -1}
    if meta.get("other_dogs"):
        return {"why": "more than one dog", "score": -1}
    if meta.get("sam_iou", 0) < 0.8:
        return {"why": "unclear cut-out", "score": -1}
    keep = largest(mask)
    ys, xs = np.nonzero(keep)
    h, w = keep.shape
    x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
    if x0 <= 2 or y0 <= 2 or x1 >= w - 3 or y1 >= h - 3:
        return {"why": "cut off by the frame", "score": -1}
    bw, bh = x1 - x0 + 1, y1 - y0 + 1
    if bw < 200:
        return {"why": "too small in the photo", "score": -1}
    aspect = bw / bh
    band = keep[y1 - max(2, int(bh * 0.1)): y1 + 1, x0: x1 + 1].any(0)
    runs = legs(band, gap=max(2, int(bw * 0.02)))
    head = meta.get("head")
    end = None
    if head:
        t = ((head["box"][0] + head["box"][2]) / 2 - x0) / bw
        end = "right" if t > 0.62 else "left" if t < 0.38 else None
    m = {"aspect": round(aspect, 2), "legs": runs, "head_end": end, "px": int(bw)}
    if aspect < 0.95:
        return m | {"why": "not side-on (narrower than tall)", "score": -1}
    if runs < 2:
        return m | {"why": "legs not apart", "score": -1}
    if head and end is None:
        return m | {"why": "facing the camera (head in the middle)", "score": -1}
    under = keep[y1 - max(2, int(bh * 0.15)): y1 + 1, x0 + int(bw * 0.4): x0 + int(bw * 0.6) + 1]
    m["under_belly_clear"] = round(1 - float(under.mean()), 2)
    if m["under_belly_clear"] < 0.6:
        return m | {"why": "not standing (no gap under the belly)", "score": -1}
    score = min(aspect, 1.6) + 0.4 * (end is not None) + 0.4 * ("standing" in meta.get("caption", "").lower()) + 0.2 * min(runs, 4) / 4 + 0.2 * min(bw / 600, 1)
    return m | {"why": None, "score": round(score, 3)}


def largest(mask: np.ndarray) -> np.ndarray:
    from scipy.ndimage import label
    lab, n = label(mask)
    if n <= 1:
        return mask
    sizes = np.bincount(lab.ravel())[1:]
    return lab == (1 + int(sizes.argmax()))


def legs(band: np.ndarray, gap: int) -> int:
    """Runs of filled columns, a gap narrower than `gap` closed."""
    runs, last, inside = 0, -10**9, False
    for i, v in enumerate(band):
        if v:
            if not inside and i - last > gap:
                runs += 1
            inside, last = True, i
        else:
            inside = False
    return runs


def trace(bid: str, nn: str, height_cm: float) -> dict:
    meta, mask = load(bid, nn)
    keep = largest(mask)
    ys, xs = np.nonzero(keep)
    x0, x1, y1 = xs.min(), xs.max(), ys.max()
    head = meta.get("head")
    if head and head["score"] < 0.15:
        head = None                    # too doubtful to say which way the dog faces, or where its head is
    if head:
        flip = (head["box"][0] + head["box"][2]) / 2 < (x0 + x1) / 2
    else:                              # the head, neck and chest end holds more of the dog (33 of 35 agree)
        mid = (x0 + x1) // 2
        flip = keep[:, x0:mid].sum() > keep[:, mid:x1 + 1].sum()
    if flip:
        keep = keep[:, ::-1]
        W = keep.shape[1]
        x0, x1 = W - 1 - x1, W - 1 - x0
        hb = [W - head["box"][2], head["box"][1], W - head["box"][0], head["box"][3]] if head else None
    else:
        hb = head["box"] if head else None
    front = hb[0] if hb else x1 - 0.25 * (x1 - x0)            # the head's back edge, or a quarter in from the front
    a, b = int(x0 + 0.35 * (front - x0)), int(x0 + 0.75 * (front - x0))
    tops = [np.argmax(keep[:, c]) for c in range(a, b + 1) if keep[:, c].any()]
    back_px = y1 - float(np.median(tops))
    k = height_cm / back_px
    c = max(find_contours(np.pad(keep, 1).astype(float), 0.5), key=len)
    c = approximate_polygon(c, tolerance=max(1.0, 0.004 * back_px))
    pts = [[round(float((col - 1 - x0) * k), 1), round(float((y1 - (row - 1)) * k), 1)] for row, col in c]
    out = {"outline": pts, "flipped": bool(flip)}
    if hb:
        out["head_box"] = [round((hb[0] - x0) * k, 1), round((y1 - hb[3]) * k, 1),
                           round((hb[2] - x0) * k, 1), round((y1 - hb[1]) * k, 1)]
    return out


def pick_all(todo: list[dict]) -> None:
    scale = json.loads(SCALE.read_text())["breeds"]
    src, shared = sources(), shared_files()
    everyone = breeds()
    doc = json.loads(PROFILES.read_text()) if PROFILES.exists() else {
        "version": "side-profiles-1",
        "about": "Side-view silhouettes traced from freely licensed photographs (scripts/breeds/side_profiles.py): "
                 "facing right, ground at y = 0, cm, the back at the standard's height at the withers. Each is "
                 "derived from the photograph named, under its licence; credit its author.",
        "breeds": {}}
    for b in todo:
        bid = b["id"]
        cfile = PHOTOS / bid / "candidates.json"
        if not cfile.exists():
            print(f"{bid:28s} no photographs fetched")
            continue
        cands = json.loads(cfile.read_text())
        s = src.get(bid, {})
        judged = []
        for i, c in enumerate(cands["candidates"]):
            nn = c["photo"][:-4]
            if nn in s.get("skip", []) or not (MASKS / bid / f"{nn}.json").exists():
                continue
            why = not_this_breed(c, b, shared)
            j = {"why": why, "score": -1} if why else judge(*load(bid, nn))
            if j["score"] > 0 and monochrome(PHOTOS / bid / c["photo"]):
                j |= {"score": round(j["score"] - 0.5, 3), "monochrome": True}
            other = j["score"] > 0 and named_otherwise(load(bid, nn)[0].get("caption", ""), b, everyone)
            if other:
                j |= {"score": round(j["score"] - 0.6, 3), "named": other}
            judged.append((nn, c, j))
        (WORK / "judged").mkdir(parents=True, exist_ok=True)
        (WORK / "judged" / f"{bid}.json").write_text(json.dumps([[nn, j] for nn, _, j in judged], indent=1))
        if s.get("photo"):
            best = next(((nn, c, j) for nn, c, j in judged if nn == s["photo"]), None)
        else:
            ok = [t for t in judged if t[2]["score"] > 0]
            best = max(ok, key=lambda t: t[2]["score"]) if ok else None
        if best is None:
            doc["breeds"].pop(bid, None)
            print(f"{bid:28s} NO SIDE VIEW among {len(judged)}")
            continue
        nn, c, j = best
        rec = {"source": {"article": cands["article"], "file": c["file"], "page": c["page"], "author": c["author"],
                          "licence": c["licence"]},
               "photo": nn, "picked": "by hand" if s.get("photo") else "by score", "score": j.get("score"),
               "height_cm": scale[bid]["inputs"]["height_cm"]}
        rec |= trace(bid, nn, rec["height_cm"])
        doc["breeds"][bid] = rec
        print(f"{bid:28s} {nn} score {j.get('score')} of {len(judged)}  {c['licence']}")
    doc["breeds"] = dict(sorted(doc["breeds"].items()))
    text = json.dumps(doc, indent=1, ensure_ascii=False)
    text = re.sub(r"\[\s*(-?[\d.]+),\s*(-?[\d.]+)\s*\]", r"[\1, \2]", text)       # a point to a line
    PROFILES.write_text(text + "\n")


def review(todo: list[dict]) -> None:
    """The picked photographs with their outlines drawn over, six by six, numbered as the sheets are."""
    profiles = json.loads(PROFILES.read_text())["breeds"]
    ids = sorted(json.loads(SCALE.read_text())["breeds"])
    out = WORK / "review"
    out.mkdir(parents=True, exist_ok=True)
    T, L = 300, 34
    font = ImageFont.load_default(size=12)
    tiles = []
    for n, bid in enumerate(ids, 1):
        im = Image.new("RGB", (T, T + L), "white")
        d = ImageDraw.Draw(im)
        p = profiles.get(bid)
        if p:
            ph = Image.open(PHOTOS / bid / f"{p['photo']}.jpg").convert("RGB")
            _, mask = load(bid, p["photo"])
            edge = Image.fromarray(((largest(mask) ^ np.roll(largest(mask), 3, 0)) * 255).astype(np.uint8))
            ph.paste((255, 60, 0), mask=edge)
            ph.thumbnail((T, T))
            im.paste(ph, ((T - ph.width) // 2, (T - ph.height) // 2))
            d.text((4, T + 2), f"{n} {bid}  #{p['photo']} {p['picked']}", fill="black", font=font)
            d.text((4, T + 17), f"{p['source']['licence']}; {p['source']['author'][:38]}", fill="#666", font=font)
        else:
            d.text((4, T + 2), f"{n} {bid}  no side view", fill="#c00", font=font)
        tiles.append(im)
    for s0 in range(0, len(tiles), 36):
        chunk = tiles[s0:s0 + 36]
        sheet = Image.new("RGB", (6 * T, math.ceil(len(chunk) / 6) * (T + L)), "#ddd")
        for i, t in enumerate(chunk):
            sheet.paste(t, ((i % 6) * T, (i // 6) * (T + L)))
        sheet.save(out / f"review-{s0 // 36 + 1}.png")
        print(out / f"review-{s0 // 36 + 1}.png")
