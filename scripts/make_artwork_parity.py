#!/usr/bin/env python3
"""Write fixtures/artwork/: three heads' vector maps (as a release carries them, each with its breed's coat layers,
decision 197, its eyes' outline, decision 205, its nose's, decision 206,
and its regions as its coat colours them, decision 207) and parity.json, the sha256 of every artwork's mask on each at sizes 0, 0.3, 0.5 and 1
(petpop_library.artwork, 128 px), and `cases`: each coat layer at those sizes with every region switch on, with none,
and with one at a size of its own, and `print`: every artwork and coat layer on the beagle at its default size, drawn
at PRINT_PX, the print's painted square (decision 203). tests/unit/test_artwork_draw.py and packages/scene/src/artwork.test.ts both check
their own masks against it: the kiosk and the print draw alike.

    python scripts/make_artwork_parity.py
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "packages" / "library" / "python")]
import numpy as np  # noqa: E402

from petpop_library import artwork as AW  # noqa: E402

OUT = ROOT / "fixtures" / "artwork"
HEADS = ("beagle", "shih_tzu", "australian_shepherd")
SIZES = (0.0, 0.3, 0.5, 1.0)
PX = 128
PRINT_PX = 2040   # kit_figure.PRINT_TILE less its gutters: an artwork is drawn at its tile's size (decision 203)


def hashes(maps: dict[str, dict], arts: list[dict]) -> dict[str, str]:
    out = {}
    for b, vm in maps.items():
        for art in arts:
            for s in SIZES:
                try:
                    m = AW.mask(vm, art, PX, s)
                except KeyError:
                    continue
                out[f"{b}/{art['name']}/{s}"] = hashlib.sha256(m.tobytes()).hexdigest()
    return out


def cases(maps: dict[str, dict]) -> list[dict]:
    """Each head's coat layers, at each size: every switch on (on: None), none on, and the first at 0.9."""
    out = []
    for b, vm in maps.items():
        for art in vm.get("artworks") or []:
            switches = sorted({f["when"] for f in art["features"] if f.get("when")})
            ways = [(None, {}), ([], {})] + ([([switches[0]], {switches[0]: 0.9})] if switches else [])
            for s in SIZES:
                for on, sizes in ways:
                    m = AW.mask(vm, art, PX, s, on, sizes)
                    out.append({"breed": b, "name": art["name"], "size": s, "on": on, "sizes": sizes,
                                "sha256": hashlib.sha256(m.tobytes()).hexdigest()})
    return out


def print_masks(maps: dict[str, dict], arts: list[dict]) -> dict[str, str]:
    """The beagle's artworks and coat layers at their default sizes, PRINT_PX square."""
    vm = maps["beagle"]
    out = {}
    for art in [*arts, *(vm.get("artworks") or [])]:
        try:
            m = AW.mask(vm, art, PRINT_PX)
        except KeyError:
            continue
        out[art["name"]] = hashlib.sha256(m.tobytes()).hexdigest()
    return out


def main() -> None:
    sys.path.insert(0, str(ROOT / "scripts" / "heads"))
    import kit_heads as K
    src = ROOT / "var" / "imports" / "dog-heads" / "07-vector-map"
    OUT.mkdir(parents=True, exist_ok=True)
    maps = {}
    arts = [json.loads(p.read_text()) for p in sorted((ROOT / "data" / "artwork").glob("*.json"))]
    for b in HEADS:   # the map step 08 releases: the coat's layers, the eyes' and the nose's outlines (decisions 205, 206)
        maps[b] = K.prepare(b, src, K.artworks(), K.palette_names())["map"]
        (OUT / f"{b}.map.json").write_text(json.dumps(maps[b], separators=(",", ":")) + "\n")
    doc = {"px": PX, "sizes": SIZES, "masks": hashes(maps, arts), "cases": cases(maps),
           "print": {"breed": "beagle", "px": PRINT_PX, "masks": print_masks(maps, arts)}}
    (OUT / "parity.json").write_text(json.dumps(doc, indent=1) + "\n")
    print(f"{len(doc['masks'])} masks, {len(doc['cases'])} coat cases")


if __name__ == "__main__":
    main()
