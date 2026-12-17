"""Breed presets from data/breeds/{species}.json."""
from __future__ import annotations

import json
from functools import lru_cache
from typing import Any

from .paths import BREEDS_DIR


@lru_cache
def breed_doc(species: str) -> dict[str, Any]:
    return json.loads((BREEDS_DIR / f"{species}.json").read_text())


def all_breeds(species: str) -> list[dict[str, Any]]:
    return breed_doc(species)["breeds"]


def get_breed(species: str, breed_id: str) -> dict[str, Any] | None:
    for b in all_breeds(species):
        if b["id"] == breed_id:
            return b
    return None


def search(species: str, q: str | None = None) -> list[dict[str, Any]]:
    """The species' breeds that match q, as rank() orders them."""
    return rank(all_breeds(species), q)


def rank(items: list[dict[str, Any]], q: str | None = None) -> list[dict[str, Any]]:
    """Case-insensitive search on the label, the short label and the id: a name that starts with q
    first, then one with a word that does, each in the order of the short label the kiosk shows; 'mixed' always
    last. Without q, every breed in that order."""
    def names(b: dict[str, Any]) -> list[str]:
        return [b["label"].lower(), b.get("short_label", b["label"]).lower()]

    shown = lambda b: b.get("short_label", b["label"]).lower()  # noqa: E731
    if q:
        ql = q.strip().lower()
        hits = [b for b in items if any(ql in n for n in names(b)) or ql in b["id"]]
        hits.sort(key=lambda b: (not any(n.startswith(ql) for n in names(b)),
                                 not any(w.startswith(ql) for n in names(b) for w in n.split()), shown(b)))
    else:
        hits = sorted(items, key=shown)
    mixed = [b for b in hits if b["id"] == "mixed"]
    return [b for b in hits if b["id"] != "mixed"] + mixed
