"""Step 06, unwrap (scripts/heads/unwrap_heads.py): what is written around Blender's unwrap and bake."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "heads"))

import unwrap_heads as U  # noqa: E402

OBJ = ("mtllib h.mtl\no h\nv 0 0 0\nv 1 0 0\nv 1 1 0\nv 0 1 0\nv 2 0 0\nvt 0 0\nvt 1 0\nvt 1 1\nvt 0 1\nvt 2 0\n"
       "vn 0 0 1\nusemtl skin\ns 1\ng nose\nf 1/1/1 2/2/1 3/3/1 4/4/1\ng face\nf 2/2/1 5/5/1 3/3/1\n")


def unwrap():
    vertex = np.array([0, 1, 2, 3, 1, 4, 2])
    uv = np.array([[.1, .1], [.5, .1], [.5, .5], [.1, .5], [.6, .1], [.9, .1], [.5, .5]], np.float32)
    return uv, vertex, np.array([4, 3])


def test_the_new_uvs_replace_the_old_and_nothing_else_changes():
    text = U.with_uvs(OBJ, *unwrap())
    lines = text.splitlines()
    assert [ln for ln in lines if ln.startswith(("v ", "vn ", "g ", "usemtl", "mtllib", "s "))] == \
        [ln for ln in OBJ.splitlines() if ln.startswith(("v ", "vn ", "g ", "usemtl", "mtllib", "s "))]
    vt = [ln for ln in lines if ln.startswith("vt ")]
    assert len(vt) == 6   # (0.5, 0.5) is shared; (0.5, 0.1) and (0.6, 0.1) are one vertex on both sides of a seam
    faces = [ln for ln in lines if ln.startswith("f ")]
    coords = {i + 1: tuple(map(float, ln.split()[1:])) for i, ln in enumerate(vt)}
    corners = [c.split("/") for f in faces for c in f.split()[1:]]
    assert np.allclose([coords[int(c[1])] for c in corners], unwrap()[0], atol=1e-6)
    assert [c[0] for c in corners] == ["1", "2", "3", "4", "2", "5", "3"] and all(c[2] == "1" for c in corners)
    assert lines.index(vt[0]) < next(i for i, ln in enumerate(lines) if ln.startswith("vn "))


def test_a_face_order_that_does_not_match_is_refused():
    uv, vertex, totals = unwrap()
    with pytest.raises(ValueError, match="vertex"):
        U.with_uvs(OBJ, uv, vertex[::-1].copy(), totals)
    with pytest.raises(ValueError, match="faces"):
        U.with_uvs(OBJ, uv, vertex, np.array([7]))


def test_the_material_keeps_only_the_baked_diffuse_colour():
    mtl = U.material(OBJ, "pug")
    assert "newmtl skin" in mtl and "map_Kd pug__head_basecolor.png" in mtl
    assert not any(k in mtl for k in ("map_Bump", "map_Kn", "norm ", "map_Pr", "map_Pm", "bump "))


def result(**stretch):
    st = {"angle_stretch": {"p50": 1.5}, "area_outside_half_to_double": 0.1, "flipped_triangles": 0, **stretch}
    return {"breed_id": "pug", "status": "unwrapped", "notes": [], "stretch": st,
            "seam": {"length_mm": 70.0}, "plane": {"z_cut": -2.3}, "bake": {"check": {"p95": 3.0}}}


def test_notes_flag_a_fold_much_stretch_or_a_bad_bake():
    assert U.verdict(result()) == []
    assert "flipped" in U.verdict(result(flipped_triangles=3))[0]
    assert "texel density" in U.verdict(result(area_outside_half_to_double=0.6))[0]
    bad = result()
    bad["bake"]["check"]["p95"] = 40
    assert "bake" in U.verdict(bad)[0]
    assert "collapsed" in U.verdict(result(collapsed_area=0.4))[0]
    fallback = {**result(), "unwrap": {"method": "ANGLE_BASED"}}
    assert "angle based" in U.verdict(fallback)[0]
    again = {**fallback, "notes": ["seam_shape: 3 ends"] + U.verdict(fallback)}
    assert U.verdict(again) == ["seam_shape: 3 ends"] + U.verdict(fallback)   # applying it twice adds nothing


def test_review_and_sheets_cover_every_head(tmp_path):
    from PIL import Image
    for b in ("akita", "pug"):
        (tmp_path / b).mkdir()
        (tmp_path / b / "unwrap.json").write_text(json.dumps({**result(), "breed_id": b}))
        for v in U.SHEET_VIEWS:
            Image.new("RGB", (32, 32), "grey").save(tmp_path / b / f"{b}__{v}.png")
    (tmp_path / "results.jsonl").write_text(json.dumps({"breed_id": "beagle", "status": "failed", "error": "x"}) + "\n")
    every = U.everything(tmp_path)
    assert [r["breed_id"] for r in every] == ["akita", "beagle", "pug"]
    pages = U.write_review(tmp_path, every)
    assert [p.name for p in pages] == ["unwrap-01.png"] and (tmp_path / "review.html").is_file()
