#!/usr/bin/env python3
"""Audit and import the breed-specific dog-head OBJ ZIP library, then package complete kits.

The source ZIPs are never changed or extracted by this script. Each archive is read in memory, checked for unsafe or
ambiguous paths, flattened to the part library's one-folder convention, and passed through Studio's own OBJ importer.
The derived GLB is for the apps; the normalised OBJ, MTL and textures are kept together in the .obj.zip for Blender.

    python scripts/heads/import_dog_heads.py audit
    python scripts/heads/import_dog_heads.py blender-audit
    python scripts/heads/import_dog_heads.py import --apply [--breed corgi_pembroke ...]
    python scripts/heads/import_dog_heads.py commit --apply [--breed corgi_pembroke ...]
    python scripts/heads/import_dog_heads.py package --apply
    python scripts/heads/import_dog_heads.py oriented-obj --breed doberman [--out DIR]   # quads, placed as in the library
    python scripts/heads/import_dog_heads.py eyes --apply [--breed doberman ...]   # each head's eyes from its step 07 eye circle

audit, blender-audit and oriented-obj are also preparation steps 01 to 03 (scripts/heads/01_audit.py, 02_inspect.py,
03_orient.py), which write their reports to the steps' numbered folders. Without --apply, import, commit and package
are dry runs. Imports refuse to replace an edited part or a breed with a
committed kit. Commit commits every breed's kit that is new or changed since its last commit and has no problems (after
the curator's pass over its colour regions). Packaging includes every committed dog kit, but refuses to
publish until every non-mixed breed has a complete, clean, committed kit; a head alone is a head-only kit, sold as a
bust. Normalisation and import reports live under var/imports/dog-heads/.
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import html
import io
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import zipfile
from functools import lru_cache
from pathlib import Path, PurePosixPath
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import backend  # noqa: E402,F401  (puts packages/*/python on sys.path)

from backend.api.part_library import obj_groups, obj_to_glb, read_glb  # noqa: E402
from backend.api.store import make_store  # noqa: E402
from backend.core.config import settings  # noqa: E402
from petpop_library import part_sizes as S  # noqa: E402
from petpop_library.parts import kit_problems  # noqa: E402

from steps import LIBRARY, ORIENTED, SOURCE, WORK  # noqa: E402,F401
IMPORT_CONFIG = ROOT / "data" / "breeds" / "dog_head_import.json"
ROLES = ("basecolor", "normal", "metallic", "roughness")
REQUIRED_ROLES = {"basecolor", "normal"}
MAX_FILES = 32
MAX_MEMBER_BYTES = 512 * 1024 * 1024
MAX_TOTAL_BYTES = 1024 * 1024 * 1024
MAP_LINE = re.compile(r"^(\s*(?P<kind>map_\w+|bump|disp|norm)\s+)(?P<value>.*?)(\s*)$", re.I)
MTLLIB_LINE = re.compile(r"^(\s*mtllib\s+)(.*?)(\s*)$", re.I | re.M)
NEWMTL = re.compile(r"^\s*newmtl\s+(.+?)\s*$", re.I | re.M)
USEMTL = re.compile(r"^\s*usemtl\s+(.+?)\s*$", re.I | re.M)
TEXTURE_ROLE = {
    "map_kd": "basecolor", "map_d": "basecolor", "map_kn": "normal", "map_bump": "normal", "bump": "normal",
    "norm": "normal", "map_pm": "metallic", "map_pr": "roughness",
}


class ArchiveError(ValueError):
    """One source archive cannot be imported safely or unambiguously."""


def dog_breeds() -> dict[str, dict]:
    doc = json.loads((ROOT / "data" / "breeds" / "dog.json").read_text())
    return {b["id"]: b for b in doc["breeds"]}


def expected_breeds() -> set[str]:
    # "mixed" is the generic fallback, not a breed with its own authored head.
    return set(dog_breeds()) - {"mixed"}


@lru_cache
def import_config() -> dict:
    return json.loads(IMPORT_CONFIG.read_text())


def orientation_pre(breed: str) -> tuple[np.ndarray | None, dict | None]:
    """Source-frame rotation for a known orientation outlier: a yaw about +Y (the face to +Z), then a roll about the
    front axis +Z (the head level, its bilateral symmetry on the YZ plane). Positive angles are counter-clockwise
    looking down the axis (right-handed)."""
    override = import_config()["overrides"].get(breed)
    if not override:
        return None, None
    yaw, roll = float(override.get("yaw_degrees", 0.0)), float(override.get("roll_degrees", 0.0))
    y, r = np.deg2rad(yaw), np.deg2rad(roll)
    ry = np.array([[np.cos(y), 0, np.sin(y)], [0, 1, 0], [-np.sin(y), 0, np.cos(y)]])
    rz = np.array([[np.cos(r), -np.sin(r), 0], [np.sin(r), np.cos(r), 0], [0, 0, 1]])
    matrix = np.eye(4)
    matrix[:3, :3] = rz @ ry
    info = {"yaw_degrees": yaw, "reason": override["reason"]}
    if roll:
        info["roll_degrees"] = roll
    return matrix, info


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _file_sha(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _safe_files(z: zipfile.ZipFile) -> dict[str, bytes]:
    infos = z.infolist()
    files = [i for i in infos if not i.is_dir()]
    if len(files) > MAX_FILES:
        raise ArchiveError(f"{len(files)} files, over the {MAX_FILES}-file limit")
    if any(i.flag_bits & 1 for i in infos):
        raise ArchiveError("encrypted archives are not supported")
    if any(i.file_size > MAX_MEMBER_BYTES for i in files) or sum(i.file_size for i in files) > MAX_TOTAL_BYTES:
        raise ArchiveError("archive exceeds the uncompressed-size limit")
    names = []
    for i in infos:
        name = i.filename
        p = PurePosixPath(name)
        mode = i.external_attr >> 16
        if not name or "\x00" in name or "\\" in name or p.is_absolute() or ".." in p.parts or re.match(r"^[A-Za-z]:", name):
            raise ArchiveError(f"unsafe archive path {name!r}")
        if mode and stat.S_ISLNK(mode):
            raise ArchiveError(f"symlink {name!r} is not supported")
        if not i.is_dir():
            if str(p) in ("", "."):
                raise ArchiveError(f"unsafe archive path {name!r}")
            names.append(name)
    canonical = [str(PurePosixPath(n)) for n in names]
    for key, values in (("canonical", canonical), ("case-insensitive canonical", [n.casefold() for n in canonical])):
        duplicate = sorted(n for n, count in collections.Counter(values).items() if count > 1)
        if duplicate:
            raise ArchiveError(f"duplicate {key} paths: {duplicate}")
    by_base: dict[str, str] = {}
    for name in names:
        base = PurePosixPath(name).name
        folded = base.casefold()
        if folded in by_base:
            raise ArchiveError(f"ambiguous basename {base!r}")
        by_base[folded] = name
    return {name: z.read(name) for name in names}


def _rewrite_mtl(text: str, textures: dict[str, str], notes: list[str]) -> tuple[str, list[str]]:
    """Flatten map paths and repair known Tripo aliases only when the named file is absent."""
    missing = []
    out = []
    for line in text.splitlines(keepends=True):
        m = MAP_LINE.match(line.rstrip("\r\n"))
        ending = line[len(line.rstrip("\r\n")):]
        if not m:
            out.append(line)
            continue
        value = m.group("value")
        parts = value.split()
        if not parts:
            out.append(line)
            continue
        ref = PurePosixPath(parts[-1].replace("\\", "/")).name
        target = textures.get(ref.casefold())
        if target is None:
            role = TEXTURE_ROLE.get(m.group("kind").lower())
            target = textures.get(role or "")
            if target:
                notes.append(f"{m.group('kind')} {ref} -> {target}")
        if target is None:
            missing.append(ref)
            target = ref
        out.append(f"{m.group(1)}{value[:-len(parts[-1])]}{target}{m.group(4)}{ending}")
    return "".join(out), missing


def normalise_archive(path: Path, breeds: dict[str, dict] | None = None) -> dict[str, Any]:
    """Read one ZIP and return canonical upload files plus geometry/import metadata; write nothing."""
    breeds = breeds if breeds is not None else dog_breeds()
    match = re.fullmatch(r"([a-z0-9_]+)__head\.zip", path.name)
    if not match:
        raise ArchiveError("expected <breed_id>__head.zip")
    breed = match.group(1)
    if breed not in breeds or breed == "mixed":
        raise ArchiveError(f"unknown or non-breed dog id {breed!r}")
    with zipfile.ZipFile(path) as z:
        members = _safe_files(z)
    by_base = {PurePosixPath(name).name.casefold(): (name, data) for name, data in members.items()}
    obj_name, mtl_name = f"{breed}__head.obj", f"{breed}__head.mtl"
    required = [obj_name, mtl_name]
    missing = [n for n in required if n.casefold() not in by_base]
    if missing:
        raise ArchiveError(f"missing {missing}")
    textures: dict[str, str] = {}
    files: dict[str, bytes] = {}
    accepted = {obj_name.casefold(), mtl_name.casefold()}
    for role in ROLES:
        found = []
        for ext in ("png", "jpg", "jpeg"):
            name = f"{breed}__head_{role}.{ext}"
            if name.casefold() in by_base:
                found.append(name)
        if len(found) > 1:
            raise ArchiveError(f"multiple {role} textures: {found}")
        if found:
            name = found[0]
            textures[role] = name
            textures[name.casefold()] = name
            accepted.add(name.casefold())
        elif role not in REQUIRED_ROLES:
            continue
        else:
            raise ArchiveError(f"missing required {role} texture")
    for key, (original, _) in by_base.items():
        if key not in accepted:
            raise ArchiveError(f"unexpected file {original!r}")
    notes: list[str] = []
    if any(PurePosixPath(n).parent != PurePosixPath(".") for n in members):
        notes.append("flattened a nested archive to canonical basenames")
    obj_original = by_base[obj_name.casefold()][1]
    mtl_original = by_base[mtl_name.casefold()][1]
    obj_text = obj_original.decode("utf-8")
    mtl_text = mtl_original.decode("utf-8")
    if not MTLLIB_LINE.search(obj_text):
        raise ArchiveError("OBJ has no mtllib")
    obj_text, count = MTLLIB_LINE.subn(lambda m: f"{m.group(1)}{mtl_name}{m.group(3)}", obj_text)
    if count != 1:
        raise ArchiveError(f"expected one mtllib, found {count}")
    mtl_text, missing_maps = _rewrite_mtl(mtl_text, textures, notes)
    if missing_maps:
        raise ArchiveError(f"unresolved texture references: {sorted(set(missing_maps))}")
    if set(NEWMTL.findall(mtl_text)) != set(USEMTL.findall(obj_text)):
        raise ArchiveError("OBJ usemtl names do not match the MTL newmtl declarations")

    files[obj_name] = obj_text.encode()
    files[mtl_name] = mtl_text.encode()
    from PIL import Image

    texture_info = {}
    for role in ROLES:
        name = textures.get(role)
        if not name:
            continue
        payload = by_base[name.casefold()][1]
        files[name] = payload
        try:
            with Image.open(io.BytesIO(payload)) as im:
                im.load()  # full pixel decode: a readable header alone is not enough
                if not im.width or not im.height:
                    raise ValueError("zero-sized image")
                texture_info[name] = {"format": im.format, "mode": im.mode, "size": [im.width, im.height]}
        except Exception as exc:
            raise ArchiveError(f"unreadable {role} texture {name}: {exc}") from exc
    upload = [(name, files[name]) for name in sorted(files)]
    groups, used = obj_groups(upload)
    unclaimed = sorted(set(files) - {obj_name} - used)
    if unclaimed:
        raise ArchiveError(f"sidecars not referenced by the OBJ/MTL: {unclaimed}")
    unresolved = groups[obj_name]["missing"]
    if unresolved:
        raise ArchiveError(f"OBJ dependency check still misses {unresolved}")
    glb, source, import_notes = obj_to_glb(obj_name, files[obj_name], groups[obj_name])
    vertices, faces = read_glb(glb)
    pre, orientation = orientation_pre(breed)
    first = np.eye(4) if pre is None else pre
    oriented = vertices @ first[:3, :3].T + first[:3, 3]
    matrix, _, scale_notes = S.normalise("dog", breed, "head", "default", oriented, True)
    fit = np.eye(4) if matrix is None else np.asarray(matrix)
    transform = fit @ first
    placed = vertices @ transform[:3, :3].T + transform[:3, 3]
    raw_dims = np.ptp(vertices, axis=0)
    placed_dims = np.ptp(placed, axis=0)
    target = S.target("dog", breed, "head", "default")
    if target is None:
        raise ArchiveError(f"no head size guess for {breed}")
    vertices_raw, uv_count, normal_count = [], 0, 0
    arity: collections.Counter[int] = collections.Counter()
    faces_with_uv = 0
    for line in obj_text.splitlines():
        if line.startswith("v "):
            vertices_raw.append([float(x) for x in line.split()[1:4]])
        elif line.startswith("vt "):
            uv_count += 1
        elif line.startswith("vn "):
            normal_count += 1
        elif line.startswith("f "):
            refs = [x.split("/") for x in line.split()[1:]]
            arity[len(refs)] += 1
            faces_with_uv += all(len(x) > 1 and x[1] for x in refs)
    face_count = sum(arity.values())
    expected_triangles = sum(max(0, corners - 2) * count for corners, count in arity.items())
    if len(faces) != expected_triangles:
        raise ArchiveError(f"GLB has {len(faces)} triangles; {expected_triangles} expected from the OBJ faces")
    if not face_count or faces_with_uv != face_count:
        raise ArchiveError(f"UV coverage is {faces_with_uv}/{face_count} faces")
    if not np.isfinite(np.asarray(vertices_raw, dtype=float)).all():
        raise ArchiveError("non-finite OBJ vertices")
    return {
        "breed_id": breed,
        "source_file": str(path),
        "source_sha256": _file_sha(path),
        "source_bytes": path.stat().st_size,
        "normalised_sha256": _sha(json.dumps({"files": [(n, _sha(d)) for n, d in upload], "orientation": orientation},
                                                   sort_keys=True).encode()),
        "files": upload,
        "pre": pre.tolist() if pre is not None else None,
        "transform": transform.tolist(),
        "orientation": orientation,
        "textures": texture_info,
        "source_zip_bytes": len(source),
        "notes": notes + ([f"orientation: {orientation['reason']}"] if orientation else []) + import_notes + scale_notes,
        "warnings": [n for n in scale_notes if "thinnest side" in n],
        "mesh": {
            "vertices": len(vertices_raw), "uv_vertices": uv_count, "normals": normal_count,
            "faces": face_count, "face_arity": dict(sorted(arity.items())), "quads": arity[4],
            "quad_ratio": arity[4] / face_count, "faces_with_uv": faces_with_uv,
            "source_dimensions": raw_dims.tolist(), "normalised_dimensions_mm": placed_dims.tolist(),
            "normalised_centre_mm": ((placed.min(0) + placed.max(0)) / 2).tolist(),
            "uniform_scale": float(fit[0, 0]), "target_mm": target[0] if target else None,
            "target_source": target[1] if target else None, "glb_triangles": len(faces),
        },
    }


OBJ_VERTEX = re.compile(r"^(\s*)(v|vn)(\s+)(\S+)\s+(\S+)\s+(\S+)(.*)$")


def oriented_obj(row: dict[str, Any]) -> dict[str, bytes]:
    """The canonical OBJ in the library's placement (the orientation override, then the fit to the breed's size, in
    mm: `row["transform"]`), as quads: only its `v` and `vn` lines change, so faces, UVs, groups, materials and
    textures are the source's. For editing a head in its quad topology (the GLB the library stores is triangulated),
    e.g. with scripts/heads/adaptive_symmetry_conditioner.py, whose plane X = 0 is then the head's symmetry plane."""
    files = dict(row["files"])
    transform = np.asarray(row["transform"], dtype=float)
    linear, offset = transform[:3, :3], transform[:3, 3]
    normal_matrix = np.linalg.inv(linear).T
    obj_name = f"{row['breed_id']}__head.obj"
    lines = []
    for line in files[obj_name].decode("utf-8").splitlines():
        m = OBJ_VERTEX.match(line)
        if m:
            p = np.array([float(m.group(4)), float(m.group(5)), float(m.group(6))])
            if m.group(2) == "v":
                p = linear @ p + offset
            else:
                p = normal_matrix @ p
                p = p / (np.linalg.norm(p) or 1.0)
            line = f"{m.group(1)}{m.group(2)}{m.group(3)}{p[0]:.6f} {p[1]:.6f} {p[2]:.6f}{m.group(7)}"
        lines.append(line)
    files[obj_name] = ("\n".join(lines) + "\n").encode()
    return files


def write_oriented_objs(source: Path, selected: set[str], out: Path) -> dict[str, Any]:
    """Write each selected breed's head as an oriented quad OBJ, with its MTL and textures, to out/<breed>/."""
    rows = []
    names = sorted(source.glob("*__head.zip"))
    wanted = {p.name.split("__", 1)[0] for p in names}
    for breed in sorted(selected - wanted):
        rows.append({"breed_id": breed, "error": f"no {breed}__head.zip in {source}"})
    for path in names:
        breed = path.name.split("__", 1)[0]
        if selected and breed not in selected:
            continue
        try:
            row = normalise_archive(path)
        except ArchiveError as exc:
            rows.append({"breed_id": breed, "error": str(exc)})
            continue
        folder = out / breed
        folder.mkdir(parents=True, exist_ok=True)
        for name, data in oriented_obj(row).items():
            target = folder / name
            if not target.is_file() or target.read_bytes() != data:   # an unchanged head keeps its time, so the
                target.write_bytes(data)                                # steps after it are not shown out of date
        rows.append({"breed_id": breed, "folder": str(folder), "quads": row["mesh"]["quads"],
                     "faces": row["mesh"]["faces"], "dimensions_mm": row["mesh"]["normalised_dimensions_mm"],
                     "orientation": row["orientation"]})
    return {"out": str(out), "rows": rows,
            "summary": {"written": sum("folder" in r for r in rows), "errors": sum("error" in r for r in rows)}}


def audit(source: Path, selected: set[str], keep_files: bool = False) -> dict[str, Any]:
    breeds = dog_breeds()
    expected = expected_breeds()
    paths = sorted(source.glob("*.zip"))
    available = {p.name.removesuffix("__head.zip") for p in paths}
    unmatched = sorted(selected - available)
    if unmatched:
        raise ArchiveError(f"requested breeds have no source archive: {unmatched}")
    if selected:
        paths = [p for p in paths if p.name.removesuffix("__head.zip") in selected]
    if not paths:
        raise ArchiveError(f"no selected .zip archives under {source}")
    rows, failures = [], {}
    for index, path in enumerate(paths, 1):
        try:
            row = normalise_archive(path, breeds)
            if not keep_files:
                row.pop("files")
            print(f"[{index}/{len(paths)}] {row['breed_id']}: {row['mesh']['quads']} quads, "
                  f"x{row['mesh']['uniform_scale']:.3g}, {len(row['warnings'])} warnings", flush=True)
        except Exception as exc:
            breed = path.name.removesuffix("__head.zip")
            failures[breed] = f"{type(exc).__name__}: {exc}"
            row = {"breed_id": breed, "source_file": str(path), "error": failures[breed]}
            print(f"[{index}/{len(paths)}] {breed}: ERROR {failures[breed]}", flush=True)
        rows.append(row)
    present = {r["breed_id"] for r in rows if "error" not in r}
    return {
        "source": str(source),
        "summary": {
            "expected_breed_heads": len(expected), "archives_seen": len(paths), "valid": len(present),
            "failed": len(failures), "warnings": sum(bool(r.get("warnings")) for r in rows),
            "missing_breeds": sorted(expected - {p.name.removesuffix("__head.zip") for p in source.glob("*.zip")}),
            "unexpected_breeds": sorted({p.name.removesuffix("__head.zip") for p in source.glob("*.zip")} - expected),
        },
        "rows": rows,
    }


def _library():
    from backend.api.db import session_factory
    from backend.api.part_library import PartLibrary

    s = settings()
    return s, PartLibrary(session_factory(s.database_url), make_store(s), s.secret)


def import_heads(source: Path, selected: set[str], apply: bool, commit: bool) -> dict[str, Any]:
    report = audit(source, selected, keep_files=apply)
    if not apply:
        for row in report["rows"]:
            if "error" not in row:
                row["action"] = "would import"
        report.update(applied=False, runtime="not opened")
        return report
    s, lib = _library()
    for row in report["rows"]:
        if "error" in row:
            continue
        breed = row["breed_id"]
        files = row.pop("files")
        pre = row.pop("pre")
        try:
            result = lib.upload("dog", files, "head-library-import", breed_id=breed, scale=True,
                                pre=None if pre is None else np.asarray(pre), protect_existing=True)
            if result.skipped or len(result.items) != 1 or not result.items[0].source_url:
                raise ArchiveError(f"unexpected upload result: skipped={result.skipped}, items={len(result.items)}")
            row["import_notes"] = result.notes
            doc = lib.document("dog", breed)
            row["kit_problems"] = doc["problems"]
            if commit and not doc["problems"]:
                lib.commit("dog", breed, "head-library-import")
                row["action"] = "imported and committed"
            else:
                row["action"] = "imported"
        except Exception as exc:
            row["error"] = f"{type(exc).__name__}: {exc}"
    report["applied"] = True
    report["database_backend"] = s.database_url.split(":", 1)[0]
    return report


def commit_kits(selected: set[str], apply: bool) -> dict[str, Any]:
    """Commit each breed's kit that is uncommitted or changed and has no problems; report the rest."""
    from backend.api.db import KitRow

    s, lib = _library()
    rows = []
    for breed in sorted(selected or expected_breeds()):
        doc = lib.document("dog", breed)
        with lib.db() as db:
            kit = db.get(KitRow, ("dog", breed))
            state = "uncommitted" if not kit or not kit.committed_key else ("changed" if kit.dirty else "committed")
        row = {"breed_id": breed, "scope": doc.get("scope"), "was": state}
        if doc["problems"]:
            row.update(action="not committed", problems=doc["problems"])
        elif state == "committed":
            row["action"] = "unchanged"
        elif apply:
            row.update(action="committed", version=lib.commit("dog", breed, "head-library-import").version)
        else:
            row["action"] = "would commit"
        rows.append(row)
    count = lambda a: sum(r["action"] == a for r in rows)  # noqa: E731
    summary = {"applied": apply, "breeds": len(rows), "committed": count("committed"), "would_commit": count("would commit"),
               "unchanged": count("unchanged"), "with_problems": sorted(r["breed_id"] for r in rows if r.get("problems"))}
    return {"summary": summary, "rows": rows, "database_backend": s.database_url.split(":", 1)[0]}


def set_eyes(selected: set[str], apply: bool) -> dict[str, Any]:
    """Give each breed's library head its eyes from the eye circle of its step 07 head (regions.json), as step 08
    does when it takes a head in: for heads taken in before it did. A changed kit is then committed again."""
    import steps

    s, lib = _library()
    rows = []
    for breed in sorted(selected or expected_breeds()):
        path = steps.VECTOR_MAPPED / breed / "regions.json"
        circle = json.loads(path.read_text()).get("eye_circle") if path.is_file() else None
        if not circle:
            rows.append({"breed_id": breed, "action": "no eye circle", "error": f"{path} has no eye_circle"})
        elif apply:
            rows.append({"breed_id": breed, "action": "set" if lib.set_eyes("dog", breed, circle) else "unchanged"})
        else:
            rows.append({"breed_id": breed, "action": "would set"})
    count = lambda a: sum(r["action"] == a for r in rows)  # noqa: E731
    summary = {"applied": apply, "breeds": len(rows), "set": count("set"), "unchanged": count("unchanged"),
               "would_set": count("would set"), "without_circle": sorted(r["breed_id"] for r in rows if r["action"] == "no eye circle")}
    return {"summary": summary, "rows": rows, "database_backend": s.database_url.split(":", 1)[0]}


def _readonly_package_state() -> tuple[list[dict], list[dict], list[str]]:
    """Read committed kits from the default/local SQLite + file store without initialising or changing either."""
    import sqlite3

    var = Path(os.environ.get("PETPOP_VAR", ROOT / "var")).resolve()
    url = os.environ.get("DATABASE_URL") or f"sqlite:///{var / 'petpop.db'}"
    if os.environ.get("S3_ENDPOINT"):
        raise ArchiveError("read-only package preflight supports the local artefact store; use package --apply on a remote store")
    if not url.startswith("sqlite:///") or "?" in url:
        raise ArchiveError("read-only package preflight supports local SQLite; use package --apply on a remote database")
    database = Path(url[len("sqlite:///"):]).resolve()
    if not database.is_file():
        return [], [], []
    db = sqlite3.connect(f"file:{database}?mode=ro", uri=True)
    tables = {r[0] for r in db.execute("select name from sqlite_master where type='table'")}
    if "part_kits" not in tables:
        return [], [], []
    rows = list(db.execute("select breed_id, committed_key, dirty from part_kits where species='dog' and committed_key is not null"))
    kits, dirty = [], []
    store = var / "artefacts"
    for breed, key, is_dirty in rows:
        path = store / key
        if not path.is_file():
            raise ArchiveError(f"committed kit {breed} is missing {key}")
        kits.append({"doc": json.loads(path.read_text())})
        if is_dirty:
            dirty.append(breed)
    layouts = {p["uv_layout"] for k in kits for p in k["doc"]["parts"] if p.get("uv_layout")}
    masks = []
    if layouts and "part_masks" in tables:
        masks = [{"uv_layout": layout, "name": name, "key": key}
                 for layout, name, key in db.execute("select uv_layout, name, key from part_masks where species='dog'")
                 if layout in layouts]
    return kits, masks, dirty


def package(apply: bool) -> dict[str, Any]:
    s = lib = None
    if apply:
        s, lib = _library()
        kits, masks = lib.release_items("dog")
        from backend.api.db import KitRow

        dirty = []
        with lib.db() as db:
            for item in kits:
                row = db.get(KitRow, ("dog", item["doc"]["breed_id"]))
                if row and row.dirty:
                    dirty.append(item["doc"]["breed_id"])
    else:
        kits, masks, dirty = _readonly_package_state()
    by_breed = {k["doc"]["breed_id"]: k["doc"] for k in kits}
    missing = sorted(expected_breeds() - set(by_breed))
    incomplete = {b: kit_problems(doc) for b, doc in by_breed.items() if kit_problems(doc)}
    result = {"applied": apply, "committed_kits": len(kits), "masks": len(masks),
              "missing_breeds": missing, "incomplete_kits": incomplete, "dirty_kits": sorted(dirty)}
    if missing or incomplete or dirty:
        result["error"] = "release refused: every non-mixed breed needs a clean, complete, committed kit"
        return result
    if not apply:
        result["action"] = "would create the next signed dog release"
        return result
    from backend.api import models as m
    from backend.api.studio_library import StudioLibrary
    from petpop_library import release

    studio = StudioLibrary(s, lib.db, lib.store, None, s.secret)
    info = studio.create_release("dog", m.StaffUser(username="head-library-import", role="admin"), kits=kits, masks=masks,
                                 maps=lib.release_maps("dog"))
    bundle = lib.store.get(f"releases/dog/{info.release_version}.tar")
    manifest, files = release.read(bundle)
    result.update(action="released", release_version=info.release_version, sha256=_sha(bundle), bytes=len(bundle),
                  kit_count=len(manifest["kits"]), file_count=len(files), release_inbox=str(s.release_inbox[0]))
    return result


def _blender_environment(executable: Path) -> dict[str, str]:
    """Use a Mac app bundle's own Python when its launcher cannot discover it itself."""
    env = os.environ.copy()
    resolved = executable.resolve()
    resources = resolved.parent.parent / "Resources" if resolved.parent.name == "MacOS" else None
    if resources:
        candidates = sorted(resources.glob("*/python"), reverse=True)
        bundled = next((p for p in candidates if list(p.glob("lib/python*/encodings"))), None)
        if bundled:
            env["PYTHONHOME"] = str(bundled)
    return env


def write_review(work: Path, rows: list[dict]) -> Path:
    """A local, dependency-free review page for the three renders of every head."""
    cards = []
    for row in rows:
        breed = str(row["breed_id"])
        escaped = html.escape(breed, quote=True)
        images = "".join(f'<figure><img src="renders/{escaped}__{view}.png" alt="{escaped} {view}"><figcaption>{view}</figcaption></figure>'
                         for view in ("front", "side", "top")
                         if f"{breed}__{view}.png" in row.get("renders", [])
                         and (work / "renders" / f"{breed}__{view}.png").is_file())
        quads = html.escape(str(row.get("quads", "?")))
        boundary = html.escape(str(row.get("boundary_edges", "?")))
        non_manifold = html.escape(str(row.get("non_manifold_edges", "?")))
        cards.append(f'<section id="{escaped}"><h2>{escaped}</h2><div>{images}</div>'
                     f'<p>{quads} quads; {boundary} welded boundary edges; {non_manifold} welded non-manifold edges</p></section>')
    page = """<!doctype html><meta charset="utf-8"><title>Dog-head orientation review</title>
<style>body{font:14px system-ui;margin:24px;background:#181818;color:#eee}h1{font-size:24px}section{margin:0 0 20px;border-top:1px solid #555}h2{font-size:16px}section>div{display:flex;gap:8px}figure{margin:0}img{width:192px;height:192px;object-fit:contain}figcaption,p{color:#bbb}</style>
<h1>Dog-head orientation review</h1><p>Expected source frame: +Y up, +Z front, +X the pet's left. Front must show the face; side must show the muzzle; top must show the crown. Boundary counts are measured after a 1e-6 in-memory weld; source OBJs are unchanged.</p>
""" + "\n".join(cards)
    out = work / "review.html"
    out.write_text(page)
    return out


def blender_audit(source: Path, work: Path, selected: set[str], temp: Path, no_render: bool) -> dict[str, Any]:
    executable = Path(os.environ.get("PETPOP_BLENDER") or shutil.which("blender") or "")
    if not executable.is_file():
        raise ArchiveError("Blender not found; set PETPOP_BLENDER to its executable")
    executable = executable.resolve()  # the Mac app finds its bundled Python reliably from the real argv[0], not a symlink
    report = work / "blender-audit.json"
    log = work / "blender-audit.log"
    command = [str(executable), "--background", "--factory-startup", "--python-exit-code", "1", "--python",
               str(ROOT / "pipelines" / "blender" / "audit_dog_heads.py"), "--", str(source), str(report), str(temp)]
    for breed in sorted(selected):
        command += ["--breed", breed]
    if no_render:
        command.append("--no-render")
    work.mkdir(parents=True, exist_ok=True)
    with log.open("w") as output:
        done = subprocess.run(command, stdout=output, stderr=subprocess.STDOUT, env=_blender_environment(executable), check=False)
    if done.returncode:
        raise ArchiveError(f"Blender exited {done.returncode}; see {log}")
    result = json.loads(report.read_text())
    if not result.get("complete"):
        raise ArchiveError(f"Blender wrote an incomplete report: {report}")
    result["review"] = str(write_review(work, result["rows"]))
    result["log"] = str(log)
    result["summary"] = {
        "heads": len(result["rows"]), "import_errors": sum("vertices" not in r for r in result["rows"]),
        "with_welded_boundaries": sum(bool(r.get("boundary_edges")) for r in result["rows"]),
        "with_welded_non_manifold_edges": sum(bool(r.get("non_manifold_edges")) for r in result["rows"]),
        "non_positive_volume": sum(r.get("signed_volume", 0) <= 0 for r in result["rows"]),
    }
    return result


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("command", choices=("audit", "blender-audit", "import", "commit", "package", "oriented-obj", "eyes"))
    ap.add_argument("--source", type=Path, default=SOURCE)
    ap.add_argument("--work", type=Path, default=LIBRARY, help="where the reports go")
    ap.add_argument("--breed", action="append", default=[], help="breed id; repeatable (audit/blender-audit/import/commit)")
    ap.add_argument("--temp", type=Path, default=LIBRARY / "extracted", help="empty-parent workspace for Blender's per-ZIP extraction")
    ap.add_argument("--no-render", action="store_true", help="with blender-audit, skip front/side/top renders")
    ap.add_argument("--apply", action="store_true", help="write to the configured database/store or publish a release")
    ap.add_argument("--commit", action="store_true", help="with import --apply, commit only kits that pass kit_problems")
    ap.add_argument("--out", type=Path, default=ORIENTED,
                    help="with oriented-obj, where to write <breed>/<breed>__head.obj (quads, placed as in the library)")
    args = ap.parse_args()
    selected = set(args.breed)
    if args.command == "audit":
        result = audit(args.source, selected)
        name = "audit.json"
    elif args.command == "blender-audit":
        result = blender_audit(args.source, args.work, selected, args.temp, args.no_render)
        name = "blender-audit-summary.json"
    elif args.command == "import":
        result = import_heads(args.source, selected, args.apply, args.commit)
        name = "import.json" if args.apply else "import-dry-run.json"
    elif args.command == "commit":
        result = commit_kits(selected, args.apply)
        name = "commit.json" if args.apply else "commit-dry-run.json"
    elif args.command == "oriented-obj":
        result = write_oriented_objs(args.source, selected, args.out)
        name = "oriented-obj.json"
    elif args.command == "eyes":
        result = set_eyes(selected, args.apply)
        name = "eyes.json" if args.apply else "eyes-dry-run.json"
    else:
        result = package(args.apply)
        name = "release.json" if args.apply else "release-dry-run.json"
    args.work.mkdir(parents=True, exist_ok=True)
    out = args.work / name
    out.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result.get("summary", {k: v for k, v in result.items() if k not in {"rows"}}), indent=2))
    print(f"report: {out}")
    failed = (bool(result.get("error")) or any("error" in r for r in result.get("rows", []))
              or bool(result.get("summary", {}).get("import_errors")))
    raise SystemExit(1 if failed else 0)


if __name__ == "__main__":
    main()
