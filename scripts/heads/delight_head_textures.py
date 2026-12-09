#!/usr/bin/env python3
"""Make a head's colour texture flatter before step 06 bakes it (decision 187).

The supplied ZIP and the step 03/05 artwork are never changed. A staged copy is made for Blender, with the same OBJ,
regions and MTL but a colour map whose broad, low-frequency value gradients are reduced. The method is deliberately
conservative: soft coat-colour groups, edge-aware smoothing, and less correction on eyes and noses. It is not a
learned intrinsic-image model, so the report and the review renders remain part of the check.

    python scripts/heads/delight_head_textures.py --breed beagle --out DIR

The module is also used by unwrap_heads.py; its stage_head() returns a staged OBJ suitable for the Blender driver.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import warnings
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
from PIL import Image
from scipy.cluster.vq import kmeans2
from scipy.ndimage import gaussian_filter
from skimage.color import rgb2hsv
from skimage.restoration import denoise_bilateral

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "heads"))
sys.path.insert(0, str(ROOT / "packages" / "core" / "python"))
sys.path.insert(0, str(ROOT / "packages" / "library" / "python"))
import steps  # noqa: E402

ANALYSIS = 512
CLUSTERS = 10
STRENGTH = 0.65
# Region order is the frozen segmentation schema: eyes, nose, brows, muzzle, ears, crest, face.
REGION_STRENGTH = np.array([0.12, 0.12, 0.4, 1.0, 1.0, 1.0, 1.0])


def _resize(a: np.ndarray, size: tuple[int, int], nearest: bool = False) -> np.ndarray:
    """Resize a float image or field with Pillow, keeping scalar fields scalar."""
    if a.ndim == 2:
        im = Image.fromarray(a.astype(np.float32), mode="F")
        return np.asarray(im.resize(size, Image.Resampling.NEAREST if nearest else Image.Resampling.BICUBIC))
    return np.asarray(Image.fromarray(np.uint8(np.clip(a, 0, 1) * 255)).resize(
        size, Image.Resampling.NEAREST if nearest else Image.Resampling.LANCZOS), dtype=np.float64) / 255


def _region_strength(region: np.ndarray | None, shape: tuple[int, int], coverage: np.ndarray | None) -> np.ndarray:
    if region is None:
        return np.ones(shape)
    r = np.clip(region.astype(int), 0, len(REGION_STRENGTH) - 1)
    strength = REGION_STRENGTH[r]
    return np.where(coverage, strength, 1.0) if coverage is not None else strength


def delight_image(image: np.ndarray, region: np.ndarray | None = None, coverage: np.ndarray | None = None,
                  strength: float = STRENGTH, analysis: int = ANALYSIS) -> tuple[np.ndarray, dict[str, Any]]:
    """Return an RGB float image with broad shading reduced, and measurements of the correction.

    image is H x W x 3 in sRGB [0, 1]. region and coverage, when given, are analysis-size arrays. The output keeps
    the input resolution and its fine colour detail; only a smoothly resized value ratio is applied.
    """
    original = np.asarray(image, dtype=np.float64)
    if original.ndim != 3 or original.shape[2] != 3:
        raise ValueError("expected an H x W x 3 RGB image")
    h, w = original.shape[:2]
    small = _resize(original, (analysis, analysis))
    hsv = rgb2hsv(np.clip(small, 0, 1))
    hue, sat, value = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    if float(np.ptp(value)) < 1e-6:
        return original.copy(), {"changed": False, "reason": "constant colour"}
    # Coloured coats are grouped mostly by hue/saturation; neutral coats need value to separate black from white.
    features = np.stack([np.cos(hue * 2 * np.pi) * sat, np.sin(hue * 2 * np.pi) * sat, sat,
                         value * (0.03 + 0.97 * (1.0 - sat) ** 2)], axis=-1).reshape(-1, 4)
    with warnings.catch_warnings():   # tiny/empty colour groups are handled by the target fallback below
        warnings.simplefilter("ignore", RuntimeWarning)
        warnings.simplefilter("ignore", UserWarning)
        centres, labels = kmeans2(features, CLUSTERS, minit="++", seed=5)
    labels = labels.reshape(analysis, analysis)
    distances = ((features[:, None, :] - centres[None, :, :]) ** 2).sum(axis=2)
    temperature = max(float(np.median(np.min(distances, axis=1))) * 4.0, 0.02)
    soft = np.exp(-(distances - distances.min(axis=1, keepdims=True)) / temperature)
    soft /= np.maximum(soft.sum(axis=1, keepdims=True), 1e-12)
    smooth = denoise_bilateral(value, sigma_color=0.10, sigma_spatial=5, bins=10000, channel_axis=None)
    target = np.array([np.quantile(value[labels == k], 0.85) if np.any(labels == k) else np.median(value)
                       for k in range(CLUSTERS)])
    target_field = (soft @ target).reshape(analysis, analysis)
    if region is not None and region.shape != (analysis, analysis):
        region = _resize(region.astype(np.float32), (analysis, analysis), nearest=True)
    if coverage is not None and coverage.shape != (analysis, analysis):
        coverage = _resize(coverage.astype(np.float32), (analysis, analysis), nearest=True) > 0.5
    local_strength = _region_strength(region, (analysis, analysis), coverage) * strength
    corrected_value = np.clip(value + (target_field - smooth) * local_strength, 0, 1)
    ratio = gaussian_filter(corrected_value / np.maximum(value, 1e-3), 1.5)
    ratio = np.clip(ratio, 0.8, 2.0)
    ratio = np.clip(_resize(ratio, (w, h)), 0.8, 2.0)
    out = np.clip(original * ratio[..., None], 0, 1)
    out = np.nan_to_num(out, nan=0.0, posinf=1.0, neginf=0.0)
    report = {"changed": True, "strength": strength, "analysis": analysis, "clusters": CLUSTERS,
              "value_ratio_p50": round(float(np.median(ratio)), 4),
              "value_ratio_p95": round(float(np.quantile(ratio, 0.95)), 4),
              "value_ratio_max": round(float(ratio.max()), 4)}
    return out, report


def region_layout(obj_path: Path, regions_path: Path, size: int = ANALYSIS) -> tuple[np.ndarray, np.ndarray]:
    """Rasterise the frozen face-region labels into the original OBJ's UV atlas."""
    from petpop_library.meshkit import raster_uv
    import group_head_regions as B

    text = obj_path.read_text()
    head = B.read_obj(text)
    uv = np.array([[float(x) for x in ln.split()[1:3]] for ln in text.splitlines() if ln.startswith("vt ")])
    labels = np.asarray(json.loads(regions_path.read_text())["face_region"], dtype=int)
    if len(labels) != len(head["faces"]):
        raise ValueError("regions.json and the OBJ have different face counts")
    triangles, triangle_region = [], []
    for i, face in enumerate(head["faces"]):
        ids = [int(c[1]) - 1 for c in face]
        if any(j < 0 or j >= len(uv) for j in ids):
            raise ValueError("an OBJ face has no valid UV index")
        for j in range(1, len(face) - 1):
            triangles.append([ids[0], ids[j], ids[j + 1]])
            triangle_region.append(labels[i])
    base = SimpleNamespace(uv=uv, tri_loops=np.asarray(triangles, dtype=np.int32),
                           tri_verts=np.zeros((len(triangles), 3), dtype=np.int32))
    image, coverage = raster_uv(base, np.asarray(triangle_region, dtype=np.float32)[:, None], size, per_face=True)
    return image[..., 0].astype(int), coverage


def stage_head(breed: str, source_obj: Path, out: Path, strength: float = STRENGTH) -> tuple[Path, dict[str, Any]]:
    """Stage one head for Blender, returning its staged OBJ and the texture report."""
    source_obj = source_obj.resolve()
    folder = out / breed
    folder.mkdir(parents=True, exist_ok=True)
    obj_text = source_obj.read_text()
    (folder / source_obj.name).write_text(obj_text)
    regions = source_obj.parent / "regions.json"
    if regions.is_file():
        shutil.copy2(regions, folder / "regions.json")
    mtl_name = next((ln.split(None, 1)[1].strip() for ln in obj_text.splitlines() if ln.startswith("mtllib ")), None)
    if not mtl_name:
        raise ValueError(f"{source_obj} has no mtllib")
    mtl_text = (source_obj.parent / mtl_name).read_text()
    (folder / mtl_name).write_text(mtl_text)
    map_name = next((ln.split()[-1] for ln in mtl_text.splitlines() if ln.lower().startswith("map_kd ")), None)
    if not map_name:
        raise ValueError(f"{mtl_name} has no map_Kd")
    source_texture = source_obj.parent / Path(map_name).name
    image = np.asarray(Image.open(source_texture).convert("RGB"), dtype=np.float64) / 255
    region, coverage = region_layout(source_obj, regions, ANALYSIS)
    corrected, report = delight_image(image, region, coverage, strength=strength)
    destination = folder / source_texture.name
    if destination.suffix.lower() in (".jpg", ".jpeg"):
        Image.fromarray(np.uint8(np.round(corrected * 255))).save(destination, quality=95)
    else:
        Image.fromarray(np.uint8(np.round(corrected * 255))).save(destination)
    return folder / source_obj.name, {"breed_id": breed, "texture": source_texture.name, **report}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--source", type=Path, default=steps.FACE_REGIONS)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--breed", action="append", required=True)
    ap.add_argument("--strength", type=float, default=STRENGTH)
    args = ap.parse_args(argv)
    for breed in args.breed:
        path, report = stage_head(breed, args.source / breed / f"{breed}__head.obj", args.out, args.strength)
        print(json.dumps({"obj": str(path), **report}), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
