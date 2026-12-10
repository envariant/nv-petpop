"""The dog-head preparation steps: their numbers, names, scripts and folders, in one place.

Each step reads the one before it and writes its own numbered folder under var/imports/dog-heads/, so a step can be
rerun alone and its output is where its number says. scripts/heads/run.py runs them by number or name; each step's
own script (NN_name.py, beside this file) runs it alone with every option. The step that makes a result is the only
one that writes its folder.

This module only names things: it imports nothing heavy, so every step script and the tests can use it.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
SOURCE = ROOT / "var" / "artefacts" / "parts" / "dogs" / "heads"   # the supplied <breed>__head.zip files, never changed
WORK = ROOT / "var" / "imports" / "dog-heads"

AUDIT = WORK / "01-audit"
INSPECT = WORK / "02-inspect"
ORIENTED = WORK / "03-oriented"
CONDITIONED = WORK / "04-conditioned"
FACE_REGIONS = WORK / "05-face-regions"
FACE_REGION_EDITS = FACE_REGIONS / "edits"   # heads corrected by hand in Blender, taken in again on every run
UNWRAPPED = WORK / "06-unwrapped"
VECTOR_MAPPED = WORK / "07-vector-map"
KIT = WORK / "08-kit"
CONFIG = ROOT / "data" / "breeds" / "dog_head_import.json"   # the per-breed settings the steps read
LIBRARY = WORK / "library"   # reports of getting heads into the library (import, commit, package): not a step


@dataclass(frozen=True)
class Step:
    number: int
    name: str
    script: str          # its entry point in scripts/heads/
    reads: str
    writes: Path
    does: str

    @property
    def label(self) -> str:
        return f"{self.number:02d} {self.name}"

    @property
    def path(self) -> Path:
        return HERE / self.script


STEPS = (
    Step(1, "audit", "01_audit.py", "the supplied ZIPs", AUDIT,
         "check each ZIP: breed id, safe paths, one head OBJ and MTL, textures, UVs, quads, size guess"),
    Step(2, "inspect", "02_inspect.py", "the supplied ZIPs", INSPECT,
         "Blender: welded topology, open and non-manifold edges, volume; front, side and top renders to review"),
    Step(3, "orient", "03_orient.py", "the supplied ZIPs", ORIENTED,
         "each head as a quad OBJ in the library's placement (Y up, Z front, mm), its symmetry plane X = 0"),
    Step(4, "condition", "04_condition.py", "03-oriented", CONDITIONED,
         "Blender: cut at X = 0, condition the seam band, mirror and weld, in quads (passed/ or failed/)"),
    Step(5, "face-regions", "05_face_regions.py", "04-conditioned/passed", FACE_REGIONS,
         "group each head's faces into eyes, nose, brows, muzzle, ears, crest and face; renders, contact sheets"),
    Step(6, "unwrap", "06_unwrap.py", "05-face-regions", UNWRAPPED,
         "Blender: seam on the midline behind the front's view, Minimum Stretch UVs, the diffuse colour baked anew"),
    Step(7, "vector-map", "07_vector_map.py", "06-unwrapped", VECTOR_MAPPED,
         "each head's vector map (fixed-node splines, symmetric, one eye-line); its UVs and colour moved onto it"),
    Step(8, "kit", "08_kit.py", "07-vector-map", KIT,
         "each head as its breed's kit head: colour regions and artwork masks on its UVs, a default texture; --apply"),
)


def step(key: str | int) -> Step:
    """A step by its number ("4", "04", 4) or its name ("condition")."""
    text = str(key).strip().lower().replace("_", "-")
    for s in STEPS:
        if text in (str(s.number), f"{s.number:02d}", s.name, s.label.replace(" ", "-"), s.label.replace(" ", "_")):
            return s
    raise KeyError(f"no step {key!r}; the steps are {', '.join(s.label for s in STEPS)}")


def steps(spec: str) -> list[Step]:
    """Steps from "4", "condition", "3-5", "orient-face-regions", "3,5" or "all"."""
    if spec.strip().lower() == "all":
        return list(STEPS)
    out: list[Step] = []
    for part in spec.split(","):
        part = part.strip()
        try:
            out.append(step(part))
            continue
        except KeyError:
            pass
        for i in range(1, len(part)):   # a range "3-5" or "orient-condition"; names may hold a hyphen themselves
            if part[i] != "-":
                continue
            try:
                a, b = step(part[:i]), step(part[i + 1:])
            except KeyError:
                continue
            if a.number > b.number:
                raise KeyError(f"the range {part!r} runs backwards")
            out.extend(s for s in STEPS if a.number <= s.number <= b.number)
            break
        else:
            raise KeyError(f"no step or range {part!r}; the steps are {', '.join(s.label for s in STEPS)}")
    return out
