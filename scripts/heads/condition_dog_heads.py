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
A passed head whose mesh is left with cracks (open or non-manifold edges, loose pieces) has them closed and stays
symmetric (pipelines/blender/repair_head_mesh.py, decision 176); its repair.json maps each face to the one it was.
--repair does only that to heads already filed. A breed already filed under passed/ or failed/ is skipped (resume),
unless --force; --retry-failed redoes failed/.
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

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))

import import_dog_heads as I  # noqa: E402
import steps  # noqa: E402

DRIVER = ROOT / "pipelines" / "blender" / "condition_dog_head.py"
REPAIRER = ROOT / "pipelines" / "blender" / "repair_head_mesh.py"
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


def _faces(text: str) -> tuple[np.ndarray, list[list[int]]]:
    """An OBJ's positions and each face's vertices (0-based)."""
    v, faces = [], []
    for ln in text.splitlines():
        if ln.startswith("v "):
            v.append([float(x) for x in ln.split()[1:4]])
        elif ln.startswith("f "):
            faces.append([int(c.split("/")[0]) - 1 for c in ln.split()[1:]])
    return np.asarray(v, float).reshape(-1, 3), faces


def defects(text: str) -> dict[str, int]:
    """What keeps a head's mesh from being one closed surface: open edges (an edge of one face), non-manifold edges
    (of three or more) and pieces (sets of faces joined by edges) beyond the first. Coincident vertices count as one."""
    v, faces = _faces(text)
    _, canon = np.unique(v, axis=0, return_inverse=True)
    canon = canon.ravel()
    edges: dict[tuple[int, int], list[int]] = {}
    for i, f in enumerate(faces):
        for a, b in zip(f, f[1:] + f[:1]):
            a, b = canon[a], canon[b]
            edges.setdefault((min(a, b), max(a, b)), []).append(i)
    parent = list(range(len(faces)))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for fs in edges.values():
        for g in fs[1:]:
            parent[find(g)] = find(fs[0])
    return {"open_edges": sum(len(fs) == 1 for fs in edges.values()),
            "non_manifold_edges": sum(len(fs) > 2 for fs in edges.values()),
            "pieces": len({find(i) for i in range(len(faces))})}


def healthy(found: dict[str, int]) -> bool:
    return found["open_edges"] == found["non_manifold_edges"] == 0 and found["pieces"] <= 1


def face_map(before: str, after: str) -> list[int]:
    """For each face of the repaired head (after), the face of the head it was repaired from (before) with the same
    corners, or -1 for a face the repair made. A corner is matched to the vertex within 0.0001 mm of it."""
    from scipy.spatial import cKDTree
    v0, f0 = _faces(before)
    v1, f1 = _faces(after)
    _, canon = np.unique(v0, axis=0, return_inverse=True)
    canon = canon.ravel()
    dist, near = cKDTree(v0).query(v1)
    same = np.where(dist < 1e-4, canon[near], -1)
    old = {frozenset(canon[c] for c in f): i for i, f in enumerate(f0)}
    return [old.get(frozenset(int(same[c]) for c in f), -1) if all(same[c] >= 0 for c in f) else -1 for f in f1]


def repair_head(breed: str, folder: Path, executable: Path, env: dict[str, str]) -> dict[str, Any] | None:
    """Close the cracks a passed head was left with (decision 176): pipelines/blender/repair_head_mesh.py, in place.
    None for a head with none. Writes repair.json (what was wrong, what it did, and for each face of the repaired
    head the face it was, face_from, -1 for a new one, so what later steps hold per face can follow) and adds a
    summary to report.json. RuntimeError if the mesh could not be closed; the head is then left as it was."""
    path = folder / f"{stem(breed)}.obj"
    text = path.read_text()
    found = defects(text)
    if healthy(found):
        return None
    work = folder / f"{stem(breed)}__repairing.obj"
    proc = subprocess.run([str(executable), "--background", "--factory-startup", "--python-exit-code", "1",
                           "--python", str(REPAIRER), "--", "--input", str(path), "--output", str(work)],
                          capture_output=True, text=True, env=env)
    line = next((ln for ln in proc.stdout.splitlines() if ln.startswith("[repair] {")), None)
    done = json.loads(line[len("[repair] "):]) if line else None
    try:
        repaired = with_material(work.read_text(), text, f"{stem(breed)}.mtl") if work.is_file() else ""
    finally:
        work.unlink(missing_ok=True)
    after = defects(repaired) if repaired else None
    if done is None or proc.returncode or not after or not healthy(after):
        tail = [ln for ln in (proc.stdout + proc.stderr).splitlines() if ln.strip()][-3:]
        raise RuntimeError(f"{breed}: the mesh could not be closed ({after or ' | '.join(tail)})")
    face_from = face_map(text, repaired)
    summary = {"before": found, "after": after, "faces": [len(_faces(text)[1]), len(face_from)],
               "loose_faces": done["loose_faces"], "cut_faces": done["cut_faces"],
               "new_faces": sum(f < 0 for f in face_from),
               "faces_gone": len(_faces(text)[1]) - len({f for f in face_from if f >= 0})}
    path.write_text(repaired)
    (folder / "repair.json").write_text(json.dumps({"breed_id": breed, **summary, "face_from": face_from}) + "\n")
    report = folder / "report.json"
    if report.is_file():
        r = json.loads(report.read_text())
        r["repair"] = summary
        report.write_text(json.dumps(r, indent=1) + "\n")
    return summary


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
    if result["status"] == "passed":
        try:
            fixed = repair_head(breed, folder, executable, env)
        except RuntimeError as exc:   # filed as conditioned; the open mesh is reported, not hidden
            fixed = {"error": str(exc)}
        if fixed:
            result["repair"] = fixed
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
        return f"PASS {breed}: {figures}{repair_note(result.get('repair'))} {where}"
    return f"FAIL {breed}: {', '.join(pick['reasons'])}; best {figures}; " \
           f"{a['failing_seam_vertices']} seam vertices selected {where}"


def repair_note(fixed: dict[str, Any] | None) -> str:
    if not fixed:
        return ""
    if "error" in fixed:
        return f"; NOT CLOSED: {fixed['error']}"
    b = fixed["before"]
    return (f"; cracks closed ({b['open_edges']} open edges, {b['pieces'] - 1} loose pieces): "
            f"{fixed['faces_gone']} faces gone, {fixed['new_faces']} new")


def repair_passed(breeds: list[str], out: Path) -> int:
    """--repair: close the cracks of heads already filed under passed/ (decision 176); a sound head is left as it is."""
    executable, env = blender()
    bad = 0
    for breed in breeds:
        folder = out / "passed" / breed
        try:
            fixed = repair_head(breed, folder, executable, env)
        except RuntimeError as exc:
            print(f"FAIL {exc}", flush=True)
            bad += 1
            continue
        print(f"{'REPAIRED' if fixed else 'SOUND'} {breed}{repair_note(fixed)}", flush=True)
    return 1 if bad else 0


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
    group.add_argument("--repair", action="store_true",
                       help="only close the cracks of heads already filed under passed/ (decision 176), in place; "
                            "then 05_face_regions.py --follow-repair carries step 05 and the views over")
    args = ap.parse_args(argv)
    if args.repair:
        filed = sorted(d.name for d in (args.out / "passed").iterdir() if (d / f"{stem(d.name)}.obj").is_file())
        unknown = set(args.breed) - set(filed)
        if unknown:
            raise SystemExit(f"not filed under passed/: {sorted(unknown)}")
        return repair_passed(args.breed or filed, args.out.resolve())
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
