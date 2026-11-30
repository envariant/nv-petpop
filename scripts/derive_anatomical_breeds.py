#!/usr/bin/env python3
"""The breed database with anatomy-first part prompts (decision 141), derived from the pebble one.

    python scripts/derive_anatomical_breeds.py [--src data/breeds/dog_pebbles_simple.json] [--out data/breeds/dog_breeds_anatomical.json]

The pebble prompts told the image generators to build each part from an exact count of numbered pebbles ("made of
exactly five ... pebble forms ... 2-3. two ear pebbles ..."), which let the pebble scheme dictate the form at the
expense of breed recognisability and anatomy. This keeps everything breed-specific those prompts carry (proportions,
topline, ear set, coat features, tail carriage, colours) and rewrites each prompt around the breed's real anatomy, in
the same smooth, matte, simplified designer-toy finish. What the pipeline needs stays: one part per image, the left
legs, the front to the left, a base to stand on, a root where the tail joins, empty eye sockets for the eye inserts,
a plain white background. `pebble_counts` is dropped; `part_types` (the shared library's variants, decision 130),
`preset` and `surface` are kept as they are. Every prompt must match the pebble templates; anything else stops the
script rather than slipping through unconverted.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STYLE = "Smooth, matte, simplified designer-toy style: softly stylised, but true to the breed's real anatomy and proportions."
STYLE_NOTE = ("anatomy first: each part shaped as the breed's real anatomy, simplified into smooth, softly rounded forms "
              "with matte flat colours (designer-toy finish); no pebble counts")

# The pebble prompts' head features (every phrasing the database uses), as the anatomy they stand for.
HEAD_FEATURES = {
    "two ear pebbles hanging close to the cheeks, softly rounded": "drop ears hanging close to the cheeks, soft and rounded at the tips",
    "one rounded topknot pebble crowning the skull": "a rounded topknot of coat crowning the skull",
    "one broad ruff pebble, softly scalloped, framing the face behind the cheeks": "a full ruff of coat framing the face behind the cheeks, its edge softly scalloped",
    "two plump cheek pebbles pressed against the sides of the face": "full, rounded cheeks",
    "two small ear pebbles folded forward and down close to the skull": "small ears folded forward and down close to the skull",
    "one wide, gently bent brow pebble across the forehead, forming the brow fold": "a soft fold of skin across the forehead, above the eyes",
    "two small ear pebbles, each a short upright triangle with a firm point": "small, pricked triangular ears with firm points",
    "one brow pebble bent across both eyes like bushy eyebrows": "bushy eyebrows over both eyes",
    "two heavy jowl pebbles hanging on either side of the snout": "heavy jowls hanging on either side of the muzzle",
    "one squared muzzle-pad pebble fused to the front of the snout": "a squared, well-padded front to the muzzle",
    "one squared beard pebble hanging beneath the snout": "a squared beard beneath the muzzle",
    "two ear pebbles standing upright, each bent forward near the tip so the point folds over": "semi-erect ears whose tips fold forward",
    "two long ear pebbles, each elongated and gently bent to hang close to the cheeks, rounded at the tips, slightly flared and softly scalloped along their lower edges":
        "long ears hanging close to the cheeks, rounded at the tips, slightly flared, with softly scalloped feathering along their lower edges",
    "two tall ear pebbles, each elongated upward and tapered to a firm point, set wide apart on the crown": "tall, erect ears tapering to firm points, set wide apart on the crown",
    "two small ear pebbles bent back and folded against the skull": "small rose ears folded back against the skull",
    "two long ear pebbles, each elongated and gently bent to hang close to the cheeks, rounded at the tips": "long ears hanging close to the cheeks, rounded at the tips",
    "one soft fall pebble hanging over the brow": "a soft fall of coat hanging over the brow",
    "two tall ear pebbles, each elongated upward and tapered to a softly rounded tip, set wide apart on the crown": "tall, erect ears with softly rounded tips, set wide apart on the crown",
    "two upright ear pebbles, each tapered to a firm point": "upright, pointed ears",
    "two small ear pebbles, each a short upright triangle with a softly rounded tip": "small, pricked triangular ears with softly rounded tips",
    "two very large ear pebbles flaring outward like butterfly wings, their edges softly scalloped": "very large, upright ears flaring outward like butterfly wings, fringed along their edges",
    "two large, broad bat-ear pebbles standing upright, rounded at the tips and wide at the base": "large, upright bat ears, wide at the base and rounded at the tips",
    "one long, swept-back crest pebble flowing from the top of the skull": "a long, swept-back crest of hair flowing from the top of the skull",
    "one broad mane pebble framing the whole face": "a broad mane framing the whole face",
}


def need(m: re.Match | None, what: str, breed: str) -> re.Match:
    if not m:
        raise SystemExit(f"{breed}: the {what} does not match the pebble template; convert it by hand")
    return m


def colours(prompt: str, breed: str) -> str:
    return need(re.search(r"Matte, flat colours: .+?\.(?= )", prompt), "colour sentence", breed).group(0)


def head(label: str, prompt: str, breed: str) -> str:
    lines = prompt.split("\n")
    skull = need(re.match(r"^1\. one large pebble forming the head and snout as a single form: (.+);$", lines[1]), "head pebble", breed).group(1)
    skull = re.sub(r"its tip softly rounded and painted (.+?) as the nose", r"ending in a \1 nose", skull)
    skull = skull.replace("the underside gently bent up toward the chin", "with a neat, rounded chin beneath").replace("snout", "muzzle")
    skull = re.sub(r"\b(short|long), muzzle", r"\1 muzzle", skull)  # a stray comma in a few pebble prompts
    features = []
    for line in lines[2:]:
        m = re.match(r"^\d+(?:–\d+)?\. (.+?)[;.]$", line)
        if not m:
            continue
        if m.group(1) not in HEAD_FEATURES:
            raise SystemExit(f"{breed}: no anatomy for the head feature {m.group(1)!r}; add it to HEAD_FEATURES")
        features.append(HEAD_FEATURES[m.group(1)])
    parts = "; ".join(features)
    parts = f"{parts[0].upper()}{parts[1:]}. " if parts else ""
    return (f"The head only of a stylised {label} figurine, recognisable at a glance as a {label}: true to the breed's real "
            f"skull shape, muzzle, ears and proportions, simplified into smooth, softly rounded forms. The skull and muzzle: "
            f"{skull}. {parts}Two shallow, smooth, round eye sockets, one on each side above the muzzle, left empty for eye "
            f"inserts, with no eyeballs. Mouth closed, with no sculpted mouth.\n{colours(prompt, breed)} {STYLE} Looking "
            "straight ahead, symmetric. Plain white background. --no body --no neck --no eyeballs --no open mouth --no fur "
            "texture --no cartoon proportions")


def torso(label: str, prompt: str, breed: str) -> str:
    m = need(re.search(r"a single horizontal lozenge, (.+? from side to side), with .+?\. Along the top runs (.+?); "
                       r"underneath, (.+?); in mass, (.+?)\. Seen from the side", prompt), "torso", breed)
    size, top, under, mass = m.groups()
    return (f"The torso only of a stylised {label} figurine, shaped as a real {label}'s body: {size}. Along the top runs "
            f"{top}; underneath, {under}; in mass, {mass}. A believable chest, shoulders and hindquarters, simplified into "
            "smooth, softly rounded forms with no surface detail. Where the neck, legs and tail will join, the surface "
            f"continues smoothly: no sockets, holes or stumps.\n{colours(prompt, breed)} {STYLE} Held level, three-quarter "
            "view from the front left, symmetric about its long axis. Plain white background. --no head --no neck --no legs "
            "--no tail --no sockets --no holes --no pegs --no fur texture --no visible ribs or muscles")


def fore_leg(label: str, prompt: str, breed: str) -> str:
    m = need(re.search(r"river stone: an? (.+?) tube, (.+?), slightly swollen at the middle, .+?no sharp edges\.( .+?)? "
                       r"It ends in a smooth, rounded paw end\.", prompt), "front leg", breed)
    build, size, extra = m.group(1), m.group(2), (m.group(3) or "")
    return (f"A single left front leg only of a stylised {label} figurine, shaped like a real {label}'s front leg: {build}, "
            f"{size}, straight and upright from the elbow down through a gently sloping pastern to a compact, rounded paw."
            f"{extra} Its top is a smooth, rounded end where it joins the body; the paw is softly flattened underneath so it "
            f"stands. Simplified into smooth forms.\n{colours(prompt, breed)} {STYLE} Three-quarter view from the front "
            "left. Plain white background. --no body --no other legs --no toes --no claws --no paw pads --no fur texture")


def hind_leg(label: str, prompt: str, breed: str) -> str:
    m = need(re.search(r"Seen from the side it is an? (.*?)rounded triangle, (about .+?), standing on one corner: .+? so it "
                       r"stands\. Its lower corner sits (.+?) the top(?:, giving the leg (.+?))?\. From the front .+?no sharp "
                       r"edges\.( .+?)? It ends in a smooth, rounded paw end\.", prompt), "hind leg", breed)
    shape, size, where, lean, extra = m.group(1).strip(" ,"), m.group(2), m.group(3), m.group(4), m.group(5) or ""
    build = f", {shape.replace(', ', ' and ')}" if shape else ""
    extra = extra.replace("Its lower corner is", "Its paw end is")
    angle = f", giving the leg {lean}" if lean else ""
    return (f"A single left hind leg only of a stylised {label} figurine, shaped like a real {label}'s hind leg{build}: a "
            f"full, rounded thigh narrowing through the hock to a compact, rounded paw, {size}; the paw sits {where} the "
            f"hip{angle}.{extra} Its top is a broad, full end where it meets the body; the paw is softly flattened underneath "
            f"so it stands. Simplified into smooth forms. Seen with the front of the animal to the left.\n"
            f"{colours(prompt, breed)} {STYLE} Three-quarter view from the front left. Plain white background. --no body "
            "--no other legs --no toes --no claws --no paw pads --no fur texture")


def hind_leg_sitting(label: str, prompt: str, breed: str) -> str:
    need(re.search(r"for a seated pose, made of exactly one .+?lying on one face", prompt), "sitting leg", breed)
    return (f"A single left hind leg only of a stylised {label} figurine, folded for a seated pose as a real {label}'s hind "
            "leg folds: the full, rounded thigh resting on the ground, the hock tucked beneath it and the hind paw lying "
            "forward along the ground. Its broad, full rear side is where it meets the body. Simplified into smooth forms. "
            f"Seen with the front of the animal to the left.\n{colours(prompt, breed)} {STYLE} Three-quarter view from the "
            "front left. Plain white background. --no body --no other legs --no toes --no claws --no paw pads --no fur texture")


def tail(label: str, prompt: str, breed: str) -> str:
    desc = need(re.search(r"river stone: (.+?), its root ending in a smooth rounded dome where it joins the body\.", prompt),
                "tail", breed).group(1)
    return (f"The tail only of a stylised {label} figurine, the breed's own tail as a real {label} carries it: {desc}, its "
            "root ending in a smooth, rounded end where it joins the body. Seen with the front of the animal to the left.\n"
            f"{colours(prompt, breed)} {STYLE} Three-quarter view from the front left. Plain white background. --no body "
            "--no legs --no fur texture")


CONVERT = {"head": head, "torso": torso, "fore_leg": fore_leg, "hind_leg": hind_leg, "hind_leg_sitting": hind_leg_sitting, "tail": tail}


def derive(src: dict) -> dict:
    breeds = []
    for b in src["breeds"]:
        nb = {k: v for k, v in b.items() if k not in ("pebble_counts", "prompts")}
        nb["prompts"] = {}
        for part, prompt in (b.get("prompts") or {}).items():
            if part not in CONVERT:
                raise SystemExit(f"{b['id']}: no anatomy template for the {part} prompt")
            nb["prompts"][part] = CONVERT[part](b["label"], prompt, b["id"])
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
    out = derive(json.loads(a.src.read_text()))
    a.out.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    n = sum(len(b["prompts"]) for b in out["breeds"])
    print(f"{a.out}: {len(out['breeds'])} breeds, {n} prompts rewritten")


if __name__ == "__main__":
    main()
