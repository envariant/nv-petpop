#!/usr/bin/env python3
"""Each breed's ear profile, for step 05's ear rules (decision 165): how the ears are carried, how big they are, what
coat covers them and what coat surrounds them on the head.

    python scripts/heads/ear_profiles.py            # the table, grouped by profile
    python scripts/heads/ear_profiles.py --json     # every breed's profile as JSON

    carriage    erect | semi_erect | folded | rose | drop       data/breeds/dog_part_sizes.json, the breed's "ears"
    size        small | medium | large                          the same
    ear_coat    bare | fringed | covered                        data/breeds/dog_head_notes.json: the breed's ear form
                (fringed: a fringe or fall of feathering trails from a defined ear; covered: a fall of coat covers the
                whole ear, or the head is "framed by coated ears")
    head_coat   smooth | ruff | shaggy                          a mane, ruff or halo in the notes' extras or head
                sentence, or a long fluffy coat in data/breeds/dog_breeds_anatomical.json: ruff; a wiry or curly coat
                longer than short: shaggy; else smooth (a silky coat's length is in its ears)

These are drafts read from the breed data, which describes what the sculpts were asked for, not always what they
show: a breed's profile is corrected under its "face_regions" in data/breeds/dog_head_import.json, with the same keys
(ear_carriage, ear_size, ear_coat, head_coat), and the correction wins.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BREEDS = ROOT / "data" / "breeds"
KEYS = ("ear_carriage", "ear_size", "ear_coat", "head_coat")
CARRIAGES = ("erect", "semi_erect", "folded", "rose", "drop")

COVERED = re.compile(r"covered by|framed by coated ears|coated ears")
FRINGED = re.compile(r"fringe|feather|fall of coat|fall of hair")
RUFF = re.compile(r"\b(mane|ruff|halo)\b")


def _load(name: str):
    return json.loads((BREEDS / name).read_text())


def _find(value, key: str):
    if isinstance(value, dict):
        for k, v in value.items():
            if k == key and not isinstance(v, dict):
                return v
            found = _find(v, key)
            if found is not None:
                return found
    return None


def profiles() -> dict[str, dict[str, str]]:
    """Every breed's ear profile: the breed data's draft, with any correction from the import config."""
    sizes = _load("dog_part_sizes.json")["breeds"]
    notes = _load("dog_head_notes.json")
    coats = {e["id"]: e.get("preset", {}).get("coat", {}) for e in _load("dog_breeds_anatomical.json")["breeds"]}
    corrections = _load("dog_head_import.json").get("face_regions", {})
    out = {}
    for breed, entry in sizes.items():
        if breed == "mixed":   # the generic entry is not a breed and has no head
            continue
        size, _, carriage = str(_find(entry, "ears") or "").partition(" ")
        form = notes.get("forms", {}).get(breed, {})
        ear_text = form.get("ears", "")
        head_text = " ".join([notes.get("notes", {}).get(breed, "")] + form.get("extras", []))
        ear_coat = ("covered" if COVERED.search(ear_text + " " + head_text) else
                    "fringed" if FRINGED.search(ear_text) else "bare")
        coat = coats.get(breed, {})
        length, texture = coat.get("length"), coat.get("texture")
        head_coat = ("ruff" if RUFF.search(head_text) or (length == "long" and texture == "fluffy") else
                     "shaggy" if texture in ("wiry", "curly") and length != "short" else "smooth")
        profile = {"ear_carriage": carriage or None, "ear_size": size or None, "ear_coat": ear_coat,
                   "head_coat": head_coat}
        profile.update({k: v for k, v in corrections.get(breed, {}).items() if k in KEYS})
        out[breed] = profile
    return out


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    table = profiles()
    if args.json:
        print(json.dumps(table, indent=1))
        return 0
    groups: dict[tuple, list[str]] = {}
    for breed, p in table.items():
        groups.setdefault(tuple(p[k] for k in KEYS), []).append(breed)
    for key, breeds in sorted(groups.items(), key=lambda kv: (CARRIAGES.index(kv[0][0]) if kv[0][0] in CARRIAGES
                                                               else 9, kv[0][1:])):
        print(f"{' / '.join(str(k) for k in key):38s} {len(breeds):3d}  {', '.join(sorted(breeds))}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
