#!/usr/bin/env python3
"""Group every conditioned breed head's faces by the part of the face they belong to.

    python scripts/group_head_regions.py [--breed beagle ...] [--source DIR] [--out DIR] [--jobs 3] [--no-render]
    python scripts/group_head_regions.py --sheets      # rebuild review.html and the contact sheets only, no Blender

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
and, over every head in the output folder (a --breed run replaces only its own heads' entries):
    review.html            every head's renders, shares and notes
    contact/face-regions-NN.png   contact sheets: 12 heads a page, numbered alphabetically, each from the front,
                           three-quarter, side and top, with its shares and notes (in orange) and the region legend
    results.jsonl (one line per head), summary.json.
The review page and the contact sheets are read from each head's regions.json and renders, so after a head's folder
changes (a rerun with overrides, or an edited head taken back in) --sheets brings them up to date.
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
SHEET_VIEWS = ("front", "three_quarter", "side", "top")
PER_PAGE = 12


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


def everything(out: Path) -> list[dict[str, Any]]:
    """Every head's latest result in out: its line in results.jsonl, replaced by its regions.json when that exists
    (which is the head as it stands now, edited or not), sorted by breed."""
    found: dict[str, dict[str, Any]] = {}
    log = out / "results.jsonl"
    if log.is_file():
        for ln in log.read_text().splitlines():
            if ln.strip():
                r = json.loads(ln)
                found[r["breed_id"]] = r
    for d in sorted(out.iterdir()):
        p = d / "regions.json"
        if d.is_dir() and p.is_file():
            r = json.loads(p.read_text())
            found[r["breed_id"]] = {k: v for k, v in r.items() if k not in ("face_region", "source_face")}
    return [found[b] for b in sorted(found)]


def _font(size: int):
    from PIL import ImageFont
    for name in ("/System/Library/Fonts/Helvetica.ttc", "/System/Library/Fonts/Supplemental/Arial.ttf",
                 "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default(size)


def write_contact_sheets(out: Path, results: list[dict[str, Any]], per_page: int = PER_PAGE,
                         cell: int = 200) -> list[Path]:
    """Contact sheets of every head in out/contact/: per_page heads a page, two to a row, each from SHEET_VIEWS, numbered
    in alphabetical order, with each region's share and the notes in orange. Earlier sheets are removed first."""
    from PIL import Image, ImageDraw
    folder = out / "contact"
    folder.mkdir(exist_ok=True)
    for old in folder.glob("face-regions-*.png"):
        old.unlink()
    results = sorted(results, key=lambda r: r["breed_id"])
    big, small = _font(15), _font(12)
    legend, strip = 34, 38
    pages = []
    for p in range(0, len(results), per_page):
        heads_here = results[p:p + per_page]
        rows = (len(heads_here) + 1) // 2
        img = Image.new("RGB", (cell * 2 * len(SHEET_VIEWS), legend + rows * (cell + strip)), (17, 17, 17))
        dr = ImageDraw.Draw(img)
        x = 8
        for k, name in enumerate(G.REGIONS):
            dr.rectangle((x, 10, x + 14, 24), fill=tuple(round(255 * c) for c in G.COLOURS[k][:3]), outline=(120, 120, 120))
            dr.text((x + 19, 9), name, font=big, fill=(221, 221, 221))
            x += 30 + round(dr.textlength(name, font=big))
        page_no = f"page {p // per_page + 1} of {(len(results) + per_page - 1) // per_page}"
        dr.text((img.width - 8 - dr.textlength(page_no, font=big), 9), page_no, font=big, fill=(150, 150, 150))
        for i, r in enumerate(heads_here):
            b = r["breed_id"]
            ox, oy = (i % 2) * cell * len(SHEET_VIEWS), legend + (i // 2) * (cell + strip)
            for j, v in enumerate(SHEET_VIEWS):
                f = out / b / f"{b}__{v}.png"
                if f.is_file():
                    img.paste(Image.open(f).convert("RGB").resize((cell, cell)), (ox + j * cell, oy))
            dr.text((ox + 6, oy + 4), f"#{p + i + 1} {b}", font=big, fill=(255, 221, 0))
            if r.get("status") == "labelled":
                share = "  ".join(f"{k} {100 * s:.1f}%" for k, s in r.get("share", {}).items())
                dr.text((ox + 6, oy + cell + 3), share, font=small, fill=(200, 200, 200))
                notes = "; ".join(r.get("notes", []))
            else:
                notes = f"FAILED: {r.get('error', 'no result')}"
            if notes:
                dr.text((ox + 6, oy + cell + 19), notes, font=small, fill=(255, 153, 102))
        path = folder / f"face-regions-{p // per_page + 1:02d}.png"
        img.save(path)
        pages.append(path)
    return pages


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
    ap.add_argument("--sheets", action="store_true",
                    help="only rebuild review.html and the contact sheets from what is in --out")
    args = ap.parse_args(argv)
    if args.sheets:
        out = args.out.resolve()
        results = everything(out)
        write_review(out, results)
        pages = write_contact_sheets(out, results)
        print(f"{len(results)} heads: {out / 'review.html'} and {len(pages)} contact sheets in {out / 'contact'}")
        return 0
    sources = heads(args.source)
    selected = args.breed or sorted(sources)
    unknown = set(selected) - set(sources)
    if unknown:
        raise SystemExit(f"no conditioned head for {sorted(unknown)} in {args.source}")
    params = overrides()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    log = out / "results.jsonl"   # a --breed run keeps the other heads' lines
    kept = [ln for ln in (log.read_text().splitlines() if log.is_file() else [])
            if ln.strip() and json.loads(ln)["breed_id"] not in selected]
    log.write_text("".join(ln + "\n" for ln in kept))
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
    every = everything(out)
    write_review(out, every)
    pages = write_contact_sheets(out, every)
    failed_now = sorted(r["breed_id"] for r in results if r["status"] != "labelled")
    failed = sorted(r["breed_id"] for r in every if r["status"] != "labelled")
    summary = {"out": str(out), "heads": len(every), "labelled": len(every) - len(failed), "failed": failed,
               "with_notes": {r["breed_id"]: r["notes"] for r in every if r.get("notes")},
               "with_crest": sorted(r["breed_id"] for r in every if r.get("share", {}).get("crest", 0) > 0),
               "overrides": params, "this_run": {"heads": len(results), "failed": failed_now,
                                                 "minutes": round((time.monotonic() - started) / 60, 1)},
               "contact_sheets": len(pages)}
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))
    return 1 if failed_now else 0


if __name__ == "__main__":
    raise SystemExit(main())
