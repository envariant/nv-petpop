#!/usr/bin/env python3
"""Group every conditioned breed head's faces by the part of the face they belong to.

    python scripts/group_head_regions.py [--breed beagle ...] [--source DIR] [--out DIR] [--jobs 3] [--no-render]

The regions are eyes, nose, brows, muzzle, ears, crest (a crest or topknot of hair; most breeds have none) and face
(everything else). Blender labels each head (pipelines/blender/head_face_regions.py, which describes how) and each
result is filed and printed the moment it is ready.

Input (default var/imports/dog-heads/conditioned/passed/): <breed>/<breed>__head.obj with its MTL and textures, as
scripts/condition_dog_heads.py files them (Y up, Z front, mirrored about X = 0).
Output (default var/imports/dog-heads/face-regions/), per breed:
    <breed>__head.obj      the conditioned OBJ with its faces gathered into one "g <region>" block per region;
                           vertices, UVs, normals and every face's indices are the input's, only the face order changes
    <breed>__head.mtl and the textures, copied
    regions.json           region names, face_region (one region index per face of the grouped OBJ, in its order),
                           source_face (that face's index in the conditioned OBJ), landmarks, each region's share of
                           the surface, notes
    <breed>__front.png, __side.png, __top.png, __three_quarter.png   the head coloured by region (unless --no-render)
and review.html (every head's renders and shares), results.jsonl (one line per head as it finishes), summary.json.
In Blender, import with "Split by Group" for one object per region, or with "Vertex Groups" to keep one mesh (a vertex
on a boundary is then in both regions' groups).

A breed whose labelling needs a nudge gets parameter overrides under "face_regions" in
data/breeds/dog_head_import.json, e.g. {"pekingese": {"crest": false}}; the parameters are the driver's PARAMS.
Exit 0 when every selected head was labelled, 1 otherwise.
"""
from __future__ import annotations

import argparse
import html
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "pipelines" / "blender"))

import import_dog_heads as I  # noqa: E402
import head_face_regions as G  # noqa: E402  (the driver: its names and parameters; numpy only outside Blender)

DRIVER = ROOT / "pipelines" / "blender" / "head_face_regions.py"
DEFAULT_SOURCE = I.WORK / "conditioned" / "passed"
DEFAULT_OUT = I.WORK / "face-regions"
VIEWS = ("front", "side", "top", "three_quarter")


def overrides() -> dict[str, dict[str, Any]]:
    """Per-breed parameter overrides from the import config's "face_regions"; unknown parameters are refused."""
    out = I.import_config().get("face_regions", {})
    for breed, params in out.items():
        unknown = set(params) - set(G.PARAMS)
        if unknown:
            raise ValueError(f"face_regions.{breed}: unknown parameter(s) {sorted(unknown)}; known: {sorted(G.PARAMS)}")
    return out


def with_groups(obj_text: str, face_region: list[int], names: tuple[str, ...] = G.REGIONS) -> tuple[str, list[int]]:
    """The OBJ with its faces gathered by region, each region one "g <region>" block in the order of names (so Blender's
    "Split by Group" gives one object per region), and the input face index of every output face. Every other line is
    kept as it is; the OBJ's own g lines are dropped. Refuses an OBJ with anything but faces after its first face (a
    material or smoothing switch would then apply to other faces)."""
    lines = [ln for ln in obj_text.splitlines() if not ln.startswith("g ")]
    first = next((i for i, ln in enumerate(lines) if ln.startswith("f ")), len(lines))
    head, faces = lines[:first], lines[first:]
    if any(not ln.startswith("f ") for ln in faces if ln.strip()):
        raise ValueError("the OBJ has lines other than faces among its faces; cannot gather them by region")
    faces = [ln for ln in faces if ln.strip()]
    if len(faces) != len(face_region):
        raise ValueError(f"the OBJ has {len(faces)} faces but the labels cover {len(face_region)}")
    out, order = list(head), []
    for k, name in enumerate(names):
        mine = [i for i, r in enumerate(face_region) if r == k]
        if mine:
            out.append(f"g {name}")
            out.extend(faces[i] for i in mine)
            order.extend(mine)
    return "\n".join(out) + "\n", order


def heads(source: Path) -> dict[str, Path]:
    return {d.name: d / f"{d.name}__head.obj" for d in sorted(source.iterdir())
            if d.is_dir() and (d / f"{d.name}__head.obj").is_file()}


def file_result(result: dict[str, Any], source_obj: Path, folder: Path) -> dict[str, Any]:
    """Write the grouped OBJ and copy the MTL and textures next to the driver's regions.json and renders."""
    if result["status"] != "labelled":
        return result
    regions = json.loads((folder / "regions.json").read_text())
    text, order = with_groups(source_obj.read_text(), regions["face_region"])
    (folder / source_obj.name).write_text(text)
    regions["face_region"] = [regions["face_region"][i] for i in order]   # in the grouped OBJ's face order
    regions["source_face"] = order                                         # that face's index in the conditioned OBJ
    (folder / "regions.json").write_text(json.dumps(regions) + "\n")
    for p in source_obj.parent.iterdir():
        if p.is_file() and p.suffix.lower() in (".mtl", ".png", ".jpg", ".jpeg"):
            shutil.copy2(p, folder / p.name)
    return result


def line_for(result: dict[str, Any]) -> str:
    breed = result["breed_id"]
    if result["status"] != "labelled":
        return f"FAIL {breed}: {result.get('error', 'no result')}"
    share = "  ".join(f"{k} {100 * v:.1f}%" for k, v in result["share"].items())
    notes = f"; {'; '.join(result['notes'])}" if result.get("notes") else ""
    return f"OK {breed}: {share}{notes}"


def write_review(out: Path, results: list[dict[str, Any]]) -> None:
    def rgb(k: int) -> str:
        return ",".join(str(round(255 * c)) for c in G.COLOURS[k])
    swatches = "".join(f'<span class="sw" style="background:rgb({rgb(k)})"></span>{html.escape(name)} '
                       for k, name in enumerate(G.REGIONS))
    rows = []
    for r in sorted(results, key=lambda r: r["breed_id"]):
        b = html.escape(r["breed_id"])
        if r["status"] != "labelled":
            rows.append(f"<tr><th>{b}</th><td colspan=5 class=err>{html.escape(r.get('error', ''))}</td></tr>")
            continue
        imgs = "".join(f'<td><img src="{b}/{b}__{v}.png" loading=lazy></td>' for v in VIEWS
                       if (out / r["breed_id"] / f"{r['breed_id']}__{v}.png").is_file())
        share = "<br>".join(f"{html.escape(k)} {100 * v:.1f}%" for k, v in r["share"].items())
        notes = "<br>".join(html.escape(n) for n in r.get("notes", []))
        rows.append(f"<tr><th>{b}</th>{imgs}<td class=s>{share}<div class=n>{notes}</div></td></tr>")
    (out / "review.html").write_text(
        "<!DOCTYPE html><meta charset=utf-8><title>Face regions</title><style>"
        "body{font:13px system-ui;background:#111;color:#ddd}img{width:200px}th{text-align:left;vertical-align:top}"
        ".sw{display:inline-block;width:12px;height:12px;margin:0 3px 0 10px;vertical-align:middle}"
        ".s{vertical-align:top;white-space:nowrap}.n,.err{color:#f96}</style>"
        f"<h1>Face regions</h1><p>{swatches}</p><table>{''.join(rows)}</table>\n")


def run_chunk(chunk: list[str], sources: dict[str, Path], out: Path, render: bool, params_path: Path | None,
              executable: Path, env: dict[str, str], report) -> None:
    command = [str(executable), "--background", "--factory-startup", "--python-exit-code", "1", "--python", str(DRIVER),
               "--", "--work", str(out)]
    for breed in chunk:
        command += ["--head", f"{breed}={sources[breed]}"]
    if render:
        command.append("--render")
    if params_path:
        command += ["--overrides", str(params_path)]
    seen = set()
    with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env, text=True) as proc:
        for ln in proc.stdout:
            if ln.startswith("[regions] {"):
                result = json.loads(ln[len("[regions] "):])
                seen.add(result["breed_id"])
                report(result)
    for breed in chunk:
        if breed not in seen:
            report({"breed_id": breed, "status": "failed", "error": "Blender stopped before this head (crashed?)"})


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--breed", action="append", default=[], help="breed id; repeatable (default: every head)")
    ap.add_argument("--jobs", type=int, default=max(1, min(4, (os.cpu_count() or 2) // 2)),
                    help="Blender processes at once")
    ap.add_argument("--no-render", action="store_true", help="skip the review renders")
    args = ap.parse_args(argv)
    sources = heads(args.source)
    selected = args.breed or sorted(sources)
    unknown = set(selected) - set(sources)
    if unknown:
        raise SystemExit(f"no conditioned head for {sorted(unknown)} in {args.source}")
    params = overrides()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.jsonl").write_text("")
    params_path = None
    if params:
        params_path = out / "overrides.json"
        params_path.write_text(json.dumps(params, indent=1) + "\n")
    for breed in selected:
        shutil.rmtree(out / breed, ignore_errors=True)
    from condition_dog_heads import blender
    executable, env = blender()
    jobs = max(1, min(args.jobs, len(selected)))
    chunks = [selected[i::jobs] for i in range(jobs)]
    print(f"{len(selected)} heads to group with {jobs} Blender process(es). Output: {out}", flush=True)
    lock = threading.Lock()
    results: list[dict[str, Any]] = []
    started = time.monotonic()

    def report(result: dict[str, Any]) -> None:
        with lock:
            try:
                result = file_result(result, sources[result["breed_id"]], out / result["breed_id"])
            except Exception as exc:  # a bug in filing one head must not stop the others
                result = {**result, "status": "failed", "error": f"filing: {type(exc).__name__}: {exc}"}
            results.append(result)
            print(f"[{len(results)}/{len(selected)}] {line_for(result)}", flush=True)
            with (out / "results.jsonl").open("a") as fh:
                fh.write(json.dumps(result) + "\n")

    threads = [threading.Thread(target=run_chunk, args=(c, sources, out, not args.no_render, params_path,
                                                         executable, env, report)) for c in chunks]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    write_review(out, results)
    failed = sorted(r["breed_id"] for r in results if r["status"] != "labelled")
    summary = {"out": str(out), "heads": len(results), "labelled": len(results) - len(failed), "failed": failed,
               "with_notes": {r["breed_id"]: r["notes"] for r in results if r.get("notes")},
               "with_crest": sorted(r["breed_id"] for r in results if r.get("share", {}).get("crest", 0) > 0),
               "overrides": params, "minutes": round((time.monotonic() - started) / 60, 1)}
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
