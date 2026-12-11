#!/usr/bin/env python3
"""Step 06, unwrap: cut every head's seam at the back, unwrap it with minimum stretch and bake its artwork's diffuse
colour into one new texture on the new UVs.

    python scripts/heads/06_unwrap.py [--breed beagle ...] [--jobs 4] [--size 2048] [--iterations 100] [--no-render]
                                      [--ears attached|rim|cut]
    python scripts/heads/06_unwrap.py --sheets      # rebuild review.html and the contact sheets only, no Blender
    python scripts/heads/06_unwrap.py --labels-only [--breed ...]   # step 05's new labels onto the unwraps, no Blender
    (the same as python scripts/heads/unwrap_heads.py ...)

Input (default var/imports/dog-heads/05-face-regions/): <breed>/<breed>__head.obj, grouped by face region, with its
MTL and textures. Blender (pipelines/blender/unwrap_head.py, which describes each rule) finds the frontal plane through
the rearmost face seen from the front, marks the midline edges behind it as the seam, unwraps with Minimum Stretch,
stands the layout up (the face's midline vertical, the top of the head up), packs it, and bakes the base colour
(map_Kd) through the old UVs into a new texture on the new ones. Only the diffuse colour is kept: metallic,
roughness and normal maps are not carried on.

Output (default var/imports/dog-heads/06-unwrapped/), per breed:
    <breed>__head.obj           the grouped OBJ of step 05 with the new UVs: vertices, normals, faces, face order and
                                the region groups unchanged, every face's UV indices the new map's
    <breed>__head.mtl           one material, map_Kd only
    <breed>__head_basecolor.png the baked texture (--size pixels square)
    regions.json                step 05's (the region of every face, in the OBJ's face order), with the ears'
                                border as smoothed for the seam (ear_border says how many faces moved)
    unwrap.json                 the plane, the seam, the stretch, the bake check, notes
    <breed>__front.png, __back.png, __side.png, __three_quarter.png   the head with its new texture, the seam in red
    <breed>__uv.png             the baked texture with each face tinted by its region, as laid out
and, over every head in the folder: review.html, contact/unwrap-NN.png, results.jsonl, summary.json.

A head gets a note when its unwrap folds over itself (flipped faces) or lays part of it on nothing, when Minimum
Stretch failed on every setting and Angle Based was used, when much of its surface is laid out at more than twice or
less than half the head's mean texel density, or when the bake check differs from the artwork.
--labels-only carries step 05's labels onto heads already unwrapped, without Blender (carry_labels): when step 05
changed only labels (no vertex moved, no face added or removed) and the unwrap kept them as they were (ears
attached), the UVs do not depend on them, so each face keeps its UVs and texture and only the OBJ's grouping,
regions.json and the UV picture change. A head it cannot carry is named, to unwrap again.
Exit 0 when every selected head was unwrapped (or carried), 1 otherwise.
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

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sheets  # noqa: E402
import steps  # noqa: E402

ROOT = steps.ROOT
DRIVER = ROOT / "pipelines" / "blender" / "unwrap_head.py"
DEFAULT_SOURCE = steps.FACE_REGIONS
DEFAULT_OUT = steps.UNWRAPPED
VIEWS = ("front", "back", "side", "three_quarter")
SHEET_VIEWS = ("front", "back", "three_quarter", "uv")
LIMITS = {"flipped_faces": 0, "area_outside_half_to_double": 0.25, "bake_p95": 8.0}
REGION_TINT = {"eyes": (40, 40, 60), "nose": (230, 64, 77), "brows": (140, 204, 89), "muzzle": (242, 179, 89),
               "ears": (102, 153, 230), "crest": (179, 115, 230), "face": (217, 217, 204)}


def heads(source: Path) -> dict[str, Path]:
    """Every head step 05 labelled: breed -> its grouped OBJ."""
    out = {}
    for d in sorted(source.iterdir()) if source.is_dir() else []:
        obj, regions = d / f"{d.name}__head.obj", d / "regions.json"
        if d.is_dir() and obj.is_file() and regions.is_file():
            if json.loads(regions.read_text()).get("status") == "labelled":
                out[d.name] = obj
    return out


def with_uvs(obj_text: str, uv: np.ndarray, vertex: np.ndarray, loop_total: np.ndarray) -> str:
    """The OBJ with its UVs replaced: the vt lines are the new map's (one per distinct UV) and every face corner's vt
    index points into them. Blender keeps an OBJ's face and corner order, which is checked corner by corner against
    the loops' vertices. Every other line is kept."""
    lines = obj_text.splitlines()
    faces = [i for i, ln in enumerate(lines) if ln.startswith("f ")]
    if len(faces) != len(loop_total):
        raise ValueError(f"the OBJ has {len(faces)} faces, the unwrap {len(loop_total)}")
    key = np.round(uv.astype(np.float64), 6)
    distinct, index = np.unique(key, axis=0, return_inverse=True)
    index = index.ravel()
    starts = np.concatenate([[0], np.cumsum(loop_total)[:-1]])
    out_faces = {}
    for f, i in enumerate(faces):
        corners = lines[i].split()[1:]
        if len(corners) != loop_total[f]:
            raise ValueError(f"face {f} has {len(corners)} corners in the OBJ, {loop_total[f]} in the unwrap")
        new = []
        for k, c in enumerate(corners):
            parts = c.split("/")
            if int(parts[0]) - 1 != vertex[starts[f] + k]:
                raise ValueError(f"face {f}, corner {k}: the OBJ's vertex is not the unwrap's (face order changed?)")
            vn = parts[2] if len(parts) > 2 else ""
            new.append(f"{parts[0]}/{index[starts[f] + k] + 1}" + (f"/{vn}" if vn else ""))
        out_faces[i] = "f " + " ".join(new)
    vt_lines = [f"vt {u:.6f} {v:.6f}" for u, v in distinct]
    out, placed = [], False
    for i, ln in enumerate(lines):
        if ln.startswith("vt "):
            continue
        if not placed and (ln.startswith("vn ") or ln.startswith("f ") or ln.startswith("usemtl")
                           or ln.startswith("g ")) and any(x.startswith("v ") for x in lines[:i]):
            out.extend(vt_lines)
            placed = True
        out.append(out_faces.get(i, ln))
    return "\n".join(out) + "\n"


def material(obj_text: str, breed: str) -> str:
    name = next((ln.split(None, 1)[1].strip() for ln in obj_text.splitlines() if ln.startswith("usemtl ")), "head")
    return (f"# PetPop step 06: the artwork's diffuse colour, baked onto the unwrapped UVs\nnewmtl {name}\n"
            "Kd 1.000000 1.000000 1.000000\nKa 0.000000 0.000000 0.000000\nKs 0.000000 0.000000 0.000000\n"
            f"Ns 0.000000\nd 1.000000\nillum 1\nmap_Kd {breed}__head_basecolor.png\n")


def uv_picture(folder: Path, breed: str, uv: np.ndarray, loop_total: np.ndarray, face_region: list[int],
               size: int = 768) -> None:
    """The baked texture with every face tinted by its region where it lies in the layout."""
    from PIL import Image, ImageDraw
    base = Image.open(folder / f"{breed}__head_basecolor.png").convert("RGB").resize((size, size))
    tint = Image.new("RGB", (size, size), (0, 0, 0))
    mask = Image.new("L", (size, size), 0)
    dt, dm = ImageDraw.Draw(tint), ImageDraw.Draw(mask)
    names = list(REGION_TINT)
    starts = np.concatenate([[0], np.cumsum(loop_total)[:-1]])
    for f, (s, n) in enumerate(zip(starts, loop_total)):
        pts = [(float(u) * size, (1 - float(v)) * size) for u, v in uv[s:s + n]]
        dt.polygon(pts, fill=REGION_TINT[names[face_region[f]]])
        dm.polygon(pts, fill=110)
    Image.composite(tint, base, mask).save(folder / f"{breed}__uv.png")


VERDICTS = ("unwrap collapsed", "Minimum Stretch failed", "unwrap folds over", "stretch:", "bake differs")


def flipped(st: dict[str, Any]) -> int:
    """Flipped faces; a report from before faces were counted gave triangles, about two to a quad."""
    return st["flipped_faces"] if "flipped_faces" in st else (st.get("flipped_triangles", 0) + 1) // 2


def verdict(result: dict[str, Any]) -> list[str]:
    """The driver's notes, then a note for every limit the head is past (recomputed, so applying it again is safe)."""
    notes = [n for n in result.get("notes", []) if not n.startswith(VERDICTS)]
    st, check = result["stretch"], result["bake"]["check"]
    if st.get("collapsed_area", 0) > 0.001:
        notes.append(f"unwrap collapsed: {100 * st['collapsed_area']:.0f}% of the surface laid out on nothing")
    method = result.get("unwrap", {}).get("method", "MINIMUM_STRETCH")
    if method != "MINIMUM_STRETCH":
        notes.append(f"Minimum Stretch failed on every setting; unwrapped {method.replace('_', ' ').lower()}")
    if flipped(st) > LIMITS["flipped_faces"]:
        notes.append(f"unwrap folds over: {flipped(st)} flipped faces")
    if st["area_outside_half_to_double"] > LIMITS["area_outside_half_to_double"]:
        notes.append(f"stretch: {100 * st['area_outside_half_to_double']:.0f}% of the surface at more than twice or "
                     "less than half the mean texel density")
    if check["p95"] > LIMITS["bake_p95"]:
        notes.append(f"bake differs from the artwork (p95 {check['p95']:.0f}/255)")
    return notes


def file_result(result: dict[str, Any], source_obj: Path, folder: Path) -> dict[str, Any]:
    """Write the OBJ with the new UVs, the MTL, regions.json and the UV picture beside the driver's output."""
    if result["status"] != "unwrapped":
        return result
    breed = result["breed_id"]
    data = np.load(folder / "uv.npz")
    text = source_obj.read_text()
    (folder / source_obj.name).write_text(with_uvs(text, data["uv"], data["vertex"], data["loop_total"]))
    (folder / f"{breed}__head.mtl").write_text(material(text, breed))
    face_region = json.loads((folder / "regions.json").read_text())["face_region"]
    uv_picture(folder, breed, data["uv"], data["loop_total"], face_region)
    (folder / "uv.npz").unlink()
    result = {**result, "notes": verdict(result)}
    (folder / "unwrap.json").write_text(json.dumps(result, indent=1) + "\n")
    return result


def line_for(result: dict[str, Any]) -> str:
    breed = result["breed_id"]
    if result["status"] != "unwrapped":
        return f"FAIL {breed}: {result.get('error', 'no result')}"
    st = result["stretch"]
    text = (f"seam {result['seam']['length_mm']:.0f} mm behind z = {result['plane']['z_cut']:.1f}; angle stretch p50 "
            f"{st['angle_stretch']['p50']:.2f}, area off by 2x {100 * st['area_outside_half_to_double']:.0f}%, "
            f"bake p95 {result['bake']['check']['p95']:.0f}")
    notes = f"; {'; '.join(result['notes'])}" if result.get("notes") else ""
    return f"OK {breed}: {text}{notes}"


def everything(out: Path) -> list[dict[str, Any]]:
    """Every head's latest result: results.jsonl, replaced by its unwrap.json where that exists."""
    found: dict[str, dict[str, Any]] = {}
    log = out / "results.jsonl"
    if log.is_file():
        for ln in log.read_text().splitlines():
            if ln.strip():
                r = json.loads(ln)
                found[r["breed_id"]] = r
    for d in sorted(out.iterdir()) if out.is_dir() else []:
        p = d / "unwrap.json"
        if d.is_dir() and p.is_file():
            r = json.loads(p.read_text())
            found[r["breed_id"]] = r
    return [found[b] for b in sorted(found)]


def caption(r: dict[str, Any]) -> str:
    st = r["stretch"]
    return (f"seam {r['seam']['length_mm']:.0f} mm; angle p50 {st['angle_stretch']['p50']:.2f}; area off 2x "
            f"{100 * st['area_outside_half_to_double']:.0f}%; flipped {flipped(st)}; "
            f"bake p95 {r['bake']['check']['p95']:.0f}")


def write_review(out: Path, results: list[dict[str, Any]]) -> list[Path]:
    rows = []
    for r in results:
        b = html.escape(r["breed_id"])
        if r["status"] != "unwrapped":
            rows.append(f"<tr><th>{b}</th><td colspan=5 class=err>{html.escape(r.get('error', ''))}</td></tr>")
            continue
        imgs = "".join(f'<td><img src="{b}/{b}__{v}.png" loading=lazy></td>' for v in (*VIEWS, "uv")
                       if (out / r["breed_id"] / f"{r['breed_id']}__{v}.png").is_file())
        notes = "<br>".join(html.escape(n) for n in r.get("notes", []))
        rows.append(f"<tr><th>{b}</th>{imgs}<td class=s>{html.escape(caption(r))}<div class=n>{notes}</div></td></tr>")
    (out / "review.html").write_text(
        "<!DOCTYPE html><meta charset=utf-8><title>Unwrapped heads</title><style>"
        "body{font:13px system-ui;background:#111;color:#ddd}img{width:200px}th{text-align:left;vertical-align:top}"
        ".s{vertical-align:top;max-width:260px}.n,.err{color:#f96}</style>"
        f"<h1>Unwrapped heads</h1><p>The seam is red; the UV picture tints each face by its region.</p>"
        f"<table>{''.join(rows)}</table>\n")
    legend = [(name, rgb) for name, rgb in REGION_TINT.items()] + [("seam", (230, 26, 26))]
    return sheets.write(out, results, SHEET_VIEWS, "unwrap", caption, "unwrapped", legend)


def _obj_parts(text: str) -> tuple[list[str], list[str], list[list[tuple[int, int]]]]:
    """An OBJ's v lines, vt lines and faces as (vertex, vt) corners, 0-based (vt -1 where none)."""
    v, vt, faces = [], [], []
    for ln in text.splitlines():
        if ln.startswith("v "):
            v.append(ln)
        elif ln.startswith("vt "):
            vt.append(ln)
        elif ln.startswith("f "):
            corners = []
            for c in ln.split()[1:]:
                parts = c.split("/")
                corners.append((int(parts[0]) - 1, int(parts[1]) - 1 if len(parts) > 1 and parts[1] else -1))
            faces.append(corners)
    return v, vt, faces


def carry_labels(breed: str, source_obj: Path, folder: Path) -> dict[str, Any]:
    """A head already unwrapped takes step 05's new labels without unwrapping again: its UVs, texture, renders and
    unwrap.json are kept, the grouped OBJ becomes step 05's with each face's UVs as unwrapped (a face matched by its
    corners, in order), regions.json step 05's, and the UV picture is drawn again. Only for a head whose unwrap kept
    step 05's labels (ears attached) and whose mesh is unchanged (the same vertices, the same faces): raises
    ValueError, naming why, for any other, which needs unwrapping again."""
    old_regions = json.loads((folder / "regions.json").read_text())
    if set(old_regions.get("ear_border") or {}) - {"from"}:
        raise ValueError("its unwrap moved the ears' border (ears cut or rim): unwrap it again")
    new_text, old_text = source_obj.read_text(), (folder / source_obj.name).read_text()
    nv, _, nf = _obj_parts(new_text)
    ov, ovt, of = _obj_parts(old_text)
    if nv != ov:
        raise ValueError("its vertices moved since it was unwrapped: unwrap it again")
    uv_of = {tuple(c[0] for c in f): [c[1] for c in f] for f in of}
    if len(nf) != len(of) or any(tuple(c[0] for c in f) not in uv_of for f in nf):
        raise ValueError("its faces changed since it was unwrapped: unwrap it again")
    lines, out, placed, k = new_text.splitlines(), [], False, 0
    for i, ln in enumerate(lines):
        if ln.startswith("vt "):
            continue
        if not placed and (ln.startswith(("vn ", "f ", "usemtl", "g "))) and any(x.startswith("v ") for x in lines[:i]):
            out.extend(ovt)
            placed = True
        if ln.startswith("f "):
            uvs = uv_of[tuple(c[0] for c in nf[k])]
            corners = []
            for c, t in zip(ln.split()[1:], uvs):
                parts = c.split("/")
                vn = parts[2] if len(parts) > 2 else ""
                corners.append(f"{parts[0]}/{t + 1}" + (f"/{vn}" if vn else ""))
            ln, k = "f " + " ".join(corners), k + 1
        out.append(ln)
    (folder / source_obj.name).write_text("\n".join(out) + "\n")
    regions = json.loads((source_obj.parent / "regions.json").read_text())
    (folder / "regions.json").write_text(json.dumps({
        **regions, "ear_border": old_regions.get("ear_border") or {"from": "step 05's labels"},
        "labels_carried": True}) + "\n")
    uvs = np.array([[float(x) for x in t.split()[1:3]] for t in ovt])
    loop_uv = np.array([uvs[uv_of[tuple(c[0] for c in f)][j]] for f in nf for j in range(len(f))])
    uv_picture(folder, breed, loop_uv, np.array([len(f) for f in nf]), regions["face_region"])
    return json.loads((folder / "unwrap.json").read_text())


def run_chunk(chunk: list[str], sources: dict[str, Path], out: Path, args, executable: Path, env: dict[str, str],
              report) -> None:
    command = [str(executable), "--background", "--factory-startup", "--python-exit-code", "1", "--python",
               str(DRIVER), "--", "--work", str(out), "--size", str(args.size), "--margin", str(args.margin),
               "--iterations", str(args.iterations), "--ears", args.ears]
    for breed in chunk:
        command += ["--head", f"{breed}={sources[breed]}"]
    if not args.no_render:
        command.append("--render")
    seen = set()
    with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env, text=True) as proc:
        for ln in proc.stdout:
            if ln.startswith("[unwrap] {"):
                result = json.loads(ln[len("[unwrap] "):])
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
    ap.add_argument("--size", type=int, default=2048, help="the baked texture's size in pixels")
    ap.add_argument("--margin", type=int, default=16, help="island and bake margin in pixels")
    ap.add_argument("--iterations", type=int, default=100, help="Minimum Stretch iterations (decision 183)")
    ap.add_argument("--ears", choices=("attached", "rim", "cut"), default="attached",
                    help="attached: one island, the back seam only (decision 178, the default); rim: one island, "
                         "each ear opened along its rim; cut: each ear its own islands (decision 160)")
    ap.add_argument("--no-render", action="store_true", help="skip the review renders")
    ap.add_argument("--sheets", action="store_true", help="only rebuild review.html and the contact sheets")
    ap.add_argument("--labels-only", action="store_true",
                    help="no Blender: carry step 05's new labels onto heads already unwrapped (carry_labels)")
    args = ap.parse_args(argv)
    out = args.out.resolve()
    if args.sheets:
        every = everything(out)
        for r in every:   # the notes again from the measurements, so a changed limit shows
            if r["status"] == "unwrapped":
                r["notes"] = verdict(r)
                (out / r["breed_id"] / "unwrap.json").write_text(json.dumps(r, indent=1) + "\n")
        pages = write_review(out, every)
        print(f"{len(every)} heads: {out / 'review.html'} and {len(pages)} contact sheets in {out / 'contact'}")
        return 0
    sources = heads(args.source)
    selected = args.breed or sorted(sources)
    unknown = set(selected) - set(sources)
    if unknown:
        raise SystemExit(f"no labelled head for {sorted(unknown)} in {args.source}: run step 05 first")
    if args.labels_only:
        failed = []
        for breed in selected:
            try:
                carry_labels(breed, sources[breed], out / breed)
                print(f"{breed}: step 05's labels carried onto its unwrap", flush=True)
            except (ValueError, FileNotFoundError) as exc:
                failed.append(breed)
                print(f"{breed}: NOT CARRIED: {exc}", flush=True)
        pages = write_review(out, everything(out))
        print(f"{len(selected) - len(failed)} of {len(selected)} heads carried; {len(pages)} contact sheets")
        return 1 if failed else 0
    out.mkdir(parents=True, exist_ok=True)
    log = out / "results.jsonl"   # a --breed run keeps the other heads' lines
    kept = [ln for ln in (log.read_text().splitlines() if log.is_file() else [])
            if ln.strip() and json.loads(ln)["breed_id"] not in selected]
    log.write_text("".join(ln + "\n" for ln in kept))
    for breed in selected:
        shutil.rmtree(out / breed, ignore_errors=True)
    from condition_dog_heads import blender
    executable, env = blender()
    jobs = max(1, min(args.jobs, len(selected)))
    chunks = [c for c in (selected[i::jobs] for i in range(jobs)) if c]
    print(f"{len(selected)} heads to unwrap with {jobs} Blender process(es). Output: {out}", flush=True)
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
            with log.open("a") as fh:
                fh.write(json.dumps(result) + "\n")

    threads = [threading.Thread(target=run_chunk, args=(c, sources, out, args, executable, env, report))
               for c in chunks]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    every = everything(out)
    pages = write_review(out, every)
    failed_now = sorted(r["breed_id"] for r in results if r["status"] != "unwrapped")
    summary = {"out": str(out), "heads": len(every),
               "unwrapped": sum(r["status"] == "unwrapped" for r in every),
               "failed": sorted(r["breed_id"] for r in every if r["status"] != "unwrapped"),
               "with_notes": {r["breed_id"]: r["notes"] for r in every if r.get("notes")},
               "settings": {"size": args.size, "margin": args.margin, "iterations": args.iterations},
               "this_run": {"heads": len(results), "failed": failed_now,
                            "minutes": round((time.monotonic() - started) / 60, 1)},
               "contact_sheets": len(pages)}
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps({k: v for k, v in summary.items() if k != "with_notes"}, indent=2))
    return 1 if failed_now else 0


if __name__ == "__main__":
    raise SystemExit(main())
