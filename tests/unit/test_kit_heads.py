"""Step 08, kit (scripts/heads/kit_heads.py): a step 07 head's coat as vector layers and artwork masks
on its own UVs, its default texture with each layer and artwork in its own colour, and --apply making it the breed's
kit head."""
from __future__ import annotations

import io
import json
import shutil
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "heads"))

import kit_heads as K  # noqa: E402
import vector_map_heads as VMH  # noqa: E402
from tests.unit.test_vector_maps import synthetic_head  # noqa: E402

BREED = "beagle"   # a breed the library knows, for its size guess


@pytest.fixture(scope="module")
def mapped(tmp_path_factory) -> Path:
    """A synthetic head taken through step 07, its files named as the beagle's."""
    tmp = tmp_path_factory.mktemp("kit")
    synthetic_head(tmp / "06")
    assert VMH.main(["--source", str(tmp / "06"), "--out", str(tmp / "07"), "--jobs", "1"]) == 0
    src, dst = tmp / "07" / "testdog", tmp / "src" / BREED
    dst.mkdir(parents=True)
    for f in src.iterdir():
        shutil.copy(f, dst / f.name.replace("testdog", BREED))
    for f in (dst / f"{BREED}__head.obj", dst / f"{BREED}__head.mtl"):
        f.write_text(f.read_text().replace("testdog", BREED))
    return tmp / "src"


def test_each_triangle_knows_its_obj_face():
    text = "v 0 0 0\nvt 0 0\nf 1/1 1/1 1/1 1/1\nf 1/1 1/1 1/1\nf 1/1 1/1 1/1 1/1 1/1\n"
    assert K.face_of_triangle(text).tolist() == [0, 0, 1, 2, 2, 2]


def test_a_head_gets_its_regions_from_its_labels_and_an_artwork_mask_per_region_it_has(mapped):
    arts = K.artworks()
    made = K.prepare(BREED, mapped, arts, K.palette_names())
    names = {a["name"] for a in arts}
    assert "crest" in made["missing"] and "crest" not in made["masks"]   # the synthetic head has no crest
    coat = made["coat"]
    overridden = {sw.removeprefix("own_") for sw in coat["switches"]}
    assert set(made["offered"]) == {a["name"] for a in arts if a["colours"] not in overridden} - {"crest"}
    assert "markings" not in made["masks"] and "markings_c" not in made["masks"]   # the coat's layers replace them
    assert set(coat["layers"]) | set(coat["switches"]) <= set(made["masks"])
    assert made["eye"]["drawn"] == "faces" and made["nose"]["drawn"] == "outline"   # no eye circle; the nose's faces
    assert [a["name"] for a in made["map"].get("artworks") or []] == [*coat["layers"], "nose"]   # drawn from the map
    assert {"eye", "nose"} <= set(made["masks"]) and set(made["offered"]) <= set(made["masks"])
    for m in made["masks"].values():
        assert m.shape == (1024, 1024) and m.dtype == np.uint8 and m.any()
    # the eyes are step 05's labelled faces, wherever they are in the texture
    head, tri_face = K.head_of(mapped / BREED, BREED)
    eyes = K.labelled(mapped / BREED, tri_face, "eyes")
    uv = head.vt[head.faces[eyes][:, :, 1]].mean(1)
    px = np.clip((np.c_[uv[:, 0], 1 - uv[:, 1]] * 1024).astype(int), 0, 1023)
    assert made["masks"]["eye"][px[:, 1], px[:, 0]].mean() > 250
    t = made["texture"]
    assert t["base"]["hex"] == coat["colours"][0] and t["pattern"] is None
    assert t["markings"] == coat["layers"] + coat["switches"]   # the breed's own coat, on
    assert set(t["colours"]) == set(made["offered"]) | set(coat["layers"])   # each its own colour
    defaults = {a["name"]: a["default_colour"] for a in arts} | dict(zip(coat["layers"], coat["colours"][1:]))
    assert all(c["hex"] == defaults[n] and c["name"] for n, c in t["colours"].items())
    assert names >= {n for n in made["offered"]}


def test_the_review_paints_as_the_kiosk_does_and_every_option_shows(mapped, tmp_path):
    made = K.prepare(BREED, mapped, K.artworks(), K.palette_names())
    doc = K.write(BREED, tmp_path, made)
    folder = tmp_path / BREED
    assert sorted(p.name for p in folder.glob("*.png")) == sorted(
        [*doc["masks"].values(), f"{BREED}__painted.png", f"{BREED}__every.png"])
    plain, every = (np.asarray(Image.open(folder / f"{BREED}__{k}.png")) for k in ("painted", "every"))
    assert (plain != every).any()


def test_artwork_names_may_not_take_a_colour_regions_name(tmp_path):
    (tmp_path / "eye.json").write_text(json.dumps({"name": "eye", "colours": "eyes", "features": []}))
    with pytest.raises(ValueError, match="clash"):
        K.artworks(tmp_path)


def test_apply_makes_it_the_kit_head_with_these_masks_and_keeps_a_committed_kits_head(mapped, tmp_path, monkeypatch):
    from backend.api.db import KitRow, MaskRow, PartRow, session_factory
    from backend.api.part_library import PartLibrary
    from backend.api.store import LocalStore
    from sqlalchemy import select

    lib = PartLibrary(session_factory(f"sqlite:///{tmp_path / 'r.db'}"), LocalStore(tmp_path / "store"), "test")
    buf = io.BytesIO()
    Image.new("L", (64, 64), 255).save(buf, format="PNG")
    lib.upload("dog", [(f"dog-{BREED}-head-1__white_blaze.png", buf.getvalue())], "test")   # drawn on the old UVs
    doc = K.write(BREED, tmp_path / "08", K.prepare(BREED, mapped, K.artworks(), K.palette_names()))
    assert K.apply(mapped, tmp_path / "08", doc, lib) == "applied"
    kit = lib.kit("dog", BREED)
    assert sorted(kit.masks[f"dog-{BREED}-head-1"]) == sorted(doc["masks"])   # the stale mask is gone
    assert kit.texture.colours["brows"].hex == doc["texture"]["colours"]["brows"]["hex"]
    assert list(kit.map_urls) == [f"dog-{BREED}-head-1"] and kit.artworks   # the map the artworks are drawn on
    with lib.db() as db:
        head = db.scalars(select(PartRow).where(PartRow.breed_id == BREED, PartRow.kind == "head")).one()
        assert head.source_key.endswith(".obj.zip")   # the step 07 OBJ, kept for Blender
        assert db.get(MaskRow, ("dog", f"dog-{BREED}-head-1", "white_blaze")) is None
        k = db.get(KitRow, ("dog", BREED))
        k.version, k.committed_key = 1, f"kits/dog/{BREED}/kit-1.json"
        db.commit()
    # a committed kit keeps its head: the same step 07 head takes the new coat, a different one is skipped
    assert K.apply(mapped, tmp_path / "08", doc, lib) == "coat applied (head unchanged)"
    with lib.db() as db:
        assert db.get(KitRow, ("dog", BREED)).dirty
    import shutil
    moved = tmp_path / "moved"
    shutil.copytree(mapped / BREED, moved / BREED)
    obj = moved / BREED / f"{BREED}__head.obj"
    obj.write_text(obj.read_text() + "# edited\n")
    assert K.apply(moved, tmp_path / "08", doc, lib).startswith("skipped: kit version 1 is committed")
    # ...unless asked to replace it: the committed version stays as stored, the kit is to commit again
    assert not K._head_unchanged(lib, BREED, obj.read_bytes())
    assert K.apply(moved, tmp_path / "08", doc, lib, replace_committed=True) == \
        "applied (replacing committed kit version 1's head)"
    with lib.db() as db:
        head = db.scalars(select(PartRow).where(PartRow.breed_id == BREED, PartRow.kind == "head")).one()
        k = db.get(KitRow, ("dog", BREED))
        assert k.dirty and k.committed_key == f"kits/dog/{BREED}/kit-1.json"
        head.edited = True   # a head edited by hand in Studio is never replaced
        db.commit()
    assert K._head_unchanged(lib, BREED, obj.read_bytes())   # the library's head is now this one
    assert K.apply(moved, tmp_path / "08", doc, lib, reupload=True).startswith("skipped: its head")
    with lib.db() as db:
        db.scalars(select(PartRow).where(PartRow.breed_id == BREED, PartRow.kind == "head")).one().edited = False
        db.commit()
    # the same head uploaded again, its GLB made anew
    assert K.apply(moved, tmp_path / "08", doc, lib, reupload=True) == "applied (replacing committed kit version 1's head)"
    with lib.db() as db:
        db.scalars(select(PartRow).where(PartRow.breed_id == BREED, PartRow.kind == "head")).one().edited = True
        db.commit()
    obj.write_text(obj.read_text() + "# again\n")
    assert K.apply(moved, tmp_path / "08", doc, lib, replace_committed=True).startswith("skipped: its head")


def test_the_eye_mask_is_its_circle_not_its_faces():
    # a flat 20 x 20 mm sheet of two coarse triangles a quad, its UVs the sheet itself
    n, size = 10, 200
    xs = np.linspace(-10, 10, n + 1)
    v = np.array([[x, y, 0.0] for y in xs for x in xs])
    vt = (v[:, :2] + 10) / 20
    at = lambda i, j: j * (n + 1) + i   # noqa: E731
    tris = []
    for j in range(n):
        for i in range(n):
            a, b, c, d = at(i, j), at(i + 1, j), at(i + 1, j + 1), at(i, j + 1)
            tris += [[a, b, c], [a, c, d]]
    faces = np.stack([np.array(tris), np.array(tris)], -1)
    head = K.H.Head(v=v, vt=vt, faces=faces, texture=np.zeros((4, 4, 3), np.uint8))
    centre = np.array([-5.0, 0.0, 0.0])
    eyes = np.flatnonzero(np.linalg.norm(v[np.array(tris)].mean(1) - centre, axis=1) < 3.2)
    circle = {"radius": 3.0, "centre_R": centre.tolist(), "axis_R": [0, 0, 1], "centre_L": [5.0, 0, 0],
              "axis_L": [0, 0, 1]}
    mask = K.eye_mask(head, eyes, np.zeros(0, int), circle, size)
    texel = 20 / size
    assert (mask / 255).sum() * texel ** 2 == pytest.approx(np.pi * 9, rel=0.01)   # the circle's area, not the faces'
    soft = (mask > 0) & (mask < 255)
    assert soft.any() and soft.sum() < 2 * np.pi * 3 / texel * 1.5   # one texel's edge round it
    assert not mask[:, size // 2:].any()   # nothing on the other side, where no eye faces are


def test_the_eyes_outline_is_their_circle_in_the_map_drawn_at_any_size():
    """Each eye's circle traced where it lies in the UVs, into the map's frame, EYE_NODES points a
    periodic spline runs through; mirrored, it draws both eyes at any size."""
    n = 10
    xs = np.linspace(-10, 10, n + 1)
    v = np.array([[x, y, 0.0] for y in xs for x in xs])
    vt = (v[:, :2] + 10) / 20
    at = lambda i, j: j * (n + 1) + i   # noqa: E731
    tris = [t for j in range(n) for i in range(n) for t in ([at(i, j), at(i + 1, j), at(i + 1, j + 1)],
                                                             [at(i, j), at(i + 1, j + 1), at(i, j + 1)])]
    head = K.H.Head(v=v, vt=vt, faces=np.stack([np.array(tris)] * 2, -1), texture=np.zeros((4, 4, 3), np.uint8))
    mid = v[np.array(tris)].mean(1)
    eyes = np.flatnonzero((np.linalg.norm(mid - [5.0, 0, 0], axis=1) < 3.2) | (np.linalg.norm(mid - [-5.0, 0, 0], axis=1) < 3.2))
    circle = {"radius": 3.0, "centre_R": [-5.0, 0, 0], "axis_R": [0, 0, 1], "centre_L": [5.0, 0, 0], "axis_L": [0, 0, 1]}
    pts = np.array(K.eye_outline(head, eyes, np.zeros(0, int), circle, size=800))
    scale = 2 * K.A.AW.EXT / (1 - 2 * K.A.AW.MARGIN)   # map units across the UV square, here 20 mm
    assert pts.shape == (K.EYE_NODES, 2) and (pts[:, 0] > 0).all()   # the +x eye
    r = np.linalg.norm(pts - [(15 / 20 - 0.5) * scale, 0.0], axis=1) / scale * 20   # mm from the eye's centre
    assert np.abs(r - 3.0).max() < 20 / 800   # on the circle, within a traced texel
    art = K.eye_artwork(pts.tolist())
    vm = K.A.AW.release_map({"regions": {}, "island_nodes": [[-0.7, -0.7], [0.7, -0.7], [0.7, 0.7], [-0.7, 0.7]],
                             "artworks": [art]})
    for px in (256, 1024):
        m = K.A.AW.mask(vm, art, px).astype(float) / 255
        area = m.sum() * (20 / px) ** 2   # mm², the UV square being the 20 mm sheet
        assert area == pytest.approx(2 * np.pi * 9, rel=0.01)   # both eyes, the mirror the other
    with pytest.raises(ValueError):   # an eye is never switched
        K.A.AW.release_map({**vm, "artworks": [{**art, "features": [{**art["features"][0], "when": "own_ears"}]}]})


def test_the_nose_is_its_faces_outline_as_a_simplified_spline_in_the_map():
    """The nose's labelled faces traced, their stepped outline smoothed and kept as the fewest spline
    nodes within NOSE_SIMPLE_PX of it, the map's own artwork `nose`, drawn at any size."""
    n = 80   # a 20 mm sheet of 0.25 mm faces: at 512 texels a side, 6.4 a face, as a head's nose at NOSE_TRACE_PX
    xs = np.linspace(-10, 10, n + 1)
    v = np.array([[x, y, 0.0] for y in xs for x in xs])
    vt = (v[:, :2] + 10) / 20
    at = lambda i, j: j * (n + 1) + i   # noqa: E731
    tris = np.array([t for j in range(n) for i in range(n) for t in ([at(i, j), at(i + 1, j), at(i + 1, j + 1)],
                                                                      [at(i, j), at(i + 1, j + 1), at(i, j + 1)])])
    head = K.H.Head(v=v, vt=vt, faces=np.stack([tris] * 2, -1), texture=np.zeros((4, 4, 3), np.uint8))
    nose = np.flatnonzero(np.linalg.norm(v[tris].mean(1), axis=1) < 4.0)   # a disc of faces, its edge stepped
    rings = K.nose_outline(head, nose, size=512)
    scale = 2 * K.A.AW.EXT / (1 - 2 * K.A.AW.MARGIN)   # map units across the UV square, here 20 mm
    assert len(rings) == 1 and 5 <= len(rings[0]) <= 16   # one piece, a few nodes, not one a step
    pts = np.array(rings[0])
    assert K.A.AW.signed_area([tuple(p) for p in pts]) > 0   # anticlockwise
    r = np.linalg.norm(pts, axis=1) / scale * 20   # mm from the middle
    assert np.abs(r - 4.0).max() < 0.25   # within a face of the faces' edge
    art = K.nose_artwork(rings)
    vm = K.A.AW.release_map({"regions": {}, "island_nodes": [[-0.7, -0.7], [0.7, -0.7], [0.7, 0.7], [-0.7, 0.7]],
                             "artworks": [art]})
    for px in (256, 2048):
        area = (K.A.AW.mask(vm, art, px).astype(float) / 255).sum() * (20 / px) ** 2   # mm²
        assert area == pytest.approx(np.pi * 16, rel=0.03)
    with pytest.raises(ValueError):   # a nose is never switched
        K.A.AW.release_map({**vm, "artworks": [{**art, "features": [{**art["features"][0], "when": "own_muzzle"}]}]})
    assert K.nose_outline(head, np.zeros(0, int)) == []


def _ellipse(cx, cy, rx, ry, n, start=90.0, sign=1.0):
    t = np.radians(start + sign * 360.0 * np.arange(n) / n)
    return np.c_[cx + rx * np.cos(t), cy + ry * np.sin(t)].tolist()


def test_a_region_the_coat_colours_is_redrawn_as_its_patch():
    """A brow takes its coat patch as it is; the muzzle the patch's part inside its old outline, when
    that covers most of it and holds the nose; a spot that does not leaves the muzzle as it was."""
    AW = K.A.AW
    vm = {"regions": {"muzzle": _ellipse(0, -0.3, 0.2, 0.15, 20),               # node 0 the top, down the left
                      "nose": _ellipse(0, -0.22, 0.04, 0.03, 6),
                      "brows": _ellipse(-0.15, 0.1, 0.07, 0.03, 12, 0.0, -1.0)},  # clockwise from the inner end
          "island_nodes": _ellipse(0, 0, 0.7, 0.7, 64), "landmark_nodes": {"muzzle": {"nose_level": 3.0, "widest": 5.0}}}

    def coat(*feats):
        return {**vm, "artworks": [{"name": "coat_b", "features": [{"kind": "outline", **f} for f in feats]}]}

    wide = {"rings": [_ellipse(0, -0.3, 0.24, 0.12, 64)], "when": "own_muzzle"}   # wider than the muzzle, not as tall
    brow = {"rings": [_ellipse(-0.16, 0.12, 0.05, 0.035, 64)], "mirror": True, "when": "own_brows"}
    out, rep = K.coat_regions(coat(wide, brow), ["own_brows", "own_muzzle"])
    assert rep["muzzle"]["from"] == "coat" and rep["brows"]["from"] == "coat", rep
    assert len(out["regions"]["muzzle"]) == 20 and len(out["regions"]["brows"]) == 12   # the fixed node counts

    def m(v, feats):
        return AW.mask(v, {"name": "x", "features": feats}, 512) > 127

    def iou(a, b):
        return (a & b).sum() / (a | b).sum()

    muzzle = m(out, [{"kind": "region", "region": "muzzle"}])
    clipped = m(vm, [{"kind": "region", "region": "muzzle"}]) & m(vm, [{"kind": "outline", "rings": wide["rings"]}])
    assert iou(muzzle, clipped) > 0.97   # the patch, clipped to the old muzzle
    brows = m(out, [{"kind": "region", "region": "brows"}])
    assert iou(brows, m(vm, [{"kind": "outline", "rings": brow["rings"], "mirror": True}])) > 0.97   # the patch as it is
    nodes = np.array(out["regions"]["muzzle"])
    assert nodes[0, 0] == 0 and nodes[0, 1] > nodes[10, 1] and nodes[10, 0] == 0   # node 0 the top, node 10 the bottom
    assert np.allclose(nodes[1:10], nodes[19:10:-1] * [-1, 1])   # symmetric
    assert 0 < out["landmark_nodes"]["muzzle"]["nose_level"] < 10 and 0 < out["landmark_nodes"]["muzzle"]["widest"] < 10

    spot = {"rings": [_ellipse(0, -0.4, 0.03, 0.03, 16)], "when": "own_muzzle"}   # a chin spot: misses the nose
    out, rep = K.coat_regions(coat(spot), ["own_muzzle"])
    assert rep["muzzle"]["from"] == "map" and "nose" in rep["muzzle"]["why"]
    assert out["regions"]["muzzle"] == vm["regions"]["muzzle"] and out["landmark_nodes"] == vm["landmark_nodes"]


def test_apply_gives_the_head_its_eyes_from_its_eye_circle(mapped, tmp_path):
    """The head's eyes, which the screen and the thumbnail draw as domes, come from step 07's eye circle, placed as
    the upload placed the OBJ; the kit changes only when they do, and its document carries them, valid."""
    import shutil

    from jsonschema import Draft202012Validator

    from backend.api.db import KitRow, session_factory
    from backend.api.part_library import PartLibrary
    from backend.api.store import LocalStore
    from petpop_core.schemas import load_schema

    src = tmp_path / "src"
    shutil.copytree(mapped / BREED, src / BREED)
    regions = json.loads((src / BREED / "regions.json").read_text())
    circle = {"radius": 2.5, "centre_L": [6.0, 2.0, 7.0], "axis_L": [0.4, 0.0, 0.9], "centre_R": [-6.0, 2.0, 7.0], "axis_R": [-0.4, 0.0, 0.9]}
    (src / BREED / "regions.json").write_text(json.dumps({**regions, "eye_circle": circle}))
    lib = PartLibrary(session_factory(f"sqlite:///{tmp_path / 'r.db'}"), LocalStore(tmp_path / "store"), "test")
    doc = K.write(BREED, tmp_path / "08", K.prepare(BREED, src, K.artworks(), K.palette_names()))
    assert K.apply(src, tmp_path / "08", doc, lib) == "applied"
    head = next(p for p in lib.kit("dog", BREED).parts if p.kind == "head")
    assert head.eyes is not None and head.eyes.L.centre[0] > 0 > head.eyes.R.centre[0]
    kit_doc = lib.document("dog", BREED)
    eyes = next(p for p in kit_doc["parts"] if p["kind"] == "head")["eyes"]
    schema = load_schema("part_kit.schema.json")
    part = {k: v for k, v in next(p for p in kit_doc["parts"] if p["kind"] == "head").items()}
    Draft202012Validator(schema["properties"]["parts"]["items"] | {"$defs": schema["$defs"]}).validate(part)
    with lib.db() as db:
        k = db.get(KitRow, ("dog", BREED))
        k.dirty = False
        db.commit()
    assert lib.set_eyes("dog", BREED, circle) is False   # the same eyes: the kit is not changed
    with lib.db() as db:
        assert not db.get(KitRow, ("dog", BREED)).dirty
    assert lib.set_eyes("dog", BREED, {**circle, "radius": 3.0}) is True
    with lib.db() as db:
        assert db.get(KitRow, ("dog", BREED)).dirty
    assert eyes["radius"] > 0
