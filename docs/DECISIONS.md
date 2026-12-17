# Decisions

Choices made where BRIEF.md is silent or ambiguous, and where Nishant overrode it. The file is organised by topic and
describes what holds now. When a choice changes, edit its entry in place. Keep a superseded approach only as a short
"tried and dropped" note when that stops someone from trying it again.

- **Never cite an entry by number** in code, comments, schemas, docs or commit messages. Write the rule where it
  applies, or name the topic here ("see DECISIONS.md, Part kits").
- **(Nishant)** marks a call that was his. Change one of those only with him.

## Overrides of the brief

- **Every figurine keeps its own mesh; what is shared is a segmentation schema (Nishant).** Different breeds cannot
  share one mesh, so the brief's premise (every figurine is the base mesh wrapped onto the generated shape; Sections 5,
  6.5, 10, 16) is withdrawn. The schema is `data/segmentation/{species}.json` (`seg-1`, validated by
  `data/schema/segmentation.schema.json`). It defines:
  - 14 parts with their roles and sides;
  - the library regions as unions of parts;
  - 14 landmarks, with the parts each may lie in;
  - three accessory sockets (neck, head, face);
  - eight pattern regions.

  The schema is frozen before M9; meshes are not. The painter gets each figurine's own `figure_uv.obj`, `albedo.png`,
  `paint_mask.png` and `parts.png`, so toolpaths are planned per figurine (the brief's fixed atlas is withdrawn).
- **Breeds are part kits (Nishant).** Per breed there is a head, a torso, front and hind legs and a tail, each with
  variants, assembled at joints. See Part kits.
- **The first release is a bust (Nishant).** No torso, legs or tail exist yet. v1 prints a breed's head on the base
  disc, and the customer changes only its colours.
- **Commercial GenAI APIs are allowed for providers Nishant chooses**, which supersedes "no paid services" for them.
  The first is Tripo3D. Any other paid service (SES, SNS, payment, hosting) is still his call.
- **One responsive customer app in Vue, packaged with Capacitor (Nishant).** It replaces the React kiosk. See Customer
  app.
- **The Section 7 prompt is "sharp throughout" (Nishant).** See Self-hosted GenAI host.

## Repository and runtime

- **Python.** There is one venv (`.venv`, Python 3.12) for the API, the worker, the mock server and the tests.
  Blender work runs as subprocesses under a bpy interpreter (`PETPOP_BPY_PYTHON`: Python 3.11 with the `bpy` 5.x
  wheel; there is a wheel for macOS arm64, none for Linux ARM). Compute libraries (torch, CHOLMOD, pyamg) may be used
  locally for speed, but always with a scipy fallback that gives the same result.
- **Packages.**
  - Python: `packages/<name>/python/`, with `petpop_core` (paths, schemas, breeds, vocab, the parser, the manifest and
    the prompt compiler) and `petpop_library` (geometry, paint, release packer and loader, kits, artwork). The
    TypeScript side of each sits beside it in `src/`. Imports resolve through `backend/__init__.py` plus `PYTHONPATH`
    (Makefile, gates, Playwright, Docker, pytest). Blender's `run.py` adds the paths itself.
  - `backend/api` is the API contract: pydantic models and one router factory.
  - `backend/core` is the runtime that reads the GenAI profile: settings, profiles, low-fidelity stand-ins,
    `paths.mode()`, `bpy_python()`.
  - The repo is an npm workspace with one lockfile. Packages export TypeScript source, with no build step:
    `@petpop/core` (the generated client and types), `@petpop/scene` (framework-free three.js: release meshes, the
    pattern material, the stamp rasteriser, the kit figure, artwork) and `@petpop/ui-vue` (components and
    `styles.css`). Static files go through `assetUrl()`.
- **API layout.** The meta routes sit at `/api/v1` (`health`, signed `files`, the result page `r/{token}`). The
  rest:
  - The kiosk and app surface is `/api/v1/kiosk/*`: sessions, breeds, `library/{species}/…` (manifest, families,
    parts, patterns, files the manifest lists), compositions (`…/export` answers 202 and is idempotent; it issues the
    ticket), `…/bespoke`, `…/payment`, `quote`, ops.
  - The studio surface is `/api/v1/studio/*`. `spec/parse` is there only, so the kiosk never reaches an LLM.
  - The HitPay webhook (`/api/v1/payments/hitpay/webhook`) and `/sync` sit outside the app contract.
- **One contract.** Every `/api/v1` route is defined once (`backend/api/contract.py`) against an implementation
  protocol. The backend and the mock server both mount it, so their OpenAPI is identical by construction.
  `data/schema/openapi.json` is generated (`make openapi`), and gate-0 checks it for drift.
- **Frames and units.** Everything is in millimetres (1 Blender unit = 1 mm).
  - GLBs follow glTF: Y up, front +Z.
  - The kit frame is the same, with +X the pet's left.
  - Print meshes are Z up, front -Y.
  - Left and right are always the pet's own.
- **Local running.**
  - `make dev` (SQLite, the `var/` folder store, an in-process queue) is the recommended way. It loads only
    `DEV_ENV_KEYS` from `.env` (Studio logins, the staff token, the Tripo key and URL), skips empty values, and a value
    already in the shell wins (`scripts/dev_env.sh`, `scripts/env_pick.py`).
  - `make up` (Docker Compose: Postgres, Redis, MinIO, the arq workers) is production-like. The app image is
    `linux/amd64`, because there is no Linux ARM `bpy` wheel.
  - `scripts/run_job.py` runs one job outside the API on any profile.
  - `.env.example` lists every variable; docs/LOCAL.md has the rest.
- **Queue and bus.**
  - `LocalBus` uses the SQLite `jobs` table as its queue (atomic claim) and `job_events` for WebSockets.
  - `RedisBus` (arq) implements the same interface. `PETPOP_EMBED_WORKER=1` runs the worker inside the API (tests).
  - There are two queues, `kiosk` and `studio`. Job kinds are `pipeline`, `bespoke`, `batch` and `export`. Only the
    studio worker builds GenAI adapters, and importing the worker loads none. A job of the wrong kind for its queue is
    failed, not run.
- **Stages** are `run(job_id, spec, manifest, *, ctx)`. They read only through `ctx.get()` and write through
  `ctx.put()`.
- **Database migrations.** There are none beyond additive nullable columns (`ADDED_COLUMNS` in `backend/api/db.py`),
  because `create_all` never alters a table. Anything else means deleting `var/`. The breeds table is resynced from
  `data/breeds/{species}.json` on every start (added, updated, removed; a composition keeps its breed id as text).
- **Staff accounts** come from config only (`PETPOP_STUDIO_USERS`, else `PETPOP_STUDIO_PASSWORD`). `seed_staff`
  rehashes a configured account whose password changed, and leaves accounts the config does not name alone.
- **Rendering without a GPU** uses Cycles on CPU, because Workbench and EEVEE need EGL. Stage F runs its two Blender
  jobs in parallel bpy processes: the print mesh, and the paint check plus preview.
- **Mock server.** A pet named `Slowpoke`, `Oops` or `Plan B` triggers that script; otherwise `MOCK_SCRIPT` decides.
  The mock texture backend paints the PetSpec colours over the region masks.
- **Fixture pack.** Regenerated by the real mock-profile pipeline with the `fixture` preset (about 30 MB). Each pet
  keeps its `figure_mesh.npz`, so the mock server curates real meshes. The dog proxy release also carries a Labrador
  kit and the shiba bust, so the app's tests design, order and pay for kit figures.
- **Quality presets** (`PETPOP_QUALITY`): `full`, `dev`, `fixture`, `test`. Stage timeouts come from the profile.

## GenAI profiles and providers

- **Profiles.** `GENAI_PROFILE` (default `mock`) names `config/genai/<profile>.yaml`, which is validated by
  `genai-profile.schema.json`. The profile holds:
  - the mode, quality presets and timeouts;
  - endpoints, model ids and adapter backends.

  The worker never names a model or host, and `tests/unit/test_host_agnostic.py` scans it for URLs, hosts and model
  names. A job manifest's `genai` block records:
  - the profile name, version and hash;
  - the host and accelerator;
  - the adapters;
  - every model id with its pins;
  - the quality preset.

  Unvalidated workflows are recorded as `<version>-unvalidated`.
- **Per job.** Studio picks a profile per job or batch ("Run on") from `PETPOP_STUDIO_PROFILES`, always led by the
  default. `GET /studio/profiles` shows a profile with a missing key but does not let you select it. The resolved
  profile, pipeline and quality options are stored on the job at creation, so retries and resumes keep them. The
  studio worker builds one adapter set per profile on first use.
- **Pipelines** are a profile's `paths`. Each path has:
  - a title;
  - `views: none | generate`;
  - `shape`, where `single_view` skips the views;
  - a credit estimate.

  `paths.by_kind` maps job kinds to paths: on the Mac, bespoke jobs take the fast single-view path.
- **Quality options** are a profile's `options`. Each has a default, a credit add-on, and `set`/`unset` request fields
  merged over `shape.params`. Tripo's are HD texture (on, +10), HD geometry (+20) and quad mesh (+5).
- **Providers are manifests.** A vendor's wire format lives in `config/providers/<name>.yaml`, validated by
  `provider-manifest.schema.json` and run by one `ManifestProvider`. The format covers auth, the envelope, upload,
  polling, field names per capability, and licensing. A profile names the manifest and the key's environment variable.
  Swapping to an equivalent API takes a manifest and a profile. The job manifest records which provider manifest
  answered (`genai.models["provider.<name>"]`).
- **Tripo (`tripo`)**, with the key in `TRIPO_API_KEY`:
  - Stage B is text-to-image.
  - Stage C is skipped, or is image-to-multiview on the multiview pipeline.
  - Stage D is image-to-model with its texture. Single view is the default, because it is truest to the concept.
  - Stage F's `transfer` keeps the provider's texture. Provider meshes keep their texture through normalisation: no
    vertex merge, no decimation.
  - A task-creating POST is never retried after an ambiguous failure, so credits are not spent twice.
  - Credits (as of 2026-10-31, 1 credit = $0.01): single view 35, multiview 45, before add-ons.
  - Private generation and commercial use come with the account plan
    (`licence: {private: account, commercial: account}`). This has not yet been verified with a live key.
  - Which side Tripo's multiview calls "left" is to be checked on the first real job.
- **Tripo part segmentation** is an experimental switch, off by default (`segment_model`, 40 credits). Stage E keeps
  `segmented_parts.glb`, and a Tripo part that is at least 60 % one schema part takes that name throughout. Any
  failure keeps our own labels with a note; the job never fails on it. Whether it beats our labelling is still to be
  judged on real jobs.
- **Manual mode (`tripo-manual`).** Tripo Studio credits do not apply to the API, so the operator runs the same
  requests by hand:
  - The `manual` provider writes the request as a task and pauses the job (status `waiting`, not a failure).
  - Studio's Manual inbox takes the output and checks it: the image decodes; the GLB has faces and extent; Draco is
    decoded and meshopt refused.
  - The job then resumes from its stored stages.
  - A request id hashes the capability, body and inputs.
  - Moving to the API is `GENAI_PROFILE=tripo`, nothing else.

## Self-hosted GenAI host (Mac and NVIDIA profiles)

These profiles are kept but not in use while Tripo builds the library. They record what S3 found.

- **Workflows.**
  - Graphs are ComfyUI API format, generated by `scripts/make_comfy_workflows.py`; never hand-edit them.
  - Each graph carries `meta.inputs` (named value to node and input), `meta.outputs`, `meta.optional_nodes` and
    `meta.required`. The image backend sends a workflow only what its `meta.inputs` bind, so the profile alone picks
    the graphs.
  - Model file names are bound from the profile at run time, and workflows refer to `petpop-models/<dest>` (a symlink
    made by `mac/setup.sh`), never to a host path.
- **Pins.**
  - Mac setup is deterministic: tools with hashes in `mac/tools.lock`; Python locks with hashes in `mac/locks/`;
    CPython 3.11 through the pinned uv; no Homebrew. The MPS fork's `install.sh` is not run, because it installs
    unpinned code. `mac/lock.sh` re-locks with a fixed `--exclude-newer`.
  - Model weights are pinned up front from Hugging Face metadata (`scripts/models.py --pin --from-hub` writes
    `models.yaml` and `pipelines/comfy/models.lock.json`). `--fetch` verifies on download.
  - Ollama is pinned by its manifest digest.
  - MinIO is Chainguard's build, pinned by digest, because MinIO stopped publishing community images.
  - The model root is `PETPOP_MODELS`, else `~/petpop-genai/genai.env`, else `~/petpop-models`.
- **Network.** Services listen on localhost only, behind Caddy with a bearer token (`GENAI_TOKEN`) and a Cloudflare
  tunnel. A named tunnel is recommended; the quick tunnel is the fallback.
  - Cloudflare cuts a request off after about 100 s, so the shape server is a job queue: POST answers 202, then the
    client polls. The adapter polls every 3 s, caps each request at 30 s and tolerates 5 failed polls in a row.
  - The ComfyUI client never orphans a prompt. It chooses the `prompt_id` itself, retries with backoff, and dequeues
    or interrupts a prompt it gives up on before retrying.
- **Shape.**
  - Hunyuan3D-2mv full runs through ComfyUI's built-in nodes at octree 256, meshed with `VoxelToMesh` (surface net;
    `VoxelToMeshBasic` emits unwelded cubes). It is the library path: about 20 minutes for the shape, about 30 per pet in all, on an M4 Pro.
  - Turbo collapses body depth and is not used.
  - DINOv2-Large image embeddings are their own service (`EMBED_URL`). For now they are served from the shape
    server's process, to share its single model slot.
  - The Hunyuan3D-2.1 MPS fork (single view, about 6 to 7 minutes) is the fast path and the fallback. It reads only
    the DiT checkpoint and runs offline.
  - hy3dmlx is not used: its loader is not public, and it is slower.
  - Surface-net meshes are always decimated to `max_tris` (`fast-simplification`).
- **Images.**
  - The concept is plain txt2img at 1024 (`01b`). An init image or depth from the proxy made concepts look
    procedural; a white canvas shrank the subject. Style comes from the LoRA, because IP-Adapter overwrote breed
    identity.
  - The prompt says "entire figure in sharp focus … f/16, deep focus", and the negative prompt lists bokeh, depth of
    field and macro (Nishant).
  - Views come from MV-Adapter (`02b`). Its reference is the subject on 0.5 grey, filling 90 % of the frame (as its
    own preprocessing does); a white reference gave under-rotated sides. Its VAE slicing is off for diffusers 0.42.
    Azimuth 90 is the pet's left.
  - Per-view SDXL and a three-quarter concept were both tried and rejected.
  - Matting uses BiRefNet through ComfyUI core (`05_matte_birefnet`, MIT licence), not RMBG-2.0, which is
    non-commercial.
- **View scores** are measured after matting:
  - A left/right similarity gap above about 0.15 flags a view set for review and never rejects it.
  - Front/back similarity above about 0.82 flags a copied front.
  - Subject fill is reliable only on smooth backdrops.
  - Mirrored-silhouette IoU was dropped.
  - Fixed "golden" seeds do not carry across prompts; best-of-N with a score is the plan.
- **Open:**
  - the Stage D IoU gate of 0.85 (one good pet scored 0.857);
  - prompting concepts to show the tail;
  - keeping whiskers out of cat concepts (they mesh as unprintable strands).
- **Texture by projection** is the default on self-hosted profiles. Hunyuan3D-Paint is allowed only on
  `nvidia-24gb`.
- **Compose.** `infra/docker-compose.yml` serves every profile, and `infra/docker-compose.nvidia.yml` adds ComfyUI,
  Ollama and the GPU reservation. An optional `build_ca` secret covers builds behind TLS inspection.

## Pipeline stages E and F

- **Stage E segments; it moves no vertex.**
  1. It welds the seam-split vertices.
  2. It fits the morphed template: similarity ICP, an RBF landmark pull, rigid ears and tail, then a 70 %
     nearest-point pull.
  3. It transfers part labels and pattern regions by nearest point.
  4. Eyes and nose win where their weight is at least 0.5, and each part keeps its largest piece.
  5. `segmentation_valid` checks that every part is present, the left parts are on +X, and the landmarks lie inside
     their parts.

  An imperfect labelling still ships the generated mesh. Only a total failure ships the template (fallback name
  `unwrapped`). A mesh without UVs gets Smart UV Project. Stage E writes `figure_mesh.npz`, `provider_albedo.png` and
  `template_fit.npy`, and every mesh has a content-hash `mesh_id`.
- **The template meshes stay** as the reference for the schema, the Build preview, the control renders and the
  parametric fallback.
  - Their morphs are weighted -1 to 1 and clamped.
  - The cat has 12 morphs: `brachy`, `ear_drop`, `tail_curl` and `leg_len` are dropped and `ear_tuft` is added; this
    is to be confirmed when the hand-made cat mesh exists.
  - The PetSpec's closed sets live in `vocab.json`.
- **Stage F works in the figurine's own UVs** (transfer, projection, flat or Hunyuan3D-Paint) and writes `parts.png`.
  - The print mesh is made by voxel remesh, the socket cut by exact booleans, then decimation, cleaning and a trimesh
    repair.
  - Accessories are at least 1.5 mm thick.
  - A generated mesh keeps the accessories the generator drew; only the template gets library accessories.
- **Bespoke ("Make it unique").** With `KIOSK_BESPOKE=1`, a composition is sent to the studio queue as a bespoke
  job. `to_spec` turns it into the starting PetSpec, and there is one per session. Optional contact details are purged
  with the free text after 7 days. The studio returns the result through the sync.
- **Export without AI.** A library order is a `kind=export` job on the kiosk queue, and the kiosk worker builds no
  adapter, so orders work with the GenAI host unreachable. It composes the design, paints it with
  `petpop_library.paint` or `kit_figure`, and runs the print half of Stage F (`stage_f.finish_export`, shared with the
  pipeline). The bundle and `composition.json` go to `fulfilment/<ticket>_<job>/`. The manifest's `source` names the
  composition and release, and its `genai` block says "none (library export)". The ops panel lists the last 20
  orders and can reprint one.

## Library and releases

- **The order is the composition.** A composition JSON is the order record and the only input to an export. Versions:
  - 2.0: a whole mesh, with family, parts, layers and stamps;
  - 3.0: a figure of part kits;
  - 3.1: adds `form: "figure" | "bust"`.
- **A release** is a tar of `manifest.json`, `manifest.sig` and every listed file with its sha256.
  - The signature is HMAC-SHA256 with `PETPOP_RELEASE_KEY`. Unset, a published dev key is used; the committed proxy
    releases are signed with it, and a production kiosk sets its own key. HMAC keeps the PoC free of dependencies, and
    Studio and the kiosk have one operator.
  - Bundles that `make_proxy_library.py` rebuilds are byte-identical.
- **Loading.**
  - At start the API installs, oldest first, every bundle in `PETPOP_RELEASE_INBOX` newer than the active one, then
    checks again every 30 s. Fresh installs also load the proxy releases unless `PETPOP_SEED_PROXY_LIBRARY=0`.
  - The switch is an `os.replace` of the `ACTIVE` pointer, and the last two releases are kept so an order in flight
    still exports.
  - A release for another segmentation schema is refused.
  - The kiosk reads only its installed bundles, never Studio's tables.
- **Release contents by version.**
  - 2.0: `meshes/<mesh_id>/`.
  - 3.0: `kits` (the latest committed kit per breed, parts packed by content as `parts/<sha256>.glb`) and `masks`.
  - 3.2: `maps/<uv_layout>.json` and the artwork catalogue inline.
  - 3.3: a `thumbnail` per kit, named by content.

  Older bundles stay valid. Releases leave the parts' OBJ originals out.
- **Whole-figure library**, kept for breeds without a kit:
  - A release lists meshes. Families and part variants (region deltas) name their `mesh_id`, and variants exist only
    within one mesh. Breeds that share a mesh are listed on it, and the kiosk says "Same figure shape as …".
  - Studio files each finished batch figurine as its own mesh, plus one family for its breed. QC: the generated mesh
    shipped, `segmentation_valid`, a watertight print, walls above the minimum.
  - A textured mesh is the base layer, tinted per channel by base colour / `coat_hex`.
  - Delta extraction inverts composition exactly (`part_r = D·w_r / max(1, Σw)`, family = the rest). QC metrics:
    symmetry, boundary strain, new self-intersections. Auto-reject thresholds: symmetry over 3.0 mm (tails exempt),
    strain over 2.0, any new intersection. A curator can override.
  - Pattern masks are rank-normalised fields (0 to 250), so coverage c covers a share c of the region, with
    thresholds `coverage·250`.
  - Stamps are stored in base-mesh space, rasterised per triangle and grown 2 texels into the padding, so they cross
    seams cleanly. Limits: 400 stamps, 10 layers, spot sizes 3, 5 and 8 mm, a 1.5 mm brush. Symmetry writes the mirror
    stamp explicitly.
  - Compositing order: base, layers, stamps, nose, eyes, with `floor(x + 0.5)` quantisation. The TypeScript and Python
    painters are byte-identical (golden test, gate 7).
- **Studio library.**
  - Items are keyed by id, version and species. Their status runs draft, then accepted or rejected, then published,
    then superseded. Editing a published item drafts its next version.
  - Roles rank operator < curator < admin. Operators run jobs and batches; curators review and publish; admins pack
    releases.
  - A batch is one job per breed × variant × seed (at most 60), each running the full pipeline.
  - Packing writes the bundle atomically into the kiosk inbox.

## Part kits

- **Kit structure (Nishant).**
  - The torso has six attachment points (head, four legs, tail). Each point is a position, an axis out of the torso
    and a twist. Every other part has a pivot, an axis into the part and a twist.
  - Legs turn about the socket axis to one of three twists, 120 degrees apart. The head turns freely within limits.
    The tail is fixed.
  - Legs are authored as the pet's left and mirrored for the right.
  - The torso never tilts, so a figure is as tall sitting as standing.
  - Kits are versioned documents (`data/schema/part_kit.schema.json`). The geometry is `petpop_library.parts`, with a
    TypeScript twin, golden-tested. docs/PARTS.md is the guide.
- **Shared torsos, legs and tails; a head per breed (Nishant).**
  - Shared parts carry breed id `shared` (`shared__<kind>__<variant>.glb`) and are named by the breed database's part
    types. Each breed brings its own head (`<breed>__head[__<variant>].glb`) and its default texture.
  - A breed stretches each shared part per axis: its size guess, clamped to 0.4 to 2.5. Joints and sockets stretch
    with the part.
  - Only torsos have socket offsets. Legs and tails keep only their stretch.
- **Per-breed parts file.** `data/breeds/<species>_breed_parts.json` lists, per breed and kind, the offered variants
  and the default; per variant its stretch; per torso its named presets (the customer's shapes); the sitting variant;
  and the default texture. Studio seeds kits from it, and `scripts/make_breed_parts.py` never overwrites an entry.
  - A torso preset has its own stretch, plus socket offsets per slot (a translation, and Euler rotation Rz Ry Rx).
    The offsets mirror with their slots.
  - Customers choose variants from their own breed only (Nishant).
- **Size guesses.** Parts are generated one at a time, each at its own scale. `petpop_library/part_sizes.py` turns the
  breed database's proportions into millimetres per part (`data/breeds/dog_part_sizes.json`, written by
  `scripts/guess_part_sizes.py` and checked current by a test).
  - Small breeds get proportionally bigger heads, as designer toys do.
  - Every breed is 90 mm tall, or 120 mm nose to tail if that comes first (a placeholder).
  - An upload or a draft fits each part's longest side to its guess, guesses its joints from the shape, and stands the
    figure on the floor.
- **Drafts.** The draft script runs Studio's own part library on a throwaway database, so a draft guesses exactly
  what an upload would. `fore_leg` and `hind_leg_sitting` are accepted as names.
- **Upload formats.**
  - A part may be an OBJ with its MTL and textures (quads and n-gons are welcome). It is converted to a triangulated
    GLB for Studio, the app and the CPU print.
  - The original is kept as `<key>.obj.zip` with its fit matrix (the part's `source`), and Blender's
    `scripts/compose_parts.py` composes from it with the quads as authored.
  - In the GLB each position-and-UV pair is its own vertex. Merging by position alone bridged the texture across the
    UV seam (a dark zigzag down the back of every head).
  - Derived GLBs keep only the base colour, with constant metallic and roughness of 0.9 (Nishant). The supplied maps
    stay in the `.obj.zip` masters.
- **Scope.** A breed with no torso, legs or tail commits as a head-only kit (`scope: "head"`), and otherwise as a full
  kit. Scope is derived, never typed. No proxy body is ever substituted, and a release needs every non-mixed breed's
  kit to be clean and committed.
- **Busts.** A bust design is a composition 3.1 with `form: "bust"`: the head variant and its texture, nothing else.
  The print stands the head upright on the base disc, scaled to `bust_height_mm` (`config/mandrel.json`, 60 mm) and
  sunk 2 mm into the disc. A bust has its own price line (`bust`).
- **Texture templates.**
  - Each breed's head has its own template (`<species>-<breed>-head-<n>`), shared by its head variants. Torso, legs and
    tail have one template per kind, shared across breeds.
  - Masks are greyscale PNGs in a template's UVs (`<uv_layout>__<name>.png`, 64 to 4096 px). A head template also has
    its vector map (`<uv_layout>__map.json`, table `part_maps`).
  - Colour A covers every part. A mask paints in its own colour if the texture's `colours` names it; otherwise in B,
    and `<name>_c` paints in C.
  - Uploading or deleting a mask marks every kit of the species as changed.
- **Painting on screen and in print.** Both paint the same way, byte for byte (gate 7). Each part is a tile in one
  atlas, inset by a 4 px gutter. Masks are sampled bilinearly at texel centres in float64. Stamps use each part's own
  UVs.
  - Tiles are 2048 px on screen and in the print (`kitFigure.ts` TILE, `kit_figure.PRINT_TILE`), because 1024 still
    looked pixellated. A 2048 tile repaints in about 185 ms.
  - Up to 24 painted textures are kept.
  - Textures filter anisotropically, and the view renders at up to 2× the CSS pixels.
  - Artworks are drawn at the tile's own size (2040 in the print, 128 in gate 7), never resampled.
  - A part's own GLB texture is for Studio's preview only.
- **What a release can draw.** An artwork the release can draw (its template's map holds it, or the catalogue does)
  is drawn at the texture's size for it, or at its default. Anything else is painted from its mask file
  (`Release.artwork_mask`, `kitFigure.ts` `markingMask`). A kit's default texture has no catalogue artwork switched
  on, and each artwork's colour is its `default_colour`, always a master colour.
- **Figures of parts.** Each stamp belongs to one slot, in that part's own frame, so it moves with the part. A stamp
  stops at the joint seam. Extras use whole-figure sockets placed from landmarks estimated from the kit. Bespoke jobs
  start from composition 3.0 too.
- **Thumbnails.** A release carries one thumbnail per kit: the default design, painted as the print is and rendered
  in Python (`petpop_library.thumbnails`: z-buffer, three-quarter view, 256 px, transparent). It needs no browser or
  Blender. Studio caches each by a hash of everything it is drawn from.

## Customer app and kiosk

- **One app, two modes (Nishant).** `apps/customer` is Vue 3 (Vite, Pinia, Tailwind, plain three.js), responsive from
  phone to desktop.
  - `kiosk` mode: fullscreen touch, idle wipe, on-screen keyboard, five-tap staff panel, no accounts.
  - `app` mode: native inputs and normal navigation.
  - Capacitor packages it: `npm run bundle:native` makes `dist-native` (about 7 MB), with an absolute asset base and
    `VITE_API_ORIGIN`.
  - Flutter was rejected: pre-1.0, and it would mean rewriting the shader and the byte-exact rasteriser.
- **Tests.** Every screen has a Storybook story and a Playwright test. Playwright runs on kiosk (540×960), phone,
  tablet and desktop projects.
- **Themes.** Storybook has three themes (`candy`, `studio`, `toybox`). The kiosk ships `candy` until a touch review
  picks one.
- **Behaviour.**
  - The kiosk never calls an LLM or GenAI.
  - `?idle=&countdown=` overrides the idle policy (90 s plus 15 s).
  - The attract loop uses bundled figurines.
  - A screen on its way out takes no pointer events.
  - In standalone mode (`VITE_MOCK=1`), a small TypeScript matcher stands in for the parser.
- **Breed grid.** All tiles are the same: a fixed-height picture, with the name clamped to two lines. Each breed has a
  `short_label` that fits the narrowest tile (about 12 characters a line). Search matches the label, the short label
  or the id. Screen readers and every other screen use the full label.
- **Design screen.** A live preview sits over four tabs:
  - Shape: torso variant × preset, legs, tail, head, poses.
  - Markings: coat colours, the markings the breed has masks for, artworks with a size slider each, eyes and nose.
  - Paint: spots, brush, mirror, undo.
  - Extras: accessories.

  A coverage or size change repaints only what changed.
- **Fur colours** are the 24 masters (see Coat), shown in rows of eight, or rows of four on phones. A saved design
  keeps the hex it was saved with.
- **Pricing.** `config/pricing.json` holds placeholder prices until Nishant sets them; `PETPOP_PRICE_SGD` overrides
  the figurine.
  - Lines: the figurine or a bust, each extra by kind (`*` matches any), and options by rule: hand-painted spots,
    markings beyond 10, a non-standard torso shape, a pose outside the free list.
  - A coat's own layers never add to the price. A line priced 0.00 is left out.
  - `POST /kiosk/quote` prices a design unsaved. Orders and payments use the order's own quote. Both servers and
    standalone mode read the same file.
- **Payment (Nishant).** HitPay, because PayNow is required in Singapore and HitPay's PayNow fee is the lowest; cards
  go through HitPay's hosted checkout. In-app purchase does not apply to a physical product.
  - `PETPOP_PAYMENTS` is `off` (pay at the counter), `fake` (tests) or `hitpay`.
  - A signed webhook (`Hitpay-Signature`) marks a payment paid. `GET …/payment` refreshes as a fallback.
  - The export starts when the order is placed. The result link appears once the order is paid.
- **Accounts.**
  - Sign-in is passwordless: a 6-digit code by email or phone (10 minutes, 5 tries, rate-limited, stored hashed), or
    Apple or Google id tokens, verified.
  - Email and phone are stored only once verified, and are unique. Merges and lockouts are refused (409).
  - Client plugins: `@capgo/capacitor-social-login` and `@capacitor-firebase/messaging`.
  - Sessions are hashed bearer tokens (90 days). Account deletion is in-app, as the App Store requires.
  - A guest gives an email or phone for notifications and may create an account with it.
  - A kiosk forgets a sign-in when its session ends.
- **Notifications.** Push goes through FCM. Email (SES) or SMS (SNS) is sent only when push did not reach the
  customer; SMS is the dearest. SES and SNS ship as `log` until Nishant enables them. Events: order confirmed, ready to
  collect (a staff button), one-off ready. Dev servers return codes in the response for tests.

## Studio

- **Layout.** Studio is a Vue app for desktop and tablet, locked to app mode (`VITE_MODE_LOCK=app`).
  - Generate (the batch builder and the one-off path), Review, Library, Releases, the Manual inbox, and the rigging
    workbench.
  - "Fix in Blender" is a documented round-trip, not a tool.
- **Auth.** Local accounts (scrypt), with an HMAC bearer token for 12 hours. The WebSocket token goes in the `token`
  query parameter. The kiosk's staff panel uses the LAN PIN (`PETPOP_STAFF_TOKEN`).
- **The mock server curates for real.** It runs the backend's `StudioLibrary` on a private database, so both servers
  pass the same contract tests.
- **Rigging workbench.**
  - It guesses joints first, then lets the curator move pivots, sockets and axes, with symmetry on by default.
  - The breed's default texture is edited there: colours A, B and C, the pattern, up to 20 markings.
  - Edits apply locally at once and are saved one at a time from the latest copy, so quick edits never undo each
    other. Typed fields keep what is typed until it is committed.
- **Bust mode.** A head-only kit opens painted as the kiosk paints it. It shows each region mask and lets you replace,
  add or remove it, shows each artwork's colour, and can "Show" an artwork on the bust without switching it on.
  Joints, variants and poses are hidden.

## Deployment

- **The hosted backend is this backend, deployed (Nishant).** One codebase means one contract, one export path and
  one set of gates. It runs on AWS: Singapore region, EC2 on x86 (no ARM `bpy` wheel), Compose, CloudFront. The GenAI
  stages run on Tripo, so the host needs no GPU.
- **Roles.** `PETPOP_DEPLOY` is one of:
  - `cloud`: the customer app, `/kiosk`, and the export worker;
  - `studio`: Studio, `/studio`, and the studio worker, in the shop;
  - `all`.

  A route of the other role answers 404. `make up` starts the matching Compose profiles (`scripts/compose.sh`: `worker-studio`, `worker-kiosk`; the GPU
  reservation is on `worker-studio`). Postgres and MinIO start only when `DATABASE_URL` and `S3_ENDPOINT` point
  nowhere else. Caddy provides TLS when `PETPOP_TLS_DOMAIN` is set.
- **Shop to cloud.** The shop only calls out, by polling every 15 s with `PETPOP_SYNC_TOKEN`:
  - it pushes releases;
  - it pulls bespoke requests and returns their files;
  - it pulls finished print bundles.

  The `/sync` routes are a protocol between two copies of this backend, so they are not in `openapi.json`. docs/DEPLOY.md is the runbook.
- **Still open (Nishant):**
  - whether app orders are delivered or collected;
  - the price.

## Breeds and prompts

- **One breed list.** `data/breeds/dog.json` lists every breed in the parts database, in its order, with its id,
  label, `short_label`, hint and preset. It covers 58 of Singapore's 62 HDB-approved breeds
  (`data/breeds/sg_hdb_approved_dogs.json`, `scripts/hdb_coverage.py`).
  - The Welsh Terrier, Small Spitz, Volpino and Chinese Imperial Chin are left as resized relatives (Nishant).
  - The Chinese Temple Dog is listed as Fu Quan (`fu_quan`).
  - The parser takes every word of a breed's name as an alias, folds accents, and knows the HDB list's names.
- **Two part styles (Nishant).**
  - Anatomical (`dog_breeds_anatomical.json`, the default variant). Heads follow Nishant's Cane Corso: a few smooth,
    rotund triangular forms; one sentence on what makes the breed recognisable; no counts and no colours, because the
    texture paints them.
  - Sculpted pebble (`dog_pebbles_sculpted.json`, the `pebbles` variant): one sculpted pebble with softly scalloped
    folds.
  - Both are derived from `dog_pebbles_simple.json`. Per-breed head sentences and forms (`forms.ears`, `extras`) live in
    `dog_head_notes.json`.
  - Hair is always one smooth form with a direction, never strands. Skin folds are left out except on the breeds they
    define.
  - Whether customers choose a style is undecided.

## Dog-head pipeline (steps 01 to 08)

Scripts `scripts/heads/NN_name.py` each write to `var/imports/dog-heads/NN-name/`. `scripts/heads/steps.py` lists the
steps, and `run.py` runs them and reports status from file times. Heads are quad meshes: speak and measure in faces.
Every head is symmetric about X = 0. Try any new step on one head under a memory watchdog before a full run: an
unbounded walk once crashed the Mac.

- **01 to 03: import and orient.** `scripts/heads/import_dog_heads.py` (steps 01 to 03) audits the supplied `<breed>__head.zip` files, which
  are never modified. An in-memory copy repairs Tripo's texture aliases. Orientation exceptions are explicit in
  `data/breeds/dog_head_import.json`: a yaw about +Y, then a roll about +Z. Imports are dry runs by default and
  cannot replace edited or committed parts.
- **04: condition** (`scripts/heads/condition_dog_heads.py`, `pipelines/blender/repair_head_mesh.py`).
  - *Symmetry.* The head is cut on the plane and mirrored, and the seam is conditioned only where the mirror adds
    crease beyond the original (Symmetric Tolerance 2 to 5 degrees). The verdict is local, length-weighted, with at
    most 5 % over. Cut faces are repaired into quads, keeping the seam one edge line on the plane. A head can be
    accepted by eye under `conditioning` in the import file (the Fu Quan).
  - *Repair:* "a fault in the mesh is fixed, not worked around" (Nishant). In order:
    1. Cracks are cut out, welded within 0.06 mm and filled.
    2. Passages right through the head (the toy fox terrier's eye sockets) are plugged.
    3. Every other tunnel is cut out by a band round its loop, and the opening is zipped shut, a hole tried before a
       bridge. A cut that adds crossings or degenerate faces is refused.
    4. Doublets are dissolved.
    5. A final tidy moves vertices only: smoothing crossing and folded faces, relaxing degenerate ones, at most
       0.5 mm.

    Every head is genus 0, closed and exactly mirrored. A vertex moved by hand keeps the hand's position through any
    repair. `repair.json` maps faces and vertices (`face_from`,
    `vertex_from`, `moved_from`, `head_sha`), so step 05 follows with `--follow-repair`.
  - `scripts/heads/check_meshes.py` audits the conditioned heads.
  - Only the colour map (`map_Kd`) is kept from step 04 on.
  - 2026-12-08: the filed heads were lost outside the pipeline and rebuilt from step 05, so the earlier repair history
    is gone. Never delete `03-oriented/` or `artefacts/parts`.
- **05: face regions.** Regions: eyes, nose, brows, muzzle, ears, crest, face. They refine the schema's head parts
  for authoring and are not a schema change.
  - *Rules from shape* (`pipelines/blender/head_face_regions.py`):
    - the eyes are the best forward bowl with a nose pad below;
    - the nose is a convex midline pad;
    - the muzzle grows by watershed at 0.05 S to the snout's crease;
    - ears follow the breed's ear profile (`scripts/heads/ear_profiles.py`: carriage, size, coat), corrected per
      breed under `face_regions`. There is a rule each for erect, semi-erect, rose and folded ears; for drop ears, the
      sheet rule or `ear_rule: lobe` with an optional `ear_lead`.
    - Borders are straightened along edge loops, unless that loses more than `max_loss` of a region.
  - *Output.* The grouped OBJ keeps every vertex, UV and face of step 04's OBJ and gathers the faces into one block
    per region, so Blender's "Split by Group" gives one object per region. `regions.json` maps each face back
    (`source_face`).
  - *Segmenter views.* `scripts/heads/head_views.py` renders 16 views per head (8 in a ring, 4 above, 4 below) and
    records the face each pixel shows by ray cast. Masks are taken back to faces as the mean over pixels.
  - *Segmenter.* `scripts/heads/face_segmenter.py` is our own U-Net, trained from scratch on shape alone (`--colour
    none`). It runs on the GenAI host's torch and is not in the project. Its votes (`--votes`) are watershed markers;
    the rules keep the eyes and nose (`vote_keep`). Hand-labelled heads weigh 4× and pick the best epoch.
  - *Hand edits win* (Nishant). A head painted in Blender (`--paint` / `--take-paint`, vertex colours by region) or
    edited (`--take-edit`) is kept in `edits/` and taken in again on every run. Shape fixes keep vertex and face
    identity and are re-mirrored, and normals are recomputed, never copied. Hand heads are the source of every later
    step; the segmenter's value is for future heads. When the edits are done: retrain and vote in a shadow run
    (cross-validated, `--folds 5`, `--ignore-edits --out`), and score against the hand labels.
  - *Rules every head keeps* (`rule_breaks`): exactly one muzzle patch and one nose patch; at most one crest; exactly
    two eyes, two brows and two ears, one each side, none across the midline. A hand edit that breaks a rule is
    refused before anything is written.
  - *Eyes are circles.* Each eye is the largest circle inside its painted silhouette, seen along its axis, snapped
    down to one of three radii as a share of head height: small 0.043, medium 0.058, large 0.078. The two eyes are one
    mirrored circle, ringed by face. The circle is kept in `regions.json` as `eye_circle`. A first run snapped the
    silhouette's area radius to the nearest size, and Nishant found the eyes oversized.
- **06: unwrap** (`pipelines/blender/unwrap_head.py`).
  - One island, with a seam down the back of the head behind the rearmost frontal plane and the ears attached
    (`--ears attached`, Nishant). Continuous artwork across face and ears matters more than the lower stretch that
    rim seams give.
  - Minimum Stretch runs 100 iterations, then `untangle_uv` unfolds every flipped triangle in the UVs alone.
  - The colour is an Emission bake of `map_Kd`, a faithful copy. De-lighting was tried and rejected by Nishant; do
    not reintroduce it.
  - `--labels-only` carries new labels without unwrapping again.
- **07: vector map** (`07_vector_map.py`, `vector_maps.py`, `uv_remap.py`). Every breed gets its own map; shared UV
  templates and a border-collie topology template were tried and dropped, because they squeezed or failed heads.
  - *Frame:* symmetry axis at x = 0; the eye centres on y = 0; island of unit area; the island a superellipse with
    separate heights above and below.
  - *Regions:* each a closed spline on a fixed node count: ears 24, eyes 8, brows 12, muzzle 20, nose 6, crest 40;
    island 64.
  - The structure is fixed (Nishant): counts never change. A border further from its spline than `vector_maps.LIMITS`
    is kept and listed as `loose`; only the rim's bend fails a head.
  - Node 0 of a paired region is anatomical (the eye's inner corner, the brow's inner end, the ear base's corner
    nearest the eye). Landmarks are measured, not nodes: `ears_tip` (a drop ear's lowest point, otherwise the point
    farthest from the base), and the muzzle's `nose_level` and `widest`.
  - UVs are remapped onto the map (ordered nearest points, then progressive SLIM, never flipping). CHOLMOD is used
    where installed, SuperLU otherwise.
- **Artwork** (`data/artwork/`, `petpop_library/artwork.py`, `packages/scene/src/artwork.ts`). An artwork is a
  colouring option for one region (`colours`: brows, ears, ear_tips, eye_patches, muzzle, crest, or the blaze on the
  face), placed by anchors on the map's nodes and landmarks.
  - There are no free marks.
  - A feature on a region the breed lacks fails that breed unless it is optional.
  - Sizes run 0 to 1 (`{"min","max"}`, `size.default`).
  - Python and TypeScript draw byte-identically: only + - * / and sqrt, the same order, splines solved by hand, a 4×4
    scanline fill. `fixtures/artwork/parity.json` (`scripts/make_artwork_parity.py`) checks both.
  - Check artwork in 3D, not only in UV.
- **Coat** (`scripts/heads/vector_coat.py`). Each texture is vectorised into colour A plus up to three layers
  (`coat_b` to `coat_d`), traced as the simplest periodic splines within a texel at 512.
  - Round spots become six-node circles, and mirrored pieces are written as exact mirrors.
  - Shading is removed first: log luminance is fitted to the head's shape (depth, occlusion, normal) within each
    colour and divided out, then Retinex, k-means and merges. The fit can be turned off per breed (`unshade: 0`).
  - A piece lying two thirds or more on a region becomes the breed's own artwork for that region (`own_<region>`).
    That region's catalogue artworks are then withheld, and step 08 redraws brows, crest and muzzle in the released
    map as the patch (the muzzle only inside its old outline, holding the nose). Ears, eyes and nose are never redrawn.
  - Per-breed review settings are in `data/coat/tuning.json`: `masters`, `below`, `regions`, `soft_de`, `same_de`,
    `fleck_dl` and others.
  - *Palette:* 24 masters in three rows of eight, light to dark: neutrals, golds and creams, reds and browns
    (`data/coat/palette.json`, Nishant). Colours snap by CIEDE2000, because Lab distance confuses saturation with hue.
    Marigold is `kiosk_only`. The PetSpec colour names are these 24 (vocab 1.1).
- **08: kit** (`scripts/heads/kit_heads.py`). Each step 07 head becomes its breed's kit head (template
  `dog-<breed>-head-1`). It uploads:
  - the vector map, holding the coat layers, the `eye` (traced from the circle, 32 points) and the `nose` (traced from
    its faces, the fewest nodes within 4 texels at 4096) as artworks;
  - a mask per artwork at the default size, for Studio and anywhere no map has shipped.

  If the eye's or nose's drawing differs from its traced mask by more than 5 % of the area, the head keeps the mask
  (`kit.json` says which). A redrawn region that fails a test keeps its outline (`kit.json` `regions` says why).
  `--apply` writes to the library. `--replace-committed` replaces a committed kit's head, but never one edited by hand
  in Studio. `--reupload-heads` re-uploads even when unchanged.

## Gates

- On the mock profile, gates 3 to 6 and 8's yield print "SKIPPED (needs a GenAI host)" and never PASSED.
- **Gate 1** is the Playwright walkthrough on every project and on the native bundle.
- **Gate 7** runs on mock, with the real backend's Blender export and the Mac profile pointed at an unreachable host.
  It times a coverage change, not frame rate, because CI renders with software GL. It bakes every slot's tile in the
  browser and compares it byte for byte with the export's.
- **Gate 8** (mock): the curation tests, Contract 1, the Studio library contract on both servers, and a clean kiosk
  loading only a new release. Yield needs 15 published meshes from 20 figurines.
- **Gate 9:** coverage of the published releases (each breed by a kit, with masks for its default markings), the paid
  walkthrough within 3 minutes, and recognisability from a recorded rating (`scripts/recognisability.py`). Coverage
  and recognisability print SKIPPED until the data exists.
