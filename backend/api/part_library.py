"""The Studio part library: breeds as kits of parts. Curators upload labelled GLBs, Studio makes
the first guess at every joint (petpop_library.parts.auto_rig), the workbench edits rigs, poses and defaults, and a
commit freezes a versioned kit (data/schema/part_kit.schema.json) that releases and the Blender composition script
consume.

The torsos, legs and tails are a shared library (breed id `shared`, files `shared__<kind>__<variant>.glb`)
that every breed draws on; each breed brings its own head. A breed's kit is its own parts plus the shared ones it does
not override; it allows some shared variants per kind (first its part types in the breed database), stretches each
shared part per axis to its proportions (first the size guess, petpop_library.part_sizes), and has a default texture
configuration. A shared part's rig is the same for every breed, so editing it from any breed's workbench edits it for
all.

What a breed's kit starts with comes from the per-breed parts file (petpop_library.breed_parts,
data/breeds/<species>_breed_parts.json), not the breed database. Each torso variant on a breed has named presets, the
customers' shape choices: the default (the variant's stretch, no offsets) and others, each a stretch and offsets that
move and turn the torso's sockets for this breed. A breed's head variants are its own.

The same service backs the backend and the mock server (each on its own database and store), so both behave alike.
"""
from __future__ import annotations

import hashlib
import io
import json
import uuid
from datetime import UTC
from typing import Any

import numpy as np
from sqlalchemy import select, text, update

from petpop_core.breeds import all_breeds
from petpop_core.schemas import load_schema
from petpop_library import artwork as AW
from petpop_library import breed_parts as B
from petpop_library import part_sizes as S
from petpop_library import parts as P

from . import models as m
from .contract import ApiError, signed_file_url
from .db import KitRow, MapRow, MaskRow, PartRow, utcnow

ZERO_HEAD = {"yaw": 0, "pitch": 0, "roll": 0}
LIBRARY_METALLIC = 0.9
LIBRARY_ROUGHNESS = 0.9
DEFAULT_POSE = {"pose_id": "standing", "label": "Standing", "legs": {s: 0 for s in P.LEG_SLOTS}, "head": ZERO_HEAD}
LABELS = {"default": "Standard"}
SHARED_NOTE = ("The shared library: torsos, legs and tails every breed draws on. Rig them here or from any breed's "
               "workbench; each breed allows and stretches them in its own kit.")


def sitting_pose(variant: str) -> dict[str, Any]:
    """The breed database's pose: sitting, the hind legs folded."""
    return {"pose_id": "sitting", "label": "Sitting", "legs": {s: 0 for s in P.LEG_SLOTS}, "head": ZERO_HEAD,
            "variants": {"hind_leg": variant}}


def _aware(d):
    return d.replace(tzinfo=UTC) if d and d.tzinfo is None else d


def _split_map_value(value: str) -> tuple[str, str]:
    """MTL map options and the final filename token (options may have one to three values)."""
    value = value.strip()
    parts = value.split()
    return ("", "") if not parts else (value[:-len(parts[-1])], parts[-1])


def obj_groups(files: list[tuple[str, bytes]]) -> tuple[dict[str, dict[str, Any]], set[str]]:
    """Per .obj in an upload (by lower-case name): the MTL files it names and the textures they name, found among the
    upload's files. Returns ({obj: {"extra": {name: bytes}, "missing": [names]}}, names taken)."""
    import posixpath  # noqa: PLC0415
    import re  # noqa: PLC0415

    by = {n.lower(): (n, d) for n, d in files}
    base = {posixpath.basename(n.replace("\\", "/")).lower(): k for k, (n, _) in by.items()}
    groups: dict[str, dict[str, Any]] = {}
    used: set[str] = set()

    def find(ref: str):
        key = base.get(posixpath.basename(ref.strip().replace("\\", "/")).lower())
        return (key, by[key]) if key else (None, None)

    def flat(m: re.Match) -> str:  # the upload is one folder: every reference by its file name alone
        if m.re is texmap:
            options, ref = _split_map_value(m.group(2))
            return m.group(1) + options + posixpath.basename(ref.replace("\\", "/"))
        return m.group(1) + posixpath.basename(m.group(2).replace("\\", "/"))

    mtllib = re.compile(r"^(\s*mtllib\s+)(.+?)\s*$", re.M)
    texmap = re.compile(r"^(\s*(?:map_\w+|bump|disp|norm)\s+)(.+?)\s*$", re.M)
    for low, (_, data) in by.items():
        if not low.endswith(".obj"):
            continue
        text = data.decode("utf-8", "replace")
        g: dict[str, Any] = {"extra": {}, "missing": [], "obj": mtllib.sub(flat, text).encode()}
        for m in mtllib.finditer(text):
            key, found = find(m.group(2))
            if not found:
                g["missing"].append(m.group(2))
                continue
            used.add(key)
            mtl = found[1].decode("utf-8", "replace")
            g["extra"][posixpath.basename(found[0])] = texmap.sub(flat, mtl).encode()
            for t in texmap.finditer(mtl):
                _, ref = _split_map_value(t.group(2))
                tkey, tfound = find(ref)
                if tfound:
                    used.add(tkey)
                    g["extra"][posixpath.basename(tfound[0])] = tfound[1]
                else:
                    g["missing"].append(ref)
        groups[low] = g
    return groups, used


def _validate_obj_images(group: dict[str, Any]) -> None:
    """Fully decode every supplied image, including source-only maps omitted from the derived GLB."""
    import posixpath

    from PIL import Image

    for name, data in group["extra"].items():
        base = posixpath.basename(name)
        if base.lower().endswith((".png", ".jpg", ".jpeg")):
            try:
                with Image.open(io.BytesIO(data)) as im:
                    im.load()
            except Exception as exc:
                raise ApiError(422, f"not a readable texture {base}: {exc}") from exc


def _preserve_obj_pbr(scene, group: dict[str, Any]) -> list[str]:
    """Keep base colour only; use constant metal/rough values and no normal or metal/rough textures."""
    import copy

    import trimesh

    _validate_obj_images(group)
    kept = set()
    for mesh in scene.geometry.values():
        old = getattr(mesh.visual, "material", None)
        if old is None:
            continue  # an OBJ without an MTL keeps trimesh's existing colour visuals
        material = old.to_pbr() if hasattr(old, "to_pbr") else copy.copy(old)
        if material.baseColorTexture is not None:
            kept.add("base colour texture")
        material.normalTexture = None
        material.metallicRoughnessTexture = None
        material.metallicFactor = LIBRARY_METALLIC
        material.roughnessFactor = LIBRARY_ROUGHNESS
        mesh.visual = trimesh.visual.TextureVisuals(uv=mesh.visual.uv, material=material)
    kept.add(f"constant metallic/roughness {LIBRARY_METALLIC}")
    return sorted(kept)


def obj_to_glb(name: str, data: bytes, group: dict[str, Any]) -> tuple[bytes, bytes, list[str]]:
    """An OBJ (with its MTL and textures) as a GLB, triangulated and textured, for Studio, the app and the print; and
    the original zipped, quads and all, for Blender. Base colour is the GLB's only texture; normal maps
    stay in the source, and metallic and roughness are constant 0.9 factors with no texture.
    Returns (glb, source zip, notes)."""
    import zipfile  # noqa: PLC0415

    import trimesh  # noqa: PLC0415

    data = group.get("obj", data)  # its MTL named by file name alone, as the textures are in its MTL
    text = data.decode("utf-8", "replace")
    quads = sum(1 for line in text.splitlines() if line.startswith("f ") and len(line.split()) > 4)
    try:
        # Not maintain_order: that keeps one vertex per OBJ position, so a vertex on a UV seam (two `vt`s) keeps one of
        # them and the triangles along the seam stretch across the whole texture. A vertex per position
        # and UV splits the seam; the faces keep their order either way.
        loaded = trimesh.load(io.BytesIO(data), file_type="obj", resolver=trimesh.resolvers.ZipResolver(group["extra"]),
                              process=False)
    except Exception as exc:  # noqa: BLE001
        raise ApiError(422, f"not a readable OBJ: {exc}") from exc
    scene = loaded if isinstance(loaded, trimesh.Scene) else trimesh.Scene([loaded])
    if not scene.geometry:
        raise ApiError(422, "the OBJ has no mesh")
    kept = _preserve_obj_pbr(scene, group)
    glb = scene.export(file_type="glb")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for n, d in [(name.rsplit("/", 1)[-1], data), *group["extra"].items()]:
            z.writestr(zipfile.ZipInfo(n, date_time=(1980, 1, 1, 0, 0, 0)), d)
    notes = [f"an OBJ: {quads} quads (and n-gons) kept for Blender, triangulated for Studio" if quads else "an OBJ, all triangles"]
    notes += [f"kept in the GLB: {', '.join(kept)}"] if kept else []
    notes += [f"{m} is named but not in this upload: left out" for m in group["missing"]]
    return glb, buf.getvalue(), notes


def read_glb(data: bytes) -> tuple[np.ndarray, np.ndarray]:
    import trimesh  # noqa: PLC0415

    try:
        mesh = trimesh.load(io.BytesIO(data), file_type="glb", force="mesh", process=False)
    except Exception as exc:  # noqa: BLE001
        raise ApiError(422, f"not a readable GLB: {exc}") from exc
    v, f = np.asarray(mesh.vertices, float), np.asarray(mesh.faces, int)
    if not len(v) or not len(f):
        raise ApiError(422, "the GLB has no mesh")
    return v, f


class PartLibrary:
    def __init__(self, db, store, secret: str) -> None:
        self.db, self.store, self.secret = db, store, secret
        self._mesh_cache: dict[str, tuple[np.ndarray, np.ndarray]] = {}

    # ------------------------------------------------------------------ helpers
    def _breed_label(self, species: str, breed_id: str) -> str:
        if breed_id == P.SHARED:
            return "Shared parts"
        b = next((b for b in all_breeds(species) if b["id"] == breed_id), None)
        row = ((S.table(species) or {}).get("breeds") or {}).get(breed_id)  # the pebble database has more breeds
        return b["label"] if b else row["label"] if row else breed_id.replace("_", " ").title()

    def _mesh(self, row: PartRow) -> tuple[np.ndarray, np.ndarray]:
        if row.sha256 not in self._mesh_cache:
            self._mesh_cache[row.sha256] = read_glb(self.store.get(row.mesh_key))
        return self._mesh_cache[row.sha256]

    def _rows(self, db, species: str, breed_id: str) -> list[PartRow]:
        return list(db.scalars(select(PartRow).where(PartRow.species == species, PartRow.breed_id == breed_id)
                               .order_by(PartRow.kind, PartRow.variant)).all())

    def _available(self, db, species: str, breed_id: str) -> list[PartRow]:
        """The breed's own parts and the shared ones it does not override (a head is never shared)."""
        own = self._rows(db, species, breed_id)
        if breed_id == P.SHARED:
            return own
        have = {(r.kind, r.variant) for r in own}
        shared = [r for r in self._rows(db, species, P.SHARED) if (r.kind, r.variant) not in have and r.kind != "head"]
        return sorted(own + shared, key=lambda r: (P.KINDS.index(r.kind), r.variant))

    def _kit_row(self, db, species: str, breed_id: str) -> KitRow:
        row = db.get(KitRow, (species, breed_id))
        if not row:
            rec = B.recipe(species, breed_id)
            row = KitRow(species=species, breed_id=breed_id, defaults={}, poses=[DEFAULT_POSE],
                         default_pose="standing", symmetry=True, version=0, dirty=True, allowed=rec["allowed"],
                         stretch=rec["stretch"], texture=rec["texture"], presets=rec["presets"])
            db.add(row)
        return row

    def _refresh(self, kit: KitRow, avail: list[PartRow]) -> None:
        """The breed database sits every breed: once its sitting hind leg is in the library, a kit whose poses were
        never changed gets the sitting pose, as the default."""
        sitting = B.recipe(kit.species, kit.breed_id)["sitting"]
        if sitting and (kit.poses or [DEFAULT_POSE]) == [DEFAULT_POSE] and any(
                r.kind == "hind_leg" and r.variant == sitting for r in avail):
            kit.poses = [DEFAULT_POSE, sitting_pose(sitting)]
            kit.default_pose = "sitting"

    def _allowed_base(self, kit: KitRow, avail: list[PartRow], kind: str) -> list[str]:
        """A kind's allowed variants before the default: the breed's own parts, and the shared ones it allows (every
        one, for the shared library itself)."""
        listed = set((kit.allowed or {}).get(kind) or [])
        return [r.variant for r in avail if r.kind == kind
                and (r.breed_id == kit.breed_id or kit.breed_id == P.SHARED or r.variant in listed)]

    def _defaults(self, kit: KitRow, avail: list[PartRow]) -> dict[str, str]:
        """Per kind: the default set in the workbench; else the breed's own part ("default" first); else its part type
        in the breed database, from the shared library; else the first variant it allows."""
        recipe = B.recipe(kit.species, kit.breed_id)["defaults"]
        out = {}
        for kind in P.KINDS:
            variants = [r.variant for r in avail if r.kind == kind]
            own = [r.variant for r in avail if r.kind == kind and r.breed_id == kit.breed_id]
            base = self._allowed_base(kit, avail, kind)
            want = (kit.defaults or {}).get(kind)
            if want in variants:
                out[kind] = want
            elif own:
                out[kind] = "default" if "default" in own else own[0]
            elif recipe.get(kind) in variants:
                out[kind] = recipe[kind]
            else:
                out[kind] = "default" if "default" in base else (base[0] if base else "")
        return out

    def _allowed(self, kit: KitRow, avail: list[PartRow]) -> dict[str, list[str]]:
        defaults = self._defaults(kit, avail)
        out = {}
        for kind in P.KINDS:
            base = set(self._allowed_base(kit, avail, kind)) | ({defaults[kind]} if defaults[kind] else set())
            out[kind] = [r.variant for r in avail if r.kind == kind and r.variant in base]
        return out

    def _stretch(self, kit: KitRow, r: PartRow) -> tuple[list[float], bool]:
        """A part's stretch on this breed, and whether the workbench set it: set, else the size guess for a shared part
        on a breed, else none."""
        key = f"{r.kind}/{r.variant}"
        if key in (kit.stretch or {}):
            return [float(x) for x in kit.stretch[key]], True
        if r.breed_id == P.SHARED and kit.breed_id != P.SHARED:
            v, _ = self._mesh(r)
            return S.stretch_guess(kit.species, kit.breed_id, r.kind, r.variant, np.ptp(v, axis=0)), False
        return [1.0, 1.0, 1.0], False

    def _presets(self, kit: KitRow, r: PartRow) -> list[dict[str, Any]]:
        """A torso's presets on this breed, the default first, each stretch filled in: the default's is
        the variant's own (set, or the size guess); another's is its own, or the default's when it has none."""
        if r.kind != "torso":
            return []
        stored = (kit.presets or {}).get(f"torso/{r.variant}") or []
        base = self._stretch(kit, r)[0]
        first = next((x for x in stored if x.get("preset_id") == "default"), B.default_preset())
        out = [{"preset_id": "default", "label": first.get("label") or "Standard", "stretch": base, "sockets": first.get("sockets") or {}}]
        for x in stored:
            if x.get("preset_id") != "default":
                out.append({"preset_id": x["preset_id"], "label": x.get("label") or x["preset_id"],
                            "stretch": [float(v) for v in x["stretch"]] if x.get("stretch") else base, "sockets": x.get("sockets") or {}})
        return out

    def _part(self, r: PartRow, kit: KitRow | None = None) -> m.Part:
        rig = r.rig or {}
        guess = {k: m.RigGuess(method=g["method"], confidence=g["confidence"]) for k, g in (r.auto.get("guess") or {}).items()}
        stretch, set_ = self._stretch(kit, r) if kit else ([1.0, 1.0, 1.0], False)
        return m.Part(part_id=r.id, kind=r.kind, variant=r.variant, label=r.label, mesh_url=signed_file_url(self.secret, r.mesh_key),
                      tris=r.tris, sha256=r.sha256, joint=rig.get("joint"), attachments=rig.get("attachments"),
                      limits=rig.get("limits"), guess=guess, edited=r.edited, mirrored=r.mirrored,
                      shared=r.breed_id == P.SHARED, stretch=stretch, stretch_edited=set_,
                      presets=self._presets(kit, r) if kit else [],
                      source_url=signed_file_url(self.secret, r.source_key) if r.source_key else None,
                      uv_layout=P.uv_layout(r.species, kit.breed_id if kit else r.breed_id, r.kind),
                      eyes=rig.get("eyes") if r.kind == "head" else None)

    def _kit_doc(self, kit: KitRow, avail: list[PartRow]) -> dict[str, Any]:
        """The kit as data/schema/part_kit.schema.json has it (before commit fields): the allowed parts only."""
        allowed = self._allowed(kit, avail)
        parts = []
        for r in avail:
            if r.variant not in allowed[r.kind]:
                continue
            p: dict[str, Any] = {"part_id": r.id, "kind": r.kind, "variant": r.variant, "label": r.label,
                                 "mesh": {"file": r.mesh_key, "sha256": r.sha256, "tris": r.tris},
                                 "uv_layout": P.uv_layout(kit.species, kit.breed_id, r.kind),
                                 "shared": r.breed_id == P.SHARED, "stretch": self._stretch(kit, r)[0]}
            rig = r.rig or {}
            if r.source_key:
                p["source"] = {"file": r.source_key, "format": "obj", "matrix": r.source_matrix or np.eye(4).tolist()}
            if r.kind == "torso":
                p["attachments"] = rig.get("attachments")
                p["presets"] = self._presets(kit, r)
            else:
                p["joint"] = rig.get("joint")
            if r.kind == "head":
                p["limits"] = rig.get("limits") or P.DEFAULT_HEAD_LIMITS
                if rig.get("eyes"):
                    p["eyes"] = rig["eyes"]
            parts.append(p)
        # A breed with only head parts (its own or shared) is a head-only kit, its head alone a bust
        scope = "head" if avail and all(r.kind == "head" for r in avail) else "figure"
        return {"kit_version": "kit-4", "scope": scope, "species": kit.species, "breed_id": kit.breed_id,
                "version": kit.version + 1, "parts": parts, "defaults": self._defaults(kit, avail), "allowed": {k: v for k, v in allowed.items() if v},
                "texture": kit.texture, "poses": kit.poses or [DEFAULT_POSE], "default_pose": kit.default_pose}

    def _all_dirty(self, db, species: str) -> None:
        """A shared part changed: every breed's kit is out of date."""
        db.execute(update(KitRow).where(KitRow.species == species).values(dirty=True))

    def kit(self, species: str, breed_id: str, notes: list[str] | None = None) -> m.PartKit:
        with self.db() as db:
            avail = self._available(db, species, breed_id)
            kit = db.get(KitRow, (species, breed_id))
            if not self._rows(db, species, breed_id) and not kit:
                raise ApiError(404, f"no parts for {breed_id} yet")
            kit = kit or self._kit_row(db, species, breed_id)
            self._refresh(kit, avail)
            db.commit()
            doc = self._kit_doc(kit, avail)
            shared = breed_id == P.SHARED
            return m.PartKit(species=species, breed_id=breed_id, breed_label=self._breed_label(species, breed_id),
                             parts=[self._part(r, kit) for r in avail], defaults={k: v for k, v in doc["defaults"].items() if v},
                             poses=doc["poses"], default_pose=kit.default_pose, symmetry=kit.symmetry, allowed=doc["allowed"],
                             texture=kit.texture, version=kit.version, committed_at=_aware(kit.committed_at),
                             committed_by=kit.committed_by, dirty=kit.dirty and not shared,
                             problems=[] if shared else P.kit_problems(doc), notes=([SHARED_NOTE] if shared else []) + (notes or []),
                             masks=self._masks(db, species, layouts := {P.uv_layout(species, breed_id, r.kind) for r in avail}),
                             mask_urls=self._mask_urls(db, species, layouts), scope=doc["scope"],
                             map_urls=(urls := self._map_urls(db, species, layouts)),
                             artworks=AW.catalogue() if urls else [])

    def kits(self, species: str) -> m.PartKitList:
        with self.db() as db:
            breeds = sorted({r for r in db.scalars(select(PartRow.breed_id).where(PartRow.species == species)).all()}
                            | {k.breed_id for k in db.scalars(select(KitRow).where(KitRow.species == species)).all()},
                            key=lambda b: (b != P.SHARED, b))
            out = []
            for b in breeds:
                avail = self._available(db, species, b)
                kit = db.get(KitRow, (species, b)) or self._kit_row(db, species, b)
                shared = b == P.SHARED
                out.append(m.PartKitSummary(breed_id=b, breed_label=self._breed_label(species, b),
                                            kinds=sorted({r.kind for r in avail}, key=P.KINDS.index), parts=len(avail),
                                            version=kit.version, dirty=kit.dirty and not shared,
                                            problems=0 if shared else len(P.kit_problems(self._kit_doc(kit, avail)))))
            db.rollback()  # summaries never create kit rows
            return m.PartKitList(items=out)

    # ------------------------------------------------------------------ upload and the first guess
    def upload(self, species: str, files: list[tuple[str, bytes]], user: str, breed_id: str | None = None,
               scale: bool = True, pre: np.ndarray | None = None, protect_existing: bool = False) -> m.PartUploadResult:
        """`scale` (the default) fits each part to its size guess (the breed's, or for the shared library
        the median of the breeds using that variant); off for parts already in proportion (split from one figure).
        Parts come as GLBs or as OBJs with the MTL and textures they name, in the same upload. `pre` is
        a 4x4 applied to every part first (the draft script turns exports that face another way). `protect_existing`
        locks and refuses edited parts or committed kits inside this transaction, for unattended bulk imports."""
        taken: list[PartRow] = []
        skipped: list[str] = []
        done: list[str] = []
        breeds: set[str] = set()
        groups, used = obj_groups(files)
        with self.db() as db:
            if protect_existing and db.bind.dialect.name == "sqlite":
                # SQLite ignores FOR UPDATE: a write transaction serialises the check and replacement.
                db.execute(text("BEGIN IMMEDIATE"))
            for name, data in files:
                low = name.lower()
                if low in used:  # an OBJ's material or texture, taken with it
                    continue
                if low.endswith((".mtl", ".jpg", ".jpeg")):
                    skipped.append(f"{name}: no OBJ in this upload names it")
                    continue
                if low.endswith(".png"):  # a marking or pattern mask on a texture template
                    note = self._put_mask(db, species, name, data, user)
                    (done if note.startswith("mask") else skipped).append(f"{name}: {note}")
                    continue
                if low.endswith("__map.json"):  # a head template's vector map
                    note = self._put_map(db, species, name, data, user)
                    (done if note.startswith("map") else skipped).append(f"{name}: {note}")
                    continue
                parsed = P.parse_name(name)
                if not parsed:
                    skipped.append(f"{name}: expected <breed>__<kind>[__<variant>].glb (breed 'shared' for the shared library)")
                    continue
                breed, kind, variant = parsed
                breed = breed_id or breed
                if breed == P.SHARED and kind == "head":
                    skipped.append(f"{name}: a head belongs to its breed, not the shared library")
                    continue
                source = None
                if low.endswith(".obj"):
                    try:
                        data, source, what = obj_to_glb(name, data, groups[low])
                    except ApiError as exc:
                        skipped.append(f"{name}: {exc.detail}")
                        continue
                    done += [f"{name}: {w}" for w in what]
                try:
                    v, f = read_glb(data)
                except ApiError as exc:
                    skipped.append(f"{name}: {exc.detail}")
                    continue
                first = np.eye(4) if pre is None else np.asarray(pre, float)
                vp = v @ first[:3, :3].T + first[:3, 3]
                matrix, mirrored, what = S.normalise(species, breed, kind, variant, vp, scale)
                done += [f"{name}: {w}" for w in what]
                total = (matrix if matrix is not None else np.eye(4)) @ first
                glb = data
                if not np.allclose(total, np.eye(4)):
                    glb = S.transform_glb(data, total)
                    v, f = read_glb(glb)
                sha = hashlib.sha256(glb).hexdigest()
                key = f"parts/{species}/{breed}/{kind}__{variant}__{sha[:12]}.glb"
                part_query = select(PartRow).where(PartRow.species == species, PartRow.breed_id == breed,
                                                   PartRow.kind == kind, PartRow.variant == variant)
                kit_query = select(KitRow).where(KitRow.species == species, KitRow.breed_id == breed)
                if protect_existing:
                    part_query, kit_query = part_query.with_for_update(), kit_query.with_for_update()
                row = db.scalar(part_query)
                existing_kit = db.scalar(kit_query)
                if protect_existing and row and row.edited:
                    raise ApiError(409, f"{breed}: the curated {kind}/{variant} has been edited; refusing to replace it")
                if protect_existing and existing_kit and existing_kit.committed_key:
                    raise ApiError(409, f"{breed}: kit version {existing_kit.version} is committed; refusing to replace its parts")
                self.store.put(key, glb)
                self._mesh_cache[sha] = (v, f)
                if not row:
                    row = PartRow(id="pt_" + uuid.uuid4().hex[:12], species=species, breed_id=breed, kind=kind, variant=variant,
                                  label=LABELS.get(variant, variant.replace("_", " ").title()), rig={}, auto={}, edited=False,
                                  created_at=utcnow())
                    db.add(row)
                row.mesh_key, row.sha256, row.tris, row.mirrored = key, sha, int(len(f)), mirrored
                row.source_key = row.source_matrix = None
                if source is not None:
                    row.source_key = key.removesuffix(".glb") + ".obj.zip"
                    self.store.put(row.source_key, source)
                    row.source_matrix = [[float(x) for x in r] for r in total]
                row.auto = {**(row.auto or {}), "in_place": not scale}  # split from one figure, or exported on its own
                row.uploaded_by, row.updated_at = user, utcnow()
                kit = self._kit_row(db, species, breed)
                kit.dirty = True
                taken.append(row)
                breeds.add(breed)
            if P.SHARED in breeds:
                self._all_dirty(db, species)
            db.commit()
            ids = [r.id for r in taken]
        notes: list[str] = []
        for b in sorted(breeds):
            notes += self._guess(species, b)
        with self.db() as db:
            items = [self._part(db.get(PartRow, i), self._kit_row(db, species, db.get(PartRow, i).breed_id)) for i in ids]
            db.rollback()
        return m.PartUploadResult(items=items, breeds=sorted(breeds), skipped=skipped, notes=done + notes)

    # ------------------------------------------------------------------ masks
    def _put_mask(self, db, species: str, name: str, data: bytes, user: str) -> str:
        """Store <uv_layout>__<name>.png as a greyscale mask; a note saying what happened (starting "mask" when taken)."""
        from PIL import Image  # noqa: PLC0415

        parsed = P.parse_mask_name(name)
        if not parsed:
            return "expected <uv_layout>__<name>.png, e.g. dog-torso-1__white_chest.png or dog-<breed>-head-1__white_blaze.png"
        sp, layout, mask = parsed
        if sp != species:
            return f"a {sp} template, not {species}"
        try:
            img = Image.open(io.BytesIO(data))
            img.load()
        except Exception as exc:  # noqa: BLE001
            return f"not a readable PNG: {exc}"
        if min(img.size) < 64 or max(img.size) > 4096:
            return f"{img.size[0]}x{img.size[1]} pixels: masks are 64 to 4096 pixels a side"
        if img.mode in ("RGBA", "LA"):  # transparent where there is no marking
            img = Image.composite(img.convert("L"), Image.new("L", img.size, 0), img.getchannel("A"))
        buf = io.BytesIO()
        img.convert("L").save(buf, format="PNG", optimize=True)
        png = buf.getvalue()
        key = f"masks/{species}/{layout}/{mask}.png"
        self.store.put(key, png)
        row = db.get(MaskRow, (species, layout, mask)) or MaskRow(species=species, uv_layout=layout, name=mask)
        row.key, row.sha256, row.size, row.uploaded_by, row.updated_at = key, hashlib.sha256(png).hexdigest(), max(img.size), user, utcnow()
        db.add(row)
        db.execute(update(KitRow).where(KitRow.species == species).values(dirty=True))  # a release carries masks with kits
        return f"mask {mask} on {layout}"

    def _put_map(self, db, species: str, name: str, data: bytes, user: str) -> str:
        """Store <uv_layout>__map.json, a head template's vector map; a note saying what happened ("map" when taken)."""
        parsed = P.parse_mask_name(name.removesuffix(".json") + ".png")
        if not parsed or parsed[2] != "map" or "-head-" not in parsed[1]:
            return "expected <uv_layout>__map.json for a head template, e.g. dog-beagle-head-1__map.json"
        sp, layout, _ = parsed
        if sp != species:
            return f"a {sp} template, not {species}"
        try:
            vm = AW.release_map(json.loads(data))
            AW.Closed(AW.nodes_of(vm, "island"))
        except (ValueError, KeyError, TypeError) as exc:
            return f"not a vector map: {exc}"
        body = json.dumps(vm, separators=(",", ":")).encode()
        key = f"maps/{species}/{layout}.json"
        self.store.put(key, body)
        row = db.get(MapRow, (species, layout)) or MapRow(species=species, uv_layout=layout)
        row.key, row.sha256, row.version = key, hashlib.sha256(body).hexdigest(), int(vm.get("version") or 0)
        row.uploaded_by, row.updated_at = user, utcnow()
        db.add(row)
        db.execute(update(KitRow).where(KitRow.species == species).values(dirty=True))  # a release carries maps with kits
        return f"map of {layout}"

    def _map_urls(self, db, species: str, layouts: set[str]) -> dict[str, str]:
        rows = db.scalars(select(MapRow).where(MapRow.species == species, MapRow.uv_layout.in_(sorted(layouts)))).all()
        return {r.uv_layout: f"{signed_file_url(self.secret, r.key)}&v={(r.sha256 or '')[:12]}" for r in rows}

    def release_maps(self, species: str) -> list[dict[str, Any]]:
        """The vector maps of the head templates a release's kits use, as store keys."""
        layouts = {m["uv_layout"] for m in self.release_items(species)[1]}
        with self.db() as db:
            rows = db.scalars(select(MapRow).where(MapRow.species == species, MapRow.uv_layout.in_(sorted(layouts)))).all()
            return [{"uv_layout": r.uv_layout, "key": r.key} for r in sorted(rows, key=lambda r: r.uv_layout)]

    def _masks(self, db, species: str, layouts: set[str]) -> dict[str, list[str]]:
        rows = db.scalars(select(MaskRow).where(MaskRow.species == species, MaskRow.uv_layout.in_(sorted(layouts)))).all()
        out: dict[str, list[str]] = {}
        for r in sorted(rows, key=lambda r: (r.uv_layout, r.name)):
            out.setdefault(r.uv_layout, []).append(r.name)
        return out

    def _mask_urls(self, db, species: str, layouts: set[str]) -> dict[str, dict[str, str]]:
        """Each mask's PNG, signed; `v` (its content hash) changes the URL when the mask is replaced."""
        rows = db.scalars(select(MaskRow).where(MaskRow.species == species, MaskRow.uv_layout.in_(sorted(layouts)))).all()
        out: dict[str, dict[str, str]] = {}
        for r in sorted(rows, key=lambda r: (r.uv_layout, r.name)):
            out.setdefault(r.uv_layout, {})[r.name] = f"{signed_file_url(self.secret, r.key)}&v={(r.sha256 or '')[:12]}"
        return out

    def delete_mask(self, species: str, breed_id: str, uv_layout: str, name: str) -> m.PartKit:
        """Remove a mask from one of this kit's templates: its region is painted in the coat colour
        again. Every kit of the species then has changes to commit, as when a mask is uploaded."""
        with self.db() as db:
            avail = self._available(db, species, breed_id)
            if uv_layout not in {P.uv_layout(species, breed_id, r.kind) for r in avail}:
                raise ApiError(404, f"{breed_id}'s parts do not use the template {uv_layout}")
            row = db.get(MaskRow, (species, uv_layout, name))
            if row is None:
                raise ApiError(404, f"no mask {name} on {uv_layout}")
            db.delete(row)
            db.execute(update(KitRow).where(KitRow.species == species).values(dirty=True))
            db.commit()
        return self.kit(species, breed_id, notes=[f"mask {name} removed from {uv_layout}"])

    def release_items(self, species: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """What a release carries: every breed's latest committed kit, labelled, its part files as store
        keys; and every mask on the texture templates those kits' parts use, as store keys."""
        kits: list[dict[str, Any]] = []
        layouts: set[str] = set()
        with self.db() as db:
            rows = db.scalars(select(KitRow).where(KitRow.species == species, KitRow.committed_key.is_not(None),
                                                   KitRow.breed_id != P.SHARED).order_by(KitRow.breed_id)).all()
            for k in rows:
                doc = json.loads(self.store.get(k.committed_key))
                kits.append({"label": self._breed_label(species, k.breed_id), "doc": doc})
                layouts |= {p["uv_layout"] for p in doc["parts"] if p.get("uv_layout")}
            masks = [{"uv_layout": r.uv_layout, "name": r.name, "key": r.key}
                     for r in db.scalars(select(MaskRow).where(MaskRow.species == species, MaskRow.uv_layout.in_(sorted(layouts))))
                     .all()]
        return kits, sorted(masks, key=lambda x: (x["uv_layout"], x["name"]))

    def _guess(self, species: str, breed_id: str, only: str | None = None, force: bool = False) -> list[str]:
        """Run the first guess for a breed's own parts (the shared library's, for `shared`) and apply it to every part
        not edited since (or to `only`, forced). Joints are found against the breed's default torso, its own or shared."""
        with self.db() as db:
            rows = self._rows(db, species, breed_id)
            avail = self._available(db, species, breed_id)
            kit = self._kit_row(db, species, breed_id)
            self._refresh(kit, avail)
            defaults = self._defaults(kit, avail)
            torso = next((r for r in avail if r.kind == "torso" and r.variant == defaults["torso"]), None)
            limbs = {f"{r.kind}/{r.variant}": self._mesh(r) for r in rows if r.kind != "torso"}
            notes: list[str] = []
            if torso:
                # parts exported on their own (and anything rigged against a torso that was) are guessed from their shape
                placed = (torso.auto or {}).get("in_place", True)
                in_place = {f"{r.kind}/{r.variant}" for r in rows if (r.auto or {}).get("in_place", True)} if placed else set()
                guess = P.auto_rig(limbs, self._mesh(torso), in_place, ground=None if placed else 0.0)
            else:
                guess = P.AutoRig()
                guess.joints = {k: P.part_joint(k.split("/", 1)[0], v, f, None) for k, (v, f) in limbs.items()}
                if limbs:
                    notes.append(f"{breed_id}: no torso yet, so each joint is guessed from its part's shape alone")
            missing = [k for k in P.KINDS if not any(r.kind == k for r in avail) and not (k == "head" and breed_id == P.SHARED)]
            if missing:
                notes.append(f"{breed_id}: no {', '.join(k.replace('_', ' ') for k in missing)} yet")
            for r in rows:
                if only and r.id != only:
                    continue
                if r.edited and not force:
                    continue
                if r.kind == "torso":
                    if (r.auto or {}).get("in_place", True) and guess.attachments:
                        found = guess.attachments
                    else:  # a torso on its own: its sockets from its own shape
                        found = P.torso_attachments(*self._mesh(r), {})
                    r.rig = {"attachments": {s: {"position": [float(x) for x in a["position"]], "axis": [float(x) for x in a["axis"]],
                                                 "twist": 0.0} for s, a in found.items()}}
                    r.auto = {**(r.auto or {}), "guess": {s: {"method": a["method"], "confidence": a["confidence"]} for s, a in found.items()}}
                else:
                    j = guess.joints[f"{r.kind}/{r.variant}"]
                    r.rig = {"joint": {"pivot": [float(x) for x in j["pivot"]], "axis": [float(x) for x in j["axis"]], "twist": 0.0},
                             **({"limits": (r.rig or {}).get("limits") or P.DEFAULT_HEAD_LIMITS} if r.kind == "head" else {})}
                    r.auto = {**(r.auto or {}), "guess": {"joint": {"method": j["method"], "confidence": j["confidence"]}}}
                if force:
                    r.edited = False
                r.updated_at = utcnow()
            kit.dirty = True
            if breed_id == P.SHARED:
                self._all_dirty(db, species)
            db.commit()
            return notes

    def _own_or_shared(self, db, species: str, breed_id: str, part_id: str) -> PartRow:
        row = db.get(PartRow, part_id)
        if not row or row.species != species or row.breed_id not in (breed_id, P.SHARED):
            raise ApiError(404, f"unknown part {part_id}")
        return row

    def reguess(self, species: str, breed_id: str, part_id: str) -> m.PartKit:
        with self.db() as db:
            owner = self._own_or_shared(db, species, breed_id, part_id).breed_id
        notes = self._guess(species, owner, only=part_id, force=True)
        return self.kit(species, breed_id, notes)

    # ------------------------------------------------------------------ workbench edits
    def edit(self, species: str, breed_id: str, part_id: str, patch: m.PartRigPatch) -> m.PartKit:
        """Edit a part's rig. A shared part may be edited from any breed's workbench: the edit is the same for all."""
        with self.db() as db:
            row = self._own_or_shared(db, species, breed_id, part_id)
            rig = dict(row.rig or {})
            if patch.label is not None:
                row.label = patch.label.strip() or row.label
            if patch.joint is not None:
                if row.kind == "torso":
                    raise ApiError(422, "the torso has attachments, not a joint")
                rig["joint"] = self._check_joint(patch.joint.model_dump(), "pivot")
            if patch.attachments is not None:
                if row.kind != "torso":
                    raise ApiError(422, "only the torso has attachments")
                att = dict(rig.get("attachments") or {})
                for slot, a in patch.attachments.items():
                    att[slot] = self._check_joint(a.model_dump(), "position")
                rig["attachments"] = att
            if patch.limits is not None:
                if row.kind != "head":
                    raise ApiError(422, "only the head has limits")
                lim = patch.limits.model_dump()
                if any(lo > hi for lo, hi in lim.values()):
                    raise ApiError(422, "each limit is [low, high]")
                rig["limits"] = lim
            row.rig = rig
            if patch.joint is not None or patch.attachments is not None or patch.limits is not None:
                row.edited = True
            row.updated_at = utcnow()
            self._kit_row(db, species, breed_id).dirty = True
            if row.breed_id == P.SHARED:
                self._all_dirty(db, species)
            db.commit()
        return self.kit(species, breed_id)

    def _check_joint(self, j: dict[str, Any], point: str) -> dict[str, Any]:
        try:
            axis = P.unit(j["axis"])
        except ValueError as exc:
            raise ApiError(422, "an axis must not be zero") from exc
        return {point: [float(x) for x in j[point]], "axis": [float(x) for x in axis], "twist": float(j.get("twist", 0.0)) % 360.0}

    def set_eyes(self, species: str, breed_id: str, circle: dict[str, Any]) -> bool:
        """Give the breed's own heads their eyes from its labelled eye circle (regions.json's eye_circle, in the frame
        of the OBJ each head was uploaded from), placed as the upload placed the OBJ. The kit is changed only when
        the eyes are. True when any head's eyes changed. Not a hand edit: the next take-in sets them again."""
        changed = False
        with self.db() as db:
            for row in db.scalars(select(PartRow).where(PartRow.species == species, PartRow.breed_id == breed_id,
                                                        PartRow.kind == "head")):
                eyes = P.place_eyes(circle, row.source_matrix)
                if (row.rig or {}).get("eyes") != eyes:
                    row.rig = {**(row.rig or {}), "eyes": eyes}
                    row.updated_at = utcnow()
                    changed = True
            if changed:
                self._kit_row(db, species, breed_id).dirty = True
            db.commit()
        return changed

    def setup(self, species: str, breed_id: str, body: m.PartKitSetup) -> m.PartKit:
        with self.db() as db:
            kit = self._kit_row(db, species, breed_id)
            avail = self._available(db, species, breed_id)
            have = {(r.kind, r.variant) for r in avail}

            def need(kind: str, variant: str) -> None:
                if (kind, variant) not in have:
                    raise ApiError(422, f"no {kind} variant {variant}")

            if body.allowed is not None:
                for kind, variants in body.allowed.items():
                    for v in variants:
                        need(kind, v)
                kit.allowed = {**(kit.allowed or {}), **{k: list(dict.fromkeys(v)) for k, v in body.allowed.items()}}
            if body.defaults is not None:
                for kind, variant in body.defaults.items():
                    need(kind, variant)
                kit.defaults = {**(kit.defaults or {}), **body.defaults}
                allowed = dict(kit.allowed or {})  # a default is always allowed
                for kind, variant in body.defaults.items():
                    allowed[kind] = list(dict.fromkeys([*(allowed.get(kind) or []), variant]))
                kit.allowed = allowed
            if body.stretch is not None:
                stretch = dict(kit.stretch or {})
                for key, s in body.stretch.items():
                    kind, variant = key.split("/", 1)
                    need(kind, variant)
                    if s is None:
                        stretch.pop(key, None)
                    elif any(x <= 0 for x in s):
                        raise ApiError(422, "a stretch must be positive")
                    else:
                        stretch[key] = [float(x) for x in s]
                kit.stretch = stretch
            if body.texture is not None:
                kit.texture = body.texture.model_dump()
            if body.presets is not None:
                presets = dict(kit.presets or {})
                for key, items in body.presets.items():
                    need("torso", key.split("/", 1)[1])
                    ids = [x.preset_id for x in items]
                    if len(set(ids)) != len(ids):
                        raise ApiError(422, "preset ids must be unique")
                    if any(x.stretch and any(v <= 0 for v in x.stretch) for x in items):
                        raise ApiError(422, "a stretch must be positive")
                    rows = [x.model_dump() for x in items]
                    default = next((x for x in rows if x["preset_id"] == "default"), B.default_preset())
                    default["stretch"] = None  # the default's stretch is the variant's own: set it with `stretch`
                    presets[key] = [default] + [x for x in rows if x["preset_id"] != "default"]
                kit.presets = presets
            if body.poses is not None:
                ids = [p.pose_id for p in body.poses]
                if len(set(ids)) != len(ids):
                    raise ApiError(422, "pose ids must be unique")
                for p in body.poses:
                    for kind, v in p.variants.items():
                        need(kind, v)
                kit.poses = [p.model_dump() for p in body.poses]
                if kit.default_pose not in ids:
                    kit.default_pose = ids[0]
            if body.default_pose is not None:
                if body.default_pose not in [p["pose_id"] for p in kit.poses or [DEFAULT_POSE]]:
                    raise ApiError(422, f"no pose {body.default_pose}")
                kit.default_pose = body.default_pose
            if body.symmetry is not None:
                kit.symmetry = body.symmetry
            kit.dirty = True
            db.commit()
        return self.kit(species, breed_id)

    def delete(self, species: str, breed_id: str, part_id: str) -> m.PartKit:
        """Remove one of the breed's own parts (a shared part from the shared library's page)."""
        with self.db() as db:
            row = db.get(PartRow, part_id)
            if not row or row.species != species or row.breed_id != breed_id:
                raise ApiError(404, f"unknown part {part_id}")
            db.delete(row)
            self._kit_row(db, species, breed_id).dirty = True
            if breed_id == P.SHARED:
                self._all_dirty(db, species)
            db.commit()
        return self.kit(species, breed_id)

    # ------------------------------------------------------------------ commit
    def commit(self, species: str, breed_id: str, user: str) -> m.PartKit:
        """Freeze the kit as its next version: checked, valid against the kit schema, written to the store."""
        import jsonschema  # noqa: PLC0415

        if breed_id == P.SHARED:
            raise ApiError(422, "the shared library is committed with each breed's kit, not on its own")
        with self.db() as db:
            kit = self._kit_row(db, species, breed_id)
            doc = self._kit_doc(kit, self._available(db, species, breed_id))
            problems = P.kit_problems(doc)
            if problems:
                raise ApiError(409, {"kit": problems})
            doc["committed_by"], doc["committed_at"] = user, utcnow().replace(tzinfo=UTC).isoformat()
            jsonschema.validate(doc, load_schema("part_kit.schema.json"))
            key = f"kits/{species}/{breed_id}/kit-{doc['version']}.json"
            self.store.put(key, (json.dumps(doc, indent=1, sort_keys=True) + "\n").encode())
            kit.version, kit.committed_key, kit.committed_by, kit.committed_at, kit.dirty = doc["version"], key, user, utcnow(), False
            db.commit()
        return self.kit(species, breed_id)

    def document(self, species: str, breed_id: str) -> dict[str, Any]:
        """The kit as it stands, uncommitted (version 0): what scripts/draft_parts.py composes."""
        with self.db() as db:
            kit = self._kit_row(db, species, breed_id)
            self._refresh(kit, self._available(db, species, breed_id))
            doc = self._kit_doc(kit, self._available(db, species, breed_id))
            db.rollback()
        return {**doc, "version": 0, "problems": P.kit_problems(doc)}

    def committed(self, species: str, breed_id: str) -> dict[str, Any] | None:
        """The breed's latest committed kit document, or None."""
        with self.db() as db:
            kit = db.get(KitRow, (species, breed_id))
            key = kit.committed_key if kit else None
        return json.loads(self.store.get(key)) if key else None
