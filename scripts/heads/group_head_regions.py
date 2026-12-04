#!/usr/bin/env python3
"""Group every conditioned breed head's faces by the part of the face they belong to.

    python scripts/heads/group_head_regions.py [--breed beagle ...] [--source DIR] [--out DIR] [--jobs 3] [--no-render]
    python scripts/heads/group_head_regions.py --sheets      # rebuild review.html and the contact sheets only, no Blender
    python scripts/heads/group_head_regions.py --take-edit pug ~/Desktop/pug.obj   # take a head edited in Blender back in

The regions are eyes, nose, brows, muzzle, ears, crest (a crest or topknot of hair; most breeds have none) and face
(everything else). Blender labels each head (pipelines/blender/head_face_regions.py, which describes how) and each
result is filed and printed the moment it is ready.

Input (default var/imports/dog-heads/04-conditioned/passed/): <breed>/<breed>__head.obj with its MTL and textures, as
scripts/heads/condition_dog_heads.py files them (Y up, Z front, mirrored about X = 0).
Output (default var/imports/dog-heads/05-face-regions/), per breed:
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

A head edited by hand in Blender comes back with --take-edit BREED FILE: the OBJ exported from Blender with its
defaults (Forward -Z, Up Y, Scale 1) and "Object Groups" on: either the grouped OBJ imported with "Split by Group",
every object named for its region (Blender's "ears_ears" or "ears.001" are read as ears), to move faces between regions;
or imported as one mesh, to change the shape (no faces added or removed) with the head's current regions kept
(docs/PARTS.md 1f gives the Blender steps). The edit is checked against the
conditioned head (same frame, scale and place; meant to stay mirrored), the vertices that splitting by group
duplicated along the regions' borders are welded back, and the head's folder is rewritten and re-rendered:
    regions only changed   the conditioned OBJ regrouped, exactly as a labelling run writes it (source_face kept);
    the shape changed      the edited mesh, welded, regrouped, with the conditioned head's material (source_face null).
The file is kept in var/imports/dog-heads/05-face-regions/edits/<breed>.obj, and a later batch run takes that edit in
again instead of relabelling the breed; delete the file to have the breed labelled afresh.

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

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / "pipelines" / "blender"))

import import_dog_heads as I  # noqa: E402
import steps  # noqa: E402
import head_face_regions as G  # noqa: E402  (the driver: its names and parameters; numpy only outside Blender)

DRIVER = ROOT / "pipelines" / "blender" / "head_face_regions.py"
DEFAULT_SOURCE = steps.CONDITIONED / "passed"
DEFAULT_OUT = steps.FACE_REGIONS
EDITS = steps.FACE_REGION_EDITS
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
    """Contact sheets of every head in out/contact/: per_page heads a page, two to a row, each from SHEET_VIEWS,
    numbered in alphabetical order, with each region's share and the notes in orange. Earlier sheets are removed
    first."""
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
            swatch = tuple(round(255 * c) for c in G.COLOURS[k][:3])
            dr.rectangle((x, 10, x + 14, 24), fill=swatch, outline=(120, 120, 120))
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


def read_obj(text: str) -> dict[str, Any]:
    """The parts of an OBJ that taking an edit back in needs: positions, each face's corners as (v, vt, vn) with v
    0-based and vt and vn as written, the group (the last g or o line) of each face, and the vt, vn, mtllib, usemtl
    and s lines."""
    v: list[list[float]] = []
    out: dict[str, Any] = {"vt": [], "vn": [], "faces": [], "group": [], "mtllib": None, "usemtl": None, "s": None}
    group = None
    for ln in text.splitlines():
        t = ln.split()
        if not t:
            continue
        if t[0] == "v":
            v.append([float(x) for x in t[1:4]])
        elif t[0] in ("vt", "vn"):
            out[t[0]].append(ln)
        elif t[0] in ("g", "o"):
            group = ln[2:].strip()
        elif t[0] in ("mtllib", "usemtl", "s") and out[t[0]] is None:
            out[t[0]] = ln
        elif t[0] == "f":
            corners = []
            for c in t[1:]:
                parts = (c.split("/") + ["", ""])[:3]
                vi = int(parts[0])
                if any(x.startswith("-") for x in parts):
                    raise ValueError("the OBJ uses relative (negative) indices; export it from Blender")
                corners.append((vi - 1, parts[1], parts[2]))
            out["faces"].append(corners)
            out["group"].append(group)
    out["v"] = np.asarray(v, float).reshape(-1, 3)
    return out


def region_of(name: str | None) -> int:
    """A Blender object or group name read as a region: "ears", "ears_ears", "ears.001", "Ears"."""
    import re
    if name is not None:
        for candidate in (name, re.split(r"[._ ]", name)[0]):
            if candidate.lower() in G.REGIONS:
                return G.REGIONS.index(candidate.lower())
    raise ValueError(f"faces in group {name!r}: every object must be named for its region, one of {list(G.REGIONS)}")


def _turns() -> list[np.ndarray]:
    """The 24 turns of a cube: the axis swaps and flips a wrong Forward or Up setting can cause."""
    import itertools
    out = []
    for perm in itertools.permutations(range(3)):
        for signs in itertools.product((1, -1), repeat=3):
            r = np.zeros((3, 3))
            r[range(3), perm] = signs
            if np.linalg.det(r) > 0:
                out.append(r)
    return out


def check_frame(edited: np.ndarray, source: np.ndarray) -> None:
    """Refuse an edit that does not sit on the conditioned head: most of a hand-edited head is unchanged, so most of
    its vertices lie on the head's. When they do not, name the turn or scale that would put them there."""
    from scipy.spatial import cKDTree
    size = float(np.ptp(source, axis=0).max())
    tree = cKDTree(source)
    sample = edited[np.random.default_rng(0).choice(len(edited), min(len(edited), 3000), replace=False)]

    def off(points: np.ndarray) -> float:
        return float(np.median(tree.query(points)[0])) / size
    if off(sample) < 0.01:
        return
    tries = [(off(sample @ r.T * k), k, r) for k in (1, 1000, 0.001, 100, 0.01, 10, 0.1) for r in _turns()]
    best, k, r = min(tries, key=lambda t: t[0])
    if best < 0.01 and k != 1:
        raise ValueError(f"the edit is {1 / k:g} times the head's size: export it with Scale 1, and do not change "
                         "the scene's units")
    if best < 0.01:
        raise ValueError("the edit's axes are turned: import and export with Forward -Z and Up Y (Blender's "
                         "defaults), and do not clear or change the objects' rotation")
    raise ValueError("the edit does not sit on the conditioned head (half its vertices are more than "
                     f"{off(sample) * size:.1f} mm from it): was an object moved or scaled in Object Mode, or is "
                     "this another breed's head?")


def _open_edges(faces: list[list[int]]) -> int:
    from collections import Counter
    edges = Counter(tuple(sorted((f[i], f[i - 1]))) for f in faces for i in range(len(f)))
    return sum(1 for n in edges.values() if n == 1)


def _mirror_notes(co: np.ndarray, polys: list[list[int]], lab: np.ndarray) -> list[str]:
    m = G.Faces(co, polys)
    size = float(np.ptp(co, axis=0).max())
    notes = []
    off = G._nearest(co, co * [-1, 1, 1])
    gap = np.linalg.norm(co[off] - co * [-1, 1, 1], axis=1)
    if (gap > 1e-3 * size).mean() > 0.005:
        notes.append(f"edit: the mesh is not mirrored about X = 0 ({100 * (gap > 1e-3 * size).mean():.1f}% of "
                     "vertices have no mirror image)")
    twin = G._nearest(m.fc, m.fc * [-1, 1, 1])
    differs = float(m.fa[lab != lab[twin]].sum() / m.fa.sum())
    if differs > 0.005:
        notes.append(f"edit: the regions are not mirrored ({100 * differs:.1f}% of the surface differs from its "
                     "mirror image)")
    return notes


def take_edit(breed: str, edited_path: Path, source_obj: Path, folder: Path) -> dict[str, Any]:
    """Rewrite folder (a breed's face-regions folder) from a head edited in Blender; see the module docstring. Returns
    the new regions.json, without renders. Raises ValueError, naming the problem, for an edit it cannot take."""
    edit, source_text = read_obj(edited_path.read_text()), source_obj.read_text()
    src = read_obj(source_text)
    if not edit["faces"]:
        raise ValueError(f"{edited_path} has no faces")
    check_frame(edit["v"][sorted({c[0] for f in edit["faces"] for c in f})], src["v"])
    old = json.loads((folder / "regions.json").read_text()) if (folder / "regions.json").is_file() else {}
    names = set(edit["group"])
    if len(names) == 1 and not any(str(n).lower().startswith(G.REGIONS) for n in names):
        # One mesh, not split by group (the way to change the shape without opening the regions' borders): the
        # faces are the grouped OBJ's, in its order, so its current labels still hold.
        current = old.get("face_region") or []
        if len(current) != len(edit["faces"]):
            raise ValueError(f"the edit is one mesh ({next(iter(names))!r}) with {len(edit['faces'])} faces, so its "
                             f"regions come from the head's current labels, which cover {len(current)} faces: "
                             "change the shape without adding or removing faces, or split it by group and name "
                             "each object for its region")
        region = np.asarray(current, int)
    else:
        region = np.array([region_of(g) for g in edit["group"]])
    meta = {"breed_id": breed, "status": "labelled", "regions": list(G.REGIONS),
            **{k: old[k] for k in ("landmarks", "eye_radius", "params") if k in old},
            "edited": {"file": str(edited_path)}}

    # Snap the edit's corners onto the conditioned head's vertices; if every face is one of the head's, only regions
    # changed. Coincident source vertices count as one (canonical: the first with those exact coordinates).
    from scipy.spatial import cKDTree
    _, canon_of = np.unique(src["v"], axis=0, return_inverse=True)
    canon_of = canon_of.ravel()
    dist, nearest = cKDTree(src["v"]).query(edit["v"])
    snapped = canon_of[nearest]
    source_faces = {frozenset(canon_of[c[0]] for c in f): i for i, f in enumerate(src["faces"])}
    match = None
    if len(edit["faces"]) == len(src["faces"]) and float(dist.max()) < 1e-4:
        match = [source_faces.get(frozenset(snapped[c[0]] for c in f)) for f in edit["faces"]]
        if None in match or len(set(match)) != len(match):
            match = None
    folder.mkdir(parents=True, exist_ok=True)
    if match is not None:
        face_region = np.full(len(src["faces"]), G.FACE)
        face_region[match] = region
        text, order = with_groups(source_text, face_region.tolist())
        co, polys = src["v"], [[c[0] for c in src["faces"][i]] for i in order]
        lab = face_region[order]
        meta["edited"]["changed"] = "regions"
        meta["source_face"] = order
    else:
        # Weld the corners that are the same point (split by group duplicates the border vertices exactly).
        used = sorted({c[0] for f in edit["faces"] for c in f})
        welded, inverse = np.unique(edit["v"][used], axis=0, return_inverse=True)
        new_index = dict(zip(used, inverse.ravel().tolist()))
        order = [i for k in range(len(G.REGIONS)) for i in np.flatnonzero(region == k).tolist()]
        lines = [src["mtllib"] or "", f"o {breed}__head"]
        lines += [f"v {x:.6f} {y:.6f} {z:.6f}" for x, y, z in welded]
        lines += edit["vt"] + edit["vn"] + [src["usemtl"] or "", src["s"] or ""]
        for k, name in enumerate(G.REGIONS):
            mine = [i for i in order if region[i] == k]
            if mine:
                lines.append(f"g {name}")
            for i in mine:
                lines.append("f " + " ".join(
                    "/".join([str(new_index[vi] + 1), vt, vn]).rstrip("/") if (vt or vn) else str(new_index[vi] + 1)
                    for vi, vt, vn in edit["faces"][i]))
        text = "\n".join(ln for ln in lines if ln) + "\n"
        co, polys = welded, [[new_index[c[0]] for c in edit["faces"][i]] for i in order]
        lab = region[order]
        meta["edited"]["changed"] = "shape"
        meta["source_face"] = None
        opened, was = _open_edges(polys), _open_edges([[canon_of[c[0]] for c in f] for f in src["faces"]])
        if opened > was:
            meta.setdefault("notes", []).append(
                f"edit: {opened - was} more open edges than the conditioned head: the regions' borders moved apart")
    m = G.Faces(co, polys)
    meta["share"] = {name: round(float(m.fa[lab == k].sum() / m.fa.sum()), 4) for k, name in enumerate(G.REGIONS)}
    meta["notes"] = meta.get("notes", []) + _mirror_notes(co, polys, lab)
    meta["faces"] = len(polys)
    (folder / source_obj.name).write_text(text)
    for p in source_obj.parent.iterdir():
        if p.is_file() and p.suffix.lower() in (".mtl", ".png", ".jpg", ".jpeg"):
            shutil.copy2(p, folder / p.name)
    for old_render in folder.glob(f"{breed}__*.png"):
        old_render.unlink()
    regions = {**meta, "face_region": lab.tolist()}
    (folder / "regions.json").write_text(json.dumps(regions) + "\n")
    return regions


def render_given(breeds: list[str], out: Path) -> dict[str, dict[str, Any]]:
    """Render heads whose folders already hold their labels (taken-in edits) with the driver's --given."""
    from condition_dog_heads import blender
    executable, env = blender()
    command = [str(executable), "--background", "--factory-startup", "--python-exit-code", "1", "--python",
               str(DRIVER), "--", "--work", str(out)]
    for b in breeds:
        command += ["--given", b]
    done = {}
    proc = subprocess.run(command, capture_output=True, text=True, env=env)
    for ln in proc.stdout.splitlines():
        if ln.startswith("[regions] {"):
            r = json.loads(ln[len("[regions] "):])
            done[r["breed_id"]] = r
    for b in breeds:
        done.setdefault(b, {"breed_id": b, "status": "failed", "error": "render: Blender stopped before this head"})
    return done


def take_edits(pairs: list[tuple[str, Path]], sources: dict[str, Path], out: Path,
               render: bool = True) -> list[dict[str, Any]]:
    """Take each (breed, edited OBJ) in, keep the file under EDITS, render, and return the results."""
    results, taken = [], []
    EDITS.mkdir(parents=True, exist_ok=True)
    for breed, path in pairs:
        try:
            if breed not in sources:
                raise ValueError(f"no conditioned head for {breed}")
            kept = EDITS / f"{breed}.obj"
            regions = take_edit(breed, path, sources[breed], out / breed)
            if path.resolve() != kept.resolve():   # kept only once it was taken
                shutil.copy2(path, kept)
                regions["edited"]["file"] = str(kept)
                (out / breed / "regions.json").write_text(json.dumps(regions) + "\n")
            taken.append(breed)
            results.append({k: v for k, v in regions.items() if k not in ("face_region", "source_face")})
        except (ValueError, OSError) as exc:
            results.append({"breed_id": breed, "status": "failed", "error": f"edit not taken: {exc}"})
    if render and taken:
        rendered = render_given(taken, out)
        results = [rendered.get(r["breed_id"], r) if r["status"] == "labelled" else r for r in results]
    return results


def record(out: Path, results: list[dict[str, Any]]) -> None:
    """Replace these heads' lines in results.jsonl."""
    log = out / "results.jsonl"
    mine = {r["breed_id"] for r in results}
    kept = [ln for ln in (log.read_text().splitlines() if log.is_file() else [])
            if ln.strip() and json.loads(ln)["breed_id"] not in mine]
    log.write_text("".join(ln + "\n" for ln in kept) + "".join(json.dumps(r) + "\n" for r in results))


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
    ap.add_argument("--take-edit", nargs=2, action="append", default=[], metavar=("BREED", "FILE"),
                    help="take a head edited in Blender back in (repeatable); see above")
    args = ap.parse_args(argv)
    out = args.out.resolve()
    if args.sheets or args.take_edit:
        failed = []
        if args.take_edit:
            out.mkdir(parents=True, exist_ok=True)
            results = take_edits([(b, Path(f).expanduser()) for b, f in args.take_edit], heads(args.source), out,
                                 render=not args.no_render)
            record(out, results)
            for r in results:
                print(line_for(r), flush=True)
            failed = [r["breed_id"] for r in results if r["status"] != "labelled"]
        every = everything(out)
        write_review(out, every)
        pages = write_contact_sheets(out, every)
        print(f"{len(every)} heads: {out / 'review.html'} and {len(pages)} contact sheets in {out / 'contact'}")
        return 1 if failed else 0
    sources = heads(args.source)
    selected = args.breed or sorted(sources)
    unknown = set(selected) - set(sources)
    if unknown:
        raise SystemExit(f"no conditioned head for {sorted(unknown)} in {args.source}")
    params = overrides()
    out.mkdir(parents=True, exist_ok=True)
    edited = [b for b in selected if (EDITS / f"{b}.obj").is_file()]   # taken in again, not relabelled
    if edited:
        print(f"{len(edited)} head(s) edited by hand are taken in again from {EDITS}: {', '.join(edited)}")
    selected = [b for b in selected if b not in edited]
    log = out / "results.jsonl"   # a --breed run keeps the other heads' lines
    kept = [ln for ln in (log.read_text().splitlines() if log.is_file() else [])
            if ln.strip() and json.loads(ln)["breed_id"] not in selected + edited]
    log.write_text("".join(ln + "\n" for ln in kept))
    params_path = None
    if params:
        params_path = out / "overrides.json"
        params_path.write_text(json.dumps(params, indent=1) + "\n")
    for breed in selected:
        shutil.rmtree(out / breed, ignore_errors=True)
    from condition_dog_heads import blender
    executable, env = blender()
    jobs = max(1, min(args.jobs, len(selected) or 1))
    chunks = [c for c in (selected[i::jobs] for i in range(jobs)) if c]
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
    if edited:
        for result in take_edits([(b, EDITS / f"{b}.obj") for b in edited], sources, out, render=not args.no_render):
            results.append(result)
            print(f"[edit] {line_for(result)}", flush=True)
            with log.open("a") as fh:
                fh.write(json.dumps(result) + "\n")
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
