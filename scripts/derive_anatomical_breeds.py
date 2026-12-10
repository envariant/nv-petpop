#!/usr/bin/env python3
"""The breed database with the anatomical part prompts (decisions 141, 142), derived from the pebble one.

    python scripts/derive_anatomical_breeds.py [--src data/breeds/dog_pebbles_simple.json] [--out data/breeds/dog_breeds_anatomical.json]

The pebble prompts told the image generators to build each part from an exact count of numbered pebbles ("made of
exactly five ... pebble forms ... 2-3. two ear pebbles ..."), which let the pebble scheme dictate the form at the
expense of breed recognisability. The anatomical prompts follow the schema of Nishant's Cane Corso head (2026-11-30):

    The head only of a stylised Cane Corso figurine, built from a few smooth, slightly rotund triangular pebble forms
    fused together with soft joins: a broad rounded triangular skull, a short, broad rounded triangular muzzle, and small
    rounded triangular drop ears folded close to the skull. A broad, square skull. Soft, convex, minimal designer-toy
    style. A small rounded triangular nose. Smooth face with no sculpted eyes or mouth. Looking straight ahead,
    symmetric. Plain white background. --no body --no neck

that is: a few rounded triangular forms named for the anatomy they make (no counts, no numbered list), one sentence on
what makes the breed recognisable, the style, the view, a short negative list, and no colours (the breed's texture
paints it). Heads keep the eye sockets for the eye inserts. The forms come from the breed's preset (skull, muzzle)
and the pebble prompts (ears, coat features such as topknots, ruffs and beards; skin details such as jowls and brow
folds are left out); the head sentence is data/breeds/dog_head_notes.json, written per breed; the other parts' come
from the pebble prompts' proportions, topline and carriage. What the pipeline needs stays: one part per image, the left
legs, the front to the left, a base to stand on, a root where the tail joins. `pebble_counts` is dropped; `part_types`
(the shared library's variants, decision 130), `preset` and `surface` are kept as they are. Every prompt must match the
pebble templates; anything else stops the script rather than slipping through unconverted.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STYLE = "Soft, convex, minimal designer-toy style."
FORMS = "built from a few smooth, slightly rotund triangular pebble forms fused together with soft joins"
STYLE_NOTE = ("anatomical: each part built from a few smooth, slightly rotund triangular pebble forms fused with soft joins, "
              "shaped to the breed's anatomy, one sentence on what makes the breed recognisable; no counts, no colours")

# Coat features that shape a breed's head, as forms of their own. Skin details (cheeks, jowls, brow folds, muzzle pads)
# are left out: few forms read better (Nishant's Cane Corso, 2026-11-30).
HEAD_EXTRAS = {
    "one rounded topknot pebble crowning the skull": "a rounded triangular topknot crowning the skull",
    "one broad ruff pebble, softly scalloped, framing the face behind the cheeks": "a broad, softly scalloped ruff framing the face",
    "one squared beard pebble hanging beneath the snout": "a squared rounded triangular beard beneath the muzzle",
    "one brow pebble bent across both eyes like bushy eyebrows": "a brow bent across both eyes like bushy eyebrows",
    "one soft fall pebble hanging over the brow": "a soft fall of coat hanging over the brow",
    "one broad mane pebble framing the whole face": "a broad mane framing the whole face",
    "one long, swept-back crest pebble flowing from the top of the skull": "a long, swept-back crest flowing from the top of the skull",
}
SKIN = ("two plump cheek pebbles pressed against the sides of the face", "two heavy jowl pebbles hanging on either side of the snout",
        "one wide, gently bent brow pebble across the forehead, forming the brow fold", "one squared muzzle-pad pebble fused to the front of the snout")
# Every ear the pebble prompts describe, as rounded triangular ears.
HEAD_EARS = {
    "two ear pebbles hanging close to the cheeks, softly rounded": "soft rounded triangular drop ears hanging close to the cheeks",
    "two small ear pebbles folded forward and down close to the skull": "small rounded triangular drop ears folded close to the skull",
    "two small ear pebbles, each a short upright triangle with a firm point": "small, pointed triangular ears standing upright",
    "two ear pebbles standing upright, each bent forward near the tip so the point folds over": "rounded triangular ears standing upright, their tips folding forward",
    "two long ear pebbles, each elongated and gently bent to hang close to the cheeks, rounded at the tips, slightly flared and softly scalloped along their lower edges":
        "long rounded triangular ears hanging close to the cheeks, softly scalloped along their lower edges",
    "two tall ear pebbles, each elongated upward and tapered to a firm point, set wide apart on the crown": "tall, pointed triangular ears standing upright, set wide apart",
    "two small ear pebbles bent back and folded against the skull": "small rounded triangular rose ears folded back against the skull",
    "two long ear pebbles, each elongated and gently bent to hang close to the cheeks, rounded at the tips": "long rounded triangular ears hanging close to the cheeks",
    "two tall ear pebbles, each elongated upward and tapered to a softly rounded tip, set wide apart on the crown": "tall rounded triangular ears standing upright, set wide apart",
    "two upright ear pebbles, each tapered to a firm point": "pointed triangular ears standing upright",
    "two small ear pebbles, each a short upright triangle with a softly rounded tip": "small rounded triangular ears standing upright",
    "two very large ear pebbles flaring outward like butterfly wings, their edges softly scalloped":
        "very large rounded triangular ears flaring outward like butterfly wings, their edges softly scalloped",
    "two large, broad bat-ear pebbles standing upright, rounded at the tips and wide at the base": "large, broad rounded triangular bat ears standing upright",
}
NOTES = ROOT / "data/breeds/dog_head_notes.json"


def need(m: re.Match | None, what: str, breed: str) -> re.Match:
    if not m:
        raise SystemExit(f"{breed}: the {what} does not match the pebble template; convert it by hand")
    return m


def listed(forms: list[str]) -> str:
    return forms[0] if len(forms) == 1 else ", ".join(forms[:-1]) + ", and " + forms[-1]


def cap(s: str) -> str:
    return s[0].upper() + s[1:]


def head(b: dict, prompt: str, notes: dict) -> str:
    """As Nishant's Cane Corso: skull, muzzle, coat features and ears as rounded triangular forms; the breed's note; a
    small nose; eye sockets for the inserts (decision 141). A breed's entry under `forms` in the notes file replaces
    its ear form (`ears`) or its coat-feature forms (`extras`), for what the pebble prompts miss (decision 144)."""
    label, breed, pre = b["label"], b["id"], b["preset"]["head"]
    brachy = pre.get("brachycephalic")
    skull = "domed " if brachy else {"wide": "broad ", "narrow": "narrow "}.get(pre.get("muzzle_width"), "")
    muzzle = "very short, flat, broad" if brachy else ", ".join(x for x in (
        {"short": "short", "medium": "medium-length", "long": "long"}[pre["muzzle_length"]],
        {"wide": "broad", "narrow": "narrow"}.get(pre.get("muzzle_width"))) if x)
    extras, ears = [], []
    for line in prompt.split("\n")[2:]:
        m = re.match(r"^\d+(?:–\d+)?\. (.+?)[;.]$", line)
        if not m:
            continue
        item = m.group(1)
        if item in HEAD_EARS:
            ears.append(HEAD_EARS[item])
        elif item in HEAD_EXTRAS:
            extras.append(HEAD_EXTRAS[item])
        elif item not in SKIN:
            raise SystemExit(f"{breed}: no form for the head feature {item!r}; add it to HEAD_EXTRAS, HEAD_EARS or SKIN")
    if len(ears) != 1:
        raise SystemExit(f"{breed}: expected one ear description, found {len(ears)}")
    if breed not in notes["notes"]:
        raise SystemExit(f"{breed}: no head note in {NOTES.relative_to(ROOT)}")
    own = (notes.get("forms") or {}).get(breed) or {}
    if set(own) - {"ears", "extras"}:
        raise SystemExit(f"{breed}: forms in {NOTES.relative_to(ROOT)} may set only ears and extras")
    ear = own.get("ears", ears[0])
    extras = own.get("extras", extras)
    forms = [f"a {skull}rounded triangular skull", f"a {muzzle} rounded triangular muzzle", *extras, ear]
    return (f"The head only of a stylised {label} figurine, {FORMS}: {listed(forms)}. {notes['notes'][breed]} {STYLE} A small "
            "rounded triangular nose. Smooth face with two shallow, round eye sockets, one on each side above the muzzle, "
            "left empty for eye inserts, and no sculpted mouth. Looking straight ahead, symmetric. Plain white background. "
            "--no body --no neck --no eyeballs")


def torso(b: dict, prompt: str, notes: dict) -> str:
    m = need(re.search(r"a single horizontal lozenge, (.+? from side to side), with .+?\. Along the top runs (.+?); "
                       r"underneath, (.+?); in mass, (.+?)\. Seen from the side", prompt), "torso", b["id"])
    size, top, under, mass = m.groups()
    return (f"The torso only of a stylised {b['label']} figurine, {FORMS}: a deep rounded triangular chest, a rounded "
            f"triangular middle, and full rounded triangular hindquarters. {cap(size)}, with {top} along the top and "
            f"{under} underneath; in mass, {mass}. {STYLE} A smooth surface where the neck, legs and tail will join, with no "
            "sockets or holes. Held level, three-quarter view from the front left, symmetric about its long axis. Plain "
            "white background. --no head --no neck --no legs --no tail")


def fore_leg(b: dict, prompt: str, notes: dict) -> str:
    m = need(re.search(r"river stone: an? (.+?) tube, (.+?), slightly swollen at the middle, .+?no sharp edges\.( .+?)? "
                       r"It ends in a smooth, rounded paw end\.", prompt), "front leg", b["id"])
    build, size, extra = m.group(1), m.group(2), (m.group(3) or "")
    return (f"A single left front leg only of a stylised {b['label']} figurine, {FORMS}: a {build} rounded triangular "
            f"upper leg, a straight rounded triangular lower leg, and a small rounded triangular paw. {cap(size)}, standing "
            f"straight and upright.{extra} {STYLE} A smooth, rounded top where it joins the body; the paw softly flattened "
            "underneath so it stands. Three-quarter view from the front left. Plain white background. --no body --no other "
            "legs --no toes --no claws")


def hind_leg(b: dict, prompt: str, notes: dict) -> str:
    m = need(re.search(r"Seen from the side it is an? (.*?)rounded triangle, (about .+?), standing on one corner: .+? so it "
                       r"stands\. Its lower corner sits (.+?) the top(?:, giving the leg (.+?))?\. From the front .+?no sharp "
                       r"edges\.( .+?)? It ends in a smooth, rounded paw end\.", prompt), "hind leg", b["id"])
    shape, size, where, lean, extra = m.group(1).strip(" ,"), m.group(2), m.group(3), m.group(4), m.group(5) or ""
    extra = extra.replace("Its lower corner is", "Its paw end is")
    angle = f", giving the leg {lean}" if lean else ""
    return (f"A single left hind leg only of a stylised {b['label']} figurine, {FORMS}: a full rounded triangular thigh, a "
            f"rounded triangular lower leg angled at the hock, and a small rounded triangular paw. "
            f"{cap(f'{shape}, {size}' if shape else size)}; the paw sits {where} the hip{angle}.{extra} {STYLE} A broad, "
            "full top where it meets the body; the paw softly flattened underneath so it stands. Seen with the front of the "
            "animal to the left, three-quarter view from the front left. Plain white background. --no body --no other legs "
            "--no toes --no claws")


def hind_leg_sitting(b: dict, prompt: str, notes: dict) -> str:
    need(re.search(r"for a seated pose, made of exactly one .+?lying on one face", prompt), "sitting leg", b["id"])
    return (f"A single left hind leg only of a stylised {b['label']} figurine, folded for a seated pose, {FORMS}: a full "
            "rounded triangular thigh resting on the ground, a rounded triangular lower leg tucked beneath it, and a small "
            f"rounded triangular paw lying forward along the ground. Its broad, full rear side is where it meets the body. "
            f"{STYLE} Seen with the front of the animal to the left, three-quarter view from the front left. Plain white "
            "background. --no body --no other legs --no toes --no claws")


def tail(b: dict, prompt: str, notes: dict) -> str:
    desc = need(re.search(r"river stone: (.+?), its root ending in a smooth rounded dome where it joins the body\.", prompt),
                "tail", b["id"]).group(1)
    return (f"The tail only of a stylised {b['label']} figurine, built from one or two smooth, slightly rotund triangular "
            f"pebble forms fused together with soft joins: {desc}. Its root is a smooth, rounded end where it joins the body. "
            f"{STYLE} Seen with the front of the animal to the left, three-quarter view from the front left. Plain white "
            "background. --no body --no legs")


CONVERT = {"head": head, "torso": torso, "fore_leg": fore_leg, "hind_leg": hind_leg, "hind_leg_sitting": hind_leg_sitting, "tail": tail}


def derive(src: dict, notes: dict) -> dict:
    breeds = []
    for b in src["breeds"]:
        nb = {k: v for k, v in b.items() if k not in ("pebble_counts", "prompts")}
        nb["prompts"] = {}
        for part, prompt in (b.get("prompts") or {}).items():
            if part not in CONVERT:
                raise SystemExit(f"{b['id']}: no anatomy template for the {part} prompt")
            nb["prompts"][part] = CONVERT[part](b, prompt, notes)
        # keep the original key order: prompts where it was
        breeds.append({k: nb[k] for k in [*[k for k in b if k != "pebble_counts"]] if k in nb})
    out = {k: v for k, v in src.items() if k != "breeds"}
    out["style"] = STYLE_NOTE
    out["derived_from"] = "dog_pebbles_simple.json (scripts/derive_anatomical_breeds.py, decision 141)"
    out["breeds"] = breeds
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--src", type=Path, default=ROOT / "data/breeds/dog_pebbles_simple.json")
    ap.add_argument("--out", type=Path, default=ROOT / "data/breeds/dog_breeds_anatomical.json")
    a = ap.parse_args()
    out = derive(json.loads(a.src.read_text()), json.loads(NOTES.read_text()))
    a.out.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    n = sum(len(b["prompts"]) for b in out["breeds"])
    print(f"{a.out}: {len(out['breeds'])} breeds, {n} prompts rewritten")


if __name__ == "__main__":
    main()
