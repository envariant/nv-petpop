#!/usr/bin/env python3
"""Step 04, condition: condition every oriented breed head for symmetry in its quad topology, and report each failure
as it happens.

    python scripts/heads/04_condition.py [--breed doberman ...] [--jobs 4] [--force | --retry-failed]
    (the same as python scripts/heads/condition_dog_heads.py ...)

For each oriented head step 03 wrote (default var/imports/dog-heads/03-oriented/<breed>/<breed>__head.obj, in the
library's placement, symmetry plane X = 0):
 1. Blender runs adaptive_symmetry_conditioner.py (beside this file) on it (pipelines/blender/condition_dog_head.py):
    COMMIT with each attempt in turn (default: keep the negative side, then the positive, with Blend Rings 2, then 4,
    then 6) until one passes the geometric seam checks;
 2. the result is filed and printed at once.

Output (default var/imports/dog-heads/04-conditioned/):
    passed/<breed>/     <breed>__head.obj (conditioned, mirrored, welded; quads), its MTL and textures, report.json
    failed/<breed>/     <breed>__head_best.obj and .blend (the best attempt; in the .blend the failing seam vertices
                        are selected: Tab into Edit Mode), <breed>__head_oriented.obj (to start over by hand), the
                        MTL and textures, report.json with every attempt's verdict
    failures.jsonl      one line per failure, appended the moment it happens
    results.jsonl       one line per breed, as each finishes
    summary.json        written at the end
A breed already filed under passed/ or failed/ is skipped (resume), unless --force; --retry-failed redoes failed/.
A head judged acceptable by eye although its seam fails the checks is listed under "conditioning" in
data/breeds/dog_head_import.json, with the attempt to use and the reason ({"accept": "POSITIVE:6", "reason": ...}):
only that attempt runs, and its result is filed under passed/ marked "accepted", its failed checks kept in the report.
Exit 0 when every selected breed passed, 1 otherwise.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))

import import_dog_heads as I  # noqa: E402
import steps  # noqa: E402

DRIVER = ROOT / "pipelines" / "blender" / "condition_dog_head.py"
CONDITIONER = Path(__file__).resolve().parent / "adaptive_symmetry_conditioner.py"
DEFAULT_SOURCE = steps.ORIENTED
DEFAULT_OUT = steps.CONDITIONED
DEFAULT_ATTEMPTS = "NEGATIVE:2,POSITIVE:2,NEGATIVE:4,POSITIVE:4,NEGATIVE:6,POSITIVE:6"


def parse_attempts(text: str) -> list[tuple[str, int]]:
    out = []
    for item in text.split(","):
        keep, _, blend = item.strip().partition(":")
        keep = keep.strip().upper()
        if keep not in ("NEGATIVE", "POSITIVE") or not blend.strip().isdigit() or not 1 <= int(blend) <= 8:
            raise ValueError(f"bad attempt {item!r}: expected NEGATIVE|POSITIVE:<blend rings 1-8>")
        out.append((keep, int(blend)))
    if not out:
        raise ValueError("no attempts")
    return out


def accepted_by_hand() -> dict[str, dict[str, str]]:
    """Heads accepted by eye though their seam fails the checks: breed -> {"accept": "KEEP:BLEND", "reason": ...}."""
    out = I.import_config().get("conditioning", {})
    for breed, entry in out.items():
        if len(parse_attempts(entry["accept"])) != 1 or not entry.get("reason"):
            raise ValueError(f"conditioning.{breed}: expected one attempt in 'accept' and a 'reason'")
    return out


def accept(result: dict[str, Any], entry: dict[str, str]) -> dict[str, Any]:
    """File a failed result whose attempt was accepted by eye as passed, keeping the checks it failed."""
    best = result.get("best")
    if result["status"] != "failed" or "error" in result or not best or "error" in best:
        return result
    return {**{k: v for k, v in result.items() if k != "best"}, "status": "passed", "chosen": best,
            "accepted": {"attempt": entry["accept"], "reason": entry["reason"], "failed_checks": best["reasons"]}}


def blender() -> tuple[Path, dict[str, str]]:
    executable = Path(os.environ.get("PETPOP_BLENDER") or shutil.which("blender") or "")
    if not executable.is_file():
        raise SystemExit("Blender not found; set PETPOP_BLENDER to its executable")
    executable = executable.resolve()  # the Mac app finds its bundled Python from the real path, not a symlink
    return executable, I._blender_environment(executable)


def stem(breed: str) -> str:
    return f"{breed}__head"


def side_files(oriented: Path, breed: str) -> list[Path]:
    """The MTL and textures that go with a head's OBJ."""
    return [p for p in sorted(oriented.iterdir()) if p.is_file() and p.name != f"{stem(breed)}.obj"]


def with_material(obj_text: str, source_obj: str, mtl_name: str) -> str:
    """Give an OBJ Blender wrote without materials the source's mtllib and (single) usemtl back."""
    materials = [ln.split(None, 1)[1].strip() for ln in source_obj.splitlines() if ln.startswith("usemtl ")]
    lines = [ln for ln in obj_text.splitlines() if not ln.startswith(("mtllib ", "usemtl "))]
    head = [f"mtllib {mtl_name}"]
    if len(set(materials)) == 1:
        first_face = next((i for i, ln in enumerate(lines) if ln.startswith("f ")), len(lines))
        lines.insert(first_face, f"usemtl {materials[0]}")
    return "\n".join(head + lines) + "\n"


def file_result(breed: str, out: Path, oriented: Path, work: Path, result: dict[str, Any]) -> Path:
    """Move a finished breed into passed/ or failed/ with its MTL and textures; returns its folder."""
    status = result["status"]
    folder = out / status / breed
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    mtl = f"{stem(breed)}.mtl"
    source_obj = (oriented / f"{stem(breed)}.obj").read_text()
    for p in side_files(oriented, breed):
        shutil.copy2(p, folder / p.name)
    if status == "passed":
        made = work / f"{stem(breed)}.obj"
        if not made.is_file():   # accepted by hand: the best attempt is the result
            made = work / f"{stem(breed)}_best.obj"
        (folder / f"{stem(breed)}.obj").write_text(with_material(made.read_text(), source_obj, mtl))
    else:
        best = work / f"{stem(breed)}_best.obj"
        if best.is_file():
            (folder / best.name).write_text(with_material(best.read_text(), source_obj, mtl))
        blend = work / f"{stem(breed)}_best.blend"
        if blend.is_file():
            shutil.copy2(blend, folder / blend.name)
        shutil.copy2(oriented / f"{stem(breed)}.obj", folder / f"{stem(breed)}_oriented.obj")
        log = work / "blender.log"
        if log.is_file():
            shutil.copy2(log, folder / log.name)
    (folder / "report.json").write_text(json.dumps({"breed_id": breed, **result}, indent=1) + "\n")
    return folder


def oriented_heads(source: Path) -> dict[str, Path]:
    """Every oriented head step 03 wrote: breed -> its folder (<breed>/<breed>__head.obj, MTL and textures)."""
    if not source.is_dir():
        return {}
    return {d.name: d for d in sorted(source.iterdir()) if d.is_dir() and (d / f"{stem(d.name)}.obj").is_file()}


def condition_breed(breed: str, oriented: Path, out: Path, attempts: str, executable: Path, env: dict[str, str],
                    timeout: float, accepted: dict[str, str] | None = None) -> dict[str, Any]:
    started = time.monotonic()
    work = out / "work" / breed
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    command = [str(executable), "--background", "--factory-startup", "--python-exit-code", "1", "--python",
               str(DRIVER), "--", "--input", str(oriented / f"{stem(breed)}.obj"), "--work", str(work),
               "--attempts", attempts, "--conditioner", str(CONDITIONER)]
    error = None
    with (work / "blender.log").open("w") as log:
        try:
            subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, env=env, timeout=timeout, check=False)
        except subprocess.TimeoutExpired:
            error = f"Blender timed out after {timeout:.0f} s"
    result_path = work / "result.json"
    if error is None and not result_path.is_file():
        error = "Blender wrote no result (crashed?)"
    result = (json.loads(result_path.read_text()) if error is None
              else {"status": "failed", "stage": "blender", "error": error})
    result["seconds"] = round(time.monotonic() - started, 1)
    if accepted:
        result = accept(result, accepted)
    folder = file_result(breed, out, oriented, work, result)
    shutil.rmtree(work, ignore_errors=True)
    return {"breed_id": breed, "folder": str(folder), **result}


def line_for(result: dict[str, Any], out: Path) -> str:
    breed, status = result["breed_id"], result["status"]
    where = Path(result["folder"]).relative_to(out) if "folder" in result else ""
    if "error" in result:
        return f"FAIL {breed}: {result['error']} ({result.get('stage', '?')}) {where}"
    pick = result.get("chosen") if status == "passed" else result.get("best")
    if not pick:
        return f"FAIL {breed}: every attempt errored {where}"
    a = pick["after"]
    figures = (f"{pick['keep_side'].lower()} side, blend {pick['blend_rings']}: crease p95 "
               f"{pick['before']['crease_p95']:.1f}° → {a['crease_p95']:.1f}° (limit {a['crease_limit']:.1f}°)")
    not_quads = (pick.get("quads_at_seam") or {}).get("left", 0)
    if not_quads:
        figures += f"; {not_quads} face(s) at the seam not made quads (each half)"
    if status == "passed" and "accepted" in result:
        return f"ACCEPTED {breed}: fails {', '.join(result['accepted']['failed_checks'])} but accepted by eye; " \
               f"{figures} {where}"
    if status == "passed":
        return f"PASS {breed}: {figures} {where}"
    return f"FAIL {breed}: {', '.join(pick['reasons'])}; best {figures}; " \
           f"{a['failing_seam_vertices']} seam vertices selected {where}"


def compact(result: dict[str, Any]) -> dict[str, Any]:
    """A results.jsonl/failures.jsonl line: the verdicts, not every attempt's statistics."""
    keep = {k: result[k] for k in ("breed_id", "status", "folder", "stage", "error", "seconds", "accepted")
            if k in result}
    pick = result.get("chosen") or result.get("best")
    if pick:
        keep["attempt"] = {k: pick.get(k) for k in ("keep_side", "blend_rings", "reasons", "before", "after")}
    keep["attempts_tried"] = len(result.get("attempts", []))
    return keep


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source", type=Path, default=DEFAULT_SOURCE,
                    help="the oriented heads, <breed>/<breed>__head.obj (step 03's output)")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--breed", action="append", default=[], help="breed id; repeatable (default: every head)")
    ap.add_argument("--jobs", type=int, default=max(1, min(4, (os.cpu_count() or 2) // 2)),
                    help="Blender processes at once")
    ap.add_argument("--attempts", default=DEFAULT_ATTEMPTS, help="KEEP:BLEND_RINGS in order, comma-separated")
    ap.add_argument("--timeout", type=float, default=900.0, help="seconds per breed")
    group = ap.add_mutually_exclusive_group()
    group.add_argument("--force", action="store_true", help="redo breeds already filed under passed/ or failed/")
    group.add_argument("--retry-failed", action="store_true", help="redo the breeds filed under failed/")
    args = ap.parse_args(argv)
    parse_attempts(args.attempts)
    by_hand = accepted_by_hand()
    out = args.out.resolve()
    heads = oriented_heads(args.source)
    selected = set(args.breed)
    unknown = selected - set(heads)
    if unknown:
        raise SystemExit(f"no oriented head for {sorted(unknown)} in {args.source}: run step 03 first "
                         f"(python scripts/heads/03_orient.py --breed {' --breed '.join(sorted(unknown))})")
    if not heads:
        raise SystemExit(f"no oriented heads in {args.source}: run step 03 first (python scripts/heads/03_orient.py)")
    todo, skipped = [], []
    for breed in heads:
        if selected and breed not in selected:
            continue
        passed, failed = (out / "passed" / breed / "report.json").is_file(), (out / "failed" / breed / "report.json").is_file()
        if not args.force and (passed or (failed and not args.retry_failed)):
            skipped.append(breed)
            continue
        if passed or failed:
            shutil.rmtree(out / ("passed" if passed else "failed") / breed, ignore_errors=True)
        todo.append(breed)
    executable, env = blender()
    out.mkdir(parents=True, exist_ok=True)
    print(f"{len(todo)} heads to condition with {args.jobs} Blender process(es); {len(skipped)} already filed "
          f"(--force or --retry-failed to redo). Output: {out}", flush=True)
    lock = threading.Lock()
    results: list[dict[str, Any]] = []
    started = time.monotonic()
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futures = {}
        for breed in todo:
            entry = by_hand.get(breed)
            futures[pool.submit(condition_breed, breed, heads[breed], out,
                                entry["accept"] if entry else args.attempts, executable, env, args.timeout,
                                entry)] = breed
        for n, future in enumerate(as_completed(futures), 1):
            breed = futures[future]
            try:
                result = future.result()
            except Exception as exc:  # a bug in filing one breed must not stop the others
                result = {"breed_id": breed, "status": "failed", "stage": "filing",
                          "error": f"{type(exc).__name__}: {exc}"}
            results.append(result)
            with lock:
                print(f"[{n}/{len(todo)}] {line_for(result, out)}", flush=True)
                with (out / "results.jsonl").open("a") as fh:
                    fh.write(json.dumps(compact(result)) + "\n")
                if result["status"] != "passed":
                    with (out / "failures.jsonl").open("a") as fh:
                        fh.write(json.dumps(compact(result)) + "\n")
    shutil.rmtree(out / "work", ignore_errors=True)
    failed = sorted(r["breed_id"] for r in results if r["status"] != "passed")
    summary = {"out": str(out), "attempts": args.attempts, "conditioned": len(results),
               "passed": len(results) - len(failed), "failed": len(failed), "skipped": len(skipped),
               "failed_breeds": failed,
               "accepted_by_eye": sorted(r["breed_id"] for r in results if "accepted" in r),
               "minutes": round((time.monotonic() - started) / 60, 1)}
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
