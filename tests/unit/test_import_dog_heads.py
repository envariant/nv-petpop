"""Breed-head ZIP normalisation and Studio OBJ import (scripts/heads/import_dog_heads.py)."""
from __future__ import annotations

import io
import json
import struct
import sys
import zipfile
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "heads"))

import import_dog_heads as I  # noqa: E402

from backend.api.contract import ApiError  # noqa: E402
from backend.api.db import KitRow, PartRow, session_factory  # noqa: E402
from backend.api.part_library import PartLibrary, obj_groups  # noqa: E402
from backend.api.store import LocalStore  # noqa: E402
from sqlalchemy import select  # noqa: E402


def image(kind: str) -> bytes:
    out = io.BytesIO()
    mode, colour = ("RGBA", (120, 80, 40, 255)) if kind == "png" else ("RGB", (120, 80, 40))
    Image.new(mode, (2, 2), colour).save(out, format="PNG" if kind == "png" else "JPEG")
    return out.getvalue()


def glb_json(data: bytes) -> dict:
    size = struct.unpack_from("<I", data, 12)[0]
    return json.loads(data[20:20 + size])


def cube(breed: str, mtl: str | None = None) -> str:
    mtl = mtl or f"{breed}__head.mtl"
    vertices = [(x, y, z) for x in (-1, 1) for y in (0, 2) for z in (-1, 1)]
    # Six outward-facing quads. UV indices are deliberately shared: the topology check must not depend on UV splits.
    faces = [(1, 3, 4, 2), (5, 6, 8, 7), (1, 2, 6, 5), (3, 7, 8, 4), (1, 5, 7, 3), (2, 4, 8, 6)]
    lines = [f"mtllib {mtl}", f"o {breed}__head"]
    lines += [f"v {x} {y} {z}" for x, y, z in vertices]
    lines += ["vt 0 0", "vt 1 0", "vt 1 1", "vt 0 1", "usemtl head_mat"]
    for face in faces:
        lines.append("f " + " ".join(f"{v}/{((v - 1) % 4) + 1}" for v in face))
    return "\n".join(lines) + "\n"


def archive(path: Path, breed: str = "corgi_pembroke", nested: bool = False, aliases: bool = False,
            optional: bool = True) -> Path:
    obj_name, mtl_name = f"{breed}__head.obj", f"{breed}__head.mtl"
    prefix = f"{breed}__head/" if nested else ""
    textures = {
        "basecolor": f"{breed}__head_basecolor.{'png' if aliases else 'jpg'}",
        "normal": f"{breed}__head_normal.png",
        "metallic": f"{breed}__head_metallic.{'png' if aliases else 'jpg'}",
        "roughness": f"{breed}__head_roughness.{'png' if aliases else 'jpg'}",
    }
    if aliases:
        maps = ["map_Kd Color.png", "map_d Color.png", "map_Bump -bm 1.0 Normal.png",
                "map_Pm tripo_model_metallic.png", "map_Pr tripo_model_roughness.png"]
        obj = cube(breed, f"{breed}.mtl")
    else:
        maps = [f"map_Kd {textures['basecolor']}", f"map_Kn {textures['normal']}", f"norm {textures['normal']}",
                f"map_Bump -bm 1.0 {textures['normal']}"]
        if optional:
            maps += [f"map_Pm {textures['metallic']}", f"map_Pr {textures['roughness']}"]
        obj = cube(breed)
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(prefix + obj_name, obj)
        z.writestr(prefix + mtl_name, "newmtl head_mat\n" + "\n".join(maps) + "\n")
        for role, name in textures.items():
            if not optional and role in {"metallic", "roughness"}:
                continue
            z.writestr(prefix + name, image("png" if name.endswith("png") else "jpg"))
    return path


def test_canonical_archive_keeps_quads_and_scales(tmp_path: Path):
    row = I.normalise_archive(archive(tmp_path / "corgi_pembroke__head.zip"))
    assert row["mesh"]["quads"] == 6
    assert row["mesh"]["quad_ratio"] == 1
    assert row["mesh"]["faces_with_uv"] == 6
    assert row["mesh"]["glb_triangles"] == 12
    assert row["mesh"]["target_mm"] == I.S.target("dog", "corgi_pembroke", "head", "default")[0]
    assert max(row["mesh"]["normalised_dimensions_mm"]) == pytest.approx(max(row["mesh"]["target_mm"]))
    assert row["warnings"] == []
    json.dumps(I.audit(tmp_path, set()))  # report rows must never contain upload byte strings


def test_nested_tripo_aliases_are_repaired(tmp_path: Path):
    row = I.normalise_archive(archive(tmp_path / "toy_fox_terrier__head.zip", "toy_fox_terrier",
                                      nested=True, aliases=True))
    files = dict(row["files"])
    assert set(files) == {
        "toy_fox_terrier__head.obj", "toy_fox_terrier__head.mtl", "toy_fox_terrier__head_basecolor.png",
        "toy_fox_terrier__head_normal.png", "toy_fox_terrier__head_metallic.png", "toy_fox_terrier__head_roughness.png",
    }
    assert "mtllib toy_fox_terrier__head.mtl" in files["toy_fox_terrier__head.obj"].decode()
    mtl = files["toy_fox_terrier__head.mtl"].decode()
    assert "Color.png" not in mtl and "Normal.png" not in mtl and "tripo_model_" not in mtl
    assert "map_Kd toy_fox_terrier__head_basecolor.png" in mtl
    assert "map_Bump -bm 1.0 toy_fox_terrier__head_normal.png" in mtl
    assert any("flattened a nested archive" in n for n in row["notes"])
    assert obj_groups(row["files"])[0]["toy_fox_terrier__head.obj"]["missing"] == []


def test_optional_pbr_maps_are_not_required(tmp_path: Path):
    row = I.normalise_archive(archive(tmp_path / "dalmatian__head.zip", "dalmatian", optional=False))
    assert row["warnings"] == []
    assert set(dict(row["files"])) == {"dalmatian__head.obj", "dalmatian__head.mtl",
                                       "dalmatian__head_basecolor.jpg", "dalmatian__head_normal.png"}


def test_unreferenced_texture_cannot_leak_into_mask_upload(tmp_path: Path):
    path = archive(tmp_path / "corgi_pembroke__head.zip")
    with zipfile.ZipFile(path) as z:
        members = {n: z.read(n) for n in z.namelist()}
    mtl = "corgi_pembroke__head.mtl"
    members[mtl] = b"\n".join(line for line in members[mtl].splitlines() if not line.startswith(b"map_Pm ")) + b"\n"
    with zipfile.ZipFile(path, "w") as z:
        for name, data in members.items():
            z.writestr(name, data)
    with pytest.raises(I.ArchiveError, match="sidecars not referenced"):
        I.normalise_archive(path)


def test_orientation_override_turns_toy_fox_face_from_x_to_z(tmp_path: Path):
    row = I.normalise_archive(archive(tmp_path / "toy_fox_terrier__head.zip", "toy_fox_terrier",
                                      nested=True, aliases=True))
    pre = np.asarray(row["pre"])
    assert row["orientation"]["yaw_degrees"] == pytest.approx(-90, abs=1)
    face = pre[:3, :3] @ np.array([1.0, 0, 0])
    assert np.degrees(np.arccos(face @ [0, 0, 1])) < 1  # the face (source +X) now along +Z
    assert row["mesh"]["uniform_scale"] > 0


def test_a_roll_override_turns_about_the_front_axis_after_the_yaw(monkeypatch):
    """Decision 147: a yaw about +Y, then a roll about +Z; the front stays the front, up tilts toward the side."""
    monkeypatch.setattr(I, "import_config", lambda: {"overrides": {"x": {"yaw_degrees": 90, "roll_degrees": 10, "reason": "r"}}})
    pre, info = I.orientation_pre("x")
    R = pre[:3, :3]
    assert info == {"yaw_degrees": 90, "roll_degrees": 10, "reason": "r"}
    assert np.allclose(R @ [1, 0, 0], [0, 0, -1], atol=1e-9)  # the yaw: +X to -Z
    up = R @ [0, 1, 0]
    assert np.allclose(up, [-np.sin(np.radians(10)), np.cos(np.radians(10)), 0])  # the roll about +Z
    assert I.orientation_pre("absent") == (None, None)


def obj_vertices(text: str) -> np.ndarray:
    return np.array([[float(x) for x in line.split()[1:4]] for line in text.splitlines() if line.startswith("v ")])


def test_an_oriented_obj_keeps_the_quads_and_takes_the_library_placement(tmp_path: Path):
    """The OBJ for editing in quads: the same faces, UVs and files, its vertices where the GLB's are placed."""
    row = I.normalise_archive(archive(tmp_path / "toy_fox_terrier__head.zip", "toy_fox_terrier"))
    files = I.oriented_obj(row)
    name = "toy_fox_terrier__head.obj"
    before, after = row["files"], files
    assert set(files) == set(dict(before))
    src, out = dict(before)[name].decode(), after[name].decode()
    keep = lambda t: [ln for ln in t.splitlines() if not ln.startswith(("v ", "vn "))]  # noqa: E731
    assert keep(out) == keep(src)  # faces (quads), UVs, groups and materials untouched
    placed = obj_vertices(out)
    assert np.allclose(np.ptp(placed, axis=0), row["mesh"]["normalised_dimensions_mm"], atol=1e-4)
    assert np.allclose((placed.min(0) + placed.max(0)) / 2, row["mesh"]["normalised_centre_mm"], atol=1e-4)
    T = np.asarray(row["transform"])
    assert np.allclose(placed, obj_vertices(src) @ T[:3, :3].T + T[:3, 3], atol=1e-5)
    assert all(dict(before)[n] == files[n] for n in files if n != name)  # MTL and textures as they were


def test_oriented_obj_writes_each_breed_and_reports_a_missing_one(tmp_path: Path):
    src = tmp_path / "src"
    src.mkdir()
    archive(src / "corgi_pembroke__head.zip")
    result = I.write_oriented_objs(src, {"corgi_pembroke", "beagle"}, tmp_path / "out")
    assert result["summary"] == {"written": 1, "errors": 1}
    assert (tmp_path / "out" / "corgi_pembroke" / "corgi_pembroke__head.obj").is_file()
    assert (tmp_path / "out" / "corgi_pembroke" / "corgi_pembroke__head.mtl").is_file()


def test_unsafe_archive_path_is_refused(tmp_path: Path):
    path = tmp_path / "corgi_pembroke__head.zip"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("../corgi_pembroke__head.obj", cube("corgi_pembroke"))
    with pytest.raises(I.ArchiveError, match="unsafe archive path"):
        I.normalise_archive(path)


def test_unknown_breed_is_refused(tmp_path: Path):
    with pytest.raises(I.ArchiveError, match="unknown or non-breed"):
        I.normalise_archive(tmp_path / "not_a_breed__head.zip")


def test_studio_import_stores_obj_quads_and_triangulated_glb(tmp_path: Path):
    row = I.normalise_archive(archive(tmp_path / "corgi_pembroke__head.zip"))
    store = LocalStore(tmp_path / "store")
    lib = PartLibrary(session_factory(f"sqlite:///{tmp_path / 'parts.db'}"), store, "test")
    result = lib.upload("dog", row["files"], "test", breed_id="corgi_pembroke", scale=True)
    assert not result.skipped
    assert len(result.items) == 1
    doc = lib.document("dog", "corgi_pembroke")
    head = next(p for p in doc["parts"] if p["kind"] == "head")
    assert head["source"]["format"] == "obj"
    assert head["mesh"]["tris"] == 12
    document = glb_json(store.get(head["mesh"]["file"]))
    material = document["materials"][0]
    assert "normalTexture" not in material
    pbr = material["pbrMetallicRoughness"]
    assert "baseColorTexture" in pbr
    assert "metallicRoughnessTexture" not in pbr
    assert pbr["metallicFactor"] == pbr["roughnessFactor"] == 0.9
    assert len(document["images"]) == len(document["textures"]) == 1  # base colour only
    with zipfile.ZipFile(io.BytesIO(store.get(head["source"]["file"]))) as source:
        assert "corgi_pembroke__head_normal.png" in source.namelist()
        assert "corgi_pembroke__head_metallic.jpg" in source.namelist()
        assert "corgi_pembroke__head_roughness.jpg" in source.namelist()
        text = source.read("corgi_pembroke__head.obj").decode()
    assert text.count("\nf ") + text.startswith("f ") == 6
    assert doc["scope"] == "head" and doc["problems"] == []  # a head alone commits as a head-only kit (decision 150)


def test_a_uv_seam_in_an_obj_stays_split_in_its_glb():
    """Decision 201: a vertex with a `vt` on each side of a seam becomes two vertices, so no triangle stretches across
    the texture (one vertex per position kept one `vt` each, and the triangles along every head's cut spanned it)."""
    import trimesh

    from backend.api.part_library import obj_to_glb
    # two quads sharing the edge v2-v5; the left quad has it at u = 1, the right one at u = 0 (the seam)
    obj = "\n".join(["mtllib s.mtl", "o s", *(f"v {x} {y} 0" for y in (0, 1) for x in (0, 1, 2)),
                     "vt 0 0", "vt 1 0", "vt 0 1", "vt 1 1", "vt 0 0", "vt 1 0", "vt 0 1", "vt 1 1", "usemtl m",
                     "f 1/1 2/2 5/4 4/3", "f 2/5 3/6 6/8 5/7"]) + "\n"
    files = [("s.obj", obj.encode()), ("s.mtl", b"newmtl m\nmap_Kd s.png\n"), ("s.png", image("png"))]
    glb, _, _ = obj_to_glb("s.obj", obj.encode(), obj_groups(files)[0]["s.obj"])
    mesh = trimesh.load(io.BytesIO(glb), file_type="glb", force="mesh", process=False)
    assert len(mesh.vertices) == 8 and len(mesh.faces) == 4   # the seam's two vertices are each two
    uv = mesh.visual.uv[mesh.faces]
    assert np.ptp(uv[..., 0], axis=1).max() == pytest.approx(1)   # every triangle spans its own quad's UVs, no more
    assert (uv.reshape(-1, 2).min(0), uv.reshape(-1, 2).max(0)) == (pytest.approx([0, 0]), pytest.approx([1, 1]))


def test_commit_commits_new_and_changed_head_kits_once(tmp_path: Path, monkeypatch):
    """`commit` (H5): a dry run commits nothing; --apply commits each clean kit; a second run leaves them unchanged."""
    lib = PartLibrary(session_factory(f"sqlite:///{tmp_path / 'parts.db'}"), LocalStore(tmp_path / "store"), "test")
    monkeypatch.setattr(I, "_library", lambda: (type("S", (), {"database_url": "sqlite:///x"})(), lib))
    for breed in ("corgi_pembroke", "beagle"):
        row = I.normalise_archive(archive(tmp_path / f"{breed}__head.zip", breed=breed))
        lib.upload("dog", row["files"], "test", breed_id=breed, scale=True)
    dry = I.commit_kits({"corgi_pembroke", "beagle"}, apply=False)["summary"]
    assert (dry["would_commit"], dry["committed"]) == (2, 0)
    with lib.db() as db:
        assert db.get(KitRow, ("dog", "beagle")).committed_key is None
    done = I.commit_kits({"corgi_pembroke", "beagle"}, apply=True)
    assert done["summary"]["committed"] == 2 and {r["scope"] for r in done["rows"]} == {"head"}
    assert I.commit_kits({"corgi_pembroke", "beagle"}, apply=True)["summary"]["unchanged"] == 2


def test_corrupt_texture_is_rejected(tmp_path: Path):
    path = archive(tmp_path / "corgi_pembroke__head.zip")
    with zipfile.ZipFile(path) as z:
        members = {n: z.read(n) for n in z.namelist()}
    members["corgi_pembroke__head_normal.png"] = b"not an image"
    with zipfile.ZipFile(path, "w") as z:
        for name, data in members.items():
            z.writestr(name, data)
    with pytest.raises(I.ArchiveError, match="unreadable normal texture"):
        I.normalise_archive(path)


def test_mtl_options_preserve_texture_dependency(tmp_path: Path):
    path = archive(tmp_path / "corgi_pembroke__head.zip")
    with zipfile.ZipFile(path) as z:
        members = {n: z.read(n) for n in z.namelist()}
    name = "corgi_pembroke__head.mtl"
    members[name] = members[name].replace(b"map_Kd corgi_pembroke__head_basecolor.jpg",
                                           b"map_Kd -s 1 1 1 corgi_pembroke__head_basecolor.jpg")
    with zipfile.ZipFile(path, "w") as z:
        for member, data in members.items():
            z.writestr(member, data)
    row = I.normalise_archive(path)
    assert "map_Kd -s 1 1 1 corgi_pembroke__head_basecolor.jpg" in dict(row["files"])[name].decode()
    assert obj_groups(row["files"])[0]["corgi_pembroke__head.obj"]["missing"] == []


def test_atomic_protection_refuses_edited_head(tmp_path: Path):
    row = I.normalise_archive(archive(tmp_path / "corgi_pembroke__head.zip"))
    lib = PartLibrary(session_factory(f"sqlite:///{tmp_path / 'guard.db'}"), LocalStore(tmp_path / "guard-store"), "test")
    lib.upload("dog", row["files"], "test", breed_id="corgi_pembroke", protect_existing=True)
    with lib.db() as db:
        part = db.scalar(select(PartRow).where(PartRow.species == "dog", PartRow.breed_id == "corgi_pembroke"))
        part.edited = True
        db.commit()
    with pytest.raises(ApiError, match="has been edited"):
        lib.upload("dog", row["files"], "bulk", breed_id="corgi_pembroke", protect_existing=True)
    with lib.db() as db:
        part = db.scalar(select(PartRow).where(PartRow.species == "dog", PartRow.breed_id == "corgi_pembroke"))
        part.edited = False
        kit = db.get(KitRow, ("dog", "corgi_pembroke"))
        kit.version, kit.committed_key = 1, "kits/dog/corgi_pembroke/kit-1.json"
        db.commit()
    with pytest.raises(ApiError, match="is committed"):
        lib.upload("dog", row["files"], "bulk", breed_id="corgi_pembroke", protect_existing=True)


def test_unmatched_requested_breed_is_an_error(tmp_path: Path):
    archive(tmp_path / "corgi_pembroke__head.zip")
    with pytest.raises(I.ArchiveError, match="corgi_pembrok"):
        I.audit(tmp_path, {"corgi_pembroke", "corgi_pembrok"})


def test_canonical_archive_aliases_are_refused(tmp_path: Path):
    path = tmp_path / "corgi_pembroke__head.zip"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("a/corgi_pembroke__head.obj", cube("corgi_pembroke"))
        z.writestr("a/./corgi_pembroke__head.obj", cube("corgi_pembroke"))
    with pytest.raises(I.ArchiveError, match="duplicate canonical"):
        I.normalise_archive(path)


def test_import_dry_run_is_serialisable_and_writes_nothing(tmp_path: Path, monkeypatch):
    archive(tmp_path / "corgi_pembroke__head.zip")
    monkeypatch.setattr(I, "_library", lambda: pytest.fail("dry run opened the runtime"))
    result = I.import_heads(tmp_path, {"corgi_pembroke"}, False, False)
    json.dumps(result)
    assert result["rows"][0]["action"] == "would import"
    assert result["runtime"] == "not opened"
    assert not (tmp_path / "dry.db").exists()


def test_packaging_refuses_missing_complete_kits(tmp_path: Path, monkeypatch):
    runtime = tmp_path / "runtime"
    monkeypatch.setenv("PETPOP_VAR", str(runtime))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("S3_ENDPOINT", raising=False)
    monkeypatch.setattr(I, "_library", lambda: pytest.fail("read-only preflight opened the runtime"))
    result = I.package(False)
    assert result["committed_kits"] == 0
    assert len(result["missing_breeds"]) == 129
    assert "release refused" in result["error"]
    assert not runtime.exists()


def test_review_escapes_names_and_excludes_stale_renders(tmp_path: Path):
    (tmp_path / "renders").mkdir()
    (tmp_path / "renders" / "corgi_pembroke__front.png").write_bytes(b"stale")
    out = I.write_review(tmp_path, [{"breed_id": "corgi_pembroke", "renders": []},
                                    {"breed_id": 'x\"><img src=x onerror=alert(1)>', "renders": []}])
    text = out.read_text()
    assert "<img" not in text
    assert 'x\"><img' not in text
    assert "&lt;img src=x onerror=alert(1)&gt;" in text


def test_blender_environment_finds_macos_bundled_python(tmp_path: Path):
    exe = tmp_path / "Blender.app" / "Contents" / "MacOS" / "Blender"
    bundled = tmp_path / "Blender.app" / "Contents" / "Resources" / "5.1" / "python"
    (bundled / "lib" / "python3.13" / "encodings").mkdir(parents=True)
    exe.parent.mkdir(parents=True)
    exe.touch()
    assert I._blender_environment(exe)["PYTHONHOME"] == str(bundled)
