"""Which views teach the face-region segmenter and how often (decision 169): numpy only, so face_segmenter.py reads
its samples with it and the tests run without torch."""
from __future__ import annotations

from pathlib import Path

import numpy as np


def load(data: Path, breeds: list[str]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Every view of these heads: x, y, and which head (its index in breeds) each view is of."""
    xs, ys, of = [], [], []
    for i, b in enumerate(breeds):
        with np.load(data / f"{b}.npz") as z:
            xs.append(z["x"])
            ys.append(z["y"])
            of.append(np.full(len(z["x"]), i))
    return np.concatenate(xs), np.concatenate(ys), np.concatenate(of)


def by_hand(data: Path, breed: str) -> bool:
    """Whether a person drew this head's labels (a sample made before decision 169 says nothing: not)."""
    with np.load(data / f"{breed}.npz") as z:
        return bool(z["edited"]) if "edited" in z.files else False


def split(every: list[str], config: dict, hand: set[str]) -> tuple[list[str], list[str]]:
    """The heads that teach and those that measure: the holdout measures; every other head teaches unless it is
    excluded, and a head labelled by hand is never excluded (its labels are the person's, not the rules')."""
    holdout = [b for b in every if b in config["holdout"]]
    learn = [b for b in every if b not in config["holdout"] and (b not in config["exclude"] or b in hand)]
    return learn, holdout


def draws(of: np.ndarray, learn: list[str], hand: set[str], weight: int) -> np.ndarray:
    """One epoch's views, by index: each view of a hand-labelled head weight times, every other view once."""
    times = np.array([weight if b in hand else 1 for b in learn])[of]
    return np.repeat(np.arange(len(of)), times)


def folds_of(hand: set[str] | list[str], folds: int) -> dict[str, int]:
    """Cross-validation (decision 173): the hand-labelled heads dealt into folds in name order, every folds-th head to
    the same fold, so each fold has a spread of breeds and the deal is the same on every run."""
    return {b: k % folds for k, b in enumerate(sorted(hand))}


def split_fold(every: list[str], config: dict, hand: set[str], folds: int, fold: int) -> tuple[list[str], list[str]]:
    """One fold of the cross-validation: its hand-labelled heads measure; every other head teaches, as split() would
    have it but for the holdout, which plays no part (each head is measured once, by the model that did not see it)."""
    deal = folds_of(hand & set(every), folds)
    measure = [b for b in every if deal.get(b) == fold]
    learn = [b for b in every if b not in measure and (b not in config["exclude"] or b in hand)]
    return learn, measure
