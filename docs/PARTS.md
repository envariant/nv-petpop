# Part kits: authoring, rigging and composing breeds from parts (decisions 127 to 131)

A breed is a **kit** of five parts, put together at joints:

| Kind | Instances | Joint | Moves |
| --- | --- | --- | --- |
| torso | 1 | six attachment points (head, front left, front right, hind left, hind right, tail) | none |
| head | 1 | pivot + axis | yaw, pitch and roll, within the head's limits |
| front leg | 2 | pivot + axis | twist about the socket axis: 0, 120 or 240 degrees |
| hind leg | 2 | pivot + axis | twist about the socket axis: 0, 120 or 240 degrees |
| tail | 1 | pivot + axis | none |

**The shared library and the breed's head (decision 130).** Torsos, legs and tails are shared by every breed: a library
of variants named by the breed database's part types (torso `long_low`, `standard`, ...; front leg `paw`, `boot`, ...;
hind leg `bean`, `hock`, ... and the sitting `sitting_fold`; tail `bob`, `plume`, ...), each rigged once. Each breed
brings its own **head**, with its own texture template (decision 129). A breed's kit:

- **allows** some shared variants per kind: the ones customers may choose on it. It starts with its own part types in
  the breed database (the corgi: `long_low`, `paw`, `bean` and `sitting_fold`, `bob`), its defaults; you offer more in
  the workbench. Head variants are not a customer choice.
- **stretches** each shared part per axis to its proportions (a corgi's `paw` is shorter than a dane's): first the
  size guess (decision 128), adjustable in the workbench. A variant the breed's row names fills the breed's guessed
  size; any other keeps its own shape at the breed's scale.
- has a **default texture**: its colours, pattern and markings (`preset.colour` in the breed database).
- may still have parts of its own (`<breed>__torso.glb`, ...), which win over the shared ones of the same variant.
- has **torso presets** per torso variant (decision 131): the customers' shape choices. The first is the default
  (the variant's stretch, no offsets); others ("Stocky", "Long", ...) each have their own stretch and **socket
  offsets**, a move (mm) and a turn (degrees about x, then y, then z) of any torso socket for this breed. Customers
  choose a torso variant and one of its presets.
- has its own **head variants** (`<breed>__head.glb`, `<breed>__head__<variant>.glb`); the default is the curator's
  choice in the workbench, and customers see them in Shape when the breed offers more than one.

**Which parts each breed uses** lives in the per-breed parts file, `data/breeds/dog_breed_parts.json`, not in the
breed database (which describes bodies). Per breed and kind: the variants it offers and its default; per variant its
stretch (null: the size guess); per torso variant its presets; the sitting variant; the default texture. Studio
starts each breed's kit from its entry, and the workbench takes it from there. `make breed-parts` adds entries for new
breeds in the database (from their part types) and never touches existing ones, so the file is yours to edit:

```json
"corgi_pembroke": {"parts": {
  "torso": {"default": "long_low", "offer": {"long_low": {"presets": [
    {"preset_id": "default", "label": "Standard", "stretch": null, "sockets": {}},
    {"preset_id": "stocky", "label": "Stocky", "stretch": [1.2, 1.0, 0.9],
     "sockets": {"hind_left": {"translate": [1, 0, -2], "rotate": [0, 0, 8]}, "hind_right": {"translate": [-1, 0, -2], "rotate": [0, 0, -8]}}}]}}},
  "front_leg": {"default": "paw", "offer": {"paw": {"stretch": null}}}, ...},
 "sitting": "sitting_fold", "texture": {...}}
```

**Poses** are named sets of joint settings (each leg's twist, the head's angles) and may swap variants in: the
breed database sits every breed, so once `sitting_fold` is in the library a breed gets a **sitting** pose (the hind
legs folded) as its default. Each breed has an allowed list.

## 1. The parts

Names: `shared__<kind>__<variant>.glb` for the shared library (e.g. `shared__torso__long_low.glb`,
`shared__fore_leg__paw.glb`, `shared__hind_leg_sitting__sitting_fold.glb`), `<breed>__head.glb` for a breed's head.

Two ways in:

- **Exported one at a time** (the usual way, decision 128): each part generated on its own from the breed database's
  prompts (`data/breeds/dog_pebbles_simple.json`), so each comes at its own scale about its own origin and nothing in
  the files says how they fit. Studio and the draft script (section 1a) fit each part to its breed's **size guess**
  (`data/breeds/<species>_part_sizes.json`, `scripts/guess_part_sizes.py`), centre it, stand the torso on the floor
  (y = 0) and guess every joint from shape. Legs are taken as the pet's **left** legs, as the prompts ask.
- **Split in place** from one figure (the proxy kits, or a figure you model whole): the parts are in proportion and
  where they belong, so turn the scaling off ("Scale to size guess" in Studio, `--keep-scale` in the script). Studio
  then finds the joints where each part meets the torso (open cuts help), and mirrors a leg supplied on the right.

For both:

- Frame: export glTF (`.glb`), **+Y up, the pet facing +Z**, its own left on +X. (The draft script's `--front` turns
  exports that face another way.) Split-in-place parts are in **millimetres** (about 60 to 90 mm tall).
- Legs: the pet's **left** front leg and left hind leg; the right ones are their mirror.
- UVs (`uv_layout`, decision 129): every **head** has its **breed's own texture template**, and with it its own
  masks (blaze, mask, spots, ...): `dog-corgi_pembroke-head-1`. A breed's head variants share it. The torso, legs and
  tail each follow one layout shared across breeds and variants (`dog-torso-1`, ...), so their markings are painted
  once per pattern.
- File names: `<breed_id>__<kind>[__<variant>].glb`, where kind is `head`, `torso`, `front_leg`, `hind_leg` or `tail`
  and variant is lower case (`default` when absent). Example: `corgi_pembroke__torso__stocky.glb`. The breed
  database's names work too: `fore_leg` is the front leg, `hind_leg_sitting` the hind leg's `sitting` variant.
  `fixtures/parts/<species>/mixed__*.glb` are proxy kits cut from the templates (`scripts/make_proxy_parts.py`).
- OBJ (decision 138): `<breed_id>__<kind>[__<variant>].obj` instead of `.glb`, uploaded together with the `.mtl` it
  names and the textures (`.png`, `.jpg`) the MTL names, quads and n-gons as authored. Studio and the app use a
  triangulated, textured GLB made from it; Blender composes from the original (section 3), so the quads reach your
  `--modify` edits and the final mesh. Same frame (+Y up, facing +Z, or the draft's `--front`).

**Generating parts in Tripo Studio by hand**: `make part-prompts-serve` serves a page at http://127.0.0.1:8765 built
from the breed databases' prompts (`scripts/part_prompts.py`). Every breed and part is generated in two styles:
anatomical (`data/breeds/dog_breeds_anatomical.json`, decision 141: a few rounded triangular pebble forms shaped to the
breed; regenerate it with `scripts/derive_anatomical_breeds.py` after editing the head sentences in
`data/breeds/dog_head_notes.json`) and pebbles (`data/breeds/dog_pebbles_sculpted.json`, decision 143: each part a single sculpted pebble with softly
scalloped joins where folds would be, derived from `data/breeds/dog_pebbles_simple.json` by
`scripts/derive_sculpted_pebbles.py`).
Pick the part from a dropdown and the style from a switch (or press S). The breeds are an index in a sidebar, with a
column per part and a tick per style in each cell (left anatomical, right pebbles). Each breed shows its prompt to copy
(also split into the prompt and its `--no` list) and the file name to save the model as:
- a head is the breed's own: `<breed>__head`, the pebbles one `<breed>__head__pebbles`, a head variant (decision 131);
- a torso, leg or tail is the shared library's variant: `shared__torso__long_low`, the pebbles one
  `shared__torso__long_low_pebbles`, with the breeds that share it.

A check marks the ones you are happy with, with notes, saved as you go to
`data/breeds/dog_part_prompts.progress.json` (commit it to keep it). The first run folds in any earlier per-database
progress files. `make part-prompts` writes the same page as a file, `var/part-prompts.html`, which keeps its checks in
that browser only (Export and Import move them). Refresh after editing a database.

## 1b. Marking and pattern masks (decision 133)

A mask is a greyscale PNG in a texture template's UVs, white where a marking (or a pattern) is, black elsewhere.
Name it `<template>__<name>.png` and upload it with the parts (Studio, Parts): `dog-torso-1__white_chest.png`,
`dog-front_leg-1__white_socks.png`, `dog-corgi_pembroke-head-1__white_blaze.png` (a head's template is its breed's,
decision 129). The name is the marking's or the pattern's as the breed's texture names it (`white_blaze`,
`saddle_with_white_chest`, ...). Transparent pixels count as black; 64 to 4096 pixels a side; Studio keeps it greyscale.
A breed's kit lists the masks its parts' templates have. Colours: the base (colour A) everywhere, the texture's pattern
and markings in colour B; a mask named `<name>_c` (e.g. `tricolour_c`) paints colour C.

A release carries every breed's latest committed kit, its part files (once each, shared parts too) and the masks on
the templates its parts use (release 3.0).

## 1a. The draft (a script, before Studio)

    make draft-parts FILES=~/exports/corgi OUT=var/drafts/corgi_pembroke [ARGS="--shared ~/exports/shared --front -x --fuse"]

`scripts/draft_parts.py` guesses how a breed's exported parts fit together and composes the draft figure, so you see
the whole breed before touching the workbench. It runs Studio's own part library on a throwaway database, so it
guesses exactly what an upload would: the fitted parts (`<out>/store/parts/`, textures kept), a draft kit
(`<breed>.draft-kit.json`, kit-2, its problems listed) and the figure in each pose, and once per other allowed variant
(`<breed>__draft*.glb`, `.stl`). Give it the breed's head and the shared library (`--files`, `--shared`). Every leg variant is slid along its axis to stand on the
floor, so the folded sitting leg and the standing one both reach it. The sizes come from the breed's size guess:
torso proportions and width from its prompt ("about twice as long as it is tall ... moderately full from side to
side"), leg proportions from theirs ("barely taller than it is wide"), leg thickness from the build, head size from
the size class (small breeds get bigger heads) with the muzzle and ears, tail length from the preset; the whole
figure scaled to the mandrel's 90 mm height, or 120 mm nose to tail for long, low breeds. They are guesses: final
authoring starts from the draft. Upload the same exports to Studio (Parts), rig, commit, then compose with your own
edits (section 3).

## 1c. Bulk intake of the generated dog heads (decision 147)

**The preparation steps (decision 159).** Every head goes through numbered steps, each a script in `scripts/heads/`
that reads the step before it and writes its own numbered folder under `var/imports/dog-heads/`:

| Step | Script | Reads | Writes | Does |
|---|---|---|---|---|
| 01 audit | `01_audit.py` | the supplied ZIPs | `01-audit/` | checks each ZIP (below); changes nothing |
| 02 inspect | `02_inspect.py` | the supplied ZIPs | `02-inspect/` | Blender: welded topology, renders to review the orientation |
| 03 orient | `03_orient.py` | the supplied ZIPs | `03-oriented/` | each head as a quad OBJ in the library's placement, plane X = 0 |
| 04 condition | `04_condition.py` | `03-oriented/` | `04-conditioned/` | symmetry: cut, condition the seam, mirror, weld, in quads |
| 05 face-regions | `05_face_regions.py` | `04-conditioned/passed/` | `05-face-regions/` | faces grouped into face regions (1f), contact sheets |
| 06 unwrap | `06_unwrap.py` | `05-face-regions/` | `06-unwrapped/` | seam at the back and round the ears, Minimum Stretch UVs, diffuse colour baked (1g) |

```bash
python scripts/heads/run.py                         # the steps
python scripts/heads/run.py status                  # each step: done, failed, not run, out of date (per head)
python scripts/heads/run.py 4 --breed pug --force   # one step by number, or by name (condition); all its options
python scripts/heads/run.py 3-5 --breed pug         # a range, or "all"; passes on --breed, --force, --no-render
python scripts/heads/04_condition.py --breed pug    # each step is also its own script
make heads-status; make heads-04 ARGS="--breed pug"; make heads-condition; make heads STEP=3-5
```

A step's output is "out of date" when the head it was made from changed after it (step 03 rewrites a head only when
its content changed). The scripts behind the steps keep their own names (`import_dog_heads.py`,
`condition_dog_heads.py`, `adaptive_symmetry_conditioner.py`, `group_head_regions.py`, all in `scripts/heads/`), and
`scripts/heads/steps.py` names every step's folder. Getting a head into the library (import, commit, package, below)
and its colour regions (1d) are not preparation steps: they work from the supplied ZIPs.

`scripts/heads/import_dog_heads.py` is the repeatable intake for the breed-specific Tripo OBJ ZIPs. Its default source is
`var/artefacts/parts/dogs/heads/`; its reports go to `var/imports/dog-heads/library/` (the preparation steps' to their numbered folders beside it). The source archives are
never edited. The generic `mixed` entry is not a breed and is not expected to have a head.

```bash
python scripts/heads/01_audit.py                         # all 129 breed heads; no database or store writes
python scripts/heads/02_inspect.py                       # native quads, welded topology, front/side/top renders
python scripts/heads/import_dog_heads.py import                # complete dry run, including the actual OBJ-to-GLB conversion
python scripts/heads/import_dog_heads.py import --apply        # import into the configured Studio database/artefact store
python scripts/heads/import_dog_heads.py import --apply --commit  # also commit only complete, valid kits
python scripts/heads/import_dog_heads.py commit [--apply]     # commit every new or changed kit with no problems
python scripts/heads/import_dog_heads.py package               # release preflight
python scripts/heads/import_dog_heads.py package --apply       # sign and publish when every non-mixed breed is complete
python scripts/heads/03_orient.py --breed doberman      # quad OBJ placed as in the library, for Blender
```

Step 03 (also `import_dog_heads.py oriented-obj`) writes `<breed>/<breed>__head.obj` with its MTL and textures (default under
`var/imports/dog-heads/03-oriented/`): the source quads, UVs and groups unchanged, the vertices
and normals moved to the library's placement (the breed's orientation override, then the fit to its size, in mm), so
the head's symmetry plane is X = 0. The GLB the library stores is triangulated; edit in quads from this OBJ (for
example with `scripts/heads/adaptive_symmetry_conditioner.py`).

Step 04 (`scripts/heads/04_condition.py`, that is `condition_dog_heads.py`) does that for every oriented head step 03
wrote: Blender runs the symmetry conditioner on it (COMMIT about X = 0; each side with Blend Rings 2, then 4, then 6, until one passes the
geometric seam checks). It conditions only where the mirror changes the shape: at each seam point it compares the
crease the mirror would make with the crease the original head had there, removes only the slope beyond the original's
own, and holds every seam and band point to the looser of the surface-wide limit and its own value in the original, so
a symmetric midline feature (a lip cleft, a chin cleft, a fur parting) is kept, not softened, and is listed under
`midline_features` instead of failing (decision 154). The triangles and pentagons the cut leaves along the
seam are made quads first, the seam staying one edge line of vertices on X = 0 for the UV seam and unwrap (decision
156); a face that cannot be made a reasonable quad is left and counted in the report (`quads_at_seam`). Output under `var/imports/dog-heads/04-conditioned/`: `passed/<breed>/` (conditioned, mirrored,
welded quads with the MTL and textures), `failed/<breed>/` (the best attempt as OBJ and as a `.blend` with the
failing seam vertices selected, the untreated oriented OBJ, every attempt's verdict), and `failures.jsonl`, written
the moment each failure happens. A rerun skips breeds already filed; `--retry-failed` or `--force` redo them. A head
that looks right although its seam fails the checks is accepted by eye under `conditioning` in
`data/breeds/dog_head_import.json` (the attempt to use and the reason): only that attempt runs, and it is filed under
`passed/`, its report marked `accepted` with the checks it failed. The Fu Quan is (positive side, Blend Rings 6); the
Chinese Crested, whose hair is asymmetric, is left to be finished by hand.

```
python scripts/heads/04_condition.py [--breed doberman ...] [--jobs 4] [--retry-failed | --force]
```

`--breed <id>` is repeatable on audit, Blender audit and import. `--source`, `--work` and the Blender audit's `--temp`
change the folders. `PETPOP_BLENDER` names the Blender executable when it is not on PATH; on a Mac the wrapper resolves
the app bundle and its bundled Python explicitly. `--no-render` runs only the Blender geometry checks.

The intake checks canonical breed ids against `data/breeds/dog.json`, archive paths and collisions, exactly one labelled
head OBJ and MTL, texture dependencies and image readability, complete face UV indices, quad/n-gon counts, and the
existing per-breed size guesses. It flattens nested archives and repairs unresolved Tripo map aliases by their semantic
role (`map_Kd` to the breed's basecolour, for example); it does not invent missing metal or roughness maps. Orientation
exceptions live in `data/breeds/dog_head_import.json`, not in mesh rewrites: a yaw about source +Y (`yaw_degrees`), then
an optional roll about the front axis +Z (`roll_degrees`). The Toy Fox Terrier faces source +X (yaw -90.5, roll -2);
the Doberman (yaw -12.75, roll -2.75), English Toy Terrier (+13.25, +2.5) and Australian Cattle Dog (-3, -0.5) are slightly
turned and tilted. Each angle is the one that makes the head most mirror-symmetric about the YZ plane (a search over
yaw and roll in 0.25 degree steps of every stored head; the library's median is 0 for both, 90 % within 0.5 degrees),
confirmed in front/side/top renders; a head whose own shape is asymmetric (the Chinese Crested's hair) is left alone.
Pitch is not corrected: a nose pointing down is the breed's head shape. Studio records each rotation in the part's
source matrix.

An import stores the normalised OBJ, MTL and textures in the `.obj.zip`, quads and n-gons intact, beside the triangulated
GLB used by Studio and the apps. The GLB carries only its base-colour texture: no normal, metallic or roughness texture,
with metallic and roughness both the constant 0.9 (decisions 148, 149). All original supplied maps remain only in the
Studio-side OBJ masters.
Every supplied image is fully decoded before import. The importer refuses to replace an edited part or a breed whose kit
is already committed, with the check and replacement locked in one transaction. Dry runs do not open or initialise the
runtime. The Blender report distinguishes raw OBJ seam splits from topology after a 1e-6 in-memory weld, and `review.html`
gives only the current run's three views for visual orientation review. Neither source files nor in-memory audit welds
modify the authoring masters.

**A head alone is a head-only kit (decision 150).** While a breed has no torso, leg or tail parts (its own or shared),
its kit's scope is `head`: it is checked for its head alone, commits as kit-4 with `scope: "head"`, and a release
(3.1) carries it, the customer's bust. Once body parts exist the same breed commits as a full kit (`scope: "figure"`)
and is checked for every kind as before; nothing is filled with proxy parts. Packaging refuses to run until every
non-mixed breed has a clean, committed kit with no pending edits. A release created
by `package --apply` goes through Studio's normal packer and into `PETPOP_RELEASE_INBOX`, with the configured release
signing key. Read-only package preflight supports the local SQLite/file store without initialising it; a remote configured
database or artefact store requires the explicit apply path rather than an unexpected bucket or schema write.

## 1d. Colour regions from a head's own texture (decision 151)

The kit painter ignores a part's own texture, so the generated heads' colours become masks in their templates:

```bash
python scripts/derive_head_regions.py                 # every head: masks, regions.json and review.html
python scripts/derive_head_regions.py --breed beagle  # one or more (updates them in the full report)
python scripts/derive_head_regions.py --apply         # also upload the masks and set the kits' default textures
```

`petpop_library/head_regions.py` clusters each head's surface colours: the largest is the coat (colour A); up to two
more, each at least 4 % of the surface and clearly distinct, become `markings` (colour B) and `markings_c` (colour C);
the kit's default texture takes the detected colours with the pattern `markings`, so a head's default design looks
like its artwork. The nose is the small compact region at the muzzle tip; the eyes a mirrored pair of small, compact,
enclosed, front-facing regions above it. A head whose texture shows no nose or eyes gets no mask for them, and the
customer is offered no colour for them until a curator uploads one (`dog-<breed>-head-1__eye.png`, `__nose.png`).
Review `var/imports/dog-heads/regions/review.html` (each head painted with its defaults, front view, beside its
texture). `--apply` replaces the region masks a breed no longer has and leaves committed kits alone.

The first release (Track H) follows the curator's pass: fix any head's regions in Studio (or rerun with `--breed`),
then `import_dog_heads.py commit --apply` (each head-only kit as its next version), `package --apply` (the signed
release into `PETPOP_RELEASE_INBOX`), and copy the tar to the kiosk's inbox. A rehearsal on a clone of the local
studio (2026-12-03): 129 kits committed with no problems, `release-dog-2` signed (release 3.1, 129 kit-4 head kits,
227 masks, 424 MB), loaded by a clean kiosk, a beagle bust recoloured, quoted (Bust, S$39.00) and exported by the
kiosk worker in 37 s on the CPU path: one watertight body 61.4 mm tall on the disc. A bust is as wide as its head
with the ears (76 mm for the beagle), so it overhangs the 48 mm disc as a standing figure's body does.

## 1e. A bust in Studio (decision 152)

Open a head-only kit from **Parts** (its card shows only "head"): the workbench is in bust mode. The view shows the head
painted with its colour regions as the kiosk paints it (**Colour regions**), or its generated texture (**Original
texture**). **Colours** sets the coat (A), markings (B) and third (C) colours; **Colour regions** lists the head's masks,
each with its PNG and the colour it paints, to **Replace**, **Add** (a PNG on the head's UVs, white where the region is;
any file name, Studio names it `<template>__<region>.png`) or **Remove** (that region becomes the coat). Eye and nose
colours are a preview only: the customer picks them. This is the curator's pass over `derive_head_regions.py`'s
detection; commit the kit when it looks right.

## 1f. Face regions of a conditioned head (decision 157)

Each conditioned head's faces are grouped by the part of the face they belong to: **eyes, nose, brows, muzzle, ears,
crest** (a crest or topknot of hair; most breeds have none) and **face** (everything else), for the UV seams and the
unwrap that follow:

```bash
python scripts/heads/05_face_regions.py                  # step 05: every head in 04-conditioned/passed/ (2 minutes)
python scripts/heads/05_face_regions.py --breed beagle   # one or more; the other heads' results are kept
python scripts/heads/05_face_regions.py --sheets         # rebuild review.html and the contact sheets only (seconds)
```

Output under `var/imports/dog-heads/05-face-regions/<breed>/`: `<breed>__head.obj` (the conditioned OBJ with its faces
gathered into one `g <region>` block per region; vertices, UVs, normals and each face's indices unchanged, so in
Blender "Split by Group" gives one object per region and "Vertex Groups" keeps one mesh; Blender 5.1's importer
leaves those vertex groups empty, so fill them with `pipelines/blender/fill_region_groups.py`, run in Blender's Text
Editor on the imported head or headless to write a .blend), its MTL and textures,
`regions.json` (the region of every face, each face's index in the conditioned OBJ, the landmarks: nose tip, both eye
centres, the stop; each region's share of the surface; notes) and four renders coloured by region. Over every head in
the folder: `review.html`; contact sheets `contact/face-regions-NN.png` (12 heads a page, numbered alphabetically,
each from the front, three-quarter, side and top, with its shares, notes in orange and the region legend); and
`summary.json`, which lists the heads with notes and those with a crest. Both the review and the sheets are read from
each head's `regions.json` and renders, so every run rebuilds them, and `--sheets` does after a head's folder changed.

The labelling is geometric, one rule per region in the head's own landmarks, on the half x < 0 and mirrored
(`pipelines/blender/head_face_regions.py` documents each rule). Where the sculpt draws a crease, a boundary follows it
(a watershed of the concavity): the nose pad to the crease at its base, the eye socket to its rim, an ear to the crease
at its root or to where it meets the skull. Where it draws none, a landmark places it: the brows are a band one eye
radius wide above each socket; the muzzle lies in front of a plane through the stop (the midline at eye level), leaning
back 35 degrees at the bottom, and no further out than half an eye radius beyond the eye centres, so it takes the
lips, jowls, chin and beard; from there it grows, by watershed of the relief at 0.05 S, to the shallow crease where
the snout meets the cheeks, against what is surely face (the eyes, brows, ears and crest, the head more than an eye
radius behind the eye centres, the forehead above the stop, the cheeks two eye radii out). The plane alone left the
sides of the snout to the face: the Labrador's muzzle was 11 % of the head, now 18 %; the beagle's 8 %, now 15 %
(decision 162). A hanging ear's front edge, in front of the eyes, stays ear (it was taken as skull, leaving holes in
the beagle's and springer's ears); the skull in front of the eyes is only what lies within 1.5 eye radii outside them. A crest is rough or stranded surface, or a crease-bounded dome, on top of the skull and
reaching the midline.

The borders are then straightened along the mesh's edge loops (`pipelines/blender/quad_borders.py`, decision 164): a
border drawn face by face is a staircase, a corner at every other vertex. Each region's outline, nose, eyes, ears,
crest, brows and muzzle in turn, moves to the nearby path along the edges that turns least: a closed loop where the
region does not reach the midline, and square to the midline where it does, so the mirrored halves join without a kink.
A loop's corners are fixed by the poles (vertices of valence 3 or 5) it encloses: none inside means four corners,
four valence-3 poles none, so an eye socket ringed by its own loops closes with at most the one step of a spiral. The
search tries a band of 4, then 6, then 8 rings round the drawn outline and stops at the first with at most one step
beyond those corners; a region fixed earlier is never moved, and a later one runs along its border. `regions.json`
gives each outline's quarter turns beyond the corners as `border_excess` (2 is one step); `"straighten": false` under a
breed's `face_regions` leaves its borders as drawn. A search is capped (300,000 states) and a vertex that is not one fan
of faces (the vizsla has 19) is never passed through; an outline that either stops is left as drawn, with a note.

Review by eye (first run, 2026-12-04, all 129 heads labelled). Nose, eyes, brows and muzzle are right on nearly every
head; ears on the smooth-coated breeds, upright, folded or hanging. Weak, as the renders show:
- **no ears found:** the poodles, Labradoodle and Havanese (ear lobes of hair blending into the head), and the
  Bloodhound and Bullmastiff (flaps fused to the head without a crease);
- **ears take the hair beside them:** the shaggy coats (Affenpinscher, Cairn and Australian Terriers, Coton de Tulear,
  Bichon Frise, Bolognese) and the Rough Collie (its mane, not its small ears); the Chinese Crested's side hair;
- **crest to judge:** the Pekingese (a smooth dome between hair creases is called a crest), the Pomeranian, West
  Highland and Affenpinscher (rough fur on top);
- **eyes:** the Dandie Dinmont (under its hair) and the Bloodhound (small, droopy) get almost none.

A breed that needs a nudge gets parameter overrides under `face_regions` in `data/breeds/dog_head_import.json`
(`{"pekingese": {"crest": false}}`; the parameters are the driver's `PARAMS`), or it is corrected by hand in Blender.

**Painting the regions** is the easy way to correct them (decision 170):

```bash
python scripts/heads/05_face_regions.py --paint pug --open   # 05-face-regions/paint/pug.blend, opened in Blender
python scripts/heads/05_face_regions.py --take-paint pug     # after saving it
```

The file opens in Vertex Paint, the head coloured by its regions (eyes dark grey, nose red, brows green, muzzle orange,
ears blue, crest purple, face light grey) with X mirror on, so one side paints both. The palette "PetPop regions" holds
the seven colours, in that order; the Text Editor holds a note, "PetPop painting".
- **Brush:** click a palette colour, set Strength 1 and use a hard brush (no falloff): a soft edge blends colours, and
  a blended corner is not read.
- **Exact faces:** turn on Face Selection Masking (press 1, or the cube-face icon in the header), select faces (click,
  Shift-click, L for linked, B for box) and Paint › Set Color (Shift K) fills them with the brush colour.
- **Fixing the shape** (blemishes) in the same file is fine: move vertices in Edit Mode or Sculpt Mode. Add or
  remove none (no Dyntopo, Remesh, Subdivide or Decimate), leave the object where it is (no moving, turning or
  scaling in Object Mode, no applied transforms), and leave no modifiers or shape keys: `--take-paint` refuses a head
  with any of these, naming it. X mirror is on; if it was off, whichever side of a pair of vertices moved further is
  mirrored to the other, so a fix on one side reaches both.
- **Rules** (decisions 174 and 175): the muzzle and the nose are each exactly one patch, with no strays or split-off
  pieces; the crest is none or one; the eyes, the brows and the ears are exactly one patch on each side, never joined
  into one patch across the midline. Any patch counts, however small: a speck the brush left is a patch. A painting or
  edit that breaks one is not taken in: the message names the region and where (Blender's X, Y, Z, in mm), and the
  painting stays in `paint/` to fix. `--paint` lists the rules the head breaks as it stands, to fix while painting.
- Save with Ctrl S.

`--take-paint` gives each face the region whose colour most of its corners have. A tie that includes the face's old
region keeps it, so a brush stroke that just reaches a border leaves the face beyond it as it was. Any other tie goes
to the first tied region in the order above. It prints how many faces changed, how many corners were too blended to
read and how many vertices moved. Moved vertices are written into the head's own OBJ: the same vertices, faces, UVs,
material and textures (so the original textures still fit), with the normals recomputed around the moves. Every face
keeps its index in the conditioned head, so the segmenter still learns from the head (decision 171). The result is
taken in like a `--take-edit`, below: kept as `edits/<breed>.obj`, with the painting beside it as
`edits/<breed>.blend`, and taken in again on every later run. `--paint` never overwrites a painting not yet taken in:
with `--open` it opens it again as it was left, put back in Vertex Paint with X mirror, the region colours and the
palette, whatever mode it was saved in (Sculpt or Edit Mode after a shape fix). `--take-paint pug=FILE.blend` reads one from elsewhere, and `--take-paint all` takes in every painting in
`05-face-regions/paint/`. Once a painting is taken in, `--paint` makes a new file from the head as it now stands,
fixes and regions included. A head painted or edited by hand is the source of every later step (decision 172): step 05
never relabels it, a rerun of step 04 cannot replace it, and step 06 onwards read it.

Or the head is edited as a mesh and taken back in (decision 158):

```bash
python scripts/heads/05_face_regions.py --take-edit pug ~/Desktop/pug.obj
```

In Blender (the frame, scale and place must not change, and the head stays mirrored about X = 0):
- **Import** `05-face-regions/<breed>/<breed>__head.obj` with File › Import › Wavefront (.obj), leaving Forward −Z, Up Y
  and Scale 1 as they are. The objects come in turned 90° about X: that turn is the axis conversion, leave it. A unit
  is a millimetre (Blender labels it "m"; leave the scene's units alone).
- **To move faces between regions,** tick "Split by Group": one object per region. In Edit Mode select the faces,
  P › Selection, then join the new object into its region with Ctrl+J (or name it for the region: `crest`, `ears`,
  `ears.001` all read as their region). Use X-mirror selection, or do both sides.
- **To change the shape,** import without "Split by Group": one mesh, so no region border can open. Move or sculpt
  vertices only (no faces added or removed); the head's current regions are kept. Use X-mirror, or Mesh › Symmetrize.
  Change the shape first and take it in, then regroup, if a head needs both.
- Never move, turn or scale an object in Object Mode, or clear its rotation (Ctrl+A to apply is harmless).
- **Export** everything with File › Export › Wavefront (.obj): Forward −Z, Up Y, Scale 1, and, for split objects,
  "Object Groups" on.

`--take-edit` checks the edit sits on the conditioned head and refuses it otherwise, naming the fix (axes turned, the
wrong scale, an object moved). The vertices "Split by Group" duplicated along the borders are welded back. An edit
that only moved faces between regions is written exactly as a labelling run would write it: the conditioned OBJ,
regrouped, `source_face` kept. A changed shape is written as edited, welded and regrouped, with the head's material
(`source_face` null). Notes flag a head whose mesh or regions are no longer mirrored, or whose region borders opened (a
split object's border moved on one side only). The head is re-rendered and the review page and contact sheets rebuilt.
The edit is kept in `var/imports/dog-heads/05-face-regions/edits/<breed>.obj`; a later batch run takes it in again
instead of relabelling the breed. Delete the file to have the breed labelled afresh. (Like everything under `var/`,
the edits are not in git: back them up.)

## 1g. Unwrapping a head and baking its artwork (decision 160)

Step 06 gives every labelled head one new UV layout and one texture: its artwork's diffuse colour, baked onto it.

```bash
python scripts/heads/06_unwrap.py                  # every head in 05-face-regions/ (about 15 minutes, 4 Blender processes)
python scripts/heads/06_unwrap.py --breed beagle   # one or more; the other heads' results are kept
python scripts/heads/06_unwrap.py --sheets         # rebuild review.html and the contact sheets only
```

- **The seam at the back.** The frontal plane (z constant) goes through the rearmost point of the rearmost face seen
  from the front: a face that faces forward and that a ray straight forward from its centre or near one of its corners
  leaves without hitting the head. Wherever that face is (an ear's edge, a cheek, a crest), the furthest back plane
  wins. The seam is the run of midline edges (on X = 0, the edge line step 04 leaves there) behind that plane: from
  where the midline crosses it over the top, down the back, to where it crosses it underneath.
- **The ears at their root.** Each ear is cut off along the border between step 05's ear faces and the rest, and
  becomes its own island. With the back seam alone, 11 heads with long or hanging ears (cocker, springer, basset,
  cavalier, beagle, wheaten, lakeland, shar pei, toy fox terrier, boxer, shih tzu) folded over in the unwrap: 60 to
  90 % of the surface at more than twice or less than half the mean texel density, thousands of flipped triangles.
  Cut at the root, the beagle drops to 16 % and 38. Cut off, a flap is still two sheets joined at its rim (a mitten)
  and still folds (the boxer: 2004 flipped triangles), so each ear is also split into its two sides: how far each
  face points along the ear's thinnest axis, blurred over the ear's own faces (six rings) and cut at zero, so the
  split runs along the rim as a line where the facing itself is noise; stray bits are joined to the side around them
  (the boxer: 4 flipped faces). A head with no ear faces has only the back seam. Where step 05 left part of an ear
  labelled face (the cocker spaniel), that part stays on the head's island and folds there: correct the ear faces in
  step 05.
- **The ear border, smoothed for the cut (decision 161).** No edge loop of these quad grids runs round an ear root (the
  grids' loops cross the midline or spiral), so the seam follows the faces' border, and step 05's border has notches
  and spikes. Before cutting, the ears are smoothed by majority over three rings of faces, trading faces only with the
  face and the crest (never the eyes, nose, brows or muzzle); a piece of ear under 5 % of the ear faces is dropped and
  a hole in an ear filled. It moves few faces (10 to 26 on the heads tried); what stays ragged is the grid's own
  staircase where a border crosses it diagonally, and the curl of a rim (the boxer's ears lie flat on the head and
  curl under at the rim: a thin, ragged strip). The labels as cut are step 06's `regions.json`; step 05's, and any
  hand edit there, are left as they are.
- **The unwrap.** Blender's Minimum Stretch (SLIM, 30 iterations, holes filled, no flips), then the layout stood up
  (the face's midline vertical, the top of the head up), packed without turning, with a 16 px margin, and centred.
  SLIM is unstable on some heads: at one setting it lays an island on a point (the Pomeranian) or blows it up to
  10^10 (the Norwich Terrier), at another it does not. So it is tried again on a fresh UV map with holes left open,
  then with 10 iterations, then Angle Based, keeping the first acceptable layout (nothing collapsed, under half the
  surface off the mean density by two, at most 25 flipped faces) or else the best; `unwrap.json` lists every
  attempt. Stretch is reported per face (a quad is measured on its two triangles; it is flipped when either is).
- **The bake.** The base colour (`map_Kd`) through the original UVs into an Emission shader, baked with Cycles (EMIT,
  one sample: the texel colour, no light) into a 2048 px PNG on the new UVs, the margin extended. Metallic, roughness
  and normal maps are dropped; the MTL has `map_Kd` only. Checked on 3000 random points: the original texture at the
  old UVs against the baked one at the new (the pug: median 0, p95 2 of 255).

Output under `var/imports/dog-heads/06-unwrapped/<breed>/`: `<breed>__head.obj` (step 05's grouped OBJ with only its
UVs replaced: vertices, normals, faces, their order and the region groups unchanged), `<breed>__head.mtl`,
`<breed>__head_basecolor.png`, `regions.json` (step 05's with the ears as cut), `unwrap.json` (the plane, the seam, the stretch, the bake
check, notes), the head textured from the front, back, side and three-quarter with the seam in red, and `<breed>__uv.png`
(the baked texture with each face tinted by its region). Over every head: `review.html` and
`contact/unwrap-NN.png` (front, back, three-quarter, UV layout). A head is noted when its unwrap folds over (flipped
faces) or collapses, when it fell back to Angle Based, when more than a quarter of its surface is off the mean
texel density by more than two, or when the bake check differs. The ear islands follow step 05's ear border, smoothed:
an ear labelled wrong there (part of it left as face, or face taken as ear) is cut wrong here, so correct the ear
faces in step 05 (`--take-edit`) and rerun step 06 (`run.py status` lists the heads whose labels are newer than their
unwrap). Clean seams on every head, borders on edge loops, are for the shared head template (next).

## 2. Rigging in Studio (the workbench)

1. **Parts**, upload the breed's GLBs (several at once). Studio reads the names, fits each part to the breed's size
   guess (unless "Scale to size guess" is off), keeps legs as left legs, and makes its first guess at every joint:
   for parts exported one at a time, from each part's shape and the torso's, with every leg standing on the floor; for
   parts split in place, where each part touches the torso (refined to the open cut's centre), the axis from there
   into the part, and the torso's six attachment points from the default parts. Each guess shows its method and a
   confidence; the upload's notes say what was scaled or mirrored.
2. Open the breed: the assembled figure in a 3D viewport. Select a joint (a part's pivot or a torso attachment) and
   drag it; switch the gizmo to rotate to turn its axis, and set the twist. **Symmetry** (on by default) mirrors an edit
   to a left slot onto the right one and keeps the head and tail slots on the centre line.
3. **Variants**: per kind, preview one (⧉ marks the shared library), make it the default, offer it to customers on
   this breed, and set its **stretch** (side to side, up, front to back; "size guess" puts the guess back). For the
   torso, its **shapes** (presets): preview one, add one (a copy of the one shown), rename or remove it; the stretch
   shown is the preset's. Select a torso socket: with a shared torso, or any shape but the default, the gizmo and the
   numbers set this breed's **socket offset** for that shape (move and turn), mirrored by symmetry; otherwise they
   edit the torso's own socket. A shared
   part's joints are the same for every breed: edit them from any breed's workbench (or the "Shared parts" kit) and
   every breed's kit has changes to commit.
   The breed's **default texture** is edited below it: colour A, and optionally B and C (a swatch and a name each;
   C is for tricolour patterns), the pattern, and the markings (remove one by tapping it; add one of the database's,
   or type another: it is stored lower case with underscores, the name its masks are made for). Each change is saved
   as you make it.
4. Head limits, and the **poses**: each leg's twist (0, 1 or 2 thirds), the head's angles, and any variant the pose
   swaps in (sitting: the hind leg `sitting_fold`); mark the default.
5. **Commit**: Studio checks the kit (every kind present with a default, every joint set, poses within limits and
   their variants in the kit) and saves it as the breed's next kit version (`data/schema/part_kit.schema.json`, kit-2:
   the allowed parts only, each with its stretch, the texture). The shared library is committed with each breed.

## 3. Composing in Blender (the final mesh step)

`scripts/compose_parts.py` consumes a committed kit and a composition (which variant per kind, which pose) and builds
the figure: each part stretched to the breed and placed at its joint, the right legs mirrored, then joined and stood
on the floor (a breed's stretch moves its feet; the plan's matrices include the move); `--fuse` voxel-remeshes it into one
watertight surface (no walls inside the joints); `--modify edits.py` runs your `modify(obj, job)` on the joined figure
in Blender, the last authoring step (joint fillets, sculpted blends, decimation). It writes `<breed>__<pose>.glb`, the
print `.stl` and a `.plan.json` recording which part went where with which matrix.

```bash
make compose-parts KIT=var/artefacts/kits/dog/corgi_pembroke/kit-3.json FILES=var/artefacts ARGS="--all-poses --fuse"
```
```bash
python scripts/compose_parts.py --kit kit-3.json --files ~/kits/corgi --out out/ --variants torso=stocky --pose sitting --modify my_edits.py
```

`--preset stocky` composes a torso shape other than the default. `--files` is the store root (Studio's keys) or a
folder of your own GLBs named as in section 1. A part uploaded as an OBJ has its original beside its GLB
(`<key>.obj.zip`, the kit's `source`): Blender composes from it, quads as authored, and reports how many the figure
kept (`result.quads` in the plan). Blender's `bpy`
(`PETPOP_BPY_PYTHON`) does the work when it is there; without it a trimesh stand-in composes (no voxel fuse, no
`--modify`).

## 4. Designing, ordering and printing (decisions 134 to 136, 139)

In the customer app, a breed with a kit in the release is designed as a figure of parts: **Shape** offers the body
(each torso it offers, in each of its shapes), the front and back legs, tail and head when it offers more than one,
and the pose; **Markings** the coat (colour A), the markings it has masks for, their colour (B), a third colour (C)
when the texture has one, and the eyes and nose when the head has masks for them. The figure is assembled and painted
on screen with the print's rules (`@petpop/scene` kit.ts, kitPaint.ts and kitFigure.ts, checked against Python byte
for byte). **Paint** puts spots and brush dabs on the part they land on, in that part's own frame, mirrored to the
other leg or across the centre line; **Extras** puts collars, bandanas and hats on the figure's sockets, as for any
figure (decision 139). A bespoke figure can start from it.

A customer's figure of parts is a composition 3.0 (`data/schema/composition3.schema.json`): the breed's kit in the
release, a variant per kind, the torso's shape, a pose, the texture, and its spots and extras. The kiosk's export builds it with
`petpop_library.kit_figure`: every part placed as `compose_plan` says, stood on the floor, painted in its own UVs
(colour A, then the pattern's and markings' masks in colour B, `_c` masks in colour C, the head's `eye` and `nose`
masks in those colours, then the slot's spots), each distinct part (and each slot with spots of its own) a tile of
one albedo atlas (a gutter of repeated edge pixels around it),
and joined into one figure mesh grouped by slot. The print half of Stage F takes it like any figure: Blender's voxel
remesh fuses the parts with the base disc; the CPU fallback closes and fuses each part on its own.

A head-only kit (decision 150) is ordered as a bust, a composition 3.1 with `form: "bust"`: the head variant, the
texture and the eye and nose colours, and nothing else (no shape, pose, spots or extras; the schema refuses them, and
`check_kit` refuses a bust of a full kit or a figure of a head-only one). It is priced by `config/pricing.json`'s
`bust` line, with no shape or pose lines. `kit_figure.build` stands the head upright, centres it over the disc, scales
it to `config/mandrel.json`'s `bust_height_mm` and sinks it `bust_sink_mm` into the disc so the fuse joins them; the
painting and the print half are a figure's. A composition 3.1 may also be `form: "figure"`, the same as a 3.0.

In the customer app a head-only kit opens as a bust: one **Colours** tab (the coat, the markings' colour and a third
colour where the head has them, the eyes and nose where it has masks for them; the detected `markings` region is the
texture's pattern, always on, so it has a colour and no switch), no Shape, Paint or Extras, and the quote's "Bust"
line. The proxy dog release carries one for the app's tests and stories: `shiba_inu`, the proxy head alone with
region masks (`scripts/make_proxy_library.py`, `proxy_bust_kit`).

## The maths

`packages/library/python/petpop_library/parts.py` (Python) and `packages/scene/src/parts.ts` (the apps) are twins.
A joint's frame is (axis, ref, axis x ref): ref is the world front (+Z) projected off the axis (world up when the axis
points nearly front or back), turned by the twist. A part goes onto its slot by putting its pivot on the attachment
and its frame onto the attachment's frame; the pose then turns it about the attachment's frame (legs about the axis;
the head by yaw about ref, pitch about axis x ref, roll about the axis). A right leg uses the mirrored part, joint and
twist, so a symmetric pose has the same index on both sides. A stretch `s` scales the part's mesh, pivot and axis
(the axis as a direction drawn on the mesh: `s * axis`, renormalised) before it is placed, and the torso's stretch its
attachments likewise; the workbench shows the stretched figure and saves edits in the parts' own coordinates. A
preset's socket offset then acts on the stretched socket: the position moves by `translate`, and the socket's whole
frame turns by `R = Rz Ry Rx` (`rotate`, degrees; three.js Euler order 'ZYX') about it, which turns its axis and
sets its twist. The mirror slot's offset is the mirror image: `translate` x negated, `rotate` y and z negated.
