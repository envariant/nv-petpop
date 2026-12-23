#!/usr/bin/env python3
"""Run the dog-head preparation steps by number or name, alone or in a range, or see where every head stands.

    python scripts/heads/run.py                        # the steps: number, name, what each reads and writes
    python scripts/heads/run.py status [--breed pug]   # each step's output: done, failed, missing, out of date
    python scripts/heads/run.py 4 --breed pug --force  # one step, by number ...
    python scripts/heads/run.py condition --breed pug  # ... or by name; every option of its script passes through
    python scripts/heads/run.py 3-5 --breed pug        # a range ("orient-face-regions", "3,5" and "all" too)

A range runs its steps in order, each one to its end even when an earlier one failed for some heads (a head that
failed a step has no output there, so the next step leaves it out), and passes on only the options every step
understands: --breed, and --force (step 04 redoes heads already conditioned) and --no-render (steps 02, 05, 06).
Each step is also its own script, scripts/heads/NN_name.py, and steps.py names their folders.
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import steps as S  # noqa: E402

RANGE_OPTIONS = {"--breed": None, "--force": {4}, "--no-render": {2, 5, 6}}   # option -> the steps it goes to (None: all)


def listing() -> str:
    rows = [f"{s.label:<16} {s.script:<20} reads {s.reads}; writes {s.writes.relative_to(S.ROOT)}/\n"
            f"{'':<16} {s.does}" for s in S.STEPS]
    return "\n".join(rows) + "\n\nRun: python scripts/heads/run.py <number|name|range> [options]; status for progress."


def _breeds(folder: Path, marker: str) -> dict[str, Path]:
    """Breed folders under folder holding marker (with {b} for the breed id): breed -> the marker file."""
    if not folder.is_dir():
        return {}
    out = {}
    for d in sorted(folder.iterdir()):
        f = d / marker.format(b=d.name)
        if d.is_dir() and f.is_file():
            out[d.name] = f
    return out


def _when(path: Path) -> str:
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(path.stat().st_mtime)) if path.exists() else "never"


def _names(names, limit: int = 12) -> str:
    names = sorted(names)
    return ", ".join(names[:limit]) + (f" and {len(names) - limit} more" if len(names) > limit else "")


def status(only: set[str]) -> dict[str, dict]:
    """Where every step stands, per head: from the files each step writes, nothing else."""
    def keep(d: dict) -> dict:
        return {k: v for k, v in d.items() if not only or k in only}
    report: dict[str, dict] = {}
    audit = S.AUDIT / "audit.json"
    if audit.is_file():
        rows = json.loads(audit.read_text())["rows"]
        report["01 audit"] = {"run": _when(audit), "heads": len(rows),
                              "failed": sorted(r["breed_id"] for r in rows if "error" in r),
                              "with_warnings": len([r for r in rows if r.get("warnings")])}
    else:
        report["01 audit"] = {"run": "never"}
    inspect = S.INSPECT / "blender-audit.json"
    if inspect.is_file():
        rows = json.loads(inspect.read_text()).get("rows", [])
        report["02 inspect"] = {"run": _when(inspect), "heads": len(rows),
                                "failed": sorted(r.get("breed_id", "?") for r in rows if "vertices" not in r),
                                "review": str(S.INSPECT / "review.html")}
    else:
        report["02 inspect"] = {"run": "never"}
    oriented = keep(_breeds(S.ORIENTED, "{b}__head.obj"))
    report["03 orient"] = {"heads": len(oriented)}
    passed = keep(_breeds(S.CONDITIONED / "passed", "report.json"))
    failed = keep(_breeds(S.CONDITIONED / "failed", "report.json"))
    report["04 condition"] = {
        "passed": len(passed), "failed": sorted(failed),
        "not_run": sorted(set(oriented) - set(passed) - set(failed)),
        "out_of_date": sorted(b for b, f in {**passed, **failed}.items()
                              if b in oriented and oriented[b].stat().st_mtime > f.stat().st_mtime),
    }
    labelled = keep(_breeds(S.FACE_REGIONS, "regions.json"))
    conditioned = {b: S.CONDITIONED / "passed" / b / f"{b}__head.obj" for b in passed}
    edits = {p.stem for p in S.FACE_REGION_EDITS.glob("*.obj")} if S.FACE_REGION_EDITS.is_dir() else set()
    settings = json.loads(S.CONFIG.read_text()).get("face_regions", {}) if S.CONFIG.is_file() else {}
    notes, changed, labelled_ok = {}, set(), set()
    for b, f in labelled.items():
        r = json.loads(f.read_text())
        if r.get("status") == "labelled":
            labelled_ok.add(b)
        if r.get("status") != "labelled" or r.get("notes"):
            notes[b] = r.get("notes") or [r.get("error", "failed")]
        if b not in edits and r.get("params", {}) != settings.get(b, {}):
            changed.add(b)   # labelled with other settings than the config's face_regions now gives
    report["05 face-regions"] = {
        "labelled": len(labelled), "edited_by_hand": sorted(edits & set(labelled) if only else edits),
        "with_notes": notes, "not_run": sorted(set(passed) - set(labelled)),
        "out_of_date": sorted(b for b, f in labelled.items()
                              if b in conditioned and conditioned[b].is_file()
                              and conditioned[b].stat().st_mtime > f.stat().st_mtime),
        "settings_changed": sorted(changed),
        "contact_sheets": str(S.FACE_REGIONS / "contact"),
    }
    unwrapped = keep(_breeds(S.UNWRAPPED, "unwrap.json"))
    states = {b: json.loads(f.read_text()) for b, f in unwrapped.items()}
    report["06 unwrap"] = {
        "unwrapped": sum(r.get("status") == "unwrapped" for r in states.values()),
        "failed": sorted(b for b, r in states.items() if r.get("status") != "unwrapped"),
        "with_notes": {b: r["notes"] for b, r in states.items() if r.get("notes")},
        "not_run": sorted(labelled_ok - set(unwrapped)),
        "out_of_date": sorted(b for b, f in unwrapped.items()
                              if b in labelled and labelled[b].stat().st_mtime > f.stat().st_mtime),
        "contact_sheets": str(S.UNWRAPPED / "contact"),
    }
    mapped = keep(_breeds(S.VECTOR_MAPPED, "remap.json"))
    maps = {b: json.loads(f.read_text()) for b, f in mapped.items()}
    unwrapped_ok = {b for b, r in states.items() if r.get("status") == "unwrapped"}
    report["07 vector-map"] = {
        "mapped": sum(r.get("status") == "mapped" for r in maps.values()),
        "does_not_comply": sorted(b for b, r in maps.items() if r.get("status") == "does not comply"),
        "failed": sorted(b for b, r in maps.items() if r.get("status") == "failed"),
        "with_notes": {b: r["notes"] for b, r in maps.items() if r.get("notes")},
        "not_run": sorted(unwrapped_ok - set(mapped)),
        "out_of_date": sorted(b for b, f in mapped.items()
                              if b in unwrapped and unwrapped[b].stat().st_mtime > f.stat().st_mtime),
        "contact_sheets": str(S.VECTOR_MAPPED / "contact"),
    }
    kits = keep(_breeds(S.KIT, "kit.json"))
    mapped_ok = {b for b, r in maps.items() if r.get("status") == "mapped"}
    report["08 kit"] = {
        "ready": len(kits),
        "not_run": sorted(mapped_ok - set(kits)),
        "out_of_date": sorted(b for b, f in kits.items()
                              if b in mapped and mapped[b].stat().st_mtime > f.stat().st_mtime),
        "contact_sheets": str(S.KIT / "contact"),
    }
    return report


def print_status(report: dict[str, dict]) -> None:
    for name, r in report.items():
        print(f"{name}")
        for k, v in r.items():
            if isinstance(v, (list, dict)):
                if not v:
                    continue
                v = f"{len(v)}: {_names(v)}"
            print(f"    {k.replace('_', ' ')}: {v}")


def split_range_args(args: list[str]) -> list[tuple[str, str | None]]:
    """The options a range passes on, as (option, value); anything else is refused."""
    out, i = [], 0
    while i < len(args):
        a = args[i]
        if a not in RANGE_OPTIONS:
            raise SystemExit(f"{a!r} cannot go to a range of steps (only {', '.join(RANGE_OPTIONS)}): run the step "
                             "alone to use its own options")
        if a == "--breed":
            if i + 1 >= len(args):
                raise SystemExit("--breed needs a breed id")
            out.append((a, args[i + 1]))
            i += 2
        else:
            out.append((a, None))
            i += 1
    return out


def run(chosen: list[S.Step], args: list[str]) -> int:
    if len(chosen) == 1:
        per_step = {chosen[0].number: args}
    else:
        options = split_range_args(args)
        per_step = {s.number: [x for opt, val in options
                               if RANGE_OPTIONS[opt] is None or s.number in RANGE_OPTIONS[opt]
                               for x in ([opt, val] if val is not None else [opt])] for s in chosen}
    codes = {}
    for s in chosen:
        command = [sys.executable, str(s.path), *per_step[s.number]]
        print(f"\n=== step {s.label}: {' '.join(command[1:])}", flush=True)
        started = time.monotonic()
        codes[s.label] = subprocess.run(command).returncode
        print(f"=== step {s.label}: exit {codes[s.label]} in {(time.monotonic() - started) / 60:.1f} min", flush=True)
    if len(chosen) > 1:
        print("\n" + "\n".join(f"{label}: {'ok' if code == 0 else f'exit {code} (some heads failed; see above)'}"
                               for label, code in codes.items()))
    return max(codes.values(), default=0)


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ("list", "-h", "--help"):
        print(__doc__ if argv[:1] in (["-h"], ["--help"]) else listing())
        return 0
    if argv[0] == "status":
        only = {argv[i + 1] for i, a in enumerate(argv[:-1]) if a == "--breed"}
        print_status(status(only))
        return 0
    try:
        chosen = S.steps(argv[0])
    except KeyError as exc:
        raise SystemExit(exc.args[0])
    return run(chosen, argv[1:])


if __name__ == "__main__":
    raise SystemExit(main())
