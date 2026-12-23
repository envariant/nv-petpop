#!/usr/bin/env python3
"""Step 01, audit: check every supplied head ZIP, changing nothing.

    python scripts/heads/01_audit.py [--breed beagle ...] [--source DIR]

Reads var/artefacts/parts/dogs/heads/<breed>__head.zip (never changed) and checks the breed id against
data/breeds/dog.json, the archive's paths, exactly one head OBJ and MTL, the textures and that they decode, complete
UVs, quads and n-gons, and the size guess (import_dog_heads.audit). Writes var/imports/dog-heads/01-audit/audit.json
(every head's row and a summary: missing and unexpected breeds, failures, warnings). Exit 1 if any head failed.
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
    try:
        result = I.audit(args.source, set(args.breed))
    except I.ArchiveError as exc:
        raise SystemExit(str(exc))
    steps.AUDIT.mkdir(parents=True, exist_ok=True)
    report = steps.AUDIT / "audit.json"
    report.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result["summary"], indent=2))
    print(f"report: {report}")
    return 1 if any("error" in r for r in result["rows"]) else 0


if __name__ == "__main__":
    raise SystemExit(main())
