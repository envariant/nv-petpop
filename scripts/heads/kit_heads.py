"""Step 08, kit: every step 07 head ready to be its breed's kit head, and with --apply put in Studio's part library
(decision 194).

    python scripts/heads/08_kit.py [--breed beagle ...]            # write each head's masks, texture and review
    python scripts/heads/08_kit.py --apply [--breed beagle ...]    # and make them the breeds' kit heads
    python scripts/heads/08_kit.py --apply --reupload-heads        # and remake every head's GLB from its OBJ (decision 201)

The kit's head is the step 07 head: the conditioned mesh (symmetric, quads), its UVs on the breed's vector map and its
remapped colour. Its template (dog-<breed>-head-1) gets, all in those UVs, 1024 px:
  - the breed's coat as vectors (decision 197, vector_coat.py): colour A under up to three layers (coat_b, coat_c,
    coat_d), each its own colour; a mask per layer and one per region switch (own_<region>: the layers' pieces on that
    region, which on this breed replace the catalogue's artwork for it; the brows, muzzle or crest so coloured are
    redrawn in the map as their patch, the muzzle clipped to its old outline, decision 207). They replace decision
    151's `markings` and
    `markings_c` regions. `eye` and `nose` from step 05's labels (checked by hand), not found by colour; the eyes as
    their circles (decision 199), each traced where it lies in the UVs into the map as an outline of EYE_NODES
    points, the map's own artwork `eye`, so the kiosk and the print draw them at any size (decision 205); the nose
    as its labelled faces' outline, smoothed and simplified to the fewest spline nodes that keep within a texel of it,
    the map's own artwork `nose` (decision 206);
  - an artwork mask per data/artwork/*.json the breed has the regions for (decision 193) and does not colour itself:
    brows, ears, ear_tips, eye_patches, muzzle, crest, blaze; each a marking the customer may switch on, in its own
    colour (decision 194), drawn at its default size;
  - its vector map (<uv_layout>__map.json), the coat's layers in it, from which the kiosk and the print draw each
    artwork and layer at the customer's size (decisions 196, 197); the masks above are the same drawing at the
    default size, and say what the head offers.
The kit's default texture: colour A, every coat layer and region switch on, each layer and artwork in its own colour.

Writes, under var/imports/dog-heads/08-kit/: <breed>/<uv_layout>__<name>.png per mask, <breed>/kit.json (masks,
texture, artworks offered and not), <breed>/<breed>__painted.png (the UV square as the kiosk first paints it) and
<breed>__every.png (every artwork on), <breed>/<uv_layout>__map.json, and contact sheets. --apply, per breed whose kit
is not committed: uploads the step 07 OBJ, MTL and texture as the breed's head (protected: an edited head or a
committed kit refuses), removes the template's masks not made here, uploads these and the map, and sets the kit's
default texture.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import artwork as A  # noqa: E402
import import_dog_heads as I  # noqa: E402  (puts the packages on sys.path)
import steps  # noqa: E402

from petpop_library import head_regions as H  # noqa: E402
from petpop_library import kit_figure as KF  # noqa: E402
from petpop_library import parts as P  # noqa: E402

ARTWORK = steps.ROOT / "data" / "artwork"
REGION_MASKS = (H.PATTERN, f"{H.PATTERN}_c", H.EYE, H.NOSE)


def artworks(folder: Path = ARTWORK) -> list[dict[str, Any]]:
    arts = [json.loads(p.read_text()) for p in sorted(folder.glob("*.json"))]
    clash = sorted(a["name"] for a in arts if a["name"] in REGION_MASKS or a["name"].endswith("_c"))
    if clash:   # a mask name is the marking; "_c" names a marking's third-colour mask
        raise ValueError(f"artwork names clash with the colour regions' masks: {clash}")
    return arts


def palette_names() -> dict[str, str]:
    """The colours a kit's colours are named after: the master coat palette (decision 198), else the vocabulary's."""
    import vector_coat as VC
    if VC.master_palette():
        return {c["name"]: c["hex"] for c in VC.master_palette()}
    vocab = json.loads((steps.ROOT / "data" / "schema" / "vocab.json").read_text())
    return {k: v["hex"] for k, v in vocab["palette"].items()}


def face_of_triangle(obj_text: str) -> np.ndarray:
    """For each triangle H.parse_obj makes (fans, in order), the index of the OBJ face it came from."""
    sizes = [len(ln.split()) - 1 for ln in obj_text.splitlines() if ln.startswith("f ")]
    return np.repeat(np.arange(len(sizes)), [n - 2 for n in sizes])


def head_of(folder: Path, breed: str) -> tuple[H.Head, np.ndarray]:
    """The step 07 head as head_regions reads one, and each of its triangles' OBJ face."""
    from PIL import Image
    text = (folder / f"{breed}__head.obj").read_text()
    v, vt, faces = H.parse_obj(text)
    texture = np.asarray(Image.open(folder / f"{breed}__head_basecolor.png").convert("RGB"))
    return H.Head(v=v, vt=vt, faces=faces, texture=texture), face_of_triangle(text)


def labelled(folder: Path, tri_face: np.ndarray, region: str) -> np.ndarray:
    """The triangles step 05 labelled as a region."""
    lab = json.loads((folder / "regions.json").read_text())
    if region not in lab["regions"]:
        return np.zeros(0, int)
    return np.flatnonzero(np.asarray(lab["face_region"])[tri_face] == lab["regions"].index(region))


EYE_NODES = 32        # an eye's outline in its map: a fixed node count, a periodic spline through them (decision 205)
EYE_TRACE_PX = 4096   # the texels a side the eye's circle is traced at
EYE_AREA_SLACK = 0.05  # the outline's area within this share of eye_mask's (its holes filled), or the head keeps eye_mask


def _eye_triangles(head: H.Head, eyes: np.ndarray, nose: np.ndarray, circle: dict[str, Any], size: int, rings: int = 2):
    """The texels of each triangle an eye is drawn on (the eye triangles, and those within rings triangles of them
    that face the eye's way, never the nose's: the eye's own patch of surface, not another the circle's line passes,
    such as the hollow under a bulging eyeball): (rows, columns, inside, the surface's distance from its side's eye
    axis at each texel, mm a texel)."""
    tri = head.faces[:, :, 0]
    near = np.zeros(len(tri), bool)
    near[eyes] = True
    for _ in range(rings):
        corners = np.zeros(len(head.v), bool)
        corners[tri[near].ravel()] = True
        near |= corners[tri].any(1)
    near[nose] = False
    own = np.zeros(len(tri), bool)
    own[eyes] = True
    uv = head.vt[head.faces[:, :, 1]] * size
    uv[..., 1] = size - uv[..., 1]
    for t in np.flatnonzero(near):
        P = head.v[tri[t]]
        side = "R" if P[:, 0].mean() < 0 else "L"
        centre, axis = np.asarray(circle[f"centre_{side}"]), np.asarray(circle[f"axis_{side}"])
        if not own[t] and float(np.cross(P[1] - P[0], P[2] - P[0]) @ axis) <= 0:
            continue
        a, b, c = uv[t]
        den = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        if abs(den) < 1e-12:
            continue
        texel = float(np.sqrt(np.linalg.norm(np.cross(P[1] - P[0], P[2] - P[0])) / abs(den)))   # mm a texel
        x0, y0 = np.clip(np.floor(uv[t].min(0)).astype(int), 0, size - 1)
        x1, y1 = np.clip(np.ceil(uv[t].max(0)).astype(int), 0, size - 1)
        xs, ys = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
        w0 = ((b[1] - c[1]) * (xs - c[0]) + (c[0] - b[0]) * (ys - c[1])) / den
        w1 = ((c[1] - a[1]) * (xs - c[0]) + (a[0] - c[0]) * (ys - c[1])) / den
        w2 = 1 - w0 - w1
        inside = (w0 >= -1e-9) & (w1 >= -1e-9) & (w2 >= -1e-9)
        q = w0[..., None] * P[0] + w1[..., None] * P[1] + w2[..., None] * P[2] - centre
        d = np.linalg.norm(q - (q @ axis)[..., None] * axis, axis=-1)
        yield slice(y0, y1 + 1), slice(x0, x1 + 1), inside, d, texel


def eye_mask(head: H.Head, eyes: np.ndarray, nose: np.ndarray, circle: dict[str, Any], size: int = H.MASK_PX,
             rings: int = 2) -> np.ndarray:
    """The eyes' mask drawn from their circles (decision 199), not their faces: each texel the point of the surface
    under it, its value the share of that texel within its side's circle (seen along the eye's axis), so the edge is
    the circle's, smooth, wherever the faces' borders step. A head whose circle eye_outline cannot trace keeps it."""
    out = np.zeros((size, size))
    r = circle["radius"]
    for rows, cols, inside, d, texel in _eye_triangles(head, eyes, nose, circle, size, rings):
        cover = np.where(inside, np.clip((r - d) / max(texel, 1e-9) + 0.5, 0, 1), 0)
        out[rows, cols] = np.maximum(out[rows, cols], cover)
    return np.round(out * 255).astype(np.uint8)


def eye_outline(head: H.Head, eyes: np.ndarray, nose: np.ndarray, circle: dict[str, Any], nodes: int = EYE_NODES,
                size: int = EYE_TRACE_PX) -> list[list[float]] | None:
    """The eye's circle where it lies in the head's UVs, in its vector map's frame (decision 205): the line where the
    surface under the eye (eye_mask's triangles) is the circle's radius from its axis, traced at `size` texels a side,
    its longest closed piece on the map's +x side, as `nodes` points evenly along it. A periodic spline through them,
    mirrored, is the eyes, so they are drawn at any size. None when no closed line is found."""
    from skimage import measure

    d = np.full((size, size), np.inf)
    for rows, cols, inside, dd, _ in _eye_triangles(head, eyes, nose, circle, size):
        d[rows, cols] = np.where(inside, np.minimum(d[rows, cols], dd), d[rows, cols])
    r = float(circle["radius"])
    scale = 2.0 * A.AW.EXT / (1.0 - 2.0 * A.AW.MARGIN)   # map units across the UV square
    best = None
    for c in measure.find_contours(np.where(np.isfinite(d), d, 10.0 * r), r):
        if len(c) < 8 or not np.allclose(c[0], c[-1]):
            continue
        # a texel's value is at its centre; row 0 is v = 1; map = (uv - 0.5) * scale
        p = np.stack([((c[:, 1] + 0.5) / size - 0.5) * scale, (0.5 - (c[:, 0] + 0.5) / size) * scale], axis=1)
        length = float(np.linalg.norm(np.diff(p, axis=0), axis=1).sum())
        if p[:, 0].mean() > 0 and (best is None or length > best[0]):
            best = (length, p[:-1])
    if best is None:
        return None
    p = np.vstack([best[1], best[1][:1]])
    s = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
    at = np.linspace(0.0, s[-1], nodes, endpoint=False)
    return [[round(float(np.interp(t, s, p[:, 0])), 6), round(float(np.interp(t, s, p[:, 1])), 6)] for t in at]


def filled(mask: np.ndarray) -> np.ndarray:
    """A mask with its holes filled: what is shut inside its pieces (a fold or dent in the eye that faces away from its
    axis, which eye_mask leaves out) at 255. An eye has no hole, and its outline none (decision 205)."""
    from scipy import ndimage

    on = mask > 127
    return np.where(ndimage.binary_fill_holes(on) & ~on, 255, mask).astype(np.uint8)


def eye_artwork(points: list[list[float]]) -> dict[str, Any]:
    """The eyes as the map's own artwork (decision 205): the outline through the points, mirrored to the other side."""
    return {"name": H.EYE, "features": [{"kind": "outline", "rings": [points], "mirror": True}]}


NOSE_TRACE_PX = 4096   # the texels a side the nose's faces are traced at (a face's edge is about 7 of them)
NOSE_BLUR_PX = 6.0     # at NOSE_TRACE_PX: the faces' outline smoothed over about a face, so their steps go
NOSE_SIMPLE_PX = 4.0   # at NOSE_TRACE_PX (a texel at 1024): its spline keeps within this of it, on the fewest nodes
NOSE_AREA_SLACK = 0.05  # the spline's area within this share of the faces', or the head keeps their mask


def nose_outline(head: H.Head, nose: np.ndarray, size: int = NOSE_TRACE_PX) -> list[list[list[float]]]:
    """The nose's painted faces as splines in the head's vector map (decision 206): the faces traced at `size` texels
    a side, their outline smoothed over NOSE_BLUR_PX, each piece's outline (a nose has no holes: they are filled) as
    the fewest nodes, evenly along it, whose periodic spline keeps within NOSE_SIMPLE_PX of it, anticlockwise."""
    import vector_coat as VC
    from scipy import ndimage
    from skimage import measure

    if not len(nose):
        return []
    pad = int(np.ceil(4 * NOSE_BLUR_PX)) + 2
    uv = head.vt[head.faces[nose][:, :, 1]].reshape(-1, 2) * size
    x0 = int(np.floor(uv[:, 0].min())) - pad
    y0 = int(np.floor(size - uv[:, 1].max())) - pad
    side = int(np.ceil(max(np.ptp(uv[:, 0]), np.ptp(uv[:, 1])))) + 2 * pad + 2
    # the faces in a side x side window, its corner at texel (y0, x0) of the size x size square
    vt = np.c_[(head.vt[:, 0] * size - x0) / side, (head.vt[:, 1] * size + y0 - size + side) / side]
    faces = ndimage.binary_fill_holes(H.rasterise(vt, head.faces[nose], side) >= 0)
    soft = ndimage.gaussian_filter(faces.astype(float), NOSE_BLUR_PX)
    out = []
    for c in measure.find_contours(soft, 0.5):
        if len(c) < 8 or not np.allclose(c[0], c[-1]):
            continue
        nodes = VC.fewest_nodes(c[:-1], NOSE_SIMPLE_PX) + [y0, x0]
        q = VC.to_map(nodes, size)
        if A.AW.signed_area([tuple(t) for t in q]) < 0:
            q = q[::-1]
        out.append(np.round(q, 6).tolist())
    return out


def nose_artwork(rings: list[list[list[float]]]) -> dict[str, Any]:
    """The nose as the map's own artwork (decision 206): an outline per piece, never mirrored (it spans the middle)."""
    return {"name": H.NOSE, "features": [{"kind": "outline", "rings": [r]} for r in rings]}


REDEFINED = ("brows", "muzzle", "crest")   # regions a coat patch redefines (decision 207); never ears, eyes or nose
CLIPPED = ("muzzle",)   # the patch's part inside the old outline (it never grows into a blaze's stripe or eye rings)
REGION_PX = 1024        # the texels a side a patch is traced at
REGION_COVER = 2 / 3    # a clipped patch covers this much of the old region at least, and NOSE_IN of the nose
NOSE_IN = 0.95
REGION_CLEAR = 0.02     # of the new region: the most more of it than of the old may overlap another region
REGION_SPECK = 0.01     # of the new region: a piece smaller than this is a speck, left out


def _rings_of(m: np.ndarray) -> list[np.ndarray]:
    """A mask's pieces (0 to 1, at REGION_PX) as closed outlines in the map's frame, anticlockwise, first repeated
    last, largest first; specks left out."""
    import vector_coat as VC
    from skimage import measure

    out = []
    for c in measure.find_contours(np.pad(m, 1), 0.5):
        if len(c) < 8 or not np.allclose(c[0], c[-1]):
            continue
        q = VC.to_map(c - 1, REGION_PX)
        a = A.AW.signed_area([tuple(t) for t in q])
        out.append((abs(a), q if a > 0 else q[::-1]))
    out.sort(key=lambda t: -t[0])
    return [q for a, q in out if a >= REGION_SPECK * out[0][0]] if out else []


def _region_mask(vm: dict[str, Any], region: str) -> np.ndarray:
    return A.AW.mask(vm, {"name": region, "features": [{"kind": "region", "region": region}]}, REGION_PX) / 255.0


def coat_regions(vm: dict[str, Any], switches: list[str]) -> tuple[dict[str, Any], dict[str, Any]]:
    """The map with each region in REDEFINED that the breed's coat colours (its own_<region> switch: pieces lying
    MAJORITY in it, decision 197) redrawn as those pieces (decision 207), on the region's fixed nodes; and a report
    per region. A pair takes its pieces as they are, one a side; a CLIPPED region the pieces' part inside its old
    outline, when that covers REGION_COVER of it and NOSE_IN of the nose; a central one is one piece across the axis.
    The new region overlaps no other region more than the old did (REGION_CLEAR); the muzzle's landmarks are found
    again on it. A region that fails any of these keeps its outline, and the report says why."""
    import vector_maps as V
    from scipy import ndimage

    regions, marks = dict(vm["regions"]), {k: dict(v) for k, v in (vm.get("landmark_nodes") or {}).items()}
    report: dict[str, Any] = {}
    for r in REDEFINED:
        sw = f"{A.AW.OWN}{r}"
        if sw not in switches or r not in regions:
            continue
        feats = [{k: v for k, v in f.items() if k != "when"} for a in vm.get("artworks") or [] for f in a["features"]
                 if f.get("when") == sw]
        patch = A.AW.mask(vm, {"name": sw, "features": feats}, REGION_PX) / 255.0
        old = _region_mask(vm, r)
        m = np.minimum(patch, old) if r in CLIPPED else patch
        m = np.where(ndimage.binary_fill_holes(m > 0.5), np.maximum(m, (m > 0.5).astype(float)), m)
        on, was = m > 0.5, old > 0.5
        why = None
        if r in CLIPPED:
            cover = float((on & was).sum()) / max(float(was.sum()), 1.0)
            nose = _region_mask(vm, "nose") > 0.5 if "nose" in regions else None
            held = float(on[nose].mean()) if nose is not None and nose.any() else 1.0
            report[r] = {"cover": round(cover, 3), "nose_in": round(held, 3)}
            if cover < REGION_COVER or held < NOSE_IN:
                why = f"its patch covers {cover:.2f} of it and {held:.2f} of the nose"
        for other in regions:
            if why or other in (r, "nose" if r == "muzzle" else None):
                continue
            o = _region_mask(vm, other) > 0.5
            grew = float((on & o).sum()) / max(float(on.sum()), 1.0) - float((was & o).sum()) / max(float(was.sum()), 1.0)
            if grew > REGION_CLEAR:
                why = f"its patch overlaps the {other} ({grew:.3f} more than it did)"
        if not why:
            half = REGION_PX // 2
            if r in A.AW.PAIRED:
                sides = [_rings_of(np.where(np.arange(REGION_PX) < half, m, 0.0)),
                         _rings_of(np.where(np.arange(REGION_PX) >= half, m, 0.0))]
                if any(len(s) != 1 for s in sides):
                    why = f"its patch is {len(sides[0])} and {len(sides[1])} pieces a side, not one"
                else:   # each side clockwise, the right mirrored onto the left (vector_maps.left_outline)
                    ps = [sides[0][0][:-1][::-1], sides[1][0][:-1] * [-1.0, 1.0]]
                    nodes = V.paired(r, [(P, np.c_[P, np.zeros(len(P))], None) for P in ps], V.NODES[r])
            else:
                rings = _rings_of(m)
                if len(rings) != 1 or not len(V.axis_cuts(rings[0])) >= 2:
                    why = f"its patch is {len(rings)} pieces, not one across the middle"
                else:
                    nodes = V.central(rings[0], V.NODES[r])
                    if r == "muzzle" and "muzzle" in marks:
                        marks["muzzle"] = muzzle_marks(vm, rings[0], marks["muzzle"])
        report[r] = {**report.get(r, {}), "from": "coat" if not why else "map"} | ({"why": why} if why else {})
        if not why:
            regions[r] = np.round(nodes, 6).tolist()
    return {**vm, "regions": regions, **({"landmark_nodes": marks} if marks else {})}, report


def muzzle_marks(vm: dict[str, Any], outline: np.ndarray, old: dict[str, float]) -> dict[str, float]:
    """The muzzle's landmarks (vector_maps.muzzle_landmarks) on its new outline, as fractional nodes down its left:
    nose_level where it is level with the nose's centre, widest at its point nearest the old widest (that one is
    found in 3D, which the map has not)."""
    import vector_maps as V

    n = V.NODES["muzzle"]
    left = V.half_arcs(outline)[0][0]
    out = dict(old)
    if "nose" in vm["regions"]:
        ring = np.array(A.AW.Closed(A.AW.nodes_of(vm, "nose")).ring(8))
        k = V.level_crossing(left[:, 1], float(ring[:, 1].mean()))
        if k is not None:
            out["nose_level"] = round(V.arc_fraction(left, k) * n / 2, 6)
    if "widest" in old:
        w = np.array(A.AW.Closed(A.AW.nodes_of(vm, "muzzle")).at(old["widest"])[:2])
        out["widest"] = round(V.arc_fraction(left, float(np.argmin(np.linalg.norm(left - w, axis=1)))) * n / 2, 6)
    return out


def switch_mask(vm: dict[str, Any], own: list[dict[str, Any]], switch: str) -> np.ndarray:
    """A region switch's mask: every coat layer's pieces it switches, at their default size."""
    feats = [{k: v for k, v in f.items() if k != "when"} for art in own for f in art["features"] if f.get("when") == switch]
    return A.AW.mask(vm, {"name": switch, "features": feats}, H.MASK_PX)


def prepare(breed: str, source: Path, arts: list[dict[str, Any]], names: dict[str, str]) -> dict[str, Any]:
    """The breed's masks (name -> uint8 image) and kit texture, from its step 07 head."""
    import vector_coat as VC
    folder = source / breed
    head, tri_face = head_of(folder, breed)
    regions = H.detect(head)
    regions.eye_faces = labelled(folder, tri_face, "eyes")   # step 05's labels, checked by hand, over the colours
    regions.nose_faces = labelled(folder, tri_face, "nose")
    masks = {k: m for k, m in H.masks(head, regions).items() if k in (H.EYE, H.NOSE)}
    circle = json.loads((folder / "regions.json").read_text()).get("eye_circle")
    vm = json.loads((folder / "vector_map.json").read_text())
    coat = VC.vectorise(vm, head.texture, shape=VC.geometry(folder / f"{breed}__head.obj"))
    own, switches = VC.artworks(coat), VC.overrides(coat)
    vm, redrawn = coat_regions({**vm, "artworks": own}, switches)   # a region the coat colours is its patch (decision 207)
    eye, nose = {"drawn": "faces"}, {"drawn": "faces"}
    if circle and H.EYE in masks:   # the eyes as their circles, not their faces (decision 199)
        traced = eye_mask(head, regions.eye_faces, regions.nose_faces, circle)
        masks[H.EYE] = traced
        points = eye_outline(head, regions.eye_faces, regions.nose_faces, circle)
        if points is not None:   # drawn from the map at any size (decision 205)
            art = eye_artwork(points)
            drawn = A.AW.mask({**vm, "artworks": [*own, art]}, art, H.MASK_PX)
            ratio = float(drawn.astype(np.int64).sum()) / max(float(filled(traced).astype(np.int64).sum()), 1.0)
            eye = {"drawn": "mask", "area_vs_traced": round(ratio, 4)}   # the mask, unless the outline agrees
            if abs(ratio - 1.0) <= EYE_AREA_SLACK:
                vm = {**vm, "artworks": [*own, art]}
                masks[H.EYE] = drawn
                eye["drawn"] = "outline"
    rings = nose_outline(head, regions.nose_faces) if H.NOSE in masks else []
    if rings:   # the nose as its faces' spline, drawn from the map at any size (decision 206)
        art = nose_artwork(rings)
        drawn = A.AW.mask({**vm, "artworks": [*vm["artworks"], art]}, art, H.MASK_PX)
        ratio = float(drawn.astype(np.int64).sum()) / max(float(masks[H.NOSE].astype(np.int64).sum()), 1.0)
        nose = {"drawn": "mask", "nodes": [len(r) for r in rings], "area_vs_faces": round(ratio, 4)}
        if abs(ratio - 1.0) <= NOSE_AREA_SLACK:
            vm = {**vm, "artworks": [*vm["artworks"], art]}
            masks[H.NOSE] = drawn
            nose["drawn"] = "outline"
    for art in own:
        masks[art["name"]] = A.AW.mask(vm, art, H.MASK_PX)
    for sw in switches:
        masks[sw] = switch_mask(vm, own, sw)
    texture: dict[str, Any] = {"base": H.named(coat["colours"][0], names), "pattern": None,
                               "markings": [a["name"] for a in own] + switches,
                               "colours": {a["name"]: H.named(a["default_colour"], names) for a in own}}
    overridden = {sw.removeprefix(A.AW.OWN) for sw in switches}
    offered, missing = [], {}
    for art in arts:
        if art["colours"] in overridden:
            missing[art["name"]] = f"the breed's own {art['colours']} (own_{art['colours']})"
            continue
        try:
            m = A.render(vm, art, H.MASK_PX)   # 0 to 255, at the artwork's default size
        except (KeyError, ValueError) as exc:
            missing[art["name"]] = str(exc)
            continue
        if not m.any():
            missing[art["name"]] = f"no {art['colours']} on this head"
            continue
        masks[art["name"]] = m
        offered.append(art["name"])
    texture["colours"].update({a["name"]: H.named(a["default_colour"], names) for a in arts if a["name"] in offered})
    pieces = sum(len(ly["pieces"]) for ly in coat["layers"])
    return {"masks": masks, "texture": texture, "offered": offered, "missing": missing, "map": A.AW.release_map(vm),
            "coat": {"colours": coat["colours"], "layers": [a["name"] for a in own], "switches": switches,
                     "pieces": pieces}, "eye": eye, "nose": nose, "regions": redrawn}


def painted(texture: dict[str, Any], masks: dict[str, np.ndarray], every: bool = False, size: int = 1024) -> np.ndarray:
    """The UV square as the kiosk paints it (kit_figure.paint_tile): the default texture, or with every marking on."""
    if every:
        texture = {**texture, "markings": [n for n in masks if n not in REGION_MASKS]}
    return KF.paint_tile(size, texture, masks, "#3B2412", "#1E1B1A")


def write(breed: str, out: Path, made: dict[str, Any]) -> dict[str, Any]:
    from PIL import Image
    layout = P.uv_layout("dog", breed, "head")
    folder = out / breed
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob(f"{layout}__*.png"):
        old.unlink()
    files = {}
    for name, m in made["masks"].items():
        files[name] = f"{layout}__{name}.png"
        Image.fromarray(m, "L").save(folder / files[name], optimize=True)
    (folder / f"{layout}__map.json").write_text(json.dumps(made["map"], separators=(",", ":")) + "\n")
    Image.fromarray(painted(made["texture"], made["masks"])).save(folder / f"{breed}__painted.png")
    Image.fromarray(painted(made["texture"], made["masks"], every=True)).save(folder / f"{breed}__every.png")
    doc = {"breed_id": breed, "uv_layout": layout, "masks": files, "map": f"{layout}__map.json",
           "texture": made["texture"], "offered": made["offered"],
           "missing": made["missing"], "coat": made["coat"], "eye": made["eye"], "nose": made["nose"],
           "regions": made["regions"]}
    (folder / "kit.json").write_text(json.dumps(doc, indent=2) + "\n")
    return doc


def _head_unchanged(lib, breed: str, obj: bytes) -> bool:
    """Whether the library's head for the breed was taken from exactly this step 07 OBJ (its stored source)."""
    import io
    import zipfile

    from sqlalchemy import select

    from backend.api.db import PartRow
    with lib.db() as db:
        row = db.scalar(select(PartRow).where(PartRow.species == "dog", PartRow.breed_id == breed, PartRow.kind == "head"))
        key = row.source_key if row else None
    if not key:
        return False
    z = zipfile.ZipFile(io.BytesIO(lib.store.get(key)))
    stored = next((z.read(n) for n in z.namelist() if n.lower().endswith(".obj")), None)
    return stored == obj


def apply(source: Path, out: Path, doc: dict[str, Any], lib, replace_committed: bool = False, reupload: bool = False) -> str:
    """Make the breed's step 07 head its kit head, with these masks and texture. Returns what happened. A committed
    kit keeps its head: if the library's head is this step 07 OBJ, only its masks, map and texture change (the kit is
    then changed, to commit again); if not, it is skipped, unless replace_committed: then the step 07 head replaces
    it (never a head edited by hand in Studio), the committed version staying as it was stored, and the kit is
    changed, to commit as its next version (decision 199). reupload: the step 07 head replaces it even when the library's
    head is from the same OBJ, made again by the current OBJ-to-GLB conversion (decision 201); implies replace_committed."""
    from sqlalchemy import select

    from backend.api import models as m
    from backend.api.db import KitRow, MaskRow, PartRow
    breed, layout = doc["breed_id"], doc["uv_layout"]
    src = source / breed
    coat_only = False
    with lib.db() as db:
        kit = db.get(KitRow, ("dog", breed))
        committed = kit is not None and kit.committed_key
        version = kit.version if kit is not None else None
    replacing = False
    if committed:
        if not reupload and _head_unchanged(lib, breed, (src / f"{breed}__head.obj").read_bytes()):
            coat_only = True
        elif not (replace_committed or reupload):
            return f"skipped: kit version {version} is committed and its head differs from step 07's"
        else:
            with lib.db() as db:
                edited = [r.variant for r in db.scalars(select(PartRow).where(
                    PartRow.species == "dog", PartRow.breed_id == breed, PartRow.kind == "head")) if r.edited]
            if edited:
                return f"skipped: its head ({', '.join(edited)}) was edited by hand in Studio"
            replacing = True
    if not coat_only:
        files = [(f"{breed}__head.obj", (src / f"{breed}__head.obj").read_bytes()),
                 (f"{breed}__head.mtl", (src / f"{breed}__head.mtl").read_bytes()),
                 (f"{breed}__head_basecolor.png", (src / f"{breed}__head_basecolor.png").read_bytes())]
        # a committed kit's replacement is checked above (not edited); the library would refuse any committed kit
        result = lib.upload("dog", files, "08-kit", breed_id=breed, scale=True, protect_existing=not replacing)
        if result.skipped or len(result.items) != 1:
            raise RuntimeError(f"the head was refused: {result.skipped}")
    with lib.db() as db:
        for row in db.scalars(select(MaskRow).where(MaskRow.species == "dog", MaskRow.uv_layout == layout)):
            if row.name not in doc["masks"]:
                db.delete(row)   # the old regions, drawn on the supplied head's UVs, or an artwork it no longer has
        db.commit()
    masks = [(f, (out / breed / f).read_bytes()) for f in [*doc["masks"].values(), doc["map"]]]
    result = lib.upload("dog", masks, "08-kit", breed_id=breed)
    if result.skipped:
        raise RuntimeError(f"masks or map refused: {result.skipped}")
    lib.setup("dog", breed, m.PartKitSetup(texture=m.BreedTexture.model_validate(doc["texture"])))
    return ("coat applied (head unchanged)" if coat_only else
            f"applied (replacing committed kit version {version}'s head)" if replacing else "applied")


def main(argv: list[str] | None = None) -> int:
    import sheets
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--breed", action="append", default=[])
    ap.add_argument("--source", type=Path, default=steps.VECTOR_MAPPED)
    ap.add_argument("--out", type=Path, default=steps.KIT)
    ap.add_argument("--apply", action="store_true", help="make them the breeds' kit heads in the part library")
    ap.add_argument("--replace-committed", action="store_true",
                    help="with --apply: a committed kit's head too is replaced by step 07's (never one edited by hand)")
    ap.add_argument("--reupload-heads", action="store_true",
                    help="with --apply: upload every step 07 head again, an unchanged one too, so the library remakes its GLB "
                         "(after a change to the OBJ-to-GLB conversion, decision 201); implies --replace-committed")
    args = ap.parse_args(argv)
    breeds = args.breed or sorted(d.name for d in args.source.iterdir() if (d / "remap.json").is_file()
                                  and json.loads((d / "remap.json").read_text()).get("status") == "mapped")
    arts, names = artworks(), palette_names()
    lib = I._library()[1] if args.apply else None
    results = []
    for b in breeds:
        r: dict[str, Any] = {"breed_id": b}
        try:
            doc = write(b, args.out, prepare(b, args.source, arts, names))
            r.update(status="ready", offered=doc["offered"], missing=sorted(doc["missing"]),
                     colours=len(doc["coat"]["colours"]))
            if lib is not None:
                r["library"] = apply(args.source, args.out, doc, lib, args.replace_committed, args.reupload_heads)
        except Exception as exc:   # one head's failure is reported; the next still runs
            r.update(status="failed", error=f"{type(exc).__name__}: {exc}")
        results.append(r)
        print(f"{b}: {r['status']}" + (f", {len(r['offered'])} artworks, {r['colours']} coat colours"
                                      + (f", {r['library']}" if "library" in r else "") if r["status"] == "ready"
                                      else f": {r['error']}"), flush=True)
    (args.out / "results.jsonl").write_text("".join(json.dumps(r) + "\n" for r in results))
    pages = sheets.write(args.out, results, ("painted", "every"), "kit", lambda r: f"{len(r['offered'])} artworks", "ready")
    ok = [r for r in results if r["status"] == "ready"]
    summary = {"heads": len(results), "ready": len(ok), "failed": [r["breed_id"] for r in results if r["status"] != "ready"],
               "applied": sum(r.get("library", "").startswith("applied") for r in ok) if lib is not None else "not asked",
               "coat_applied": sum(r.get("library", "").startswith("coat applied") for r in ok),
               "skipped": {r["breed_id"]: r["library"] for r in ok if r.get("library", "applied").startswith("skipped")},
               "contact_sheets": len(pages)}
    (args.out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))
    return 0 if len(ok) == len(results) else 1
