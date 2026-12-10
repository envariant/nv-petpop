#!/usr/bin/env python3
"""Step 02, inspect: open every supplied head in Blender and render it for review, changing nothing.

    python scripts/heads/02_inspect.py [--breed beagle ...] [--source DIR] [--no-render]

Blender (pipelines/blender/audit_dog_heads.py) imports each ZIP's OBJ in a scratch folder and measures it: native
quads, open and non-manifold edges after a 1e-6 in-memory weld, signed volume; and renders it from the front, side and
top in the source frame (Y up, Z front), to confirm the orientation by eye. Writes, under
var/imports/dog-heads/02-inspect/: blender-audit.json (every head), blender-audit-summary.json, blender-audit.log,
review.html and the renders. Exit 1 if Blender could not read a head.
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
    ap.add_argument("--no-render", action="store_true", help="only the geometry checks")
    args = ap.parse_args(argv)
    import import_dog_heads as I
    try:
        result = I.blender_audit(args.source, steps.INSPECT, set(args.breed), steps.INSPECT / "extracted",
                                 args.no_render)
    except I.ArchiveError as exc:
        raise SystemExit(str(exc))
    report = steps.INSPECT / "blender-audit-summary.json"
    report.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result["summary"], indent=2))
    print(f"review: {result['review']}\nreport: {report}")
    return 1 if result["summary"]["import_errors"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
