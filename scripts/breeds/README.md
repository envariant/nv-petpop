# Breed proportions

Tools for judging each breed's head size against its body, to real proportions. The head scale itself
(`data/breeds/dog_head_scale.json`) comes from published research, by `scripts/make_head_scale.py`; these draw it.

| Script | Reads | Writes |
|---|---|---|
| `head_profiles.py [breed ...]` | the step 07 head meshes (`var/imports/dog-heads/07-vector-map/`) | `data/breeds/dog_head_profiles.json` |
| `side_profiles.py fetch` | Wikipedia and Commons | candidate photographs, `var/imports/breed-profiles/photos/` |
| `side_profiles.py segment` | the photographs | the dog cut out of each, `var/imports/breed-profiles/masks/` |
| `side_profiles.py pick` | the cut-outs | `data/breeds/dog_side_profiles.json` |
| `side_profiles.py review` | the picks | each pick over its photograph, `var/imports/breed-profiles/review/` |
| `reference_library.py [breed ...]` | the accepted photographs and their cut-outs | each cut out, facing right, as WebP, and `index.json` (where each stands in cm, its credit), `var/imports/breed-profiles/library/`: the body editor's reference photographs |
| `profile_sheets.py` | the three data files and the head scale | contact sheets, `var/imports/breed-profiles/sheets/` |
| `body_primitives.py fit` | the silhouettes and the breed presets | `data/breeds/dog_body_proportions.json` |
| `body_primitives.py sheets` / `check` | the proportions, head outlines and head scale | `primitives-N.png`, `check-N.png` in the sheets folder |
| `apps/body-editor` (`make body-editor`) | the proportions, head outlines and head scale; the versions | an app to reshape and review each breed; `data/breeds/dog_body_versions.json` |
| `body_primitives.py pdf` | the same | `review.pdf` in the sheets folder: A4, 15 breeds a page, a notes line under each, to print for a reviewer |

`head_profiles.py` sees each head mesh from the side (z toward the nose, y up) and traces its outline, ears and nose
as vectors, with the nearer eye's circle and the head's length (nose tip to the back of the skull), so an outline can
be drawn at the researched length. It traces finely (20 pixels a mesh unit), smooths each contour along its length to
take out the pixel steps (the ears and nose, whose inner edges follow the faces' region labels, more than the head) and
keeps the points every 0.04 units of change, so the outlines draw as smooth splines with their tips intact.

`side_profiles.py` finds a side view of every breed: the photographs on its English Wikipedia article (or the
Commons category `data/breeds/side_profile_sources.json` names), free ones only (public domain, CC0, CC BY,
CC BY-SA). OWLv2 finds the dog and its head in each, SAM cuts the dog out (`segment_dogs.py`, run with the GenAI
host's torch venv, offline, from the models already in the Hugging Face cache: nothing is downloaded). Each cut-out
is scored as a side view (one dog, all of it in frame, wider than tall, legs apart at the ground, head at one end) and
the best is traced: facing right, the ground at y = 0, in cm, its back at the standard's height at the withers. The
photographs stay in `var/`; the repo keeps only the traced outline, with the photograph's page, author and licence,
which the outline is derived from and must credit. A wrong pick is fixed in `side_profile_sources.json`: `photo`
names the candidate to trace, `skip` the ones that are not the breed; then `pick` again.

`fetch --openverse` adds up to 40 photographs per breed from Openverse (Flickr and other openly licensed
collections; Wikimedia's own are left to fetch). It uses the Openverse client in the macOS Keychain (service
`openverse`), which `openverse_register.py` registers once per email address; without one it is anonymous, ten searches
a day. `fetch --openverse --more` searches Openverse again, for "<breed> dog show" (a show stacks the dog side-on) and "<breed> dog" without the photograph category, which Flickr's images lack, for the breeds still without a side view.

Florence-2's caption rules a photograph out when it describes the dog lying, sitting, running, carrying something or
in a coat, or the picture as a painting, card, print, ornament or the like; a caption that names another breed and
not this one lowers the photograph's score, since Florence-2 often names the breed it sees.

Wikimedia rate-limits clients that do not identify themselves with contact details: the fetch pauses between
requests and waits a minute or more whenever it is told 429; a rerun skips the breeds already fetched.

`profile_sheets.py` draws every breed's silhouette to one scale between the smallest and the largest, its head mesh
over its photographed head at the researched size, and the head meshes alone to a larger scale.

`body_primitives.py` takes each breed's body length to height, chest depth and tail kind from its standard
(`data/breeds/dog_body_research.json`, quoted; a withers-to-tail length gets 0.15 H added, to reach from the point of
shoulder to the point of buttock): photographs overstate the body's length (coat, three-quarter poses) and hide the
elbow. From the photographs it takes the rest.
It turns the silhouettes into measurements, not pictures. From each it measures, in units of the
height at the withers, the body's length from rump to forechest, the brisket's and the loin's heights, the legs'
width, how far the hocks stand behind the rump, where the nose is carried, and the tail's angle and length (legs and
tail opened away first, so the torso is measured on its own). Each measurement in its plausible range is blended
half and half with the median of the breeds of the same torso type and leg length; a breed without a usable
photograph takes the median, the presets giving the chest's depth and the tuck-up. The dog is drawn from primitives:
trunk and neck one shape by torso type, a rounded triangle (rump, brisket, and a corner drawn out into the neck
under the back of the head) for the deep-chested, standard and compact, a rounded oblong for the heavy, fluffy and
long-and-low; the hind leg another rounded triangle (the thigh from buttock to stifle, pointing down to the foot, its
back bowed through the hock), the fore leg an oblong, each leg stretched to stand on the ground, the head mesh at the researched length times how much bigger the head looks than its skull (its photographed head box over the drawn head, where the detector was sure, blended with the median of its coat length's; never below the skull), and a tail of the breed's kind (bob, curled, sickle,
plume, sabre, whip, otter). `primitive_sheets.py` draws them to one scale; `check` draws each fit over its silhouette.

## The body editor

The body editor is its own app, [apps/body-editor](../../apps/body-editor/README.md): reviewing every breed's body and
reshaping it, one breed at a time, served from this computer only. Reviewers sign in (`make body-editor-user NAME=...`
adds one, or changes their password; the names, password hashes and signing key stay in `var/body-editor/`, never
committed).

Each breed has a line of versions, numbered from 1, no branches, in one committable file,
`data/breeds/dog_body_versions.json`. Clicking "Looks right" or "Needs work" records the next version: the shape, the
verdict, the notes, the reviewer and the time, and the pose the shape resolves to (each joint in cm: shoulder, elbow,
wrist and foot; hip, stifle, hock and foot; the nape and the withers; the angle at each joint and each section's
slope), so the pose can be read without running the geometry. A changed shape can be marked either way; a shape that
is already a version can be marked only with the other verdict than its newest version's, which promotes it (or sends
it back) as the next version, with no change. Clicking a version shows it; changing it and marking it records the next
version after the latest. Edits between versions are the breed's draft, kept as they are made.

The shape is a few parameters, schema `body-shape-4`, drawn by [packages/body-shape](../../packages/body-shape): the
only geometry, which the app imports and the server runs through node (`node packages/body-shape/src/cli.js < breeds.json`). In units of the height at the
withers:

- size: the height at the withers in cm, which scales the whole dog.
- trunk: length, depth, wedge to oblong (how full the rear is), tuck-up, lean (the trunk turned about the withers;
  above 0 the rump drops), roundness, forechest. The trunk and neck are one shape.
- neck: its angle and length from the withers to the nape, and its thickness there. The neck does not turn with the
  lean, so the lean sets how high the back sits against the nape.
- head: the breed's mesh outline at its researched size, times a size; its tilt; its pivot, the point of the head
  that sits on the neck's pivot point (a quarter of the neck's thickness in from the middle of its flat end, the side
  from the nape to the throat, so it follows from the neck's shape) and that the head tilts about: from the back of
  the skull (0) to the nose (1), and below or above the eye in head depths. It starts at 0.33 and -0.39, the point
  of the head that sat there in every breed's starting shape before the pivot could move (the median).

Only shapes of the current schema are read, by the app and the server alike: when the schema changes, the stored
versions and drafts are converted once (with a backup in `var/body-editor/backups/`) rather than on every read.
body-shape-4's conversion gave the 24 versions from before the pivot the starting pivot, and moved the few made with
the first pivot by the difference between its point on the neck and the current one.
- each leg: a pivot fixed in the trunk, (u, v) from the rump to the brisket and the underline to the topline, so it
  moves with the trunk; three sections (fore: upper arm, forearm, pastern; hind: thigh, second thigh, hock) and a
  foot, each with a length and a width (the foot's back sits at the pastern's back, so a longer foot reaches only
  forward); the pastern's or hock's slope; where the foot stands from the pivot. The two
  upper sections bend to meet the pastern (the elbow back, the stifle forward); a leg that cannot reach the ground
  hangs straight and the page says by how much. "Fit to the ground" scales the two upper sections to reach.
- tail: kind, angle, length, width.

A breed with no version starts from its fitted proportions (`dog_body_proportions.json`) and head. From its photograph
(blended half and half with similar breeds; the group's median where there is no photograph): the body's depth,
tuck-up and lean; where each foot stands, the fore against the chest (the fore leg's pivot sits above it, inside the
chest) and the hind against the rump; the forechest; the head's carriage and tilt (the head outline turned about its
nose until it covers the photographed head best), which set the neck. From the hind angulation: the stifle's bend and
the hock's slope. From the leg's length (the brisket's height and the leg-length class): the pastern and the hock.
