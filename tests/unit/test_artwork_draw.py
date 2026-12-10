"""The print draws a head's artwork as the kiosk does, byte for byte (decision 196): petpop_library.artwork against
fixtures/artwork/parity.json, which packages/scene/src/artwork.test.ts checks the kiosk's copy against too."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pytest

from petpop_library import artwork as AW

ROOT = Path(__file__).resolve().parents[2]
FIX = ROOT / "fixtures" / "artwork"
PARITY = json.loads((FIX / "parity.json").read_text())
ARTS = [json.loads(p.read_text()) for p in sorted((ROOT / "data" / "artwork").glob("*.json"))]


def head(breed: str) -> dict:
    return json.loads((FIX / f"{breed}.map.json").read_text())


@pytest.mark.parametrize("breed", ["beagle", "shih_tzu"])
def test_every_artwork_at_every_size_gives_the_kiosks_bytes(breed):
    vm = head(breed)
    for art in ARTS:
        for s in PARITY["sizes"]:
            m = AW.mask(vm, art, PARITY["px"], s)
            assert hashlib.sha256(m.tobytes()).hexdigest() == PARITY["masks"][f"{breed}/{art['name']}/{s}"], \
                f"{breed}/{art['name']}/{s}: data/artwork changed? run scripts/make_artwork_parity.py"


def test_the_parity_fixture_is_current():
    import sys
    sys.path.insert(0, str(ROOT / "scripts"))
    import make_artwork_parity as P
    assert P.hashes({b: head(b) for b in ("beagle", "shih_tzu")}, ARTS) == PARITY["masks"]


def test_each_artwork_has_a_size_and_grows_with_it():
    vm = head("beagle")
    for art in ARTS:
        assert 0 <= art["size"]["default"] <= 1, art["name"]
        small, big = (AW.mask(vm, art, 128, s).astype(int).sum() for s in (0.0, 1.0))
        assert big > small or art["colours"] not in vm["regions"], art["name"]   # the beagle has no crest   # every artwork's slider does something
        assert AW.mask(vm, art, 128, None).tobytes() == AW.mask(vm, art, 128, art["size"]["default"]).tobytes()


def test_a_sized_number_runs_from_min_to_max():
    r = {"min": 0.2, "max": 0.6}
    assert AW.sized(r, 0.0) == 0.2 and AW.sized(r, 1.0) == 0.6 and AW.sized(r, 0.5) == pytest.approx(0.4)
    assert AW.sized([r, 0.1], 1.0) == [0.6, 0.1]


def test_the_spline_is_scipys_periodic_cubic():
    from scipy.interpolate import CubicSpline
    t = np.linspace(0, 2 * np.pi, 9)[:-1]
    nodes = [(float(np.cos(a) * (1 + 0.3 * np.sin(3 * a))), float(np.sin(a))) for a in t]
    sp = AW.Closed(nodes)
    ref = CubicSpline(np.arange(9), np.vstack([nodes, nodes[:1]]), bc_type="periodic")
    for u in (0.0, 0.25, 3.7, 7.99):
        x, y, dx, dy = sp.at(u)
        assert (x, y) == pytest.approx(tuple(ref(u)), abs=1e-12)
        assert (dx, dy) == pytest.approx(tuple(ref(u, 1)), abs=1e-12)


def test_a_mask_is_greyscale_on_the_edge_and_full_inside():
    vm = head("beagle")
    m = AW.mask(vm, {"features": [{"kind": "region", "region": "muzzle"}]}, 256)
    assert m.max() == 255 and ((m > 0) & (m < 255)).any()
