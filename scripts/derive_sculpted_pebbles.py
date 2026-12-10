#!/usr/bin/env python3
"""The pebbles style as one sculpted pebble (decision 143), derived from the pebble breed database.

    python scripts/derive_sculpted_pebbles.py [--src data/breeds/dog_pebbles_simple.json] [--out data/breeds/dog_pebbles_sculpted.json]

The pebble prompts built each head from a counted set of pebbles fused together with visible seams ("made of exactly
five ... pebble forms ... fused together with soft, visible seams ... 2-3. two ear pebbles ..."). Nishant wants the
look of a single sculpted pebble instead, with softly scalloped joins where folds would normally be. This keeps each
prompt's breed-specific shapes, colours, view and style, and rewrites:
- a head as one pebble form whose features (ears, cheeks, brows, topknots, beards, ruffs) flow out of it, each set off
  by a softly scalloped fold where the animal would have one; no counts, no numbered pebbles, no seams;
- the torso, legs and tail (already one pebble each) as "sculpted as a single ... pebble form", the legs with a softly
  scalloped fold at the wrist, the hock or the seated fold;
- `--no extra forms` as `--no seams --no separate pieces`;
- a breed with head forms of its own in data/breeds/dog_head_notes.json (decision 144: the Japanese Chin's feathering,
  the Wire Fox Terrier's brows and beard, the poodles' topknot and coated ears...) gets those forms instead of the
  pebble prompt's ears and coat features, each set off by a softly scalloped fold, as in the anatomical style.
Everything else in the database stays as it is (part_types, preset, surface, pebble_counts for the record). Every prompt
must match the pebble templates; anything else stops the script rather than slipping through unconverted.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NOTES = ROOT / "data/breeds/dog_head_notes.json"  # a breed's own head forms (decision 144), shared with the anatomical style

# Every head feature the pebble prompts use, as a feature of one sculpted pebble with its fold.
FEATURES = {
    "two ear pebbles hanging close to the cheeks, softly rounded":
        "two softly rounded ears hanging close to the cheeks, each meeting the skull in a softly scalloped fold",
    "two small ear pebbles folded forward and down close to the skull":
        "two small ears folded forward and down close to the skull, the folds softly scalloped",
    "two small ear pebbles, each a short upright triangle with a firm point":
        "two small ears, each a short upright triangle with a firm point, rising from the skull in softly scalloped joins",
    "two ear pebbles standing upright, each bent forward near the tip so the point folds over":
        "two upright ears, each bent forward near the tip so the point folds over in a softly scalloped fold",
    "two long ear pebbles, each elongated and gently bent to hang close to the cheeks, rounded at the tips, slightly flared and softly scalloped along their lower edges":
        "two long ears, elongated and gently bent to hang close to the cheeks, rounded at the tips, slightly flared and softly "
        "scalloped along their lower edges, meeting the skull in softly scalloped folds",
    "two tall ear pebbles, each elongated upward and tapered to a firm point, set wide apart on the crown":
        "two tall ears, each elongated upward and tapered to a firm point, set wide apart on the crown and rising from it in "
        "softly scalloped joins",
    "two small ear pebbles bent back and folded against the skull":
        "two small ears bent back and folded against the skull, the folds softly scalloped",
    "two long ear pebbles, each elongated and gently bent to hang close to the cheeks, rounded at the tips":
        "two long ears, elongated and gently bent to hang close to the cheeks, rounded at the tips, meeting the skull in softly "
        "scalloped folds",
    "two tall ear pebbles, each elongated upward and tapered to a softly rounded tip, set wide apart on the crown":
        "two tall ears, each elongated upward and tapered to a softly rounded tip, set wide apart on the crown and rising from "
        "it in softly scalloped joins",
    "two upright ear pebbles, each tapered to a firm point":
        "two upright ears, each tapered to a firm point, rising from the skull in softly scalloped joins",
    "two small ear pebbles, each a short upright triangle with a softly rounded tip":
        "two small ears, each a short upright triangle with a softly rounded tip, rising from the skull in softly scalloped joins",
    "two very large ear pebbles flaring outward like butterfly wings, their edges softly scalloped":
        "two very large ears flaring outward like butterfly wings, their edges softly scalloped, rising from the skull in softly "
        "scalloped joins",
    "two large, broad bat-ear pebbles standing upright, rounded at the tips and wide at the base":
        "two large, broad bat ears standing upright, rounded at the tips and wide at the base, rising from the skull in softly "
        "scalloped joins",
    "two plump cheek pebbles pressed against the sides of the face":
        "full, plump cheeks swelling from the sides of the face, set off by softly scalloped folds",
    "two heavy jowl pebbles hanging on either side of the snout":
        "heavy jowls hanging on either side of the snout, set off by softly scalloped folds",
    "one wide, gently bent brow pebble across the forehead, forming the brow fold":
        "a wide, gently bent brow across the forehead, forming a softly scalloped brow fold",
    "one squared muzzle-pad pebble fused to the front of the snout":
        "a squared muzzle pad on the front of the snout, set off by a softly scalloped fold",
    "one rounded topknot pebble crowning the skull": "a rounded topknot crowning the skull, set off by a softly scalloped fold",
    "one broad ruff pebble, softly scalloped, framing the face behind the cheeks": "a broad, softly scalloped ruff framing the face behind the cheeks",
    "one squared beard pebble hanging beneath the snout": "a squared beard hanging beneath the snout, set off by a softly scalloped fold",
    "one brow pebble bent across both eyes like bushy eyebrows":
        "a brow bent across both eyes like bushy eyebrows, set off by softly scalloped folds",
    "one soft fall pebble hanging over the brow": "a soft fall of coat hanging over the brow, its edge softly scalloped",
    "one broad mane pebble framing the whole face": "a broad mane framing the whole face, set off by a softly scalloped fold",
    "one long, swept-back crest pebble flowing from the top of the skull":
        "a long, swept-back crest flowing from the top of the skull, its edge softly scalloped",
}
SINGLE = "sculpted as a single"
NEGATIVE = ("--no extra forms", "--no seams --no separate pieces")


def need(ok: bool, what: str, breed: str) -> None:
    if not ok:
        raise SystemExit(f"{breed}: the {what} does not match the pebble template; convert it by hand")


def fold(form: str, how: str) -> str:
    """A breed's own head form as a feature of the one pebble: set off by a softly scalloped fold."""
    return form if "scalloped" in form else f"{form}, {how}"


def head(prompt: str, breed: str, own: dict | None = None) -> str:
    """`own`: the breed's head forms from dog_head_notes.json (`ears`, `extras`), replacing the pebble prompt's ear and
    coat features as they do in the anatomical style (decision 144)."""
    lines = prompt.split("\n")
    m = re.match(r"^The head only of a stylised (.+?) figurine, made of exactly \w+ smooth, slightly rotund triangular pebble "
                 r"forms, like polished river stones, fused together with soft, visible seams\. Each pebble is gently bent, "
                 r"rounded, elongated or tapered to shape the breed; there are no other forms:$", lines[0])
    need(bool(m), "head's opening", breed)
    first = re.match(r"^1\. one large pebble forming the head and snout as a single form: (.+);$", lines[1])
    need(bool(first), "head pebble", breed)
    snout = re.sub(r"\b(short|long), snout", r"\1 snout", first.group(1))  # a stray comma in a few pebble prompts
    features = [f"the head and snout, {snout}"]
    ears, others, rest = [], [], []
    for line in lines[2:]:
        f = re.match(r"^\d+(?:–\d+)?\. (.+?)[;.]$", line)
        if f:
            if f.group(1) not in FEATURES:
                raise SystemExit(f"{breed}: no sculpted wording for the head feature {f.group(1)!r}; add it to FEATURES")
            features.append(FEATURES[f.group(1)])
            (ears if ("ear pebble" in f.group(1) or "bat-ear" in f.group(1)) else others).append(FEATURES[f.group(1)])
        else:
            rest.append(line)
    if own:
        ear = [fold(own["ears"], "meeting the skull in softly scalloped folds")] if "ears" in own else ears
        extras = [fold(e, "set off by a softly scalloped fold") for e in own["extras"]] if "extras" in own else others
        features = features[:1] + extras + ear  # coat features first, as in the anatomical style
    need(len(rest) == 2 and "set into the head pebble" in rest[0] and NEGATIVE[0] in rest[1], "head's closing", breed)
    return (f"The head only of a stylised {m.group(1)} figurine, sculpted as a single smooth, slightly rotund triangular pebble "
            "form, like a polished river stone, gently bent, rounded, elongated and tapered to shape the breed. Its features "
            "flow out of the one form, with softly scalloped joins where folds would normally be, and no seams: "
            + "; ".join(features) + ".\n" + rest[0].replace("set into the head pebble", "set into the head") + "\n"
            + rest[1].replace(*NEGATIVE))


def single(prompt: str, breed: str, part: str, fold: tuple[str, str] | None = None) -> str:
    """A part that is already one pebble: 'sculpted as a single', the fold where the animal has one."""
    need(prompt.count("made of exactly one ") == 1 and NEGATIVE[0] in prompt, part, breed)
    out = prompt.replace("made of exactly one ", f"{SINGLE} ").replace(*NEGATIVE)
    out = out.replace("where it joins the body", "where it meets the body")
    if fold:
        need(out.count(fold[0]) == 1, f"{part}'s paw end", breed)
        out = out.replace(*fold)
    return out


CONVERT = {
    "head": head,
    "torso": lambda p, b: single(p, b, "torso"),
    "fore_leg": lambda p, b: single(p, b, "front leg", ("It ends in a smooth, rounded paw end.",
                                                         "It ends in a smooth, rounded paw end, set off by a softly scalloped fold at the wrist.")),
    "hind_leg": lambda p, b: single(p, b, "hind leg", ("It ends in a smooth, rounded paw end.",
                                                        "A softly scalloped fold marks the hock, above a smooth, rounded paw end.")),
    "hind_leg_sitting": lambda p, b: single(p, b, "sitting leg", ("Its forward corner is a smooth, rounded paw end.",
                                                                   "Its forward corner is a smooth, rounded paw end, with a softly scalloped fold where the thigh folds over the lower leg.")),
    "tail": lambda p, b: single(p, b, "tail"),
}
LEFT = re.compile(r"seam(?!s --no separate)|fused|exactly|pebbles|other forms|extra forms|joins the body", re.I)


def derive(src: dict, forms: dict | None = None) -> dict:
    forms = forms or {}
    breeds = []
    for b in src["breeds"]:
        prompts = {}
        for part, prompt in (b.get("prompts") or {}).items():
            if part not in CONVERT:
                raise SystemExit(f"{b['id']}: no sculpted template for the {part} prompt")
            prompts[part] = head(prompt, b["id"], forms.get(b["id"])) if part == "head" else CONVERT[part](prompt, b["id"])
            left = LEFT.search(prompts[part].replace("--no seams --no separate pieces", "").replace("and no seams:", ""))
            if left:
                raise SystemExit(f"{b['id']} {part}: {left.group(0)!r} is still in the prompt")
        breeds.append({**b, "prompts": prompts})
    out = {k: v for k, v in src.items() if k != "breeds"}
    out["style"] = ("pebbles, sculpted: each part a single smooth, slightly rotund triangular pebble form, its features flowing "
                    "out of it with softly scalloped joins where folds would normally be; no seams")
    out["derived_from"] = "dog_pebbles_simple.json (scripts/derive_sculpted_pebbles.py, decision 143)"
    out["breeds"] = breeds
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--src", type=Path, default=ROOT / "data/breeds/dog_pebbles_simple.json")
    ap.add_argument("--out", type=Path, default=ROOT / "data/breeds/dog_pebbles_sculpted.json")
    a = ap.parse_args()
    out = derive(json.loads(a.src.read_text()), json.loads(NOTES.read_text()).get("forms") or {})
    a.out.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    print(f"{a.out}: {len(out['breeds'])} breeds, {sum(len(b['prompts']) for b in out['breeds'])} prompts rewritten")


if __name__ == "__main__":
    main()
