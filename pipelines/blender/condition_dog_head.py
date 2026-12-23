"""Blender driver for scripts/heads/condition_dog_heads.py: condition one oriented quad head OBJ for symmetry.

    blender -b --factory-startup --python-exit-code 1 --python condition_dog_head.py -- \
        --input <breed>__head.obj --work DIR --attempts NEGATIVE:2,POSITIVE:2,NEGATIVE:4 --conditioner PATH

Runs scripts/heads/adaptive_symmetry_conditioner.py (COMMIT, plane X = 0) with each attempt's kept side and Blend Rings in
turn, from a fresh import each time, and stops at the first that passes its geometric checks. Writes to DIR:
    result.json             status (passed | failed), every attempt's verdict and figures, the chosen or best attempt
    <stem>.obj              the passing mesh (quads; no materials: the caller restores the source MTL)
    <stem>_best.obj/.blend  when none passes: the best attempt, its failing seam vertices selected in the .blend
Exit 0 when one passed, 1 when none did (the result is written either way), 2 on a usage error.
"""
import argparse
import contextlib
import importlib.util
import io
import json
import sys
import traceback
from pathlib import Path

import bpy


def load_conditioner(path):
    spec = importlib.util.spec_from_file_location("adaptive_symmetry_conditioner", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.register()
    return module


def import_mesh(path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.wm.obj_import(filepath=str(path))
    meshes = [o for o in bpy.context.scene.objects if o.type == 'MESH']
    if not meshes:
        raise RuntimeError(f"no mesh in {path}")
    obj = max(meshes, key=lambda o: len(o.data.vertices))
    for o in bpy.context.scene.objects:
        o.select_set(o == obj)
    bpy.context.view_layer.objects.active = obj
    return obj


def export_obj(obj, path):
    for o in bpy.context.scene.objects:
        o.select_set(o == obj)
    bpy.ops.wm.obj_export(filepath=str(path), export_selected_objects=True, export_materials=False,
                          export_normals=True, export_uv=True, export_triangulated_mesh=False, apply_modifiers=True)


def score(attempt):
    """Lower is better: fewer failed checks, then the smaller seam crease over its limit."""
    if "error" in attempt:
        return (99, 0.0)
    after = attempt["after"]
    return (len(attempt["reasons"]), after["crease_p95"] - after["crease_limit"])


def summary_of(report, asc):
    ok, reasons = asc.verdict(report)
    after, before = report["after"], report.get("before", {})
    return {
        "pass": ok, "reasons": reasons,
        "before": {"crease_p95": before.get("crease_deg_seam_edges", {}).get("p95"),
                   "slope_p95": before.get("cross_seam_slope_deg", {}).get("p95")},
        "after": {"crease_p95": after["crease_deg_seam_edges"].get("p95", 0.0), "crease_limit": after["crease_limit_deg"],
                  "band_crease_p95": after["crease_deg_band"].get("p95"),
                  "roughness_p95": after["curvature_roughness_seam"].get("p95"),
                  "roughness_limit": after["curvature_roughness_limit"],
                  "slope_p95": after["cross_seam_slope_deg"].get("p95"),
                  "failing_seam_vertices": after["failing_seam_vertices"],
                  "over_limit_share": after.get("over_limit_share"),
                  "midline_feature_vertices": after.get("midline_features", {}).get("seam_vertices", 0),
                  "midline_feature_crease_p95": after.get("midline_features", {}).get("crease_deg", {}).get("p95"),
                  "open_edges_on_plane": after.get("open_edges_on_plane")},
        "seam_vertices": after["seam_vertices"], "normals": report.get("normals"),
        "mirror": report.get("mirror"), "conditioning": report.get("conditioning"),
        "quads_at_seam": report.get("quads_at_seam"),
    }


def main(argv):
    ap = argparse.ArgumentParser(prog="condition_dog_head")
    ap.add_argument("--input", type=Path, required=True)
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--attempts", required=True, help="KEEP:BLEND_RINGS,... e.g. NEGATIVE:2,POSITIVE:2")
    ap.add_argument("--conditioner", type=Path, required=True)
    args = ap.parse_args(argv)
    attempts = []
    for item in args.attempts.split(","):
        keep, _, blend = item.partition(":")
        attempts.append((keep.strip().upper(), int(blend)))
    asc = load_conditioner(args.conditioner)
    args.work.mkdir(parents=True, exist_ok=True)
    stem = args.input.stem
    done, best = [], None
    for keep, blend in attempts:
        attempt = {"keep_side": keep, "blend_rings": blend}
        try:
            obj = import_mesh(args.input)
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                result = bpy.ops.mesh.adaptive_symmetry_conditioner(mode='COMMIT', axis='X', plane_offset=0.0,
                                                                    keep_side=keep, blend_rings=blend)
            line = next((ln for ln in buf.getvalue().splitlines() if ln.startswith("[symmetry] {")), None)
            if 'FINISHED' not in result or line is None:
                raise RuntimeError(f"the conditioner did not finish: {result}")
            attempt.update(summary_of(json.loads(line[len("[symmetry] "):]), asc))
        except Exception as exc:   # one attempt's failure is reported, the next attempt still runs
            attempt["error"] = f"{type(exc).__name__}: {exc}"
            attempt["traceback"] = traceback.format_exc(limit=4)
            done.append(attempt)
            print("[condition] attempt", keep, blend, "error:", attempt["error"], flush=True)
            continue
        done.append(attempt)
        print("[condition] attempt", keep, blend, "pass" if attempt["pass"] else f"fail: {attempt['reasons']}",
              flush=True)
        if attempt["pass"]:
            export_obj(obj, args.work / f"{stem}.obj")
            write(args.work, {"status": "passed", "chosen": attempt, "attempts": done})
            return 0
        if best is None or score(attempt) < score(best):
            best = attempt
            export_obj(obj, args.work / f"{stem}_best.obj")
            bpy.ops.wm.save_as_mainfile(filepath=str(args.work / f"{stem}_best.blend"), copy=True)
    write(args.work, {"status": "failed", "best": best, "attempts": done})
    return 1


def write(work, result):
    (work / "result.json").write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    try:
        code = main(argv)
    except SystemExit as exc:
        code = exc.code if isinstance(exc.code, int) else 2
    sys.exit(code)
