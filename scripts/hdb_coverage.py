#!/usr/bin/env python3
"""How many of Singapore's HDB-approved dog breeds the breed list makes (decision 146).

    python scripts/hdb_coverage.py [--strict]

Reads data/breeds/sg_hdb_approved_dogs.json (the 62 approved breeds, each with the breeds in data/breeds/dog.json that
make it, or the breed it is a resized version of) and prints the covered, the resized and the missing. --strict exits 1
when an approved breed has no breed of its own.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def report(hdb: dict, breeds: dict[str, dict]) -> tuple[list[str], bool]:
    rows = hdb["approved"]
    unknown = sorted({i for r in rows for i in r["breeds"]} - set(breeds)) + sorted(
        {r["scaled_from"] for r in rows if r.get("scaled_from")} - set(breeds))
    covered = [r for r in rows if r["breeds"]]
    scaled = [r for r in rows if not r["breeds"] and r.get("scaled_from")]
    missing = [r for r in rows if not r["breeds"] and not r.get("scaled_from")]
    lines = [f"HDB-approved dog breeds: {len(covered)}/{len(rows)} with a breed of their own ({100 * len(covered) // len(rows)} %)"]
    if scaled:
        lines.append("  resized from another breed: " + ", ".join(f"{r['name']} ({breeds[r['scaled_from']]['label']})" for r in scaled
                                                                  if r["scaled_from"] in breeds))
    if missing:
        lines.append("  missing: " + ", ".join(r["name"] for r in missing))
    adore = [i for ids in hdb["project_adore"].values() for i in ids]
    lines.append(f"Project ADORE: {sum(i in breeds for i in adore)}/{len(adore)} ("
                 + ", ".join(breeds[i]["label"] if i in breeds else f"{i}?" for i in adore) + ")")
    if unknown:
        lines.append("  not in the breed list: " + ", ".join(unknown))
    return lines, not missing and not scaled and not unknown


def main() -> int:
    hdb = json.loads((ROOT / "data/breeds/sg_hdb_approved_dogs.json").read_text())
    breeds = {b["id"]: b for b in json.loads((ROOT / "data/breeds/dog.json").read_text())["breeds"]}
    lines, complete = report(hdb, breeds)
    print("\n".join(lines))
    return 1 if "--strict" in sys.argv and not complete else 0


if __name__ == "__main__":
    raise SystemExit(main())
