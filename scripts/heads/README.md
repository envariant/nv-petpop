# Dog-head preparation

Numbered steps, each reading the one before and writing its own numbered folder under `var/imports/dog-heads/`
(docs/PARTS.md 1c):

| Step | Script | Reads | Writes |
|---|---|---|---|
| 01 audit | `01_audit.py` | the supplied ZIPs (`var/artefacts/parts/dogs/heads/`) | `01-audit/` |
| 02 inspect | `02_inspect.py` | the supplied ZIPs | `02-inspect/` |
| 03 orient | `03_orient.py` | the supplied ZIPs | `03-oriented/` |
| 04 condition | `04_condition.py` | `03-oriented/` | `04-conditioned/` |
| 05 face-regions | `05_face_regions.py` | `04-conditioned/passed/` | `05-face-regions/` |
| 06 unwrap | `06_unwrap.py` | `05-face-regions/` | `06-unwrapped/` |
| 07 vector-map | `07_vector_map.py` | `06-unwrapped/` | `07-vector-map/` |
| 08 kit | `08_kit.py` | `07-vector-map/` | `08-kit/` (and, with `--apply`, the part library) |

```bash
python scripts/heads/run.py                        # the steps
python scripts/heads/run.py status                 # where every head stands
python scripts/heads/run.py condition --breed pug  # a step by name or number (4), with its own options
python scripts/heads/run.py 3-5 --breed pug        # a range, or all
make heads-status | make heads-04 ARGS="--breed pug" | make heads STEP=3-5
```

The rest of this folder is what the steps run, under their own names: `import_dog_heads.py` (the ZIP intake, and the
library's import, commit and package), `condition_dog_heads.py` and `adaptive_symmetry_conditioner.py` (step 04),
`group_head_regions.py` (step 05, with `--sheets` and `--take-edit`), `unwrap_heads.py` (step 06),
`vector_map_heads.py` with `vector_maps.py` and `uv_remap.py` (step 07), `sheets.py` (the contact sheets) and
`steps.py`, the one list of steps and folders.
Step 05 takes every eye in as a circle: the largest circle inside the eye as painted, seen along its
own axis, its radius snapped down to one of three sizes (a share of the head's height, `head_face_regions.EYE_SIZES`), ringed by face; the
painting under `edits/` stays as painted, and regions.json's `eye_circle` keeps the circle for step 08's eye mask, and for the head's eyes, which the screen and the
thumbnails draw as irises under glossy domes. The circle's centre is recorded at the painted eye's rim, the opening of
its socket, not down in it where its faces' own centre lies (an iris there sank, and an eye looking sideways sat nearer
the midline than its socket); the labels and step 08's masks are cut by distance from the eye's axis, so the centre's
place along it changes neither. `group_head_regions.py --eye-rims` brings the centres of heads already filed to their
rims (and into steps 06 and 07's copies) without relabelling; then `import_dog_heads.py eyes --apply`.
When step 05 changes only labels (no vertex moved, no face added or removed), `06_unwrap.py --labels-only` carries them
onto the heads already unwrapped without Blender: with the ears attached the UVs do not depend on the labels, so a
re-unwrap only passes them on (checked: a carried head and Blender's own unwrap of the same labels agree to 1e-6).
Before any step 06 run after a label change, measure step 07's compliance on the current UVs first.
Step 07 gives every head its own vector map: the island a superellipse, each region a spline with a
fixed number of nodes (`vector_maps.NODES`), symmetric across the axis, the eyes on one horizontal line; node k means
the same place on every breed, so artwork drawn on the nodes carries over. The structure is fixed: the counts are not raised
for a head. A region its spline cannot follow within the fit aimed for (`vector_maps.LIMITS`) keeps the spline anyway,
simpler than the paint, and the head's notes call the border loose (smooth its painting at step 05 for a
closer fit). A head whose rim bends further than `RIM_BEND_LIMIT` does not comply. A head that complies has its UVs moved onto its map and its
colour resampled; `07-vector-map/contact/` shows each head's layout, map and new texture.
`artwork.py` draws an artwork described once on the map's nodes (`data/artwork/*.json`) as a mask on
every mapped head's UVs, into `var/imports/dog-heads/artwork/<name>/`.
`vector_coat.py` vectorises each step 07 head's coat: its texture, the light its shape baked in
divided out, split into up to four colours laid one on another, each layer's pieces traced as closed splines on the
map; a piece mostly on one region (ears, eyes, brows, muzzle, crest) is the breed's own artwork for it. A plain run
writes `08-kit/coat/` with review sheets (texture, the vectors drawn back, the pieces by region); a breed whose coat
needs it gets reviewed settings in `data/coat/tuning.json` (the australian shepherd's merle; `masters` names a
breed's master colours, colour A first; `below` keeps its layers under a share of the head's height; `regions` names
the head regions its layers may lie in; `fleck_dl` keeps flecks in its lightest colour as a layer of their own; `unshade: 0` skips the shading fit where it takes a lit marking for light).
Every layer's colour is snapped to its nearest master colour in `data/coat/palette.json`, which
`coat_palette.py COAT_DIR OUT_DIR [RADIUS]` rebuilds from a run's `coat.json` files (`masters.json`: the masters and
each breed colour's master and distance).
Step 08 makes each step 07 head its breed's kit head: its coat as vector layers (`vector_coat.py`,
replacing the raster colour regions; eyes and nose from step 05's labels, the eyes drawn as their circles) and an artwork mask per
`data/artwork/*.json` the breed has the regions for and does not colour itself, all on its UVs, its map carrying the
coat's layers, the eyes' traced outline and the nose's faces' outline as a simplified spline (so they are drawn at any size, not sampled from a mask), its brows, muzzle and crest redrawn as the coat's patch where the coat colours them (the muzzle clipped to its old outline; never the ears, eyes or nose), and a default texture with the coat on and each layer and artwork in its own colour. A plain run writes
them to `08-kit/` with review images; `--apply` uploads the head, removes its template's old masks and uploads these;
a committed kit keeps its head, and takes the new masks, map and texture only if its head is this step 07 OBJ. `--replace-committed` lets a committed kit's head be replaced too (never one edited by hand in Studio), to commit as
the kit's next version. `--reupload-heads` uploads every head again, an unchanged one too, so the library remakes its
GLB from the OBJ (after the OBJ-to-GLB conversion changed to keep the UV seam split).
Each coat outline is the spline through the fewest nodes within a texel of its trace, every spot a circle of its area,
and a right-hand piece that mirrors a left one is its exact mirror.
`uv_template_groups.py` grouped the unwrapped heads to share UV templates (superseded by 189),
into `06-unwrapped/templates/`.
`fit_template.py` is a prototype, not yet a step: it fits the border collie (the shared head template) to a head by
landmarks, into `var/imports/dog-heads/template/`.
`head_views.py` is another: it renders each head from sixteen views with the face every pixel shows, and takes an
image segmenter's masks back onto the faces (`render`, `project`, and `check`, the round trip with step 05's own
labels), into `var/imports/dog-heads/views/`. Its `dataset`, `train`, `predict` and `compare` build,
train and measure the face-region segmenter, `face_segmenter.py`, a small U-Net trained from scratch with torch from
the GenAI host's venv; `data/breeds/face_region_training.json` says which heads teach and measure it. Step 05's
`--votes` labels from the segmenter's votes, the rules keeping eyes and nose (`vote_keep` names what
they keep). A head corrected by hand (`--take-edit`) teaches the segmenter as trusted, and in the holdout it is the
measure that picks the model. Step 05's `--paint` and `--take-paint` correct a head by painting its
regions in Blender (`pipelines/blender/paint_regions.py`). Once every head is painted, `train` and
`predict --folds 5`, a shadow step 05 (`--votes --ignore-edits --out DIR`) and `head_views.py score --shadow DIR`
measure the segmenter and the votes against the hand labels without touching them.
Step 04 closes the hair-thin cracks and loose slivers conditioning can leave, keeping the head symmetric
(`pipelines/blender/repair_head_mesh.py`; `04_condition.py --repair` for heads already filed), and step 05's
`--follow-repair` carries the votes and any hand labels over to the repaired faces; render the views again after
. The same repair plugs a passage right through a head (eye sockets open from one side to the other),
capping its openings, and cuts out every other tunnel (an ear fused to the cheek, a hole by an
ear) along a band round one of its loops and its mirror, capping the openings flat, so that every head is genus 0;
a cut whose caps would pass through the head is refused and a wider band or another loop tried. Last
it tidies the head: degenerate faces (needles, slivers) and faces that pass through each other are mended by moving
vertices only, so every face keeps its place and its labels; a hand edit's own moves are kept, and step 05
tidies a hand's shape the same way when it takes it in.
`check_meshes.py` audits every conditioned head for holes, tunnels, flipped, degenerate and crossing faces and
writes `04-conditioned/mesh-check.md`, each problem placed in its spot and face region.

A new step gets the next number: a script `NN_name.py`, an entry in `steps.py`, a folder `NN-name/`.
