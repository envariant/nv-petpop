"""Compositions (BRIEF Section 16, contract 2): the kiosk's order record and the only input to a library export.

A composition names one release; every id in it must exist there, in the right region. Shared by the backend and
the mock server so both refuse the same compositions. Composition 3.0 (decision 134) is a figure of part kits: the
breed's kit in the release, a variant per kind it allows, the torso's shape, a pose and a texture. Composition 3.1
(decision 150) names its form: a figure, or a bust, a head-only kit's head and texture alone.
"""
from __future__ import annotations

from typing import Any

from petpop_core.schemas import composition_errors

KIT_VERSIONS = ("3.0", "3.1")  # compositions of part kits (decisions 134, 150)


def is_kit(body: dict[str, Any]) -> bool:
    return body.get("composition_version") in KIT_VERSIONS


def is_bust(body: dict[str, Any]) -> bool:
    return body.get("form") == "bust"


def errors(manifest: dict[str, Any], body: dict[str, Any]) -> list[str]:
    """Schema errors, then id errors against the release manifest."""
    errs = composition_errors(body)
    return errs or check_ids(manifest, body)


def check_ids(manifest: dict[str, Any], body: dict[str, Any]) -> list[str]:
    """Every id in a composition must exist in the release it names, in the right region (shared with the backend)."""
    errs = []
    if body["release_version"] != manifest["release_version"]:
        errs.append(f"release_version: this kiosk serves {manifest['release_version']}")
    if is_kit(body):
        return errs + check_kit(manifest, body)
    mesh_id = body["mesh_id"]
    if mesh_id not in {m["id"] for m in manifest["meshes"]}:
        errs.append(f"mesh_id: unknown {mesh_id}")
    fams = {f["id"]: f["mesh_id"] for f in manifest["families"]}
    if body["family_id"] not in fams:
        errs.append(f"family_id: unknown {body['family_id']}")
    elif fams[body["family_id"]] != mesh_id:
        errs.append(f"family_id: {body['family_id']} is built on another mesh")
    deltas = {d["id"]: (d["region"], d["mesh_id"]) for d in manifest["region_deltas"]}
    for region, pid in body["parts"].items():
        if pid not in deltas or deltas[pid][0] != region:
            errs.append(f"parts.{region}: unknown {pid}")
        elif deltas[pid][1] != mesh_id:
            errs.append(f"parts.{region}: {pid} belongs to another mesh (part variants never cross meshes)")
    shells = {s["id"] for s in manifest["shell_parts"]}
    errs += [f"shells: unknown {s['part_id']}" for s in body["shells"] if s["part_id"] not in shells]
    patterns = {p["id"] for p in manifest["pattern_layers"]}
    errs += [f"layers: unknown {layer['pattern_id']}" for layer in body["layers"] if layer["pattern_id"] not in patterns]
    return errs


def kit_of(manifest: dict[str, Any], breed_id: str) -> dict[str, Any] | None:
    return next((k for k in manifest.get("kits") or [] if k["breed_id"] == breed_id), None)


def check_kit(manifest: dict[str, Any], body: dict[str, Any]) -> list[str]:
    """A composition 3.x against the breed's kit in the release: its version, an allowed variant per kind, a shape of
    the chosen torso, a pose the breed allows; a bust (3.1) is of a head-only kit, a figure of a full one."""
    from petpop_library.parts import kit_scope

    kit = kit_of(manifest, body["breed_id"])
    if not kit:
        return [f"breed_id: no part kit for {body['breed_id']} in {manifest['release_version']}"]
    errs = []
    if body["kit_version"] != kit["version"]:
        errs.append(f"kit_version: {manifest['release_version']} has kit version {kit['version']} for {body['breed_id']}")
    allowed = kit.get("allowed") or {k: [p["variant"] for p in kit["parts"] if p["kind"] == k] for k in kit["defaults"]}
    head_only = kit_scope(kit) == "head"
    if head_only != is_bust(body):
        errs.append(f"form: {body['breed_id']} has a head-only kit: order it as a bust (composition 3.1, form bust)"
                    if head_only else f"form: {body['breed_id']}'s kit is a figure; a bust is of a head-only kit")
        return errs
    if head_only:
        heads = allowed.get("head") or [p["variant"] for p in kit["parts"] if p["kind"] == "head"]
        if body["variants"]["head"] not in heads:
            errs.append(f"variants.head: {body['variants']['head']} is not offered on {body['breed_id']}")
        return errs
    pose = next((p for p in kit["poses"] if p["pose_id"] == body["pose_id"]), None)
    if pose is None:
        errs.append(f"pose_id: {body['breed_id']} has no pose {body['pose_id']}")
    swapped = (pose or {}).get("variants") or {}
    for kind, v in body["variants"].items():
        if kind not in swapped and v not in (allowed.get(kind) or []):
            errs.append(f"variants.{kind}: {v} is not offered on {body['breed_id']}")
    torso = next((p for p in kit["parts"] if p["kind"] == "torso" and p["variant"] == body["variants"]["torso"]), None)
    if torso and body["preset_id"] not in {x["preset_id"] for x in torso.get("presets") or [{"preset_id": "default"}]}:
        errs.append(f"preset_id: torso {torso['variant']} has no shape {body['preset_id']}")
    shells = {s["id"] for s in manifest["shell_parts"]}  # extras on a figure of parts (decision 139)
    errs += [f"shells: unknown {s['part_id']}" for s in body.get("shells") or [] if s["part_id"] not in shells]
    return errs


def sample_kit(manifest: dict[str, Any], breed_id: str | None = None, pet_name: str = "Biscuit") -> dict[str, Any]:
    """A valid composition for tests and gates: the breed's (or the first) kit with its defaults, default shape and
    pose, its default texture; a bust (3.1) for a head-only kit."""
    from petpop_library.parts import kit_scope

    kit = kit_of(manifest, breed_id) if breed_id else (manifest.get("kits") or [None])[0]
    if not kit:
        raise ValueError("the release has no part kit")
    texture = kit.get("texture") or {"base": {"name": None, "hex": "#C8763A"}, "markings": []}
    body = {"composition_version": "3.0", "species": manifest["species"], "release_version": manifest["release_version"],
            "breed_id": kit["breed_id"], "kit_version": kit["version"], "variants": dict(kit["defaults"]),
            "preset_id": "default", "pose_id": kit["default_pose"], "pet_name": pet_name,
            "texture": {"base": texture["base"], "secondary": texture.get("secondary"), "tertiary": texture.get("tertiary"),
                        "pattern": texture.get("pattern"), "markings": list(texture.get("markings") or []),
                        **({"colours": dict(texture["colours"])} if texture.get("colours") else {}),
                        **({"sizes": dict(texture["sizes"])} if texture.get("sizes") else {})},
            "eye_colour": "#3B2412", "nose_colour": "#1E1B1A"}
    if kit_scope(kit) == "head":
        body.update(composition_version="3.1", form="bust", variants={"head": kit["defaults"]["head"]})
        del body["preset_id"], body["pose_id"]
    return body


def sample(manifest: dict[str, Any], *, layers: int = 3, stamps: int = 0, pet_name: str = "Biscuit", seed: int = 0,
           files: dict[str, bytes] | None = None, family: str | None = None) -> dict[str, Any]:
    """A valid composition for tests and gates: the first family (or `family`) with its default parts, the first
    `layers` pattern layers at their default coverage, and `stamps` spots spread over its mesh."""
    import numpy as np

    fam = next(f for f in manifest["families"] if f["id"] == family) if family else manifest["families"][0]
    body = {
        "composition_version": "2.0", "species": manifest["species"], "release_version": manifest["release_version"],
        "mesh_id": fam["mesh_id"], "pet_name": pet_name, "family_id": fam["id"],
        "parts": dict(fam["default_parts"]), "shells": [], "base_colour": "#C8763A",
        "layers": [{"pattern_id": p["id"], "coverage": p["coverage"]["default"], "colour": p["default_colour"]}
                   for p in manifest["pattern_layers"][:layers]],
        "stamps": [], "eye_colour": "#3B2412", "nose_colour": "#1E1B1A",
    }
    if stamps:
        co = mesh_co(manifest, fam["mesh_id"], files)
        rng = np.random.default_rng(seed)
        for i in rng.choice(len(co), stamps, replace=False):
            body["stamps"].append({"p": [round(float(x), 3) for x in co[i]], "r": float(rng.choice([1.5, 3.0, 5.0])),
                                   "colour": "#1E1B1A"})
    if manifest["shell_parts"]:
        s = manifest["shell_parts"][0]
        body["shells"].append({"part_id": s["id"], "colour": s["default_colour"]})
    return body


def mesh_co(manifest: dict[str, Any], mesh_id: str, files: dict[str, bytes] | None = None):
    """Vertex positions of a release mesh: from the release's files when given, else from the committed proxy
    bundle of the same version (tests and gates on the proxy library)."""
    from pathlib import Path

    from . import figure, release

    if files is None:
        bundle = Path(__file__).resolve().parents[4] / "fixtures" / "library" / f"{manifest['release_version']}.tar"
        if not bundle.exists():
            raise ValueError(f"pass the files of {manifest['release_version']} to place stamps on its mesh")
        _, files = release.read(bundle.read_bytes())
    entry = next(m for m in manifest["meshes"] if m["id"] == mesh_id)
    return figure.load(files[entry["package"]]).co


def to_spec(manifest: dict[str, Any], body: dict[str, Any], seed: int) -> dict[str, Any]:
    """A composition as a bespoke job's starting PetSpec (BRIEF Section 16: POST /compositions/{id}/bespoke): the
    breed preset it started from, its colours, eyes and accessories, and the pet name. A composition 3.0 gives its
    texture's colours, pattern and markings (those a PetSpec names), its eyes and its extras."""
    from petpop_core.breeds import all_breeds
    from petpop_core.spec import default_spec, fill_colour_names

    species = body["species"]
    breed = body.get("breed_id") if body.get("breed_id") in {b["id"] for b in all_breeds(species)} else "mixed"
    spec = default_spec(species, breed, seed=seed, pet_name=body.get("pet_name") or None)
    if is_kit(body):  # a figure of parts or a bust (decisions 139, 150): its texture's colours and markings
        texture = body["texture"]
        spec["colour"]["base"] = {"name": "custom", "hex": texture["base"]["hex"].upper()}
        if texture.get("secondary"):
            spec["colour"]["secondary"] = {"name": "custom", "hex": texture["secondary"]["hex"].upper()}
        from petpop_core.schemas import load_schema  # noqa: PLC0415

        colour = load_schema("petspec.schema.json")["properties"]["colour"]["properties"]
        if texture.get("pattern") in colour["pattern"]["enum"]:
            spec["colour"]["pattern"] = texture["pattern"]
        known = colour["markings"]["items"]["enum"]
        spec["colour"]["markings"] = [m for m in dict.fromkeys(texture.get("markings") or []) if m in known][:5]
        if body.get("eye_colour"):
            spec["eyes"]["hex"] = body["eye_colour"].upper()
    else:
        spec["colour"]["base"] = {"name": "custom", "hex": body["base_colour"].upper()}
        spec["eyes"]["hex"] = body["eye_colour"].upper()
    kinds = {s["id"]: s["kind"] for s in manifest["shell_parts"]}
    spec["accessories"] = [{"type": kinds[s["part_id"]], "colour_hex": s["colour"].upper()} for s in body.get("shells") or [] if s["part_id"] in kinds]
    return fill_colour_names(spec)
