#!/usr/bin/env python3
"""Write fixtures/artwork/: two heads' vector maps (as a release carries them) and parity.json, the sha256 of every
artwork's mask on each at sizes 0, 0.3, 0.5 and 1 (petpop_library.artwork, 128 px). tests/unit/test_artwork_draw.py and
packages/scene/src/artwork.test.ts both check their own masks against it: the kiosk and the print draw alike.

    python scripts/make_artwork_parity.py
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "packages" / "library" / "python")]
from petpop_library import artwork as AW  # noqa: E402

OUT = ROOT / "fixtures" / "artwork"
HEADS = ("beagle", "shih_tzu")
SIZES = (0.0, 0.3, 0.5, 1.0)
PX = 128


def release_map(vm: dict) -> dict:
    """What a release carries of a head's vector map: what the artwork is drawn from."""
    keep = ("breed", "version", "regions", "island_nodes", "landmarks", "landmark_nodes")
    return {k: vm[k] for k in keep if k in vm}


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


def main() -> None:
    src = ROOT / "var" / "imports" / "dog-heads" / "07-vector-map"
    OUT.mkdir(parents=True, exist_ok=True)
    maps = {}
    for b in HEADS:
        maps[b] = release_map(json.loads((src / b / "vector_map.json").read_text()))
        (OUT / f"{b}.map.json").write_text(json.dumps(maps[b]) + "\n")
    arts = [json.loads(p.read_text()) for p in sorted((ROOT / "data" / "artwork").glob("*.json"))]
    (OUT / "parity.json").write_text(json.dumps({"px": PX, "sizes": SIZES, "masks": hashes(maps, arts)}, indent=1) + "\n")
    print(f"{len(hashes(maps, arts))} masks")


if __name__ == "__main__":
    main()
