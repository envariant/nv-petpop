#!/usr/bin/env python3
"""Step 03, orient: write every head as a quad OBJ in the library's placement, the input of step 04.

    python scripts/heads/03_orient.py [--breed beagle ...] [--source DIR]

For each supplied ZIP (never changed): the source quads, UVs and groups unchanged, the vertices and normals turned by
the breed's orientation override in data/breeds/dog_head_import.json and scaled to its size guess, in mm, so the head
is Y up, Z front and its symmetry plane is X = 0 (import_dog_heads.oriented_obj). Writes, under
var/imports/dog-heads/03-oriented/: <breed>/<breed>__head.obj with its MTL and textures, and oriented.json. A rerun
rewrites the selected heads (after an orientation override changed, rerun this step, then step 04 with --force).
Exit 1 if any head could not be read.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import steps  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source", type=Path, default=steps.SOURCE)
    ap.add_argument("--breed", action="append", default=[], help="breed id; repeatable (default: every ZIP)")
    args = ap.parse_args(argv)
    import import_dog_heads as I
    result = I.write_oriented_objs(args.source, set(args.breed), steps.ORIENTED)
    report = steps.ORIENTED / "oriented.json"
    steps.ORIENTED.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps(result, indent=2) + "\n")
    for row in result["rows"]:
        if "error" in row:
            print(f"FAIL {row['breed_id']}: {row['error']}")
    print(json.dumps(result["summary"], indent=2))
    print(f"heads: {steps.ORIENTED}\nreport: {report}")
    return 1 if result["summary"]["errors"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
