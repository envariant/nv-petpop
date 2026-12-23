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
| `profile_sheets.py` | the three data files and the head scale | contact sheets, `var/imports/breed-profiles/sheets/` |
| `body_primitives.py fit` | the silhouettes and the breed presets | `data/breeds/dog_body_proportions.json` |
| `body_primitives.py sheets` / `check` | the proportions, head outlines and head scale | `primitives-N.png`, `check-N.png` in the sheets folder |
| `body_primitives.py pdf` | the same | `review.pdf` in the sheets folder: A4, 15 breeds a page, a notes line under each, to print for a reviewer |

`head_profiles.py` sees each head mesh from the side (z toward the nose, y up) and traces its outline, ears and nose
as vectors, with the nearer eye's circle and the head's length (nose tip to the back of the skull), so an outline can
be drawn at the researched length.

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
