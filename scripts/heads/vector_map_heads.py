#!/usr/bin/env python3
"""Step 07, vector-map: every head's own vector map, and its UVs and colour moved onto it (decision 189).

    python scripts/heads/07_vector_map.py [--breed beagle ...] [--jobs 4] [--budget 3000]
    python scripts/heads/07_vector_map.py --sheets      # rebuild the contact sheets only
    (the same as python scripts/heads/vector_map_heads.py ...)

Input (default var/imports/dog-heads/06-unwrapped/): <breed>/<breed>__head.obj with its UVs, regions.json, the MTL
and <breed>__head_basecolor.png.

Each head's vector map (vector_maps.py) is drawn from its layout: the island a superellipse, every region a spline
with a fixed number of nodes, symmetric across the axis, the eyes on one horizontal line. The structure is fixed: the node counts are not raised for
a head. A region its spline cannot follow within the fit aimed for keeps the spline anyway (decision 200): the head is
mapped, its notes and pictures say which border is loose and by how much. A head whose rim bends too far fails here
(its map is written, marked, with its pictures, to look at). A head that complies has its UVs moved onto its map
(uv_remap.py) and its colour resampled onto them.

Output (default var/imports/dog-heads/07-vector-map/), per breed:
    vector_map.json             the map: frame, island, every region's nodes, the fit, whether it complies
    <breed>__head.obj           step 06's OBJ with the new UVs, nothing else changed
    <breed>__head.mtl           step 06's
    <breed>__head_basecolor.png the colour resampled onto the new UVs (the same size as step 06's)
    regions.json                step 06's
    remap.json                  the measures of the move: squeeze, stretch, flipped triangles, how far the borders
                                ended from the map, seconds
    <breed>__layout.png         the head's own layout by region with its splines over it
    <breed>__vector.png         the vector map, its nodes marked (node 0 white)
    <breed>__mapped.png         the new texture with the map's outlines and the eye-line over it
and, over every head in the folder: results.jsonl, summary.json, contact/vector-map-NN.png.
Heads run in their own processes, --jobs at a time, each solver held to 3 threads.
Exit 0 when every selected head was mapped, 1 otherwise.
"""
from __future__ import annotations

import argparse
import json
import multiprocessing
import os
import shutil
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sheets  # noqa: E402
import steps  # noqa: E402

DEFAULT_SOURCE = steps.UNWRAPPED
DEFAULT_OUT = steps.VECTOR_MAPPED
THREADS = 3
LIMITS = {"flipped": 0, "squeeze_p0.1": 0.25, "stretch_p99.9": 5.0}   # beyond these a mapped head gets a note


def heads(source: Path) -> list[str]:
    return sorted(d.name for d in source.iterdir()
                  if d.is_dir() and (d / f"{d.name}__head.obj").is_file() and (d / "regions.json").is_file())


def notes(r: dict[str, Any]) -> list[str]:
    out = []
    if r.get("flipped", 0) > LIMITS["flipped"]:
        out.append(f"{r['flipped']} triangles turned over")
    if r.get("squeeze_p0.1", 1) < LIMITS["squeeze_p0.1"]:
        out.append(f"squeezed to {r['squeeze_p0.1']} of its share of texture in places")
    if r.get("stretch_p99.9", 1) > LIMITS["stretch_p99.9"]:
        out.append(f"stretched to {r['stretch_p99.9']} times its share of texture in places")
    return out


def map_head(breed: str, source: Path, out: Path, budget: int) -> dict[str, Any]:
    """One head, start to end (in its own process). Never raises: a failure is the result."""
    import numpy as np
    from PIL import Image
    import uv_remap as U
    import vector_maps as V
    t0 = time.time()
    src, dst = source / breed, out / breed
    dst.mkdir(parents=True, exist_ok=True)
    say = U.clock()
    result: dict[str, Any] = {"breed_id": breed}
    try:
        lay = V.layout(src, breed)
        vm = V.vector_map(lay, breed)
        (dst / "vector_map.json").write_text(json.dumps(vm) + "\n")
        V.pictures(vm, lay, dst / f"{breed}__layout.png", dst / f"{breed}__vector.png")
        result.update(island=vm["island"], rim_bend=round(vm["frame"]["rim_bend_most"], 4),
                      fit={r: round(m, 4) for r, (_, m) in vm["fit"].items()})
        if not vm["complies"]:
            return {**result, "status": "does not comply", "error": "; ".join(vm["breaches"]),
                    "seconds": round(time.time() - t0, 1)}
        new_uv, stats = U.remap(lay, vm, budget=budget, say=say)
        texture = Image.open(src / f"{breed}__head_basecolor.png")
        size = texture.size[0]
        img, _ = U.resample(lay.uv, new_uv, U.triangles(lay.faces), texture, size=size,
                            margin=round(U.MARGIN * size))
        img.save(dst / f"{breed}__head_basecolor.png")
        obj = src / f"{breed}__head.obj"
        (dst / obj.name).write_text(U.with_uvs(obj.read_text(), new_uv))
        for name in ("regions.json", f"{breed}__head.mtl"):
            if (src / name).is_file():
                shutil.copy2(src / name, dst / name)
        V.overlay(vm, img, dst / f"{breed}__mapped.png", U.EXT, U.MARGIN)
        result.update(status="mapped", **stats, seconds=round(time.time() - t0, 1))
        result["notes"] = vm.get("loose", []) + notes(result)
    except Exception as exc:  # one head's failure must not stop the others
        result.update(status="failed", error=f"{type(exc).__name__}: {exc}", seconds=round(time.time() - t0, 1))
    (dst / "remap.json").write_text(json.dumps(result, indent=1) + "\n")
    return result


def caption(r: dict[str, Any]) -> str:
    return (f"squeeze {r['squeeze_p0.1']}, stretch {r['stretch_p99.9']}, off the map {r['off_map_most']}, "
            f"{r['seconds']} s")


def everything(out: Path) -> list[dict[str, Any]]:
    return [json.loads((d / "remap.json").read_text()) for d in sorted(out.iterdir())
            if d.is_dir() and (d / "remap.json").is_file()] if out.is_dir() else []


def write_sheets(out: Path, results: list[dict[str, Any]]) -> list[Path]:
    import vector_maps as V
    legend = [(n, V.COLOURS[n]) for n in ("eyes", "nose", "brows", "muzzle", "ears", "crest", "face")]
    return sheets.write(out, results, ("layout", "vector", "mapped"), "vector-map", caption, "mapped", legend)


def line_for(r: dict[str, Any]) -> str:
    if r["status"] == "mapped":
        return f"{r['breed_id']}: {caption(r)}" + (f"; {'; '.join(r['notes'])}" if r.get("notes") else "")
    return f"{r['breed_id']}: {r['status'].upper()}: {r.get('error', '')}"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--breed", action="append", default=[], help="breed id; repeatable (default: every head)")
    ap.add_argument("--jobs", type=int, default=max(1, min(4, (os.cpu_count() or 2) // THREADS)),
                    help="heads at once, each in its own process")
    ap.add_argument("--budget", type=int, default=3000, help="solver iterations at most per head")
    ap.add_argument("--sheets", action="store_true", help="only rebuild the contact sheets")
    args = ap.parse_args(argv)
    out = args.out.resolve()
    if args.sheets:
        every = everything(out)
        pages = write_sheets(out, every)
        print(f"{len(every)} heads: {len(pages)} contact sheets in {out / 'contact'}")
        return 0
    available = heads(args.source)
    selected = args.breed or available
    unknown = set(selected) - set(available)
    if unknown:
        raise SystemExit(f"no unwrapped head for {sorted(unknown)} in {args.source}: run step 06 first")
    out.mkdir(parents=True, exist_ok=True)
    log = out / "results.jsonl"   # a --breed run keeps the other heads' lines
    kept = [ln for ln in (log.read_text().splitlines() if log.is_file() else [])
            if ln.strip() and json.loads(ln)["breed_id"] not in selected]
    log.write_text("".join(ln + "\n" for ln in kept))
    for breed in selected:
        shutil.rmtree(out / breed, ignore_errors=True)
    for var in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "VECLIB_MAXIMUM_THREADS", "MKL_NUM_THREADS"):
        os.environ.setdefault(var, str(THREADS))   # the workers inherit it
    jobs = max(1, min(args.jobs, len(selected)))
    print(f"{len(selected)} heads to map with {jobs} process(es). Output: {out}", flush=True)
    started = time.monotonic()
    results: list[dict[str, Any]] = []
    ctx = multiprocessing.get_context("spawn")
    with ProcessPoolExecutor(max_workers=jobs, mp_context=ctx, max_tasks_per_child=1) as pool:
        futures = {pool.submit(map_head, b, args.source.resolve(), out, args.budget): b for b in selected}
        for fut in as_completed(futures):
            try:
                r = fut.result()
            except Exception as exc:  # the worker itself died (memory, a signal)
                r = {"breed_id": futures[fut], "status": "failed", "error": f"worker: {type(exc).__name__}: {exc}"}
                (out / futures[fut]).mkdir(parents=True, exist_ok=True)
                (out / futures[fut] / "remap.json").write_text(json.dumps(r, indent=1) + "\n")
            results.append(r)
            print(f"[{len(results)}/{len(selected)}] {line_for(r)}", flush=True)
            with log.open("a") as fh:
                fh.write(json.dumps(r) + "\n")
    every = everything(out)
    pages = write_sheets(out, every)
    failed_now = sorted(r["breed_id"] for r in results if r["status"] != "mapped")
    summary = {"out": str(out), "heads": len(every),
               "mapped": sum(r["status"] == "mapped" for r in every),
               "does_not_comply": sorted(r["breed_id"] for r in every if r["status"] == "does not comply"),
               "failed": sorted(r["breed_id"] for r in every if r["status"] == "failed"),
               "with_notes": {r["breed_id"]: r["notes"] for r in every if r.get("notes")},
               "this_run": {"heads": len(results), "not_mapped": failed_now,
                            "minutes": round((time.monotonic() - started) / 60, 1)},
               "contact_sheets": len(pages)}
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps({k: v for k, v in summary.items() if k != "with_notes"}, indent=2))
    return 1 if failed_now else 0


if __name__ == "__main__":
    raise SystemExit(main())
