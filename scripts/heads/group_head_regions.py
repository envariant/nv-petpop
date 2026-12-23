#!/usr/bin/env python3
"""Group every conditioned breed head's faces by the part of the face they belong to.

    python scripts/heads/group_head_regions.py [--breed beagle ...] [--source DIR] [--out DIR] [--jobs 3] [--no-render]
    python scripts/heads/group_head_regions.py --sheets      # rebuild review.html and the contact sheets only, no Blender
    python scripts/heads/group_head_regions.py --votes       # the face-region segmenter's votes decide the regions
                                                             # but eyes and nose, where head_views.py left them
    python scripts/heads/group_head_regions.py --take-edit pug ~/Desktop/pug.obj   # take a head edited in Blender back in
    python scripts/heads/group_head_regions.py --paint pug [--open]   # a head ready to paint its regions in Blender
    python scripts/heads/group_head_regions.py --take-paint pug       # take the painted head back in
    python scripts/heads/group_head_regions.py --eye-rims [--breed pug]   # eye centres forward to their rims, no Blender

The regions are eyes, nose, brows, muzzle, ears, crest (a crest or topknot of hair; most breeds have none) and face
(everything else). Blender labels each head (pipelines/blender/head_face_regions.py, which describes how) and each
result is filed and printed the moment it is ready. Every eye, labelled or painted, is then made a circle where it
lies, of one of three sizes (head_face_regions.round_eyes), ringed by face; regions.json's eye_circle
gives it.

Input (default var/imports/dog-heads/04-conditioned/passed/): <breed>/<breed>__head.obj with its MTL and textures, as
scripts/heads/condition_dog_heads.py files them (Y up, Z front, mirrored about X = 0).
Output (default var/imports/dog-heads/05-face-regions/), per breed:
    <breed>__head.obj      the conditioned OBJ with its faces gathered into one "g <region>" block per region;
                           vertices, UVs, normals and every face's indices are the input's, only the face order changes
    <breed>__head.mtl and its colour texture, copied (no normal, metallic or roughness maps)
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
on a boundary is then in both regions' groups; Blender 5.1 leaves the groups empty: pipelines/blender/fill_region_groups.py
fills them).

A head edited by hand in Blender comes back with --take-edit BREED FILE: the OBJ exported from Blender with its
defaults (Forward -Z, Up Y, Scale 1) and "Object Groups" on: either the grouped OBJ imported with "Split by Group",
every object named for its region (Blender's "ears_ears" or "ears.001" are read as ears), to move faces between regions;
or imported as one mesh, to change the shape (no faces added or removed) with the head's current regions kept
(docs/PARTS.md 1f gives the Blender steps). The edit is checked against the
conditioned head (same frame, scale and place; meant to stay mirrored), the vertices that splitting by group
duplicated along the regions' borders are welded back, and the head's folder is rewritten and re-rendered:
    regions only changed   the conditioned OBJ regrouped, exactly as a labelling run writes it (source_face kept);
    vertices only moved    the head's own vertices and faces (none added or removed, the same order): the conditioned
                           OBJ with the moved positions and their normals, regrouped, its UVs, material and textures
                           unchanged (source_face kept);
    the shape changed      the edited mesh, welded, regrouped, with the conditioned head's material (source_face null).
The file is kept in var/imports/dog-heads/05-face-regions/edits/<breed>.obj, and a later batch run takes that edit in
again instead of relabelling the breed; delete the file to have the breed labelled afresh.

Painting is the easier way to correct a head: --paint BREED writes
05-face-regions/paint/<breed>.blend (pipelines/blender/paint_regions.py), the head coloured by its regions, open in
Vertex Paint with X mirror and a palette of the regions (--open starts Blender on it). Paint the mistakes over, save,
and --take-paint BREED (or BREED=FILE.blend) reads the colours back: each face takes the region whose colour most of its
corners have (a corner whose colour is no region's, a soft brush's blend, does not count; a tie, or a face with no
clean corner, keeps the region it had). The result goes in as a --take-edit of the regions would (kept under edits/,
taken in again on every run, trusted by the segmenter), and the painted file is kept beside it as
edits/<breed>.blend. --paint on a painting not yet taken in never overwrites it: it is opened as it was left, back in Vertex Paint with
its mirror, colours and palette whatever mode it was saved in. Once
taken in, --paint starts a new file from the head as it now stands, fixes and regions included. The shape can be fixed in the same file
: vertices moved in Edit or Sculpt Mode, none added or removed. The moves are kept mirrored (of a vertex
and its twin, the one that moved further wins), and the head's own OBJ is rewritten with them: the same vertices,
faces, UVs, material and textures, the normals made again round the moves, then tidied as step 04 tidies a head
(degenerate and crossing faces mended by moving vertices). --take-paint all takes in every painting
in paint/.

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
from condition_dog_heads import copy_colour_material  # noqa: E402
import sheets  # noqa: E402
import ear_profiles  # noqa: E402
import steps  # noqa: E402
import head_face_regions as G  # noqa: E402  (the driver: its names and parameters; numpy only outside Blender)

DRIVER = ROOT / "pipelines" / "blender" / "head_face_regions.py"
DEFAULT_SOURCE = steps.CONDITIONED / "passed"
DEFAULT_OUT = steps.FACE_REGIONS
EDITS = steps.FACE_REGION_EDITS
PAINTER = ROOT / "pipelines" / "blender" / "paint_regions.py"
TIDY_SHAPES = True   # a hand edit that moved vertices is tidied as step 04 tidies a head
MOVED = 1e-4    # mm: a vertex further than this from where it was has been moved (Blender keeps 32-bit floats)
BLENDED = 0.1   # a painted corner further than this (sRGB, 0..1) from every region's colour is a blend: it does not count
VOTES = steps.WORK / "views"   # scripts/heads/head_views.py: every head's views and the segmenter's votes
VIEWS = ("front", "side", "top", "three_quarter")
SHEET_VIEWS = ("front", "three_quarter", "side", "top")
PER_PAGE = sheets.PER_PAGE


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
    copy_colour_material(source_obj.parent, folder)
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


def write_contact_sheets(out: Path, results: list[dict[str, Any]], per_page: int = PER_PAGE,
                         cell: int = 200) -> list[Path]:
    """Contact sheets of every head in out/contact/face-regions-NN.png (sheets.py): each from SHEET_VIEWS, with each
    region's share, the notes and the region legend."""
    legend = [(name, tuple(round(255 * c) for c in G.COLOURS[k][:3])) for k, name in enumerate(G.REGIONS)]
    return sheets.write(out, results, SHEET_VIEWS, "face-regions",
                        lambda r: "  ".join(f"{k} {100 * s:.1f}%" for k, s in r.get("share", {}).items()),
                        "labelled", legend, per_page, cell)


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


def tidy_shape(text: str) -> tuple[str, dict[str, Any]] | None:
    """A head OBJ (the conditioned head's lines, the hand's positions) with its degenerate faces and faces that pass
    through each other mended by moving vertices (condition_dog_heads.tidy_head): the OBJ with the
    tidied positions and their normals made again, and what the tidy did; None if it mended nothing (or there is
    no Blender)."""
    import tempfile
    from condition_dog_heads import blender, tidy_head
    try:
        executable, env = blender()
    except SystemExit:
        return None
    with tempfile.TemporaryDirectory() as tmp:
        done = tidy_head(text, Path(tmp) / "shape", executable, env)
    if not done:
        return None
    result, said = done
    head, pos = read_obj(text), read_obj(result)["v"]
    touched = np.linalg.norm(pos - head["v"], axis=1) > 0
    normals = smooth_normals(pos, head["faces"], head["vn"], touched)
    return with_positions(text, pos, normals), {k: x for k, x in said.items() if k != "moved_from"}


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
    match, moved = None, False
    if len(edit["v"]) == len(src["v"]) and len(edit["faces"]) == len(src["faces"]):
        # the head's own vertices and faces, only moved (a painting's fixes, or such an edit taken in again): every
        # face keeps its identity, and the moved positions and their normals replace the head's
        by_index = {frozenset(c[0] for c in f): i for i, f in enumerate(src["faces"])}
        match = [by_index.get(frozenset(c[0] for c in f)) for f in edit["faces"]]
        if None in match or len(set(match)) != len(match):
            match = None
        elif float(np.abs(edit["v"] - src["v"]).max()) > MOVED:
            moved = True
            touched = np.linalg.norm(edit["v"] - src["v"], axis=1) > MOVED
            # made again round the moves: an editor's normals cannot be copied over line for line, since it numbers
            # them in its own order and the head's faces keep the head's numbers (that scrambled them)
            normals = smooth_normals(edit["v"], src["faces"], src["vn"], touched)
            source_text = with_positions(source_text, edit["v"], normals)
            tidied = tidy_shape(source_text) if TIDY_SHAPES else None
            if tidied:   # the hand's shape, its degenerate and crossing faces mended
                source_text, meta["edited"]["tidied"] = tidied
                edit["v"] = read_obj(source_text)["v"]
    if match is None and len(edit["faces"]) == len(src["faces"]) and float(dist.max()) < 1e-4:
        match = [source_faces.get(frozenset(snapped[c[0]] for c in f)) for f in edit["faces"]]
        if None in match or len(set(match)) != len(match):
            match = None
    folder.mkdir(parents=True, exist_ok=True)
    if match is not None:
        face_region = np.full(len(src["faces"]), G.FACE)
        face_region[match] = region
        face_region, meta["eye_circle"] = G.round_eyes(   # Each eye a circle where it is painted
            G.Faces((edit if moved else src)["v"], [[c[0] for c in f] for f in src["faces"]]), face_region)
        text, order = with_groups(source_text, face_region.tolist())
        co, polys = (edit if moved else src)["v"], [[c[0] for c in src["faces"][i]] for i in order]
        lab = face_region[order]
        meta["edited"]["changed"] = "vertices" if moved else "regions"
        if moved:
            meta["edited"]["moved"] = int((np.linalg.norm(edit["v"] - src["v"], axis=1) > MOVED).sum())
        meta["source_face"] = order
    else:
        # Weld the corners that are the same point (split by group duplicates the border vertices exactly).
        used = sorted({c[0] for f in edit["faces"] for c in f})
        welded, inverse = np.unique(edit["v"][used], axis=0, return_inverse=True)
        new_index = dict(zip(used, inverse.ravel().tolist()))
        region, meta["eye_circle"] = G.round_eyes(
            G.Faces(welded, [[new_index[c[0]] for c in f] for f in edit["faces"]]), region)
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
    breaks = G.rule_breaks(m, lab)
    if breaks:   # A hand edit that breaks the regions' rules is not taken, so it can be fixed
        raise ValueError("the regions break the rules: " + " | ".join(breaks))
    meta["share"] = {name: round(float(m.fa[lab == k].sum() / m.fa.sum()), 4) for k, name in enumerate(G.REGIONS)}
    meta["notes"] = meta.get("notes", []) + _mirror_notes(co, polys, lab)
    meta["faces"] = len(polys)
    (folder / source_obj.name).write_text(text)
    copy_colour_material(source_obj.parent, folder)
    for view in VIEWS:   # the review renders, made again
        (folder / f"{breed}__{view}.png").unlink(missing_ok=True)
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
            if regions["edited"].get("tidied"):   # the kept edit holds the tidied shape too, vertex for vertex
                e, pos = read_obj(kept.read_text()), read_obj((out / breed / f"{breed}__head.obj").read_text())["v"]
                touched = np.linalg.norm(pos - e["v"], axis=1) > 0
                kept.write_text(with_positions(kept.read_text(), pos, smooth_normals(pos, e["faces"], e["vn"], touched)))
            taken.append(breed)
            results.append({k: v for k, v in regions.items() if k not in ("face_region", "source_face")})
        except (ValueError, OSError) as exc:
            results.append({"breed_id": breed, "status": "failed", "error": f"edit not taken: {exc}"})
    if render and taken:
        rendered = render_given(taken, out)
        results = [rendered.get(r["breed_id"], r) if r["status"] == "labelled" else r for r in results]
    return results


def with_positions(text: str, v: np.ndarray, vn: list[str] | np.ndarray) -> str:
    """The OBJ with its v lines replaced by v (in order) and its vn lines by vn (lines as written, or normals)."""
    vn_lines = [ln if isinstance(ln, str) else "vn {:.4f} {:.4f} {:.4f}".format(*ln) for ln in vn]
    out, i, j = [], 0, 0
    for ln in text.splitlines():
        if ln.startswith("v "):
            ln, i = "v {:.6f} {:.6f} {:.6f}".format(*v[i]), i + 1
        elif ln.startswith("vn "):
            ln, j = vn_lines[j], j + 1
        out.append(ln)
    if i != len(v) or j != len(vn_lines):
        raise ValueError(f"the OBJ has {i} vertices and {j} normals, not {len(v)} and {len(vn_lines)}")
    return "\n".join(out) + "\n"


def mirror_moves(old: np.ndarray, new: np.ndarray) -> tuple[np.ndarray, dict[str, int]]:
    """new, kept mirrored about X = 0 as the heads are: of a vertex and its mirror twin (on the head as it was), the one
    that moved further is mirrored onto the other, so a fix made on one side (X mirror off) reaches both; a vertex on
    the midline stays on it. A vertex with no twin moves as it was moved."""
    from scipy.spatial import cKDTree
    size = float(np.linalg.norm(old.max(0) - old.min(0)))
    dist, twin = cKDTree(old).query(old * [-1, 1, 1])
    paired = np.flatnonzero(dist <= 1e-5 * size)
    moved = np.linalg.norm(new - old, axis=1)
    out = new.copy()
    i, j = paired, twin[paired]
    take = moved[j] > moved[i]
    out[i[take]] = new[j[take]] * [-1, 1, 1]
    middle = i[j == i]
    out[middle, 0] = old[middle, 0]
    one_sided = int(((moved[i] > MOVED) != (moved[j] > MOVED)).sum() // 2)
    return out, {"vertices_moved": int((np.linalg.norm(out - old, axis=1) > MOVED).sum()),
                 "moved_on_one_side": one_sided, "unpaired": int(len(old) - len(paired)),
                 "largest_move_mm": round(float(np.linalg.norm(out - old, axis=1).max()), 3)}


def smooth_normals(v: np.ndarray, faces: list[list[tuple[int, str, str]]], vn: list[str],
                   only: np.ndarray) -> list[str | np.ndarray]:
    """The OBJ's vn lines, those used by a face with a vertex in only (bool per vertex) recomputed from v: each the
    area-weighted mean of the normals of the faces whose corners use it; the rest kept as written."""
    cv = np.array([c[0] for f in faces for c in f])
    cn = np.array([int(c[2]) - 1 if c[2] else -1 for f in faces for c in f])
    cf = np.repeat(np.arange(len(faces)), [len(f) for f in faces])
    start = np.cumsum([0] + [len(f) for f in faces[:-1]])
    nxt = np.arange(len(cv)) + 1
    last = start + np.array([len(f) for f in faces]) - 1
    nxt[last] = start
    face_n = np.zeros((len(faces), 3))
    np.add.at(face_n, cf, np.cross(v[cv], v[cv[nxt]]))   # Newell: twice the area along the face's normal
    touched = np.zeros(len(faces), bool)
    np.logical_or.at(touched, cf, only[cv])
    redo = np.zeros(len(vn), bool)
    redo[cn[(cn >= 0) & touched[cf]]] = True
    sums = np.zeros((len(vn), 3))
    ok = cn >= 0
    np.add.at(sums, cn[ok], face_n[cf[ok]])
    out: list[str | np.ndarray] = list(vn)
    for k in np.flatnonzero(redo):
        n = sums[k] / max(float(np.linalg.norm(sums[k])), 1e-12)
        out[k] = n
    return out


def regions_from_paint(rgb: np.ndarray, face: np.ndarray, before: np.ndarray,
                       blended: float = BLENDED) -> tuple[np.ndarray, dict[str, int]]:
    """Every face's region from its corners' painted colours (rgb: corners x 3, sRGB 0..1; face: each corner's face;
    before: each face's region when it was made ready to paint): the region whose colour most of its corners have.
    A corner further than blended from every region's colour does not count; a tie that includes the face's old
    region, or a face with no corner that counts, keeps the old region; any other tie goes to the first of the tied
    regions in REGIONS' order."""
    palette = np.array([G.COLOURS[k] for k in range(len(G.REGIONS))])
    dist = np.linalg.norm(rgb[:, None, :] - palette[None], axis=2)
    near, clean = dist.argmin(1), dist.min(1) <= blended
    votes = np.zeros((len(before), len(G.REGIONS)), int)
    np.add.at(votes, (face[clean], near[clean]), 1)
    top = votes.max(1)
    lab = np.where(top > 0, votes.argmax(1), before)
    tie = (top > 0) & ((votes == top[:, None]).sum(1) > 1) & (votes[np.arange(len(before)), before] == top)
    lab[tie] = before[tie]
    return lab, {"faces_changed": int((lab != before).sum()), "corners_blended": int((~clean).sum()),
                 "faces_unread": int((top == 0).sum())}


def run_painter(args: list[str], blend: Path | None = None) -> dict[str, Any]:
    """paint_regions.py in Blender (background); its "[paint]" line, or RuntimeError with Blender's last words."""
    from condition_dog_heads import blender
    executable, env = blender()
    command = [str(executable), "--background", *([str(blend)] if blend else ["--factory-startup"]),
               "--python-exit-code", "1", "--python", str(PAINTER), "--", *args]
    proc = subprocess.run(command, capture_output=True, text=True, env=env)
    for ln in proc.stdout.splitlines():
        if ln.startswith("[paint] {"):
            return json.loads(ln[len("[paint] "):])
    tail = [ln for ln in (proc.stdout + proc.stderr).splitlines() if ln.strip()][-4:]
    raise RuntimeError("Blender: " + " | ".join(tail))


def prepare_paint(breed: str, out: Path, open_it: bool = False) -> tuple[Path, bool]:
    """out/paint/<breed>.blend: the head as it stands, coloured by region, ready to paint, and True; or, if a painting
    not yet taken in is there, that painting as it was left (never overwritten), and False."""
    head, target = out / breed / f"{breed}__head.obj", out / "paint" / f"{breed}.blend"
    if target.exists():
        if open_it:
            open_in_blender(target)
        return target, False
    if not head.is_file():
        raise ValueError(f"{breed} has no labelled head in {out}: run step 05 for it first")
    target.parent.mkdir(parents=True, exist_ok=True)
    colours = target.parent / f"{breed}__colours.json"
    colours.write_text(json.dumps([list(G.COLOURS[k]) for k in range(len(G.REGIONS))]))
    try:
        run_painter(["prepare", str(head), str(colours), str(target)])
    finally:
        colours.unlink(missing_ok=True)
    if open_it:
        open_in_blender(target)
    return target, True


def spread_labels(faces: list[list[int]], lab: np.ndarray) -> np.ndarray:
    """lab with every -1 given the label most of its labelled edge-neighbours have (ties: the first region), in
    rounds, so a patch of new faces fills from its rim inwards."""
    lab = np.asarray(lab, int).copy()
    by_edge: dict[tuple[int, int], list[int]] = {}
    for i, f in enumerate(faces):
        for a, b in zip(f, f[1:] + f[:1]):
            by_edge.setdefault((min(a, b), max(a, b)), []).append(i)
    near = [set() for _ in faces]
    for fs in by_edge.values():
        for i in fs:
            near[i].update(j for j in fs if j != i)
    while (lab < 0).any():
        todo = np.flatnonzero(lab < 0)
        given = {}
        for i in todo:
            known = [lab[j] for j in near[i] if lab[j] >= 0]
            if known:
                given[i] = int(np.bincount(known, minlength=len(G.REGIONS)).argmax())
        if not given:
            lab[todo] = G.FACE   # nothing labelled touches them
            break
        for i, k in given.items():
            lab[i] = k
    return lab


def follow_repair(breed: str, source_obj: Path, out: Path, votes_dir: Path = VOTES) -> list[str]:
    """Carry what step 05 and the segmenter hold per face over to a head step 04 repaired, using its
    repair.json (face_from: for each face of the repaired head, the face it was, -1 for a new one): the votes
    (votes_dir/<breed>/votes.npz; a new face has none), and a hand edit (edits/<breed>.obj, the old one kept in
    edits/before-repair/), whose labels move with their faces and whose new faces take the label most of their
    neighbours have. Done once: what is already in the repaired head's faces is left. Returns what it did."""
    import hashlib
    rep = json.loads((source_obj.parent / "repair.json").read_text())
    face_from = np.asarray(rep["face_from"], int)
    before, after = rep["faces"]
    # which repair a file has followed; a tidy keeps every face, so its head's own hash tells it apart
    rep_id = hashlib.sha1(face_from.tobytes() + rep.get("head_sha", "").encode()).hexdigest()[:16]
    did = []
    votes = votes_dir / breed / "votes.npz"
    if votes.is_file():
        with np.load(votes) as z:
            data = {k: z[k] for k in z.files}
        if str(data.get("repair", "")) != rep_id and len(data["share"]) == before:
            data["repair"] = np.array(rep_id)
            old = face_from >= 0
            share = np.full((after, data["share"].shape[1]), np.nan)
            share[old] = data["share"][face_from[old]]
            pixels = np.zeros(after, data["pixels"].dtype)
            pixels[old] = data["pixels"][face_from[old]]
            np.savez_compressed(votes, **{**data, "share": share, "pixels": pixels})
            did.append(f"votes for {after} faces ({int((~old).sum())} new, without votes)")
    edit = EDITS / f"{breed}.obj"
    regions = out / breed / "regions.json"
    kept = EDITS / "before-repair" / f"{breed}.json"
    followed = json.loads(kept.read_text()).get("repair") if kept.is_file() else None
    if edit.is_file() and regions.is_file() and followed != rep_id:
        r = json.loads(regions.read_text())
        tidied = (rep.get("tidied") or {}).get("moved_from")
        if (tidied is not None and before == after and np.array_equal(face_from, np.arange(after))
                and r.get("edited", {}).get("changed") == "vertices"):
            # a tidy under a hand edit that moved vertices: the edit keeps every vertex it moved, and
            # takes the tidy's move on every other
            e, head = read_obj(edit.read_text()), read_obj(source_obj.read_text())
            pos = e["v"].copy()
            for i, x, y, z in tidied:
                if np.linalg.norm(pos[i] - (x, y, z)) <= MOVED:
                    pos[i] = head["v"][i]
            touched = np.linalg.norm(pos - e["v"], axis=1) > 0
            (EDITS / "before-repair").mkdir(exist_ok=True)
            shutil.copy2(edit, EDITS / "before-repair" / f"{breed}.obj")
            edit.write_text(with_positions(edit.read_text(), pos, smooth_normals(pos, e["faces"], e["vn"], touched)))
            kept.write_text(json.dumps({"repair": rep_id, "faces": [before, after]}) + "\n")
            did.append(f"hand-moved shape kept; the tidy's moves taken on {int(touched.sum())} vertices it left")
        elif len(r["face_region"]) == before:
            if r.get("source_face") is None or r.get("edited", {}).get("changed") == "shape":
                raise ValueError(f"{breed}: its hand edit reshaped the head, so its faces cannot follow the repair: "
                                 "paint it again from the repaired head")
            lab = np.full(before, -1)
            lab[np.asarray(r["source_face"], int)] = r["face_region"]
            text = source_obj.read_text()
            moved = r.get("edited", {}).get("changed") == "vertices"
            vertex_from = rep.get("vertex_from")
            if moved and (vertex_from is None or min(vertex_from) < 0):
                raise ValueError(f"{breed}: its hand edit moved vertices; carry them over by painting it again")
            carried = np.where(face_from >= 0, lab[np.clip(face_from, 0, None)], -1)
            head = read_obj(text)
            faces = [[c[0] for c in f] for f in head["faces"]]
            new = spread_labels(faces, carried)
            note = ""
            if moved:   # a repair that made no vertex: the hand's moves follow their vertices
                old_at = head["v"].copy()   # where each vertex was before the repair's tidy moved it
                for i, x, y, z in tidied or []:
                    old_at[i] = (x, y, z)
                hand = read_obj(edit.read_text())["v"][np.asarray(vertex_from, int)]
                by_hand = np.linalg.norm(hand - old_at, axis=1) > MOVED
                pos = np.where(by_hand[:, None], hand, head["v"])
                touched = np.linalg.norm(pos - head["v"], axis=1) > 0
                text = with_positions(text, pos, smooth_normals(pos, head["faces"], head["vn"], touched))
                note = f"; the hand's moves kept on {int(by_hand.sum())} vertices"
            (EDITS / "before-repair").mkdir(exist_ok=True)
            shutil.copy2(edit, EDITS / "before-repair" / f"{breed}.obj")
            edit.write_text(with_groups(text, new.tolist())[0])
            kept.write_text(json.dumps({"repair": rep_id, "faces": [before, after]}) + "\n")
            did.append(f"hand labels carried to {after} faces ({int((face_from < 0).sum())} new, labelled from "
                       f"their neighbours){note}")
    return did


def rules_to_fix(folder: Path) -> list[str]:
    """The rules a head's regions break as step 05 left it: what its painting must fix to be taken."""
    head = read_obj((folder / f"{folder.name}__head.obj").read_text())
    lab = np.asarray(json.loads((folder / "regions.json").read_text())["face_region"])
    return G.rule_breaks(G.Faces(head["v"], [[c[0] for c in f] for f in head["faces"]]), lab)


def open_in_blender(path: Path) -> None:
    """Blender's window on a painting, left running, the head put back in the state for painting whatever mode it
    was saved in (paint_regions.py resume)."""
    from condition_dog_heads import blender
    executable, env = blender()
    subprocess.Popen([str(executable), str(path), "--python", str(PAINTER), "--", "resume"], env=env,
                     start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def same_corners(face: np.ndarray, corner_vertex: np.ndarray, line: np.ndarray, vertex: np.ndarray,
                 obj_faces: list) -> bool:
    """Whether each painted face (its corners in order, face[i] the face of corner i) has the vertices its OBJ face
    (line[face]) has, once the painting's vertices are mapped to the OBJ's (vertex)."""
    starts = np.flatnonzero(np.r_[True, face[1:] != face[:-1]])
    if len(starts) != len(line):
        return False
    ends = np.r_[starts[1:], len(face)]
    mapped = vertex[corner_vertex]
    return all(mapped[a:b].tolist() == [c[0] for c in obj_faces[line[k]]]
               for k, (a, b) in enumerate(zip(starts, ends)))


def take_paint(breed: str, blend: Path, sources: dict[str, Path], out: Path,
               render: bool = True) -> dict[str, Any]:
    """Read a painted head (prepare_paint's file), regroup step 05's OBJ by the painted regions and take that in as an
    edit of the regions; keep the painting as edits/<breed>.blend."""
    try:
        if not blend.is_file():
            raise ValueError(f"no painting at {blend}: make one with --paint {breed}")
        head = out / breed / f"{breed}__head.obj"
        regions = json.loads((out / breed / "regions.json").read_text())
        work = out / "paint" / f"{breed}__read.npz"
        run_painter(["read", str(work)], blend)
        with np.load(work) as z:
            lab, report = regions_from_paint(z["rgb"], z["face"], z["petpop_before"])
            line, z_keys = z["petpop_face"], set(z.files)
            co, vertex = (z["co"], z["petpop_vertex"]) if "co" in z_keys else (None, None)
            corners = (z["face"], z["corner_vertex"]) if "corner_vertex" in z_keys else None
        work.unlink(missing_ok=True)
        if len(line) != len(regions["face_region"]) or sorted(line.tolist()) != list(range(len(line))):
            raise ValueError(f"the painting has {len(line)} faces and the head {len(regions['face_region'])}: step 05 "
                             "relabelled or reshaped the head since it was painted; paint it again")
        face_region = np.empty(len(line), int)
        face_region[line] = lab
        text = head.read_text()
        if "co" in z_keys:
            obj = read_obj(text)
            if len(vertex) != len(obj["v"]) or sorted(vertex.tolist()) != list(range(len(vertex))):
                raise ValueError(f"the painting has {len(vertex)} vertices and the head {len(obj['v'])}: paint it again")
            if corners is not None and not same_corners(*corners, line, vertex, obj["faces"]):
                raise ValueError("the painting's faces no longer join the head's vertices as they did (vertices "
                                 "reordered, or faces rebuilt): only colours and vertex positions may change")
            new = obj["v"].copy()
            new[vertex] = co
            new, shape = mirror_moves(obj["v"], new)
            report.update(shape)
            if shape["vertices_moved"]:
                touched = np.linalg.norm(new - obj["v"], axis=1) > MOVED
                text = with_positions(text, new, smooth_normals(new, obj["faces"], obj["vn"], touched))
        painted = out / "paint" / f"{breed}__painted.obj"
        painted.write_text(with_groups(text, face_region.tolist())[0])
        result = take_edits([(breed, painted)], sources, out, render=render)[0]
        painted.unlink(missing_ok=True)
        if result["status"] == "labelled":
            shutil.move(str(blend), EDITS / f"{breed}.blend")
            blend.with_suffix(".blend1").unlink(missing_ok=True)   # Blender's backup of the previous save
        return {**result, "painted": report}
    except (ValueError, RuntimeError, OSError, KeyError) as exc:
        return {"breed_id": breed, "status": "failed", "error": f"painting not taken: {exc}"}


def record(out: Path, results: list[dict[str, Any]]) -> None:
    """Replace these heads' lines in results.jsonl."""
    log = out / "results.jsonl"
    mine = {r["breed_id"] for r in results}
    kept = [ln for ln in (log.read_text().splitlines() if log.is_file() else [])
            if ln.strip() and json.loads(ln)["breed_id"] not in mine]
    log.write_text("".join(ln + "\n" for ln in kept) + "".join(json.dumps(r) + "\n" for r in results))


def run_chunk(chunk: list[str], sources: dict[str, Path], out: Path, render: bool, params_path: Path | None,
              executable: Path, env: dict[str, str], report, votes: dict[str, Path] | None = None) -> None:
    command = [str(executable), "--background", "--factory-startup", "--python-exit-code", "1", "--python", str(DRIVER),
               "--", "--work", str(out)]
    for breed in chunk:
        command += ["--head", f"{breed}={sources[breed]}"]
        if breed in (votes or {}):
            command += ["--votes", f"{breed}={votes[breed]}"]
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


def eye_rims(breeds: list[str], out: Path) -> list[dict[str, Any]]:
    """Bring each head's recorded eye centre forward along its axis to its painted eye's rim, as round_eyes now
    records it, without taking the head in again: only regions.json's eye_circle centres change (the labels and step
    08's masks are cut by distance from the axis). The painted eye is the hand edit's; a head brought forward
    already moves by nothing."""
    rows = []
    for b in breeds:
        path, edit_path = out / b / "regions.json", EDITS / f"{b}.obj"
        meta = json.loads(path.read_text()) if path.is_file() else {}
        circle = meta.get("eye_circle")
        if not circle or not edit_path.is_file():
            rows.append({"breed_id": b, "error": "no eye circle" if not circle else f"no hand edit {edit_path}"})
            continue
        edit = read_obj(edit_path.read_text())
        welded, inverse = np.unique(edit["v"].round(6), axis=0, return_inverse=True)   # split by group: borders twice
        inverse = inverse.ravel()
        m = G.Faces(welded, [[int(inverse[c[0]]) for c in f] for f in edit["faces"]])
        eye = np.array([region_of(g) == G.EYES for g in edit["group"]])
        if not eye.any():
            rows.append({"breed_id": b, "error": f"{edit_path} has no eye faces by group"})
            continue
        flip = np.array([-1.0, 1.0, 1.0])
        centre, axis = np.asarray(circle["centre_R"], float), np.asarray(circle["axis_R"], float)
        left = m.fc[:, 0] < 0
        depth = (G.rim_depth(m, eye & left, centre, axis) + G.rim_depth(m, eye & ~left, centre * flip, axis * flip)) / 2
        front = centre + depth * axis
        new = {**circle, "centre_R": front.round(4).tolist(), "centre_L": (front * flip).round(4).tolist()}
        carried = []
        if new != circle:
            path.write_text(json.dumps({**meta, "eye_circle": new}) + "\n")
            for later in (steps.UNWRAPPED, steps.VECTOR_MAPPED):   # the copies the later steps carry, same OBJ frame
                p = later / b / "regions.json"
                doc = json.loads(p.read_text()) if p.is_file() else {}
                if doc.get("eye_circle") == circle:
                    p.write_text(json.dumps({**doc, "eye_circle": new}) + "\n")
                    carried.append(later.name)
        rows.append({"breed_id": b, "moved_mm": round(depth, 3), "of_radius": round(depth / circle["radius"], 2),
                     "carried_to": carried})
    return rows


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
    ap.add_argument("--votes", nargs="?", type=Path, const=VOTES, metavar="DIR",
                    help="label from the face-region segmenter's votes, DIR/<breed>/votes.npz (default "
                         "var/imports/dog-heads/views/, scripts/heads/head_views.py), with the rules' "
                         "eyes and nose; a head without votes, or whose face_regions say votes: false, by the rules")
    ap.add_argument("--take-edit", nargs=2, action="append", default=[], metavar=("BREED", "FILE"),
                    help="take a head edited in Blender back in (repeatable); see above")
    ap.add_argument("--ignore-edits", action="store_true",
                    help="label the heads edited by hand afresh too, as if they were not (a shadow run to measure the "
                         "labelling against them); only with an --out other than step 05's own")
    ap.add_argument("--paint", action="append", default=[], metavar="BREED",
                    help="make a head ready to paint its regions in Blender, OUT/paint/<breed>.blend (repeatable)")
    ap.add_argument("--open", action="store_true", help="with --paint: open the painting in Blender")
    ap.add_argument("--follow-repair", action="append", default=[], metavar="BREED",
                    help="after 04_condition.py --repair: carry the votes and any hand edit over to the repaired "
                         "head, then label it again (repeatable; all: every head with a repair.json)")
    ap.add_argument("--take-paint", action="append", default=[], metavar="BREED[=FILE]",
                    help="take a painted head back in (repeatable; FILE defaults to OUT/paint/<breed>.blend; "
                         "all: every painting in OUT/paint/)")
    ap.add_argument("--eye-rims", action="store_true",
                    help="bring each head's recorded eye centre forward to its painted eye's rim, in regions.json "
                         "only (no Blender, no relabelling); with --breed, only those")
    args = ap.parse_args(argv)
    out = args.out.resolve()
    if args.eye_rims:
        rows = eye_rims(args.breed or sorted(p.parent.name for p in out.glob("*/regions.json")), out)
        for r in rows:
            carried = f"; carried to {', '.join(r['carried_to'])}" if r.get("carried_to") else ""
            print(f"{r['breed_id']}: " + (r["error"] if "error" in r else
                                          f"centre forward {r['moved_mm']} mm ({r['of_radius']} of the radius){carried}"),
                  flush=True)
        return 1 if any("error" in r for r in rows) else 0
    if args.ignore_edits and out == DEFAULT_OUT.resolve():
        ap.error("--ignore-edits would overwrite the heads edited by hand: give it its own --out")
    if args.paint:
        bad = 0
        for b in args.paint:
            try:
                path, fresh = prepare_paint(b, out, args.open)
                print(f"{b}: {'paint' if fresh else 'carry on with the painting, as it was left, in'} {path}, save, "
                      f"then --take-paint {b}", flush=True)
                if fresh:
                    for line in rules_to_fix(out / b):
                        print(f"    to fix: {line}", flush=True)
            except (ValueError, RuntimeError) as exc:
                print(f"{b}: {exc}", flush=True)
                bad += 1
        return 1 if bad else 0
    if args.sheets or args.take_edit or args.take_paint:
        failed = []
        if args.take_edit or args.take_paint:
            out.mkdir(parents=True, exist_ok=True)
            sources = heads(args.source)
            results = take_edits([(b, Path(f).expanduser()) for b, f in args.take_edit], sources, out,
                                 render=not args.no_render)
            items = [i for item in args.take_paint
                     for i in (sorted(p.stem for p in (out / "paint").glob("*.blend")) if item == "all" else [item])]
            if "all" in args.take_paint:
                print(f"{len(items)} painting(s) in {out / 'paint'}", flush=True)
            for item in items:
                b, _, f = item.partition("=")
                r = take_paint(b, Path(f).expanduser() if f else out / "paint" / f"{b}.blend", sources, out,
                               render=not args.no_render)
                if "painted" in r:
                    q = r["painted"]
                    print(f"{b}: {q['faces_changed']} faces changed region; {q['corners_blended']} corners blended "
                          f"(not counted)" + (f"; {q['vertices_moved']} vertices moved (at most {q['largest_move_mm']} "
                                              f"mm), {q['moved_on_one_side']} mirrored from the side that moved"
                                              if q.get("vertices_moved") else ""), flush=True)
                results.append(r)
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
    if args.follow_repair:
        repaired = [b for b in sources if (sources[b].parent / "repair.json").is_file()]
        follow = repaired if "all" in args.follow_repair else args.follow_repair
        missing = set(follow) - set(repaired)
        if missing:
            raise SystemExit(f"no repair.json for {sorted(missing)}: run 04_condition.py --repair first")
        for b in follow:
            did = follow_repair(b, sources[b], out, args.votes or VOTES)
            print(f"{b}: {'; '.join(did) or 'already follows its repair'}", flush=True)
        args.breed = sorted(set(args.breed) | set(follow))
    selected = args.breed or sorted(sources)
    unknown = set(selected) - set(sources)
    if unknown:
        raise SystemExit(f"no conditioned head for {sorted(unknown)} in {args.source}")
    params = overrides()
    out.mkdir(parents=True, exist_ok=True)
    edited = [] if args.ignore_edits else [b for b in selected if (EDITS / f"{b}.obj").is_file()]   # taken in again,
    # not relabelled
    if edited:
        print(f"{len(edited)} head(s) edited by hand are taken in again from {EDITS}: {', '.join(edited)}")
    selected = [b for b in selected if b not in edited]
    log = out / "results.jsonl"   # a --breed run keeps the other heads' lines
    kept = [ln for ln in (log.read_text().splitlines() if log.is_file() else [])
            if ln.strip() and json.loads(ln)["breed_id"] not in selected + edited]
    log.write_text("".join(ln + "\n" for ln in kept))
    # every head gets its breed's ear profile, under any override from the import config
    ears = ear_profiles.profiles()
    driver_params = {b: {**ears.get(b, {}), **params.get(b, {})} for b in selected if ears.get(b) or params.get(b)}
    params_path = None
    if driver_params:
        params_path = out / "overrides.json"
        params_path.write_text(json.dumps(driver_params, indent=1) + "\n")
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

    votes = {b: args.votes / b / "votes.npz" for b in selected
             if args.votes and (args.votes / b / "votes.npz").is_file()}
    if args.votes:
        print(f"{len(votes)} of {len(selected)} heads have the segmenter's votes in {args.votes}", flush=True)
    threads = [threading.Thread(target=run_chunk, args=(c, sources, out, not args.no_render, params_path,
                                                         executable, env, report, votes)) for c in chunks]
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
