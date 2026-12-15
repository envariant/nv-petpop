# Decisions

Choices made where BRIEF.md is silent or ambiguous. Newest at the bottom.

1. **Branch.** The cloud session is pinned to branch `claude/serene-darwin-imby77`; it plays the role CLAUDE.md gives `poc`. Each milestone is also pushed as a snapshot branch `milestone/mN` with a PR against `main`, so every milestone gets its own PR while work continues.
2. **Proxy base meshes moved into S0.** The fixture pack (S0) and the Build-screen preview (S1) both need the base meshes, so `scripts/make_proxy_base.py` and `scripts/check_base_mesh.py` are built first.
3. **Python layout.** One project venv (`.venv`, Python 3.12) for API, worker, mock server and tests. Blender scripts run as subprocesses under the bpy interpreter (`PETPOP_BPY_PYTHON`, default `/opt/bpy/bin/python`, Python 3.11 + `bpy` 5.0), mirroring the production "Blender via subprocess" design. Shared contract models and the rule-based parser live in `backend/core/` and are imported by the mock server.
4. **Rendering engine.** Workbench and EEVEE need EGL/GPU and crash headless; all mock renders use Cycles on CPU at low samples.
5. **PetSpec enumerations.** Closed sets chosen where Section 3 lists none: body.size tiny/small/medium/large, build slim/standard/stocky, a 12-name coat palette (custom hex maps to the nearest name), 12 patterns (the Build screen shows the 8 that fit the species), markings white_blaze/white_socks/white_chest/dark_mask/points, 6 eye colours, 5 nose colours. `overrides` only allows `ears.asymmetry`. `ears.tufted` (cat) drives the `ear_tuft` morph.
6. **Cat morph list (spec gap).** Section 10 says "cat: 12, no brachy split, add ear_tuft", which does not add up from 15. Chosen: drop `brachy`, `ear_drop`, `tail_curl`, `leg_len`, add `ear_tuft` (12). `vocab.species_substitutes` maps the dropped dog targets onto cat ones. To confirm with whoever builds the hand-made cat mesh.
7. **Morph weights** range -1..1 with 0 = the base mesh; slot contributions are summed and clamped. `ears.asymmetry` is prompt-only in the PoC (no per-side morph exists in Section 10).
8. **Units.** Base meshes, wraps and print meshes are in millimetres (1 Blender unit = 1 mm), 90 mm tall; GLBs keep those units and the viewers fit the camera to the bounds.
9. **Region masks.** Pattern and marking regions are baked once per base mesh into two UV-space RGBA masks (`mask_a.png`, `mask_b.png`). The preview shader, the mock renders and the albedo bake read the same masks, so swatches, preview and output agree.
10. **One contract router.** `backend/core/contract.py` defines every `/api/v1` route once against an implementation protocol; the mock server and the backend mount it, so their OpenAPI is identical by construction and `data/schema/openapi.json` is generated from it (`make openapi`), with a drift check in gate-0.
11. **Mock script selection.** The mock server picks a script by pet name (`Slowpoke`, `Oops`, `Plan B`), otherwise `MOCK_SCRIPT` (default `normal`), so every kiosk state is reachable from the touchscreen with no headers.
12. **Fixture pack v1** is produced by the numpy/trimesh stand-in (`make_fixtures.py --lowfi`, `fidelity: low`); S2 regenerates it from the real mock-mode pipeline. About 32 MB.
13. **GPU gates.** Gates 3 to 5 exit 0 after printing `gate-N: SKIPPED (needs GPU)` in mock mode and never print PASSED; gate-6 likewise skips (needs the kiosk screen and GPU).
14. **MSW parser.** Standalone mode (`VITE_MOCK=1`) uses a small TypeScript synonym matcher over `vocab.json` instead of the Python rule parser; it is only for demos without a backend.
15. **Visual directions.** Three Storybook themes over the same components, selected with the toolbar (kiosk: `?theme=`): `candy` (default: warm paper, orange dog / violet cat accents, 36 px radius), `studio` (neutral greys, tight radius, product-shop feel) and `toybox` (dark indigo, saturated yellow/teal, chunky shadows). The kiosk ships `candy` until the touch review picks one.
16. **Build layout.** Portrait 1080x1920: selectors scroll in a left column, the live preview is a fixed 400 px column on the right, labelled "Preview". The preview albedo is painted on a 256 px canvas from the UV region masks (same rules as the bake) and the morph weights come from a TypeScript port of `morph_weights`; both update in well under 100 ms.
17. **Kiosk frame.** The SPA renders a fixed 1080x1920 canvas scaled to the window; R3F canvases measure with `offsetSize` so the CSS scale does not shrink the drawing buffer. Tests run at 540x960 with touch enabled.
18. **Idle policy overrides.** `?idle=&countdown=` (seconds) override the session's idle policy for tests and demos; production uses the API's 90 s + 15 s.
19. **Attract loop content** comes from the bundled fixture pack (the first six pets), so the attract screen works with no API call; S5 can swap in real demo figurines.
20. **Fixture GLBs are Y-up** (glTF convention, front +Z), matching the Blender exporter; print meshes stay Z-up in millimetres.
21. **make dev queue and events.** The brief pairs "two Python processes" with "in-process asyncio queue + fakeredis", which cannot span processes. `LocalBus` uses the SQLite `jobs` table as the queue (atomic claim of the oldest queued row, one running job at a time) and a `job_events` table that the API tails for WebSockets. `RedisBus` (arq + Redis lists) implements the same interface for the GPU host. `PETPOP_EMBED_WORKER=1` runs the worker thread inside the API process (tests, smoke runs).
22. **Stage signature.** Stages are `run(job_id, spec, manifest, *, ctx)`: the brief's `(job_id, spec, manifest)` plus a keyword-only context carrying the store, adapters, progress callback and settings. Stages read inputs only through `ctx.get()` (the artefact store) and write through `ctx.put()`.
23. **Quality profiles.** `PETPOP_PROFILE` = `full` (brief values: 1024/768 px, 2048 albedo, 0.15 mm voxels, 250 k tris), `dev` (default in mock mode, ~45 s per job on 4 CPU cores), `fixture` (fixture pack, ~3 MB per pet) and `test` (contract, pipeline and regression tests). Mock-mode stage timeouts are the brief's times 6 because Blender runs on CPU.
24. **Mock texture source.** In mock mode the views are renders of the same flat colours, so the mock texture backend paints the PetSpec colours over the region masks in the fixed UV layout instead of projecting the views. Per-region colour correction toward the PetSpec hex values runs on generated textures (real mode).
25. **Wrap details.** Coarse fit = ICP (similarity) + landmark pull propagated with an RBF (the Surface Deform role); fine fit = shrinkwrap by projection along normals (both directions, 3 mm limit) on the body shell only, three passes of rising strength. Ears and tail keep their morph shape with a rigid fit (Section 14 mitigation). Validation is relative to the morphed template (the wrap must not add self-intersections). Multires is not used on the ~6 k-quad proxies.
26. **Blender container.** The worker image bundles the `bpy` wheel (Python 3.11) and runs the Blender stages as subprocesses with Cycles on CUDA, instead of a separate `blender` service; the compose file therefore has api, worker, comfyui, ollama, postgres, redis, minio.
27. **Print mesh.** Shells, accessories and the base disc are joined, voxel-remeshed, the socket is cut with exact booleans, decimated, then cleaned (merge, fill pin-holes, drop loose fragments < 0.5 %); a trimesh repair pass removes boolean slivers before STL/3MF. Accessories are thickened in the library so nothing prints under 1.5 mm, and the collar sinks slightly into the neck.
28. **Proxy morph fixes.** `leg_len` stretches everything below the leg tops continuously (no fold), `fluff` pushes along smoothed normals by 1.8 mm, and tail roots sit inside the body so the print is one solid. These are proxy-only; the hand-built meshes define their own shape keys.
29. **Fixture pack v2** is regenerated by the real mock-mode pipeline with the `fixture` profile; intermediates (control renders, wrapped mesh) are pruned to keep it near 30 MB.
30. **Accessory UVs.** Accessories carry their own small UV islands but are flat-coloured materials in the GLB; `figure_uv.obj` (the painter layout) contains the pet only.
31. **M2.5 GenAI profiles.** `GENAI_PROFILE` replaces `PETPOP_MODE`; the mode, quality presets (`PETPOP_QUALITY` replaces `PETPOP_PROFILE`), stage timeouts, pacing references, expected timings, residency rules, endpoints, model ids and adapter backends all come from `config/genai/<profile>.yaml`, validated against `data/schema/genai-profile.schema.json`. `tests/unit/test_host_agnostic.py` scans the worker's string literals for URLs, hosts, ports, model files, model names and workflow file names.
32. **Manifest 1.1** adds a required `genai` block: profile name, version and file hash, host and accelerator, adapters, every model id the job may use with its pins from `models.yaml`, and the quality preset. Workflow versions are recorded as `<version>-unvalidated` until a workflow is validated.
33. **Workflow bindings.** API-format graphs contain no PrimitiveNodes (they are UI-only), so each generated workflow carries `meta.inputs` (named value -> [node id, input]), `meta.outputs` (name -> SaveImage/SaveGLB node), `meta.optional_nodes` (bypass rules, e.g. the LoRA until it exists) and `meta.required`. Model file names are bound from the profile at run time; node ids are generated by `scripts/make_comfy_workflows.py`. Node classes and inputs were read from each pack's source at the pinned commit.
34. **Background matting** of generated images is done by the worker (`white_key`: largest non-white component, holes filled, re-centred), not by a BiRefNet node, to keep custom-node dependencies minimal; the workflows render on a plain white background.
35. **Texture by projection** is the default on every profile, including mock: the four views are registered to the wrapped mesh by silhouette bounding box, occlusion-tested (pet and accessories) against a z-buffer, blended by max(0, n.v)^2, texels no view sees fall back to the PetSpec flat colours, then per-region colour correction and seam padding. Hunyuan3D-Paint (`hy_paint`) is allowed only on `nvidia-24gb`.
36. **Mac shape service.** Hunyuan3D-2.1 runs outside ComfyUI on the Mac (`mac/shape_server`, the VladimirTalyzin/hunyuan3d-2.1-mac MPS fork) behind `SHAPE_URL`; it is single-view, so `mac-m4pro` sends the front view only. The hy3dmlx MLX port could not be located and is not used.
37. **Tunnel.** Each Mac service listens on localhost only; Caddy (`mac/Caddyfile`, written-order `route`, bearer token) fronts them on one port and a Cloudflare tunnel exposes that port. The adapters send `Authorization: Bearer $GENAI_TOKEN` on every call.
38. **Model pins.** `models.yaml` pins repo, file, Hugging Face revision and size (checked against the Hugging Face API). Superseded in part by 42: the SHA256 values are now written up front from Hugging Face's metadata rather than on the host. ComfyUI, its node packs and the MPS fork are pinned to their commits as of 2026-10-28.
39. **MinIO image.** MinIO stopped publishing community images in October 2025; the stack uses Chainguard's free MinIO build pinned by digest (`minio` RELEASE.2026-10-23T20-06-51Z).
40. **Compose split.** `infra/docker-compose.yml` runs api, worker (arq), postgres, redis and minio for every profile; `infra/docker-compose.nvidia.yml` adds ComfyUI, Ollama and the worker's GPU reservation for `nvidia-24gb`. The app image takes an optional `build_ca` BuildKit secret for builds behind a TLS-inspecting proxy (empty by default).
41. **Deterministic Mac setup.** Everything `mac/setup.sh` installs is pinned in the repo and checked before use: tools (uv, Ollama, Caddy, cloudflared) as exact releases with SHA256/512 in `mac/tools.lock`, CPython 3.11.17 through the pinned uv, every Python package `==`-pinned with hashes for macOS 15+ arm64 and wheels only (`mac/locks/*.txt`, `uv pip sync --require-hashes`), and four code checkouts at commits. Homebrew is dropped (the Xcode Command Line Tools are the only prerequisite). The fork's `install.sh` is not run because it clones Tencent's Hunyuan3D-2.1 at HEAD, `git pull`s it on re-runs and installs unpinned torch; `setup.sh` does the same steps from pins. `mac/lock.sh` resolves with a fixed `--exclude-newer` date, so re-locking is reproducible; it runs in the VM because it installs nothing.
42. **Weight pins up front.** `scripts/models.py --pin --from-hub` writes each file's SHA256 (from Hugging Face's LFS metadata at the pinned revision; small non-LFS files are read and hashed) into `pipelines/comfy/models.lock.json` and the entry's SHA256 into `models.yaml`. No weights are downloaded, so the pins are committed before any host exists. A host's `--fetch` hashes each file as it downloads and keeps nothing that differs. Only `repo: local` entries (the S4 LoRA) are pinned on the host with `--pin`.
43. **Ollama model pin.** Ollama cannot pull by digest, so `models.yaml` pins the tag's manifest digest (`sha256:845dbda0…`, read from registry.ollama.ai) and `setup.sh` compares it with `/api/tags` after the pull; a moved tag fails the setup. Ollama checks each layer against the manifest itself.
44. **Shape on the Mac reads only the DiT folder.** Hunyuan3D-2.1's `hunyuan3d-dit-v2-1/model.fp16.ckpt` holds the DiT, the VAE and the DINOv2 conditioner (built from the config's inline DINOv2 settings), so the Mac fetches neither `hunyuan3d-vae-v2-1` nor `facebook/dinov2-*` (the fork's paint pipeline needs DINOv2-giant; the Mac textures by projection). The shape server sets `HF_HUB_OFFLINE=1` and fails with 503 rather than downloading when the weights are missing.
45. **Octree 192 on the Mac.** The MPS fork measured 30 steps at octree 192 in 5.7 min on an M4 Pro (7.6 s per step). Octree 256 has 2.4x the voxels (about +2.5 min) for surface detail that stage E's wrap onto the base topology smooths away. Expected per-pet time is revised from 8-12 to 12-16 min.
46. **hy3dmlx not used.** `AgenticVibes/hy3dmlx-shape-v2.1` (MLX weights of the same model) exists, but its loader package is neither public on GitHub nor on PyPI, and its published 12.9 s per step on an M3 Ultra is slower than the MPS fork's 7.6 s on an M4 Pro.
47. **No torchaudio in the ComfyUI venv.** Its newest macOS wheel (2.11) does not match torch 2.13; ComfyUI does not require it and no PetPop workflow uses audio.

## Two apps, one core (refactor after M2.5, BRIEF Section 17)

48. **Python packages live in `packages/<name>/python/`.** `petpop_core` (paths, schemas, breeds, vocab, spec merge, rule parser, manifest, prompt compiler and its Jinja templates) and `petpop_library` (base-mesh geometry `meshkit`, accessories, per-vertex colouring; later delta extraction, QC, release packer and loader). The TypeScript side of each package sits beside it in `src/`. Imports resolve through one bootstrap in `backend/__init__.py` (any entry point that imports `backend` can import both packages) plus `PYTHONPATH` in the Makefile, gates, `make dev`, Playwright and the Docker image, and pytest's `pythonpath`. Blender's `run.py` adds the paths itself because bpy runs without the backend's environment.
49. **What stays in `backend/`.** The API contract (pydantic models and the shared router factory) moves from `backend/core` to `backend/api` (it is the API, and the mock server already imports from `backend`). `backend/core` keeps the backend runtime: settings, GenAI profiles, the low-fidelity stand-ins and the runtime switches (`paths.mode()`, `mock_speed()`, `bpy_python()`), which read the GenAI profile and so cannot live in a package.
50. **npm workspaces and a fourth package.** The repo root is an npm workspace (`packages/core`, `packages/viewer`, `packages/ui`, `apps/kiosk`, `apps/studio`) with one lockfile. Packages export TypeScript source (no build step); the apps' Vite configs dedupe React and three. The brief names three packages; shared touch UI (frame, tiles, swatches, chips, keyboard, theme CSS) goes in a fourth, `@petpop/ui`, rather than being copied into both apps. The generated API client and types live in `@petpop/core` (both apps use them). Static assets go through `assetUrl()` so the same viewer works at `/` (kiosk) and `/studio/` (studio).
51. **API 2.0.0 layout.** Meta routes stay at `/api/v1` (`health`, signed `files`, the public result page `r/{token}`); the kiosk surface is `/api/v1/kiosk/*` (`sessions`, `breeds`, `bespoke`, `ops`) and the studio surface `/api/v1/studio/*` (`auth/login`, `auth/me`, `breeds`, `spec/parse`, `jobs`, events, `tweak`, `fulfil`, `retry`, `queue`). `/spec/parse` is studio-only: the kiosk never reaches an LLM. Browsers cannot set headers on a WebSocket, so the studio token goes in the events URL's `token` query parameter.
52. **Staff auth.** Local accounts in `staff_users` (scrypt hashes); `POST /studio/auth/login` returns an HMAC-signed bearer token (12 h) carrying the username and role; roles rank operator < curator < admin. Every studio route needs operator for now; curator and admin gates arrive with curation and publish (M8). Accounts come from `PETPOP_STUDIO_USERS` (`name:role:password;...`), else one account per role sharing `PETPOP_STUDIO_PASSWORD` (a random dev value under `var/` if unset, like the other secrets). The mock server accepts operator, curator and admin with `PETPOP_STUDIO_PASSWORD`, default `petpop-dev` (it holds no real data). The kiosk's five-tap panel keeps the LAN PIN (`PETPOP_STAFF_TOKEN`).
53. **Bespoke from the kiosk before compositions exist.** `POST /kiosk/bespoke {session_id, spec, contact?}` (403 unless `KIOSK_BESPOKE=1`) enqueues a `bespoke` job on the studio queue and returns a ticket and "we'll message you"; one per session (409 after). The optional contact is purged with free text after 7 days. M7 adds `POST /kiosk/compositions/{id}/bespoke` per Section 16. Studio jobs have no per-session cap (the three-run cap was a kiosk rule).
54. **Two queues.** `jobs.queue` (`kiosk` | `studio`) and `jobs.kind` (`pipeline` | `bespoke` | `export`); the local bus claims per queue, one job at a time per queue; arq uses `petpop:studio` and `petpop:kiosk` with `StudioWorkerSettings` and `KioskWorkerSettings`; Compose runs `worker-studio` and `worker-kiosk`, and the NVIDIA GPU reservation moves to `worker-studio`. Only the studio worker builds adapters; importing the worker loads no real adapter (tested). A job of the wrong kind on a queue is failed, not run. There are no database migrations in the PoC: after pulling this change, delete `var/` (and the Compose Postgres volume).
55. **The kiosk between the refactor and M7.** Attract, Species, Breed, then a Design screen that shows the breed preset on the base mesh until the library tools land; "Make it unique" sits on Design. Gate 1 now runs one walkthrough per app: the studio walkthrough is the old Generate journey behind a sign-in, the kiosk one ends at Design or "Make it unique".
56. **Studio UI.** Same portrait frame and UI kit as the kiosk (simplest; it also runs on a desktop browser), real text inputs on the sign-in screen, no idle wipe, a top bar with the user, the queue and sign-out. The phone result page stays in the kiosk app, which serves `/r/*`.
57. **CLAUDE.md is Section 15's text verbatim.** It drops two lines the M2.5 follow-up had added (`mac/lock.sh` and the "Mac setup is fully pinned" ownership rule); the deterministic Mac setup itself is unchanged and documented in `mac/RUNBOOK.md` and items 41 to 44.

## M7: kiosk library mode (BRIEF Section 16)

58. **Proxy library from the base meshes' own shape keys.** `scripts/make_proxy_library.py` builds `fixtures/library/release-{dog,cat}-1.tar` with no GenAI. Each region part is the base mesh's shape keys for one preset enumeration value (`vocab.json` maps values to weights), cut to its region by `region_weights` and feathered by the vertex-group weights: dog 4 families, 24 region deltas; cat 3 families, 19. The five shell parts are the accessory library on its neck, head and face sockets; the ten pattern layers come from `petpop_library.patterns`. `CREATED_AT` is fixed, so a rebuild is byte-identical. Studio replaces this content in M8 through the same bundle format.
59. **Pattern masks are rank-normalised fields, not literal signed distances.** Each pattern is a scalar field over the surface: distance from its core (the chest from the body front, the socks from the floor, the points from the extremities), plus value noise for tabby, brindle and merle. The field is rank-normalised over the pattern's allowed region to 0..250, so coverage c covers a fraction c of that region and the slider moves the edge at a steady rate; texels outside the region hold 255 and are never covered. The shader and the export threshold at `coverage * 250` with a 2-level soft edge. The masks are 1024², packed four channels per RGBA PNG; the eye and nose masks fill the last two channels of the third file.
60. **Stamps are stored in base-mesh space and rasterised per triangle.** A stamp is `{p, r, colour}` in millimetres on the undeformed base mesh: the kiosk maps a hit back through the hit triangle's barycentrics. So a stamp stays put when parts change, and it paints every triangle its sphere touches, whichever UV island holds it. That is what makes a stamp across a UV seam land correctly. The edge is feathered over 0.5 mm, stamps composite "over" in order, and the layer is quantised to 8 bits. The TypeScript rasteriser is a line-for-line port of the Python one and matches it byte for byte (golden test). Both sides grow the stamp layer 2 texels into the UV padding so bilinear sampling never reads an empty texel at a seam. Limits: 400 stamps and 10 layers per composition; spots are 3, 5 or 8 mm, the brush 1.5 mm.
61. **Symmetry writes the mirrored stamp explicitly** (`x -> -x`, skipped within half a radius of the midline), so the composition alone reproduces the print. Undo removes the last stroke: one tap, or one brush drag.
62. **Compositing order and maths are shared.** Base colour, then the pattern layers in order, then stamps, then nose, then eyes, all in 0..255 floats quantised with `floor(x + 0.5)`. The kiosk's GLSL (`PatternMaterial.ts`) and `petpop_library.paint.composite` implement the same function. Gate 7 bakes the shader into an RGBA8 target and compares it with the export's render of the same composition, texel for texel.
63. **The preview is the final asset.** The kiosk loads the release's `base.bin` (positions, triangles, corner UVs, shell ids), applies the family and region deltas by summation, exactly as `petpop_library.deltas.compose` does for the export, and splits vertices at UV seams for three.js. Shells sit on sockets placed from the composed mesh's landmarks. Deltas are little-endian float16, decoded on the kiosk.
64. **Release format and trust.** A release is a tar of `manifest.json`, `manifest.sig` (HMAC-SHA256 of the manifest bytes) and every listed file with its sha256. The key is `PETPOP_RELEASE_KEY`; unset, both sides use a published development key, which is what the committed proxy releases are signed with. A production kiosk sets its own key and so refuses dev-signed bundles. HMAC rather than public-key signing keeps the PoC dependency-free; Studio and Kiosk are run by the same operator.
65. **Release loading.** At start the API installs, oldest first, every bundle in `PETPOP_RELEASE_INBOX` (default `var/releases/inbox`; Studio drops bundles there in M8) that is newer than the active release, then re-checks every 30 s. A fresh kiosk also loads the committed proxy releases unless `PETPOP_SEED_PROXY_LIBRARY=0`. Installed releases live in `var/releases/<species>/<version>/`. The switch is an `os.replace` of the `ACTIVE` pointer, so readers see the old release or the new one, never half of either. The last two are kept, so an order placed just before a switch still exports. A release whose base topology differs from the kiosk's base mesh is refused.
66. **Kiosk library API (3.0.0).** The brief's paths sit under `/kiosk`: `GET /kiosk/library/{species}` (the active release: its manifest and files URL), `.../families`, `.../parts?region=` (`ears`, `tail`, `muzzle`, `head`, `legs`, or `shells`), `.../patterns`, and `.../files/{path}` (only files the manifest lists). The composition routes are `POST /kiosk/compositions`, `GET /kiosk/compositions/{id}`, `POST .../export` (202 and idempotent; it issues the ticket) and `POST .../bespoke`. `POST /kiosk/bespoke {spec}` from the refactor is removed: "Make it unique" now saves the design as a composition and sends that to the studio (Section 16), whose `to_spec` turns it into the bespoke job's starting PetSpec. The breaking change is why the version is 3.0.0.
67. **Export without AI.** An export is a `kind=export` job on the kiosk queue whose spec carries the composition. The kiosk worker loads the release the composition names, composes the deltas, renders the albedo at atlas size with `petpop_library.paint` and upscales it to the profile's `albedo_px`, then runs the print half of Stage F, factored out as `stage_f.finish_export` and shared with the pipeline. That half fuses the shells through the accessory path, adds the base and mandrel socket, and runs the print and paint checks, GLB, thumbnail and turntable. Finally it copies the print bundle plus `composition.json` to `fulfilment/<ticket>_<job>/`. The manifest's new optional `source` block names the composition and release, and its `genai` block records "none (library export)". Measured at the profile's print quality: about 37-39 s per species with 10 layers, 400 stamps and a shell.
68. **The order is the composition.** `compositions` rows hold the JSON as the order record. Their export state is the export job's (draft, exporting, ready, failed), and the ticket is issued at export. The five-tap ops panel lists the last 20 orders and can reprint one, which copies its bundle to the fulfilment folder again. Syncing orders to a Studio orders table is later work (Section 17).
69. **Library tables.** `families`, `region_deltas`, `shell_parts`, `pattern_layers` (versioned items keyed by id and version, with status draft/accepted/rejected/published, files, tags, QC metadata, source job and batch) and `curation_batches` are the Studio's library, which M8 fills. The kiosk never reads them; it reads only its installed bundles (Section 17: the kiosk reads nothing else from Studio).
70. **Starting composition.** A breed starts on the family that lists it (else `family_standard`) and on the parts whose tags match its preset's enumeration values. Its preset colours become the base colour, its pattern and markings become the first layers, and its nose and eye colours carry over, all in `apps/kiosk/src/lib/compose.ts`.
71. **Design screen.** One screen with a live preview above four tabs: Shape (Body plus a chip per region, parts as thumbnail tiles), Markings (coat colour, ten pattern tiles, a slider and swatches per active layer), Paint (spot sizes, brush, colour, mirror, a "turn figure" toggle so a drag can rotate instead of paint, undo, dab count) and Extras (accessories, one per socket, with colours; eye and nose colours). Then Name, then Order: a progress bar until the export finishes, then the ticket and QR. A coverage change only writes a uniform and re-renders its own layer row (about 1.5 ms per update, no texture uploads). Gate 7 measures that instead of frame rate, because CI renders with software GL.
72. **Gate 7 runs on the mock profile.** The real backend's export uses Blender on CPU, so no GenAI host is needed. "With the GenAI host unreachable" is tested by pointing the `mac-m4pro` profile at `127.0.0.1:9` for both the export timing script and the real-backend walkthrough. The kiosk still completes the order because its worker builds no adapter.

## M8: Studio curation and releases (BRIEF Sections 16 and 17)

73. **A batch is jobs, not a new runner.** `POST /studio/batches {species, breeds, variants, seeds}` creates a `curation_batches` row and one `kind=batch` job per breed × variant × seed on the studio queue (at most 60 per batch). Each job runs the full pipeline, A to F, so every figurine has a GLB and a turntable for review. Then the studio worker curates it. Variants are PetSpec patches applied over the breed preset; the builder offers six (preset, big ears, stocky, slim, long tail, short muzzle), and seeds count up from 1.
74. **Extraction inverts the composition exactly.** `part_r = D * w_r / max(1, Σw)` for the five regions, and `family = D - Σ part_r`, where D is the wrapped figurine minus the base mesh. So a figurine's family plus its five parts recomposes it to float16 precision (≤ 0.002 mm on the fixture pack), and a part carries only its region's offsets. The brief's "full-mesh family delta" is therefore the body that remains once the regions are taken out.
75. **QC metrics.** Each metric is reported per region and for the family.
    - Wrap validity: Stage E's `wrap_valid`, and a parametric or unwrapped fallback counts as invalid. An invalid wrap rejects everything.
    - Symmetry error: mean distance in mm between a delta and its X mirror (through a nearest-vertex mirror map of the base), weighted by the region.
    - Boundary strain: 95th-percentile relative change in edge length in the region's feather band when the part is applied to the bare base.
    - Self-intersection: crossing triangle pairs within a shell, found with a KD-tree on triangle centroids and an edge-through-triangle test, counted per region by vertex. Crossings the base mesh already has are subtracted: the proxy cat base has 12.
76. **Auto-reject thresholds** are symmetry over 3.0 mm, boundary strain over 2.0, or any new self-intersection. Tails are exempt from symmetry, since curled and sickle tails are asymmetric by design. The thresholds were calibrated on the fixture pack, which is real pipeline output on the mock profile: clean pets pass every region, and the folded brachycephalic muzzles of gus and mochi, plus a few leg crossings, are rejected. A curator can still accept an auto-rejected part, and the metric stays visible.
77. **Item life cycle.** Items are keyed by (id, version, species), because ids such as `shell_collar` repeat across species. Statuses run draft → accepted or rejected → published → superseded. Editing a published item creates the next version as a draft; publishing it supersedes the previous published version and regenerates the thumbnail (for patterns, the preview at the default coverage). Unpublish returns an item to accepted. Candidate ids are `<region>_<breed>_<job prefix>` and `family_<breed>_<job prefix>`. Studio starts from the proxy release, imported as published version 1, so its first release is `release-<species>-2`.
78. **A parts set** is a figurine's family plus at least four of its five region parts, all published. Gate 8's yield criterion (at least 15 parts sets from 20 figurines) counts these.
79. **Releases.** `POST /studio/releases {species}` needs the admin role. It packs the latest published version of every family, region part, shell and pattern, plus `base.bin`, `mesh.json` and the atlas masks, with the shared `petpop_library.packer`. It then stores the bundle, writes it atomically into the kiosk inbox, and records it in `library_releases`. A release is refused while a region has no published part. A family's default part that is not published falls back to the first published part of that region. A kiosk on the same box loads the release at once; others pick it up within 30 s.
80. **Roles.** Operators run jobs and batches and browse everything. Curators review, edit, publish and unpublish. Admins pack releases.
81. **Studio screens.** Login lands on Generate, the batch builder; the old Build, Brief and Name flow is the "One-off figurine" path (bespoke jobs). The top bar switches between Generate, Review, Library and Releases. Review shows a card per figurine with its turntable video, then one row per candidate with its QC line, accept, reject and a ★ "hero" tag, and publish. "Fix in Blender" is a documented round-trip (download the GLB, edit it on the base topology, re-run it as a one-off), not a tool.
82. **The mock server curates for real.** Its Studio side is the backend's `StudioLibrary` on a private SQLite database and store. Batch figurines "finish" on a script with a fixture pet's real pipeline output, then curation, QC, publish and packing run unchanged, so both implementations pass the same contract test. A mock release also switches the mock kiosk.
83. **Gate 8 on the mock profile.** It covers:
    - the curation unit tests;
    - Contract 1;
    - the Studio library contract test on both implementations;
    - the studio screen tests;
    - `scripts/gate8_clean_kiosk.py`: a real batch on the stand-ins is published and released; a second install with no proxy library loads only that bundle and exports a composition built from the new family and parts;
    - the curation walkthrough against the real backend.

    The yield criterion needs a GenAI host and prints SKIPPED (`scripts/gate8_yield.py`).

## Before S3

84. **The shape server queues meshes as jobs.** Cloudflare ends any proxied request after about 100 s (HTTP 524), on both quick and named tunnels, and a Hunyuan3D-2.1 mesh takes about 6 minutes on the M4 Pro. So the shape API now works like ComfyUI's prompt queue:
    - `POST /v1/shape` validates the request, checks that the weights are present (503 at once if not), queues the job and answers `202 {job_id}`.
    - One worker thread runs jobs in order, which keeps one model resident.
    - `GET /v1/shape/{id}` reports queued, running, done or failed; `GET /v1/shape/{id}/mesh` returns the GLB.
    - `/v1/free` never blocks: during a run it unloads afterwards.
    - Finished jobs are kept for an hour.

    The adapter submits, polls every 3 s and downloads, with every request capped at 30 s. It tolerates up to 5 consecutive failed polls (a tunnel blip) and gives up at the stage deadline. The old handler also ran the model inside an `async` route, which blocked even `/health` for the whole run; the job thread removes that too. The fake GenAI host logs every request's duration, and the profile test asserts that none takes more than 30 s.
85. **Named tunnel as the recommended path.** RUNBOOK §4 leads with the named tunnel: a free Cloudflare account, a domain on Cloudflare, three one-time `cloudflared` commands, and `CF_TUNNEL` / `CF_HOSTNAME` in `~/petpop-genai/genai.env`, so `make -C mac tunnel` always serves the same hostname. The quick tunnel (no account, random hostname per start) stays as the fallback.
86. **Concept without proxy-mesh control.** The S3 sweep (docs/s3/2-concept-sweep.png) showed the img2img init from the proxy's flat render and the depth ControlNet make the concept look procedural. Plain txt2img at 1024 (c3) gives the best breed recognisability; weak depth (strength 0.35 to 35 %) is the fallback if stage D needs a predictable pose. The style comes from the LoRA, not from IP-Adapter style references, which overwrite breed identity.
87. **No white-canvas start.** Starting from a white canvas at denoise 0.92 gives white backgrounds but shrinks the subject and turns some breeds into line art (docs/s3/3-concept-white-canvas.png). Backgrounds are fixed after generation by a background-removal model instead of the `white_key` colour key.
88. **Per-view SDXL views ruled out for the library.** Depth ControlNet plus IP-Adapter per view trades identity against viewpoint and never draws a back (docs/s3/4-views-per-view-sdxl.png). Multi-view generation (MV-Adapter) is the library path; whether the kiosk keeps per-view views or uses front-only texture is decided after the MV-Adapter test.
89. **MV-Adapter and Hunyuan3D-2mv on the Mac.** ComfyUI-MVAdapter at its pinned commit, with current diffusers (0.42) instead of its own 0.31 pin, which ComfyUI's transformers rules out. SDXL as a diffusers fp16 folder saved under the plain file names (`models.yaml` `rename`), because its loader passes no variant. Hunyuan3D-2mv (and the 5-step turbo) run through ComfyUI's built-in nodes; the MPS fork has no 2mv support and is not needed.
90. **Folders by relative path.** `mac/setup.sh` links `ComfyUI/petpop-models` to the model root, so workflows name `petpop-models/<dest>` and never an absolute host path.
91. **Model root in genai.env.** `PETPOP_MODELS` is read from the environment, then `~/petpop-genai/genai.env`, then `~/petpop-models`, by both `setup.sh` and `mac/Makefile`; setup keeps the file in step.
92. **DINOv2-Large as an embed service.** Image embeddings (view consistency, best-of-N, LoRA curation, library search) are their own GenAI service in the profile (`EMBED_URL`, Caddy `/embed/*`), served for now by the shape server's process so they share its one-model slot. Clients never call the shape service for them, so the model can move to its own process by changing only the profile and the proxy.
93. **Sweep scores.** The white-border score alone rewards blank images; every view set is also scored for subject fill (share of the frame unlike the border colour) and DINOv2 similarity to the concept, with front/back similarity as a check that the back is not a copy of the front.
94. **Golden seed not pursued.** A seed's effect does not carry across prompts, settings or the LoRA; seeds are fixed only for evaluation. Best-of-N with an automatic score is the alternative, after the LoRA.
95. **MV-Adapter without VAE slicing.** ComfyUI-MVAdapter's model makeup node calls `pipeline.enable_vae_slicing()`, which diffusers 0.42 (decision 89) no longer has on pipelines, so workflow 02b sets `enable_vae_slicing` off. Four 768 px views decode in one batch, which fits the Mac's 24 GB; if memory runs short, the node can be patched to call `pipeline.vae.enable_slicing()` instead.
96. **Left and right are the pet's own.** Checked on the Mac: MV-Adapter's azimuth 90 draws the pet's left side (nose toward image left), and Tencent's Hunyuan3D-2mv example `left.png` images face image left too, matching `meshkit` (left = camera at +X). Workflow 02b now maps batch index 1 to `view_left` and 3 to `view_right` (docs/s3/5-views-mvadapter-scored.png); 03 takes the views unchanged.
97. **Reading the DINOv2 view scores.** Similarity to the concept mixes identity with viewpoint: a face-on "back" scores as high as a true side view, so it judges a view set only together with front/back similarity (a real back scored 0.52 to 0.69, a copied front 0.87 to 0.92) and the left/right balance (one side far above the other means it is under-rotated, e.g. 0.88 against 0.64). For best-of-N concepts, which share the front viewpoint, similarity alone is usable. Subject fill is reliable on smooth backdrops only; textured floors count as subject (docs/s3/5-views-mvadapter-scored.png), so it is measured after matting once a background-removal model is in place.
98. **BiRefNet through ComfyUI core; surface-net meshing.** Background removal uses ComfyUI's own `LoadBackgroundRemovalModel` + `RemoveBackground` with ZhengPeng7/BiRefNet `model.safetensors` (MIT, 0.44 GB, pinned for both profiles in a new `background_removal` model folder), not the MV-Adapter pack's `BiRefNet` node, whose default `briaai/RMBG-2.0` is non-commercial and loads remote code. Workflow 03 meshes with `VoxelToMesh` (surface net), because `VoxelToMeshBasic` emits an unwelded cube per boundary voxel (all three S3 meshes, docs/s3/6); the 2mv sampler, scheduler and mesher are named workflow inputs so the profile can set them.
99. **Sharp throughout (changes the Section 7 prompt, at Nishant's direction).** The c3 concepts come out as macro photos: focus on the face, the ears, back, paws and tail soft, and MV-Adapter carries that softness into every view. The positive now says "entire figure in sharp focus" in its first CLIP chunk and "f/16, deep focus, crisp detail from front to back" with the photo terms; the negative adds bokeh, (shallow) depth of field, tilt-shift, macro photo, out of focus, soft focus and background blur. "Depth of field" stays out of the positive because captions use it for blurred photos. The fixture `prompts.json` files keep the old text until the fixtures are next rebuilt.
100. **View checks after J1 to J3 (docs/s3/7 to 9).** Views are scored after BiRefNet matting, since the backdrop alone moved a side gap from 0.023 to 0.074. Left/right balance flags a set for review at a gap above about 0.15 (observed 0.005 to 0.033 on five pets, including a calico whose flanks differ; 0.325 for an under-rotated side), and never rejects one: 2mv full built a clean frenchie from that set. Front/back similarity flags above about 0.82 (a real calico back scored 0.765, copied fronts 0.87 to 0.92). Coat colour moves front/back more than the side gap. Not caught by any score yet: both sides turning the head toward the camera by the same amount (tabby). Mirrored-silhouette IoU does not separate good from bad sets and is dropped.
101. **2mv full for the library; turbo not adopted.** With surface-net meshing, full gives clean meshes for the golden and the frenchie (1347 s and 1197 s on the Mac at octree 256). Turbo collapses body depth on every sampler tried: `euler/simple` is its best (cleaner surface, about 230 s), `euler/normal` detaches the tail, `lcm/simple` fragments.
102. **Front reference for MV-Adapter; the sharp prompt does the work (X1 to X4, docs/s3/10 to 14).** With the decision 99 prompt, all five concepts are sharper throughout (median edge focus +12 to +53 %, the softest tenth up on every pet) and the MV-Adapter views keep their tails and edges; 2mv full on them gives a clean golden (1191 s). A three-quarter concept (needs weak 45° proxy depth to hold the angle; the prompt alone left the calico frontal) with MV-Adapter targets offset to 315/45/135/225 leaves the sides under-rotated and turned the golden's back into a rear three-quarter, so it is not adopted. One sharp-prompt golden drifted to a three-quarter pose under "front view": watch for it in best-of-N, and reword "front to back" if it recurs.
103. **S3 settings integrated (mac-m4pro v3, nvidia-24gb v2).** The image backend sends a workflow only what its `meta.inputs` bind, so the profile alone picks the graphs: `01b_concept_txt2img` (no proxy init or depth), `02b_views_mvadapter` on the Mac (NVIDIA keeps `02` until its image provides MV-Adapter's diffusers folders, S6), and matting method `birefnet` through `05_matte_birefnet` instead of `white_key`, whose colour key cannot cut a txt2img concept from its grey backdrop. The style LoRA's trigger word is dropped while no LoRA is loaded. Stage D on the Mac runs Hunyuan3D-2mv full through ComfyUI (octree 256, surface net); `shape.fallback.backend: http` makes the Hunyuan3D-2.1 shape server the single-view fallback. `fast-simplification` is a dependency, because surface-net meshes (410k to 500k faces) are always decimated to `max_tris`.
104. **Library path by default, a fast path by job kind.** Profile `paths` names a shape mode per path, and `paths.by_kind` maps job kinds to paths: on the Mac, bespoke jobs (the kiosk's "make it unique") take the fast path, the front view alone on the shape server (Hunyuan3D-2.1, 397 s), about 16 min in all against about 30 min for the library path. Batch and Studio pipeline jobs stay on the library path. NVIDIA has no fast path: 2mv full fits its latency budget.
105. **MV-Adapter reference on mid-grey at 90 % of the frame.** The first real library job, whose MV-Adapter reference was the matted concept on white with an 8 % margin, gave under-rotated sides, a flared back and a tail spread over the ground. MV-Adapter's own `preprocess_image` puts the subject on 0.5 grey with its longer side at 90 % of the frame; with that reference the same concept and seed gave true profiles, a real back and a curled tail (docs/s3/17). The stage D IoU fell from 0.896 to 0.857 on that pet, near the 0.85 gate: watch it over more pets before raising or lowering the gate.
106. **The ComfyUI client never orphans a prompt.** A tunnel drop while polling a 20-minute 2mv prompt failed Stage D, and the runner's retry queued a second prompt behind the still-running first. Polls and downloads now retry with backoff; prompts carry a client-chosen id (ComfyUI accepts `prompt_id`), so a POST cut off after the host queued it is checked, not re-sent; and a prompt the client gives up on is dequeued or interrupted (`/interrupt` with that `prompt_id` only) before any retry. Three tunnel drops in the later runs were ridden out.
107. **Single view from a front concept stays (for now).** Hunyuan3D-2.1 single view, on front vs three-quarter (c9) concepts for golden and calico (docs/s3/19), returns a front-facing mesh either way (it works out the pet's front), takes the same 320 to 335 s, and is better from whichever concept shows the tail: the golden's 3/4 (tail upright, where the front concept hid it and the mesh laid it flat) and the calico's front (curled tail visible, hidden in its 3/4). A 3/4 shape input would also need a second, front concept for MV-Adapter. Next lever: prompt the concept to show the tail, tested on more pets; and keep whiskers out of cat concepts, since the mesh models them as unprintable strands.
108. **Commercial GenAI API backend (Nishant's direction, 2026-10-31).** The pipeline can run its GenAI stages on a commercial API instead of a GenAI host of our own; the first is Tripo3D (profile `tripo`), a paid service Nishant subscribed to for this, with commercial use and private generation (this supersedes the "no paid services" rule for providers he chooses). The product is unchanged: the kiosk never calls GenAI, and Stages E and F still wrap onto the base mesh and bake into its UV layout, which the library, pattern tools and print depend on. Stage B is the provider's text-to-image; Stage C is skipped (`image.views: none`); Stage D is its image-to-model with its own texture (single view is truest to the concept, decision 107); Stage F's new `transfer` texture carries the provider's texture onto the base UVs by nearest surface point, so no view projection can ghost. Provider meshes keep their texture through normalisation (no vertex merge or decimation). Task-creating POSTs are never retried after an ambiguous failure, so credits are not spent twice. The key is read from `TRIPO_API_KEY`, never committed. The mock, Mac and NVIDIA profiles stay as they are.
109. **Providers are manifests.** A vendor API's wire format (auth, JSON envelope, upload, task polling, field names per capability, how private generation and commercial use are obtained) is data in `config/providers/<manifest>.yaml`, validated by `data/schema/provider-manifest.schema.json` and executed by one `ManifestProvider`; a GenAI profile points at a manifest and names the key's environment variable. Swapping to an equivalent API is a manifest and a profile (a test runs an API with entirely different routes and field names from its manifest alone), and a GenAI API of our own later only has to implement a wire format a manifest can describe. The job manifest records which provider manifest and version answered (`genai.models["provider.<name>"]`); Tripo's comes from its Python SDK 1.0.0 (2026-10-14).
110. **Private generation.** Tripo grants private generation and commercial use per account plan; no per-request flag is documented in SDK 1.0.0 (which forwards unknown fields), so `licence: {private: account, commercial: account}` records it, and `create_extras` is where a request flag goes if Tripo's docs for Nishant's access name one. Not verified against a live key yet.
111. **Manual mode (profile `tripo-manual`, API 3.2.0).** Tripo Studio credits do not apply to the API, so the library is built by hand first: a `manual` provider kind uses the same manifest to build the same request the API would get, but writes it as a manual task (the JSON body, input files, settings and the manifest's Tripo Studio steps) and pauses the job (new job status `waiting`; not a failure, no retry or fallback). Studio's new Manual inbox shows each task and takes the output; the upload is checked (an image decodes; a GLB has faces and a real extent; Draco is decoded via DracoPy, meshopt refused), stored where the job looks, and the job re-queued; it resumes from its stored stages and the provider returns the file as if the API had, with a synthetic task record (`manual-<request>`, no credits). A request id hashes the capability, body and inputs, so a resumed job finds its own output and another seed is a new task. Contract: `GET /studio/manual`, `GET /studio/manual/{task_id}`, `POST /studio/manual/{task_id}/result`; mock-server, MSW, the TypeScript client and the backend in one commit. Switching to the API is `GENAI_PROFILE=tripo`, nothing else.
112. **Local setups.** Native `make dev` (SQLite, folder store, in-process queue; Blender via a Python 3.11 venv with the `bpy` wheel, which exists for macOS arm64) is the recommended way to run the PoC on Nishant's computer; Docker Compose (`make up`: Postgres, Redis, MinIO, both arq workers) is the production-like option, with the app image pinned to `linux/amd64` (no Linux ARM `bpy` wheel; Docker Desktop emulates it on Apple Silicon) and the Tripo variables passed through. docs/LOCAL.md; `.env.example` lists every variable. `scripts/run_job.py` runs one job on any profile outside the API (the provider harness check; resumable in manual mode).
113. **GenAI profile per job (API 3.3.0).** `GENAI_PROFILE` is the default: kiosk bespoke jobs and any job that names none run on it. Studio picks per job or batch ("Run on", in Generate and on the one-off Name screen) from `PETPOP_STUDIO_PROFILES` (comma-separated, always led by the default; unset = the default only), listed by `GET /studio/profiles` with readiness (a profile whose API key is missing is shown, not selectable). The resolved name is stored on the job (and batch) at creation, so a waiting or retried job always runs on its own profile whatever the server's settings later; tweaks and retries keep it. The studio worker keeps one set of adapters per profile, built on first use. New nullable columns reach existing databases through a small additive migration (`ADDED_COLUMNS` in backend/api/db.py), since `create_all` never alters a table.
114. **Pipelines per job: single view or multiview (API 3.4.0).** A profile's `paths` are its pipelines, each with a title, whether Stage C makes the four views (`views: none | generate`), how Stage D shapes (`shape: single_view` goes straight to the single-view shape), a credit estimate and a note; Studio picks one per job or batch ("Pipeline", under "Run on") and the job records it, like its profile (job kinds keep `paths.by_kind`). Tripo: single view (default; concept to image-to-3D) or multiview (concept to Tripo image-to-multiview in Stage C, then multiview-to-3D on all four views). The Mac's library and fast paths become multiview (MV-Adapter and Hunyuan3D-2mv) and single view under the same names, so the self-hosted multiview path is selectable again; mock offers both. Manifests gained `image_to_multiview` with per-view `results`; in manual mode it is a four-slot task (one upload per view, the job resumes when all are in). Tripo API credits per figurine (developers.tripo3d.ai/en/pricing, 2026-10-31; 1 credit = $0.01): single view 35 (text-to-image 5, image-to-3D with texture 30), multiview 45 (adds image-to-multiview 10), before the quality add-ons. Which side Tripo's multiview calls "left" is checked on the first real job (it matters to the side-view silhouette check, not to the texture, which comes from the mesh).
115. **Quality switches per job.** A profile's `options` list the switches Studio toggles per job ("Quality"), each with a default, its credit add-on and the request fields each side sets (`set`/`unset`, merged over `shape.params`); jobs and batches record them. Tripo: HD texture (on by default, +10), HD geometry (+20), quad mesh (+5). Studio shows the estimate per figurine (pipeline plus add-ons; in manual mode Tripo Studio's own credits apply instead). Stage E re-wraps every model onto the base mesh, so quad topology never reaches the figurine and HD geometry is partly smoothed away; HD texture is transferred as is. Both are offered because they cost little and may matter for a future path that keeps the provider's mesh.
116. **Every figurine keeps its own mesh; what is shared is a segmentation schema (Nishant, 2026-10-31).** This overrides the brief's premise that every figurine is the base mesh wrapped onto the generated shape (Sections 5, 6.5, 10 and 16; decisions 25, 58, 60, 65, 74 and the wrap clause of 108 rest on it). Different breeds cannot share one mesh. The generated mesh is the figurine, at full detail, with its own UVs and texture; Stage E no longer moves a vertex but labels the mesh to the species schema in `data/segmentation/{species}.json` (`seg-1`, validated by `data/schema/segmentation.schema.json`): 14 parts with their roles and sides, the library regions as unions of parts, 14 landmarks with the parts each may lie in, three accessory sockets (neck, head, face) and eight pattern regions. The template meshes stay, as the reference that defines and transfers the schema (fitted to each generated mesh by the old wrap's coarse fit, then labels by nearest surface point), the Build preview, the control renders and the parametric fallback. Each mesh has a `mesh_id` (content hash); breeds and variations that share a mesh are labelled so, and library part variants exist only within one mesh. The painter gets each figurine's own `figure_uv.obj`, `albedo.png`, `paint_mask.png` and a `parts.png` label map, so toolpaths are planned per figurine (the brief's "fixed atlas, toolpaths cached per island" is withdrawn). The schema, not a mesh, is frozen before M9. HD geometry and quad (decision 115) now reach the figurine. Done in three steps (PROGRESS Track E): spec, the pipeline, then library mode.
117. **Stage E segments, Stage F works on the figurine's own mesh (API 3.5.0).** Stage E reads Stage D's GLB, welds vertices split at UV seams (UVs stay per corner), fits the morphed template to it (similarity ICP on the body, RBF landmark pull, rigid ears and tail, a 70 % nearest-point pull; never shipped), and transfers part weights and pattern regions by nearest point on a dense sampling of the fitted template. Eye and nose parts win where their weight is at least 0.5 (template parts overlap); each part keeps its largest connected piece and strays join their neighbours' part; weights are feathered over the mesh's neighbourhoods with the vertex's own part kept strongest; landmarks snap to the nearest vertex inside the parts the schema allows. Validation (every part present, left parts on +X, landmarks inside their parts) sets `segmentation_valid`; an imperfect labelling still ships the generated mesh, and only a failure to label at all ships the morphed template (fallback value `unwrapped`, kept as the API's name). Meshes without UVs are unwrapped by Blender's Smart UV Project (one cell per triangle without Blender, marked low fidelity). Stage E writes `figure_mesh.npz` (`petpop_library.figure`, the template's data shape plus `mesh_id`, schema version and source), `provider_albedo.png` when the provider textured its mesh, and `template_fit.npy`, which Studio curation reads until library mode moves to per-mesh releases. Stage F textures that mesh in its own UVs (`transfer` keeps the provider's image untouched; projection, flat and Hunyuan3D-Paint paint the figure mesh), writes `parts.png`, and the Blender stages build the object from the package. A generated mesh carries the accessories the generator drew, so only the template gets library accessories. Manifest metrics `wrap_valid`/`wrap_notes` become `segmentation_valid`/`segmentation_notes` plus `mesh_id`, `segmentation_version` and `figure_tris`; the artefact kind `wrapped` becomes `segmented` (API 3.5.0); the committed fixture manifests were migrated in place (names only). `raster_uv` is vectorised in batches with the loop's exact semantics (verified texel for texel on both templates), and the fake Tripo mesh is the voxel hull's outer surface (11 k faces) instead of a box soup (300 k). The Blender wrap script is removed; `regress` checks one schema per species instead of one topology.
118. **Release 2.0: a library of meshes (API 3.6.0).** A release lists its `meshes`: each is one content-hashed mesh on the species segmentation schema, shipped as the viewer's PPB1 binary, an info JSON (mesh_id, schema version, landmarks), the figure package the export reads (`figure_mesh.npz`), its pattern masks in its own UVs, an optional texture and a thumbnail, all under `meshes/<mesh_id>/`; it lists every breed of every family built on it, which is how breeds that share a mesh are labelled. Families and part variants (region deltas) name their `mesh_id`; a family's delta may be null (the mesh as published); a composition (version 2.0) names its `mesh_id` instead of a base-mesh version, and the kiosk and the backend refuse a family or part from another mesh. A kiosk refuses a release for another segmentation schema (it used to refuse another base topology). The kiosk loads one mesh at a time (the family's), switching mesh resets the parts to that mesh's variants and clears stamps, which live on the mesh; the Design screen says "Same figure shape as ..." for the other breeds on the mesh. The export composes and paints on the composition's mesh. The proxy library has one mesh per species, the template itself, so every breed shares it and the stamp golden is unchanged. Studio keeps meshes in its store (`library/<species>/meshes/<mesh_id>/`), packs them per release from what its published families and part variants name, and until L2 still measures curated parts on the template mesh. Figure packages are written with fixed zip timestamps, so equal meshes give equal bytes and bundles rebuild byte for byte.
119. **Studio publishes each figurine as a mesh of its own (API 3.7.0).** Curation no longer extracts template deltas: a finished batch figurine is filed as its own library mesh (its `figure_mesh.npz`, with the albedo the pipeline made for it as the mesh's texture) and one family on that mesh for its breed, as a draft or auto-rejected. Its QC is the mesh's: the generated mesh shipped (no template fallback), `segmentation_valid`, a watertight print and walls above the printer's minimum. Adding breeds to a family is how breeds share a mesh; the Studio editor shows each family's `mesh_id` and the breeds of every other family on it ("shared with"), and the release lists them per mesh. Part variants stay optional and per mesh (the proxy template keeps its own), so a release no longer needs a part in every region. A textured mesh is the base layer of a composition: the export and the kiosk shader tint its texture per channel by base colour / `coat_hex` (the texture's mean outside the eyes and nose, computed when packing; the texture is resampled to the atlas size so screen and print sample the same texels), then layers, stamps, eyes and nose as before; a composition on a textured mesh starts untinted with no extra layers. The batch summary's `parts_sets_published` becomes `meshes_published`; gate 8 needs 15 published meshes from 20 figurines. The fixture pack is regenerated by the pipeline (each pet keeps its `figure_mesh.npz`), so the mock server curates real figure meshes; the template-delta extraction and its QC remain for variants within one mesh and are tested on template variants.
120. **Stage F runs its Blender work as two processes side by side.** The print mesh (voxel remesh, exact booleans, decimation; about 25 s at the Mac profile's quality) is mostly single-threaded, so the paint check and the preview (Draco GLB, thumbnail, 36 turntable frames; about 21 s) now run in a second bpy process at the same time. A library export on the 4-core cloud host went from 55 to 61 s (borderline against gate 7's 60 s) to about 40 s, and every pipeline job's Stage F gains the same. The worker logs each Blender task's time.
121. **Tripo part segmentation, an experimental per-job switch (API 3.8.0).** Tripo's mesh segmentation (`POST /v3/mesh/segment`, 40 credits; developers.tripo3d.ai/en/docs/mesh-segment, 2026-11-01) takes the model by file token, task id or URL and returns one GLB whose parts are separate meshes, without names. The Tripo manifest gains a `segment_model` capability (manual mode too: the operator segments in Tripo Studio and uploads the GLB), and the Tripo profiles a "Tripo part segmentation" switch, off by default, whose request fields (`model: v2.0-20260430`, the semantic beta, `segmentation_granularity: balanced`) live in the option's `segmentation.params`. With it on, Stage E uploads the shape, keeps the result as `segmented_parts.glb`, maps every vertex to a Tripo part by nearest vertex, and snaps our labels to Tripo's cuts: a part whose vertices are at least 60 % one schema part takes that name throughout; a part that mixes labels keeps ours. The schema still names every part, so the rest of the pipeline and the library are unchanged. A failure or an unsupported provider keeps the template labels with a note; the job never fails on it. Whether it beats the template labelling is judged on real jobs (compare `parts.png` with the switch off and on); cross-mesh parts (Tripo's part completion) wait for that verdict. The Tripo profiles' switch notes no longer describe the retired wrap.
122. **One responsive customer app in Vue, packaged with Capacitor (Nishant, 2026-11-01).** The customer app goes to the app stores and to kiosks, on screens from phones to desktop landscape, so it is rebuilt in Vue 3 (Vite, Pinia, Tailwind, plain three.js) as `apps/customer`, responsive throughout, with a runtime mode: `kiosk` (fullscreen touch, idle wipe, on-screen keyboard, five-tap staff panel, no accounts) or `app` (the store app and the browser: system keyboard, normal navigation). Capacitor packages the same build for iOS and Android; kiosks run it in a locked Android tablet, an iPad with Guided Access, or Chromium/Electron in kiosk mode. Flutter was checked first: Flutter Scene 0.19 now runs on every platform with custom GLSL materials and frame capture, but it is pre-1.0 ("minor releases can carry breaking changes") and a port would rewrite the 3D layer, the pattern shader and the byte-exact stamp rasteriser in Dart and re-prove print = screen, so it is not adopted. Step one moves every framework-free part of the viewer (release meshes, deltas, the pattern material, the stamp rasteriser and its golden test, the library loader, the breed composer) into `@petpop/scene`, adds a plain three.js stage (fit, spin, orbit, picking) and a `ComposedFigure` class, and has the React viewer re-export it, so the React kiosk and Studio run unchanged until each is retired. Studio follows the customer app; the hosted backend that app-store orders need is a separate decision. Step two (done): every customer screen in Vue with `@petpop/ui-vue` components; layouts stack on phones and sit side by side from tablet landscape up (`landscape:md:`); Playwright runs every screen test and the walkthrough on kiosk (540x960), phone (390x844), tablet (1180x820) and desktop (1440x900) projects, and gates 0, 1, 2 and 7 run against `apps/customer`; Storybook (`@storybook/vue3-vite`) has a story per screen with a mode switch; the API serves `apps/customer/dist`; the React kiosk is deleted. In app mode the text fields are native inputs (the system keyboard); the API origin is `VITE_API_ORIGIN` for native builds, with CORS for the Capacitor origins. Step three (done): `npm run bundle:native` prunes the web build to what a device needs (the app, the Draco WebAssembly decoder, the attract loop's six figurines in `src/showcase.json`: about 7 MB, from 82 MB) into `dist-native`, Capacitor's `webDir`; gate 1 runs the walkthrough on it. The asset base is absolute (`/`): the phone result page lives at `/r/<token>`, and Capacitor serves the build at its origin's root. Step four (done): Studio in Vue, desktop first: a top bar, screens that use the width (Build beside its live preview, the batch list beside the builder, the library editor beside its grid, the manual task beside its list) and stack on a tablet; native text fields (the on-screen keyboard is the kiosk's). `VITE_MODE_LOCK=app` keeps Studio in app mode whatever a kiosk on the same origin remembered. Playwright runs on a desktop (1440x900) and a tablet in portrait (820x1180); the tablet run skips the three tests that change the shared mock server's library, releases and manual inbox. With Studio ported, `@petpop/viewer` and the React half of `@petpop/ui` are deleted; the theme CSS moves to `@petpop/ui-vue/styles.css`. A screen on its way out takes no pointer events, so a quick second tap lands on the new screen.
123. **The hosted backend is this FastAPI backend, deployed (proposed, Nishant, 2026-11-01).** App-store orders need a
   backend on the public internet; it stays Python and FastAPI, and more than that, it is this backend: the same
   contract, the same workers and Stage F, the Compose mode already running on Postgres, Redis and S3 (`make up`).
   Not a second service: one codebase means one contract (`openapi.json`), one export path (print = screen) and one
   set of gates. What it adds, each behind a contract version bump: a public `/app` surface beside `/kiosk` (a
   customer's device instead of a store kiosk session), customer identity (email link or Sign in with Apple, which
   the App Store requires once any third-party login is offered), payment for a physical product (Apple and Google
   allow an external processor such as Stripe for physical goods, so no in-app purchase), a shipping address and an
   order status the app polls or is pushed, and fulfilment that routes a paid export to a print location. Hardening
   for the open internet: per-device tokens and rate limits on the public routes, CORS narrowed to the app origins,
   HTTPS at the edge, Studio and the staff routes behind their own login (and preferably a private network).
   The GenAI stages stay on the Tripo API, so the host needs no GPU: the API and a CPU worker for Stage F (Blender
   via `bpy`) fit a small VM or a container platform. Open for Nishant: the host (a VM with Compose is the shortest
   path), the payment provider, and whether Studio runs hosted or stays in the shop; each is a paid service, so each
   is his call (CLAUDE.md). Nothing is built until those are chosen.
   Chosen so far (Nishant, 2026-11-01): AWS, Singapore region, an EC2 instance running the Compose stack (x86: `bpy`
   has no Linux ARM wheel, so no Graviton); Studio self-hosted in the shop, chosen by a deployment setting that
   `make up` honours; PayNow must be offered. Then (2026-11-02): CloudFront as the CDN, HitPay as the payment
   provider (decision 125), kiosks talk to the cloud (decision 124). Still open: whether app customers sign in,
   whether app orders are delivered or collected in the shop, how a customer hears the figurine is ready, and the
   price.
124. **Deployment roles and the shop-to-cloud sync (Nishant, 2026-11-02).** One setting, `PETPOP_DEPLOY` (`all` |
   `cloud` | `studio`), decides what a process serves and runs: the cloud serves the customer app and `/kiosk` and
   runs the kiosk export worker; the studio serves Studio and `/studio` and runs the studio worker; `all` is one box.
   A route of the other role answers 404 (one contract, one app; nothing is compiled out). `make up` reads the role
   from `.env` and starts the matching Compose profiles (`scripts/compose.sh`), with Postgres and MinIO only when
   `DATABASE_URL` and `S3_ENDPOINT` do not point elsewhere (RDS, `S3_ENDPOINT=aws` with the EC2 instance role) and
   Caddy for TLS when `PETPOP_TLS_DOMAIN` is set. Kiosks talk to the cloud. The shop only calls out: a sync agent in
   the studio's API process pushes release bundles (the cloud verifies them with the shared `PETPOP_RELEASE_KEY`),
   pulls bespoke requests and runs them under the cloud's job id, returns their customer-facing files (the result
   page stays on the cloud, Studio shows its link), and pulls finished orders' print bundles into the shop's
   fulfilment folder. The `/sync` routes sit behind a shared bearer token (`PETPOP_SYNC_TOKEN`) and are a protocol
   between two copies of this backend, which always ship together, so they are not in `openapi.json` (the app
   contract) or the mock server; `tests/server/test_deploy_roles.py` runs both roles in one process. Polling every
   15 s keeps the shop free of inbound ports; a bespoke request is minutes of work, so the delay does not matter.
   Studio's own one-offs keep their result pages on the shop machine. docs/DEPLOY.md is the runbook.
125. **Payment for an order: HitPay, PayNow and cards (Nishant, 2026-11-02; API 3.9.0).** PayNow is required in
   Singapore and HitPay's PayNow fee is the lowest of the providers compared (0.65% + S$0.30 from S$100, 0.9% below,
   per its pricing page; Stripe's is about 1.3%). `PETPOP_PAYMENTS` picks `off` (the default: pay at the counter),
   `fake` (tests and demos: a "simulate payment" button) or `hitpay`. The session says whether and how the server
   takes payment (`payment`: price, methods, provider); `POST /kiosk/compositions/{id}/payment` starts one for an
   ordered composition (PayNow: the QR payload the app renders, from HitPay's `generate_qr`; card: HitPay's hosted
   checkout URL, opened in the app or shown as a QR on a kiosk), a new call replaces a pending one;
   `GET .../payment` refreshes a pending payment from HitPay (the fallback when a webhook is missed);
   `POST .../payment/simulate` exists for the fake provider only. HitPay's dashboard webhook (JSON, `Hitpay-Signature`
   = HMAC-SHA256 of the raw body with the salt) marks a payment paid at `POST /api/v1/payments/hitpay/webhook`, a
   provider-to-server route outside the app contract. The export starts as soon as the order is placed, so the
   figurine is ready when the payment lands; the print bundle goes to the fulfilment folder (and to the shop's sync)
   and the result page link appears only once the order is paid. HitPay's key and salt are environment variables,
   never committed. Price: `PETPOP_PRICE_SGD` (a placeholder until Nishant sets it). Payments in the app replace
   App Store in-app purchase: the figurine is a physical product.
126. **Customer accounts, guest checkout and notifications (Nishant, 2026-11-02; API 3.10.0).** Accounts sign in
   without passwords: a six-digit code to an email or phone (10 minutes, five tries, one every 30 s, ten an hour;
   stored hashed), or Sign in with Apple or Google, whose id tokens the server verifies against the providers'
   published keys (issuer, audience = our client ids, expiry, Apple's nonce). An account's email and phone are kept
   only once verified and are unique across accounts; Apple or Google bringing a verified email that an account holds
   signs in to that account and links the provider (Apple's private relay addresses make their own account until the
   customer adds an email). Adding an email or phone that another account holds, linking an Apple or Google sign-in
   that is another account's, and removing an account's last way to sign in are refused (409). Sessions are random
   bearer tokens stored as hashes (90 days, revoked on sign-out). Deleting an account (required in-app by the App
   Store) removes its sign-ins, sessions and devices and strips it from its orders. Checkout: a guest must give an
   email or phone (the order's contact, unverified, used only to notify), and may tick "create an account with it",
   which sends a code and places the order as the new account; a signed-in customer's own email or phone is used.
   A kiosk never remembers a sign-in beyond its session; the app remembers it on the device. Notifications: push to
   the account's app installs (Firebase Cloud Messaging for both platforms, free; one server integration), email
   (Amazon SES) and SMS (Amazon SNS) only when neither push nor email went, as SMS is the dearest; each event once
   per channel, from a background thread. Events: order confirmed, ready to collect (a staff button on the kiosk's
   ops panel), one-off ready (when the studio returns it). SES and SNS are paid per message, so they ship off
   (`log`) until Nishant enables them (CLAUDE.md); development servers return codes in the response so screens and
   tests can show them. The same `Accounts` service backs the mock server (a throwaway SQLite file, fake providers),
   so both servers behave identically. Client plugins: `@capgo/capacitor-social-login` (Apple and Google, native and
   web) and `@capacitor-firebase/messaging` (push). Pricing groundwork: an order carries a quote of line items
   (today one, the figurine at `PETPOP_PRICE_SGD`); options and extras become further lines in `backend/api/pricing.py`
   and the payment asks for the total.
127. **Breeds as part kits (Nishant, 2026-11-03).** The library changes from labelled whole meshes with region
   deltas (decisions 116 to 119) to kits: per breed a head, a torso, a front leg, a hind leg and a tail, each with
   variants, assembled at joints. The torso carries six attachment points (head, four legs, tail), each a position,
   an axis out of the torso and a twist; every other part a pivot, an axis into the part and a twist. Legs turn about
   the socket axis to one of three twists 120 degrees apart; the head turns freely about all three axes within its
   limits; the tail is fixed. Front and hind legs are authored as the pet's left and mirrored for the right (pivot,
   axis and twist mirrored, so a symmetric pose has equal indices). Customers choose torso variants (shape) and, where
   defined, leg and tail variants, from their own breed only (Nishant's choice); poses come from a per-breed allowed
   list, one at first. Markings: one texture layout per part kind shared across breeds and variants, a mask per part
   kind per pattern (Nishant's choice); heads may split per breed later. Parts are authored by Nishant as labelled
   GLBs, split in place from one figure (frame: glTF, mm, +Y up, +Z front, +X the pet's left). Studio's rigging
   workbench makes the first guess analytically (the patch where each part touches the torso, refined to an open
   cut's centre; the axis from there into the part; legs supplied on the right are mirrored to the left), then lets
   him move pivots and attachments and turn axes in a 3D viewport with symmetry on by default, set head limits and
   poses, and commit a versioned kit (`data/schema/part_kit.schema.json`). A separate Blender script consumes committed
   kits and compositions for the final mesh modifications. The geometry lives in `petpop_library/parts.py` with a
   TypeScript twin for the apps. docs/PARTS.md is the guide. Phases: the maths and proxy kits; the Studio part library
   and workbench; the Blender composition script; then the switch of releases, compositions, the customer app and
   the print export to kits.
128. **Guessed part sizes and draft figures (Nishant, 2026-11-03).** Each part is generated and exported on its own,
   so it comes at its own scale about its own origin and is not in proportion to the breed. The breed database
   (Nishant's `data/breeds/dog_pebbles_simple.json`, 107 breeds, a superset of `dog.json`) states proportions in each
   part's prompt and a preset per breed; `petpop_library/part_sizes.py` turns them into millimetres per part in the
   kit frame (`data/breeds/dog_part_sizes.json`, regenerated by `scripts/guess_part_sizes.py`, checked current by a
   test). Model, in torso heights: torso length and width from its prompt; fore leg width from the build and leg
   type, height from its prompt's ratio; the standing hind leg reaches the same floor from the hip, its width from its
   ratio; the folded sitting leg from the standing one; head width from the size class (tiny 1.0 down to large 0.72:
   small breeds get bigger heads, as designer toys do) and muzzle, length from the muzzle, ears adding height or
   width; tail from the preset's length and the part type. The torso stays level in every pose (kits never tilt it),
   so the figure is as tall standing or sitting. Every breed is scaled to the same 90 mm height (one mandrel, one box),
   or to 120 mm nose to tail when that comes first (a placeholder like the mandrel's numbers; dachshunds and basset
   hounds come out about 46 to 53 mm tall). An upload (API 3.12.0: a `scale` switch, on by default, and `notes`) and
   the draft script fit each part's longest side to its guess with its textures kept, centre it, stand the torso on
   the floor, guess joints from shape (sockets from the torso's shape, not a part's arbitrary origin) and slide each
   leg variant along its axis to the floor; legs are taken as left legs. Mirroring a right leg applies only to parts
   split in place, and keeps the texture now too. The draft script composes the draft figure per variant; final
   authoring (Studio's workbench, then compose with `--modify`) starts from there. `fore_leg` and `hind_leg_sitting`
   are accepted as names (the front leg; the hind leg's `sitting` variant).
129. **A texture template per breed head (Nishant, 2026-11-03).** Amends decision 127's markings: every breed's head
   has its own texture template (`uv_layout` `<species>-<breed>-head-<n>`), and so its own masks for head markings
   (blaze, mask, spots and the like), shared by that breed's head variants. The torso, legs and tail keep one layout
   each, shared across breeds and variants, with a mask per pattern. The kit schema checks the names; the per-part
   markings of the P6 switch read a head's masks from its breed's template.
130. **A shared library of torsos, legs and tails; a head per breed (Nishant, 2026-11-03).** Torso, leg and tail assets
   are shared among the breeds, named by the breed database's part types (6 torsos, 4 front legs, 3 hind legs and the
   sitting `sitting_fold`, 9 tails), and rigged once (breed id `shared`, files `shared__<kind>__<variant>.glb`); each
   breed brings its own head and its default texture configuration (colours, pattern, markings: `preset.colour`).
   One shared variant spans very different proportions across breeds (the `paw` front leg is barely taller than wide
   on a corgi, three times on others), so each breed **stretches** every shared part per axis (Nishant's choice):
   first the size guess (a variant the breed's row names fills its guessed box; any other keeps its shape at the
   breed's scale, clamped to 0.4 to 2.5), set in the workbench. A shared part's joints and sockets stretch with it
   (`s * point`, `s * axis` renormalised), in `petpop_library.parts` and its TypeScript twin alike (golden-tested).
   Each breed **allows** some variants per kind (Nishant's choice): first its own part types, the defaults; the
   curator offers more. Defaults: one set in the workbench, else the breed's own part, else its part type from the
   library. Poses may swap variants in; a breed whose poses were never changed gets the database's sitting pose (hind
   leg `sitting_fold`) as its default once that leg is in the library. Kits are `kit-2` (API 3.13.0): parts carry
   `shared` and `stretch`, the kit `allowed` and `texture`, poses `variants`. Editing a shared part marks every
   breed's kit as changed. The size table is keyed by part type, and the shared library is fitted to the median of
   the breeds using each variant. Composition stands the figure on the floor, since a breed's stretch moves its feet.
   The draft script now runs Studio's own part library on a throwaway database, so a draft guesses exactly what an
   upload would.
131. **A per-breed parts file; torso presets with socket offsets; breed head variants (Nishant, 2026-11-07).** The breed
   database stays a description of bodies; which parts each breed uses is defined separately, in
   `data/breeds/<species>_breed_parts.json` (`petpop_library.breed_parts`): per breed and kind the variants it offers and
   its default, per variant its stretch (null: the size guess), per torso variant its presets, the sitting variant and
   the default texture. Studio seeds each breed's kit from it (it no longer reads the breed database for that);
   `scripts/make_breed_parts.py` seeds new breeds from the database's part types and never overwrites an entry. Each
   torso variant on a breed has **named presets**, the customers' shape choices (Nishant's choice among ranges, presets
   or both): the first is the default (the variant's own stretch); each other has its own stretch and **socket
   offsets**, per slot a translation (mm, figure frame, on the stretched torso) and a rotation of the socket's frame
   (Euler degrees, Rz Ry Rx, about the socket), so a breed can move and turn where its head, legs and tail attach
   without its own torso. Offsets mirror with their slots (x of the translation, y and z of the rotation negated) and
   are in `petpop_library.parts` and its TypeScript twin alike (golden-tested). In the workbench, socket edits on a
   shared torso, or on any preset but the default, set the breed's offset for the shape previewed; the breed's own
   torso's default shape edits its sockets. Heads stay breed-specific, with variants (`<breed>__head__<variant>.glb`).
   Kits are `kit-3` (API 3.14.0: `Part.presets`, `PartKitSetup.presets`); compositions choose a torso variant and a
   preset (`compose_parts.py --preset`); drafts compose every shape.
132. **The breed's default texture is edited in the workbench (Nishant, 2026-11-07).** Colour A (base), optional B
   (secondary) and C (tertiary, new in API 3.15.0, for tricolour patterns), each a hex and an optional name; the pattern;
   the markings (lower-case names with underscores, at most 20, the names per-part masks are made for). The editor
   offers the breed database's patterns and markings (a unit test keeps the list complete) and takes others typed.
   Edits go to a working copy and are saved one at a time with the latest copy, so quick edits never undo each other;
   a colour picker saves once it settles. Found on the way: leaving the rigging workbench never worked, since three
   r169's TransformControls.dispose() throws (it calls traverse, gone from the controls); the workbench now detaches
   and frees the gizmo itself. And a kit whose texture had an unnamed colour failed its schema check on commit; colour
   names may be null.
   And two races the gates caught on the tablet run: torso-shape edits made quickly (a rename, then a stretch) could
   undo each other, so shape edits now apply locally at once and are saved one at a time with the latest list; and a
   save's answer landing while a field was being typed reset the field, so the workbench's typed fields keep what is
   typed until it is committed (Enter or leaving the field).
133. **The switch to part kits begins: releases carry kits and masks (P6a, 2026-11-07).** Markings and patterns on
   part kits are masks on texture templates: greyscale PNGs in a template's UVs (`<uv_layout>__<name>.png`, uploaded
   with the parts, kept greyscale, 64 to 4096 pixels), named as the breed texture names its pattern and markings. The
   base colour (A) covers every part; the pattern's and markings' masks paint colour B; a mask named `<name>_c` paints
   colour C (tricolour). Release 3.0 adds `kits` (each breed's latest committed kit-3 document plus its label, part
   files packed by content as `parts/<sha256>.glb` so a shared part is packed once) and `masks` (the masks on the
   templates those kits use, `masks/<uv_layout>/<name>.png`); each kit is checked against the kit schema and its
   files against the bundle. A release may now carry kits and no whole-figure family; one with families still needs
   a pattern layer. Releases keep their whole-figure content, so breeds without a kit work as before; 2.0 bundles stay
   valid. API 3.16.0 (`PartKit.masks`). The rest of the switch follows: compositions of kits, the customer app
   assembling parts, and the print export composing them.
134. **Composition 3.0: a figure of part kits (P6b, 2026-11-07).** For a breed with a part kit in the release, the
   order record names the breed, its kit version in that release, a variant per kind, the torso's shape (preset), a
   pose and the texture (colours A to C, pattern, markings), with the pet's name and eye and nose colours
   (`data/schema/composition3.schema.json`; the OpenAPI `Composition` is 2.0 or 3.0). The kiosk checks it against the
   kit: the version, each variant offered on the breed, a shape of the chosen torso, a pose the breed allows. A pose
   that swaps a variant in (sitting: the hind legs) overrides the composition's for that kind. Figures of part kits
   start without the whole-figure designer's paint stamps and extras (shells), and a bespoke job cannot start from
   one yet; they can come later. API 3.17.0.
135. **The print export composes kits (P6d, 2026-11-07).** A composition 3.0's export takes the breed's kit from the
   release it names and builds one figure mesh (`petpop_library.kit_figure`): the parts placed by `compose_plan` (the
   pose's own variants win), stood on the floor, turned to the print frame (Z up, -Y front), grouped by slot (body,
   head, legs, tail, as the segmentation schema names them) with landmarks estimated from the parts. Each distinct
   part is painted in its own UVs and becomes a tile of one albedo atlas, its UVs moved into the tile inset by a
   4-pixel gutter of repeated edges (UVs on a tile's edge otherwise sampled the next tile). The print half of Stage F
   is unchanged; its CPU fallback closes and fuses each part separately (a figure of parts is not one surface), and
   extras' anchors are computed only when there are extras. The part's own GLB texture is for Studio's preview; the
   print's colours are the composition's. The manifest's `source` names the breed and kit version. Gate 7 runs a
   figure of parts from upload to print, on the CPU and in Blender.
136. **The customer app designs figures of parts (P6c, 2026-11-07).** When the release has a kit for the chosen breed,
   the design store works on a composition 3.0 instead of a mesh composition: `KitFigure` (`@petpop/scene`) loads the
   part GLBs, places them with the same `placement` as Studio and the print (stretch, shape offsets, pose, the pose's
   own variants), stands the figure on the floor and paints each part on the CPU from its template's masks with the
   print's rules (`paintTile`, unit-tested against `kit_figure.paint_tile`), caching geometry, masks and textures.
   Shape offers bodies (torso variant x shape), legs, tail and head when more than one is offered (a variant a pose
   swaps in comes with its pose), and poses; Markings offers the coat, the markings the breed's parts have masks for,
   their colour, a third colour, eyes and nose. Paint and Extras are hidden for these breeds. A release of kits only
   loads (no whole-figure mesh needed). The dog fixture release carries a Labrador kit from the proxy parts (projected
   UVs, drawn masks), so the app's tests design, order and pay for one. Found on the way: framing a figure measured
   its parts in world space and fed the stage's own centring back in, pushing it off screen after the first change.
137. **Variable pricing: options and extras as quote lines (2026-11-07).** What an order costs is read from the
   composition with a price list, `config/pricing.json` (placeholder prices until Nishant sets them;
   `PETPOP_PRICE_SGD` still overrides the figurine): the figurine, then each extra by kind (a shell part's kind; `*`
   prices any kind the list does not name, so a new kind of extra needs no code), then options by rule: hand-painted
   spots, each marking beyond a free count (10, so it never charges for a breed's own look until set), a torso shape
   other than the standard one and a pose outside the free list (per id or `*`; 0.00 for now). A line priced 0.00 is
   left out. `POST /kiosk/quote` prices a design as it stands without saving it (API 3.18.0), so the customer app
   shows the price on the Design screen (tap for the lines) as extras come and go; the Order screen and the payment
   use the order's own quote. Both servers and the app's standalone mode price from the same file.
138. **Parts as OBJs, quads kept for Blender (2026-11-07).** A part may be uploaded (Studio, the draft script) as an
   OBJ with the MTL files it names and the textures they name, all in the same upload; quads and n-gons are welcome.
   Studio, the app and the CPU print path need triangles, so the OBJ becomes a textured, triangulated GLB as before
   (fitted to its size guess, rigged on it). The original is kept beside it, zipped with its MTL and textures
   (`<key>.obj.zip`), with the matrix that fits it (the draft's front turn, then the size fit): the kit records it as
   the part's `source` (kit schema; API 3.19.0 adds `source_url` to a part), and `scripts/compose_parts.py` in Blender
   composes from the original, its quads as authored, moved by that matrix and then its placement (faces turned when
   the two mirror it). References in the OBJ and MTL are taken by file name alone (one folder). Releases leave the
   originals out: the app and the CPU print never read them. An MTL or JPEG that no OBJ in the upload names is
   skipped with a note; a missing one is noted and left out.
139. **A figure of parts is painted, dressed and made bespoke like any figure (2026-11-07).** Composition 3.0 gains
   `stamps` and `shells` (API 3.20.0). A stamp belongs to one slot and sits in that part's own frame (mm, before
   stretch and placement), so spots stay put when the pose, the shape or the other parts change, and a part swapped
   for another variant takes its spots with it. Symmetry writes the mirror explicitly: a leg's spot goes on the other
   leg at the same place (the right legs are the left ones mirrored), a centre part's at -x. A spot is painted on its
   own part only, so one over a joint stops at the seam (accepted for the POC). A slot with spots gets its own atlas
   tile; the others still share their part's. The screen paints exactly what the print does: masks are sampled
   bilinearly at texel centres in float64 in both (no browser or PIL resampling), and stamps use the atlas rasteriser
   on each part's own UVs (glTF's v flipped as the export reads it); gate 7 bakes every slot's tile in the browser and
   compares it byte for byte with the export's (found and fixed on the way: the export's UV padding wrapped round the
   image's edge). Extras use the whole-figure sockets, from the landmarks the kit figure estimates (a TypeScript twin
   on screen); the export places them as for any composition, and they are priced as before. Bespoke starts from a
   composition 3.0 too: its texture's colours, pattern and the markings a PetSpec names, its eyes and extras. Legs and
   tails keep only their stretch; the torso's socket offsets are the only offsets (Nishant, 2026-11-07).
140. **Gate 9: what runs now and what waits for people (2026-11-07).** `make gate-9` checks three things:
   - **Coverage** of the releases Studio published (var/releases/inbox), not the proxy fixtures. A breed counts as
     covered by a part kit or by a family on a generated mesh. A kit needs a mask for each marking its default
     texture names. Pattern layers are required only while some breed is still on a whole-figure mesh.
   - **The walkthrough from attract to a paid order** against the real backend, within the brief's 3 minutes, for a
     whole figure and for a figure of parts.
   - **Recognisability**, which is people's judgement (the final manual pass Nishant asked for). The gate reads a
     recorded result. `scripts/recognisability.py` makes the rating sheet: a self-contained page with each figurine
     rendered as the print paints it and four breed names, the key kept apart. It also scores the answers people
     download from it.

   Coverage and recognisability print SKIPPED until the seeded library and a recorded result exist, as the GenAI
   gates do on the mock profile.
141. **Anatomy-first part prompts (2026-11-30).** The pebble prompts (`dog_pebbles_simple.json`) built every part
   from an exact count of numbered pebbles ("made of exactly five ... pebble forms ... 2-3. two ear pebbles ..."),
   with `--no realistic anatomy`. The image generators followed the pebble scheme at the expense of breed
   recognisability and anatomical correctness (Nishant). `data/breeds/dog_breeds_anatomical.json`, derived by
   `scripts/derive_anatomical_breeds.py`, keeps everything breed-specific those prompts carry and rewrites each one
   around the breed's real anatomy. Kept: proportions, topline and underline, ear set and carriage, coat features such
   as ruffs, beards and topknots, tail carriage, and colours. The finish stays smooth, matte and simplified (designer
   toy). The pipeline's needs stay too: one part per image, left legs, the front to the left, a base to stand on, a
   tail root, empty eye sockets for the inserts, a plain white background. `pebble_counts` is dropped; `part_types`,
   `preset` and `surface` are unchanged, so the size guesses and the per-breed parts file read either file alike. The
   prompts page uses the new file and keeps ticks per database.
   Revised the same day to the schema of Nishant's Cane Corso head, the aesthetic he wants: a few smooth, slightly
   rotund triangular pebble forms fused with soft joins, named for the anatomy they make (a broad rounded triangular
   skull, a short, broad rounded triangular muzzle, small rounded triangular drop ears), one sentence on what makes the
   breed recognisable ("A broad, square skull."), the designer-toy style, a small rounded triangular nose, no counts,
   no numbered lists and no colours (the breed's texture paints it). Heads keep the eye sockets for the eye inserts.
   Skull and muzzle come from the breed's preset; ears and coat features (topknot, ruff, beard, brows, mane, crest)
   from the pebble prompts, which also give the other parts' proportions; skin details (cheeks, jowls, brow folds,
   muzzle pads) are left out, as in his example. The head sentences are written per breed in
   `data/breeds/dog_head_notes.json`, the place to edit them.
142. **Both styles for every breed (2026-11-30).** Nishant generates each breed's parts in both styles, anatomical
   (decision 141) and pebbles, so the prompts page treats style as a dimension beside the part: one page, one
   progress file (`data/breeds/dog_part_prompts.progress.json`, keys `breed|part|style`). The anatomical part is the
   default variant. The pebbles one is a variant of its own in Studio, so both upload side by side: a head
   `<breed>__head__pebbles` (a breed head variant, decision 131), a shared part `shared__<part>__<variant>_pebbles`.
   Whether customers choose a style, or one style wins per breed, is left for when both are generated.
143. **Pebbles as one sculpted pebble (2026-11-30).** The pebble prompts built each head from a counted set of pebbles
   fused together with visible seams. Nishant wants the look of a single sculpted pebble, with softly scalloped joins
   where folds would normally be. `data/breeds/dog_pebbles_sculpted.json`, derived from the pebble database by
   `scripts/derive_sculpted_pebbles.py`, is what the prompts page now uses for the pebbles style:
   - Heads are "sculpted as a single smooth, slightly rotund triangular pebble form". Their features (ears, cheeks,
     jowls, brows, topknots, beards, ruffs) flow out of that one form, each set off by a softly scalloped fold where the
     animal has one. There are no counts, numbered pebbles or seams.
   - The torso, legs and tail were one pebble already. Their prompts now say "sculpted as a single", and the legs gain
     a softly scalloped fold at the wrist, the hock or the seated fold.
   - `--no extra forms` becomes `--no seams --no separate pieces`.

   Shapes, colours, views and file names are unchanged. `dog_pebbles_simple.json` stays as it is: it is the source of
   both derived databases.
144. **A breed's own head forms (2026-11-30).** The anatomical head forms come from the pebble prompts, which miss what
   typifies some breeds: the Japanese Chin's feathering, the Wire Fox Terrier's furnishings (Nishant).
   `dog_head_notes.json` now takes per-breed `forms`: `ears` replaces the breed's ear form, `extras` its coat-feature
   forms. The Japanese Chin has a swept-back mane framing the face from the cheeks and wide-set drop
   ears trailing long feathering; the Wire Fox Terrier a jutting, squared brow, a full beard and moustache blocking off
   the muzzle, and V-shaped ears folded forward. Hair is always one smooth form with a shape and a direction, like the
   Chinese Crested's "long, swept-back crest flowing from the top of the skull", which keeps the pebble look. A first
   wording in strands, whiskers and tufts made the Chin faithful but too intricate (Nishant).
   The same treatment then went to 37 more breeds whose pebble-derived heads missed what typifies them:
   - long-coated toys get falls of coat and moustaches (Shih Tzu, Maltese, Lhasa Apso, Yorkshire Terrier, Havanese,
     Pekingese, Tibetan Spaniel, Long-coat Chihuahua);
   - poodles get ears covered by a fall of coat, doodles a rounded halo of coat framing the face, the Bichon a
     powder-puff halo;
   - spaniels and setters get ears trailing a swept-down fall of feathering;
   - wire coats get the Wire Fox Terrier's squared brow and beard (Schnauzers, Scottish Terrier, Airedale, Wire-haired
     Dachshund, German Wire-haired Pointer, Brussels Griffon);
   - the Jack Russell and Airedale get V-shaped ears folded forward;
   - skin-defined breeds get their identifying folds and jowls back as single forms (Shar Pei, Bloodhound, Basset,
     Bulldog), the one exception to leaving skin out.
   The poodles' topknot became "a tall, rounded topknot of coat", and their sentence names the clean-shaven muzzle
   under it, the contrast that makes a poodle's coat read. The pebbles style (decision 143) takes the same per-breed
   forms in place of its pebble prompt's ears and coat features, each set off by a softly scalloped fold, so both
   styles carry them; the anatomical-only head sentences stay out of the pebbles prompts.
   The Coton de Tulear's topknot (not the breed's look) gave way to its own: a soft, rounded cloud of coat framing the
   face, a soft beard and moustache, and ears covered by a fall of coat merging into the cloud.
145. **One breed list (2026-11-30).** The app's breed list (`data/breeds/dog.json`) had the original 62 dog breeds; the parts
   pipeline's database (`dog_pebbles_simple.json`) has 108, the English Pointer added today. The app now lists all 108,
   each entry the database's own id, label, hint and preset, in its order, so customers can pick any breed a kit can be
   made for. The free-text parser makes every word of a breed's name an alias, so the later names' descriptive words
   ("long", "coat", "soft", "silky", "wire", "old", "water", "fox", "chin", "wheaten", ...) and shared nations are
   now generic, as "english" or "toy" already were, and the variants written "Breed (Variant)" have nicknames
   ("long-haired dachshund", "long coat chihuahua"); "pointer" alone is the English Pointer, as breed registries name
   it. The English Pointer's liver is the palette's "chocolate", as the German Shorthaired Pointer's is.
146. **Singapore's HDB-approved breeds (2026-11-30).** The breed list now covers 58 of the 62 HDB-approved breeds
   (`data/breeds/sg_hdb_approved_dogs.json`, `scripts/hdb_coverage.py`), up from 35, and all of Project ADORE.
   - **New breeds with no close match (14):** Affenpinscher, Australian Terrier, Bolognese, Cesky Terrier (the list's
     Bohemian and Czech Terrier), Chinese Temple Dog, Dandie Dinmont, German Hunting Terrier, Lakeland Terrier,
     Löwchen, Manchester Terrier, Norwegian Lundehund, Sealyham Terrier, English Toy Terrier (the "Small English
     Terrier") and Russian Toy (the "Toy Terrier"), taking the FCI breeds where the list's names are ambiguous.
   - **Close relatives that differ in more than size (8):** Phalène, Griffon Belge, Petit Brabançon, Smooth Fox
     Terrier, Norwich Terrier, English Toy Spaniel, Toy Fox Terrier, and the Hairless Dog (the small Peruvian or
     Mexican type; the Chinese Crested is listed apart).
   - **Left as a resized existing breed, per Nishant:** the Welsh Terrier (Airedale), Small Spitz (Pomeranian),
     Volpino Italiano (Japanese Spitz) and Chinese Imperial Chin (Pekingese).

   Each new breed's body parts are an existing breed's shared variants, relabelled and recoloured; its head is written
   in the pebble template with its own forms (decision 144). The parser folds accents ("Löwchen") and knows the HDB
   list's names for these breeds. The Chinese Temple Dog is listed as the Fu Quan (`fu_quan`, Nishant); "Chinese
   Temple Dog", "foo dog" and "fu dog" still find it.
147. **Bulk intake of the breed-specific dog-head OBJs (2026-12-03).** `scripts/import_dog_heads.py` audits the supplied
   `<breed>__head.zip` files against the complete dog database and imports them through Studio's existing OBJ path
   (decision 138), never by copying them into `assets/` or replacing the proxy fixtures. The supplied ZIPs remain
   untouched. An in-memory normalised copy flattens folders and repairs unresolved Tripo texture aliases by semantic
   map role; absent optional metal/roughness maps are reported, not synthesized. The size guess remains decision 128's
   per-breed table, applied once, and source-frame orientation exceptions are explicit in
   `data/breeds/dog_head_import.json`: a yaw about +Y, then a roll about the front axis +Z, each measured by mirror
   symmetry and render review (2026-12-04: the Toy Fox Terrier -90.5/-2, the Doberman -12.75/-2.75, the English Toy
   Terrier +9/+2.5, the Australian Cattle Dog -3/-0.5; Nishant spotted the residual roll).
   The stored `.obj.zip`
   retains quads and n-gons, with the upload/orientation transform in its source matrix; GLBs for Studio and the apps
   remain triangulated and now carry explicit base-colour, normal and packed metallic/roughness PBR textures rather than
   losing the latter maps in trimesh metadata. Every texture is fully decoded before import. Native Blender audits render
   front/side/top views and measure topology after an in-memory weld
   so UV/normal splits are not mistaken for holes. Imports are dry-run by default and cannot replace edited or committed
   parts. Release packaging is deliberately strict: every non-mixed breed needs a clean, complete committed kit, so the
   head library alone cannot publish a release and missing shared bodies are never filled silently with proxies.
148. **Constant library metal/rough values (Nishant, 2026-12-03).** The final library's derived GLBs have no metallic or
   roughness texture: both factors are 0.9 to start. Base colour and the normal map remain textures. Supplied metal/rough
   maps still remain in the Studio-side `.obj.zip` authoring masters, so this presentation decision does not destroy
   source artwork; release bundles contain only the derived GLBs. This supersedes decision 147's short-lived packed
   metallic/roughness-texture export. The constants live with Studio's OBJ conversion in `backend/api/part_library.py`.
149. **Base-colour-only library GLBs (Nishant, 2026-12-03).** Derived GLBs omit normal textures as well as metallic and
   roughness textures; base colour is sufficient for the final library. The constant 0.9 metal/rough factors remain.
   Normal and other supplied maps are still fully validated and retained in the Studio-side `.obj.zip` authoring masters.
   This supersedes decision 148's normal-map retention without changing the source artwork or mesh geometry.
150. **The first release is a bust: a breed's head, recoloured (Nishant, 2026-12-03).** No torso, leg or tail exists
   yet, so v1 prints a breed's head alone on the base disc and the customer changes only its colours; bodies, poses,
   painted spots and extras follow. A kit's **scope** is derived, never typed: a breed with no torso, leg or tail parts
   (its own or shared) commits as a head-only kit (kit-4, `scope: "head"`), checked for its head alone; once body parts
   exist the same breed commits as a full kit (`scope: "figure"`) as before, so nothing incomplete is released by
   accident and no proxy body is substituted (decision 147 stands). A customer's design of a head-only kit is a
   composition 3.1 with `form: "bust"`: the head variant and its texture, no torso shape or pose. The print stands the
   head upright (the kit frame's +Y up, facing front) on the base disc, centred over it, scaled to `bust_height_mm`
   (`config/mandrel.json`, 60 mm to start) and sunk 2 mm into the disc so the voxel fuse joins them. A bust is priced
   by its own line (`config/pricing.json` `bust`, the figurine's price until Nishant sets one).
151. **Colour regions from each head's own texture (Nishant, 2026-12-03).** The generated heads' base-colour textures
   are two or three flat colour areas, but the kit painter ignores a part's own texture (decision 135), so each head's
   regions become masks in its template (decision 133): its surface colours are clustered in Lab; the largest is the
   coat (colour A); up to two further colours at least 4 % of the surface and clearly distinct (delta E >= 26) become
   the masks `markings` (colour B) and `markings_c` (colour C), named by the kit's default texture's pattern
   (`markings`), whose colours are the detected ones, so a head's default design looks like its generated artwork. The
   nose is the small compact region at the muzzle tip, the eyes a mirrored pair of small, compact, enclosed,
   front-facing regions above it; where the texture does not show them (a black nose on a black coat, eyes never
   painted) no mask is made and the customer is not offered that colour, until a curator adds one in Studio.
   `scripts/derive_head_regions.py` writes the masks, a review page and a report; applying uploads the masks, removes region masks
   a breed no longer has and sets the default texture, leaving committed kits alone.

152. **Studio shows a bust and its colour regions (Nishant, 2026-12-04).** The rigging workbench assumed a figure: a
   head-only kit opened on an empty assembled view, and its region masks were visible only on the import's review page.
   A head-only kit now opens in bust mode: the head painted with its regions exactly as the kiosk paints it (the same
   `@petpop/scene` KitFigure over the kit's masks), or in its own generated texture; its colours named for the regions
   (coat, markings, third); each region's mask (markings, markings_c, eye, nose, and any other on the head's template)
   with its PNG, what it paints, and replace, add or remove; preview eye and nose colours; and the commit. Joints,
   variants and poses are hidden: they are for figures. The painter paints only the masks the texture names, so in bust
   mode the texture follows the masks (pattern `markings` while that mask exists, a colour B and C for the masks that
   need them), as `derive_head_regions.py` sets it. API 3.23.0: each part's `uv_layout`, a kit's `mask_urls` (signed,
   versioned by content so a replaced mask is fetched again) and `DELETE /studio/parts/{species}/{breed_id}/masks/{uv_layout}/{name}`
   (curator; every kit of the species then has changes to commit, as when a mask is uploaded). Replacing a mask is an
   upload under its template's name, which Studio does for the curator.

153. **`make dev` reads the logins from `.env`, and the configured staff password wins (Nishant, 2026-12-04).** `.env`
   is the Docker stack's file: its database, storage and GenAI profile must not reach `make dev`, which runs on SQLite,
   `var/` and the mock profile. So `make dev`, `make api` and `make worker` load only named keys from it
   (`scripts/dev_env.sh`; `DEV_ENV_KEYS`: the Studio logins, the staff token and the Tripo key and URL), skip empty
   values, and let a value already in the shell win (`scripts/env_pick.py`, no new dependency). Staff accounts were created once and never updated, so a password set
   after the first run had no effect; `seed_staff` now also rehashes a configured account whose password no longer
   matches. Config is the only source of staff passwords, so nothing is lost; accounts the config does not name are
   left alone.

154. **The symmetry conditioner conditions only where the mirror changes the shape, and judges each place against the
   original (Nishant, 2026-12-04).** The first full run passed 108 of 129 heads, and 85 % of the failing seam points
   were symmetric midline features, a lip cleft, a chin cleft or a fur valley, which the original head already had and
   which its mirror reproduces; on the heads that passed, the conditioner had been softening those same grooves.
   `scripts/adaptive_symmetry_conditioner.py` now keeps the original surface (a BVH, before the cut) and measures, at
   each seam vertex, the crease the original had there: the kept side's normal against the original other side's.
   C1 removes only the cross-seam slope beyond the one whose mirror makes that crease; C1 and C2 are weighted by how
   much the mirror adds to it (none up to Symmetric Tolerance, 2 degrees, full from 5), so a symmetric seam is left
   alone. The verdict is local: each seam edge and vertex, band edge and band vertex is held to the looser of the
   surface-wide limit and its own value in the original (crease from the BVH, band dihedrals from the kept half,
   curvature roughness where the seam is left alone) plus the tolerance, and a check passes while at most 5 % are
   over, the p95 the global checks used. Seam points the original itself creased beyond the limit are reported under
   `midline_features`. A half with no other side, or Symmetric Tolerance 0, conditions everywhere towards a smooth
   seam, as before. The English Toy Terrier's orientation override becomes yaw 13.25 degrees (from 9), roll 2.5 kept:
   a search on the surface distance between the head and its mirror halves its mirror error, which the earlier
   vertex-based search had missed; a re-import picks it up. The Fu Quan is asymmetric at the jaw and throat and stays
   a manual case.

155. **A head can be accepted by eye when its seam fails the checks (Nishant, 2026-12-04).** The Fu Quan's best
   symmetry plane is already X = 0, but its lower half is asymmetric (it mirrors 1.3 to 2.5 mm off at the jaw and
   throat), so its conditioned seam keeps creases beyond the limit (6 % of seam edges with the positive side and
   Blend Rings 6, against 5 % allowed). Wider bands pass the checks but deform more of the head, and the result as it
   was looks right. `data/breeds/dog_head_import.json` gains a `conditioning` section naming such a head, the one
   attempt to use and the reason; `scripts/condition_dog_heads.py` runs only that attempt and files the result under
   `passed/`, marked `accepted` with the checks it failed, so a `--force` rerun reproduces the decision instead of
   failing the head again. The checks themselves are unchanged.

156. **The symmetry conditioner makes the cut quads and keeps the seam an edge line on the plane (Nishant,
   2026-12-04).** Bisecting a quad mesh leaves a triangle where the plane cuts off a corner and a pentagon where it
   cuts off three; the heads had 46,258 cut faces, about 20 % of them triangles or pentagons. The seam must stay one
   line of vertices on the plane, edge to edge, for the UV seam and unwrapping that follow, so no repair dissolves a
   seam edge or makes a face cross the plane. Joining neighbouring cut faces does not help (they come from
   neighbouring grid quads, so the only good split of their union is the edge between them); each is repaired on its
   own, on the kept half before conditioning, so the conditioning and checks see the final topology. A triangle's
   seam edge is collapsed to its middle when no longer than 1.5 local edge lengths (one seam vertex fewer; the faces
   beside it keep their sides); a longer one is joined with a quad touching the seam at a corner, or subdivided into
   three quads. A pentagon whose seam edge is a sliver loses that edge; otherwise a seam vertex is added on its seam
   edge, where the quads come out squarest, and the hexagon split into two quads, or three around a new centre. Every
   vertex a repair makes or moves goes back onto the surface (seam vertices onto the plane), UVs are interpolated,
   and a repair whose quads would fold or bend a corner outside 20 to 160 degrees (or past the face it replaces, never
   past 175) is not made: 63 faces per half are left over 38 heads, reported in each head's `quads_at_seam`. Faces
   the source mesh already had (513 triangles and 72 larger, mostly the Maltese, Vizsla and Schipperke) are not
   touched. Collapses up to 2.5 edge lengths left fewer faces but merged enough seam vertices to make the Dandie
   Dinmont's seam measurably more creased, hence 1.5. The local verdict (decision 154) now weighs its 5 % by length, not
   by element count, so it does not change with how finely the seam is divided: every head passes, the Chinese
   Crested narrowly on its last attempt (to be checked by eye), and the Fu Quan stays accepted by eye.

157. **A conditioned head's faces are grouped into face regions by geometry (Nishant, 2026-12-04).** The regions are
   eyes, nose, brows, muzzle, ears, crest and face (the rest), asked for to prepare UV seams and the unwrap; they are a
   finer labelling of the head for authoring, not a change to the frozen segmentation schema (`seg-1`, decision 116),
   whose head parts (head, muzzle, ears, eyes, nose) they refine. They are found from the shape alone: the heads'
   textures show eyes in 56 of 129 and a nose in 91 (decision 151), the meshes are too varied for a template fit, and
   no model weights may be downloaded. On the half x < 0, mirrored: per face its thickness (one ray inwards; ears and
   strands are thin), its relief above the surrounding surface at 0.03 and 0.10 of the head's size (creases and the
   nose pad; eye sockets), and crease-bounded patches (a watershed of the concavity from convex cores, kept apart where
   their boundary is mostly or at length a crease). The eyes come first, the deepest round bowl opening forwards, so a
   topknot can never be taken for the nose: the nose is the strongly convex pad on the midline below and in front of
   them, grown to the crease at its base. Ears are thin sheets or side patches behind the eyes that protrude, grown by
   a watershed against what is surely not ear (the top of the skull, the front, the midline), the largest piece kept.
   A crest is rough or stranded surface, or a crease-bounded dome, on top reaching the midline. Brows and the muzzle
   have no crease to follow and are placed by the landmarks (a band above each socket; in front of a plane through the
   stop). Later regions win, pieces under 0.1 % of the half join their neighbours. The grouped OBJ keeps every vertex,
   UV, normal and face of the conditioned OBJ and only gathers the faces into one block per region, so Blender's
   "Split by Group" gives one object per region; `regions.json` maps each face back. On the first run every head was
   labelled (2 s a head); the weak cases (hair ears, shaggy coats, two eye sockets under hair or folds) are listed in
   PARTS 1f for review by eye, with per-breed overrides in `data/breeds/dog_head_import.json` (`face_regions`).

158. **A head's face regions corrected by hand in Blender are taken back in, not redrawn by rule (Nishant,
   2026-12-04).** `group_head_regions.py --take-edit BREED FILE` reads the OBJ exported from Blender with its defaults:
   one object per region (named for it) to regroup faces, or one mesh to change the shape with the current regions
   kept. The edit must sit on the conditioned head; most of a hand edit is unchanged, so half its vertices must lie
   within 1 % of the head's size of the head's own, and when they do not the 24 axis turns and the usual unit scales
   are tried to say what went wrong. Vertices with the same coordinates are welded (split by group duplicates the
   border vertices exactly; no distance merge, which would close the midline seam). If every edited face is one of
   the conditioned head's, only the labels change and the conditioned OBJ is regrouped as a labelling run would;
   otherwise the edited mesh is written. Edits are kept in `face-region-edits/` and a batch run takes them in again,
   so relabelling never overwrites a hand correction. The contact sheets (`contact/face-regions-NN.png`) and the
   review page are rebuilt on every run from each head's `regions.json` and renders, and `--sheets` rebuilds them
   alone.

159. **The dog heads are prepared in numbered steps, each in its own numbered folder (Nishant, 2026-12-04).** 01 audit,
   02 inspect, 03 orient, 04 condition, 05 face-regions (room for 06 UV seams, 07 unwrap). Each is a script
   `scripts/heads/NN_name.py` that reads the step before it and writes `var/imports/dog-heads/NN-name/`; the scripts
   behind them moved into `scripts/heads/` under their own names, and `scripts/heads/steps.py` is the one list of
   steps and folders. `scripts/heads/run.py` runs a step by number or name, a range or all, and reports per head what
   is done, failed, not run or out of date, from the files alone (a step's output is out of date when its input is
   newer; step 03 rewrites a head only when its content changed, so rerunning it costs nothing downstream). Step 04
   now conditions step 03's oriented heads instead of orienting the ZIPs again itself, so a head is oriented in one
   place. The existing results were moved, not regenerated: `conditioned/oriented/` became `03-oriented/`,
   `conditioned/` `04-conditioned/`, `face-regions/` `05-face-regions/` (hand edits in its `edits/`); the earlier
   intake reports at the top of `var/imports/dog-heads/` were left as they were. Importing into the library,
   committing, packaging and the colour regions (1d) stay outside the steps: they start from the ZIPs.

160. **A head is unwrapped as one island with a seam down the back, plus its ears, and its artwork's diffuse colour is
   baked onto it (Nishant, 2026-12-04).** Step 06. The back seam is Nishant's rule: the midline edges behind the
   frontal plane through the rearmost face seen from the front (wherever it is: the furthest back plane wins). With
   that seam alone, Minimum Stretch folded 11 heads with long or hanging ears over themselves, so every ear is also
   cut off at its root along step 05's ear border (Nishant chose this for every head, not only where needed, so all
   breeds share one layout scheme), and split into its two sides, since a flap cut off is still a folded mitten. The
   layout is stood up (the face's midline vertical, the top of the head up), packed without turning and centred.
   Blender's Minimum Stretch is unstable on some heads (an island laid on a point, or blown up to 10^10), so it is
   tried on a fresh UV map with other settings and then Angle Based, keeping the first acceptable layout. The bake is
   an Emission bake of the base-colour texture through the old UVs (one sample, no light): a pure copy of the
   texel colour, purer than a Diffuse bake with only Color, which multiplies by (1 - metallic). Metallic, roughness
   and normal maps are dropped. The shading visible in the baked texture is in Tripo's base colour itself; removing
   it (de-lighting) is left for later. Every head is measured (each triangle's Jacobian: angle stretch, area scale,
   flips, collapsed area) and its bake checked against the artwork at random points; the OBJ keeps step 05's
   vertices, normals, face order and region groups, only its UVs replaced.

161. **The ear border is smoothed for the seam, in step 06 only; stretch is counted per face (2026-12-04).** Nishant
   asked for the ear seam to snap to the nearest clean edge loop. None exists: on the heads tried (border collie,
   German shepherd, boxer, cocker, Jack Russell, Labrador, toy fox terrier) no closed edge loop of the quad grid
   encloses an ear (the best covers a quarter of one), since the grids' loops cross the midline or spiral. So the
   ear faces are smoothed instead, by majority over three rings, trading faces only with the face and the crest; a
   stray piece of ear is dropped and a hole filled. The labels as cut go to step 06's own `regions.json` (with what
   moved), so step 05's labels and hand edits are never rewritten. It moves 10 to 26 faces a head: the raggedness
   left is the grid's staircase and the curl of ear rims, which seams drawn once on a shared head template will
   remove (the template, from the border collie, is next: Nishant, 2026-12-04). The ear's front/back split now
   blurs how far each face points along the ear's thin axis and cuts at zero, instead of smoothing the sign, which
   is noise along the rim. The heads are quads, so the stretch report counts faces (`flipped_faces`, a quad flipped
   when either of its triangles is), and the acceptable unwrap allows 25 flipped faces where it allowed 50
   triangles.

162. **Step 05's muzzle grows to the crease of the snout; region borders along edge loops are parked (2026-12-04).**
   Nishant saw much of the muzzle missed while the nose was right: the plane through the stop is surely muzzle but
   stops short of the snout's sides. It is now the seed of a watershed over the relief at 0.05 S (a scale between
   the fine creases and the eye sockets, for the broad, shallow crease where the snout meets the cheeks) against
   what is surely face; where the sculpt draws no crease the floods meet between the two. The median muzzle went
   from about 9 % of the head to 14 %. Ears: a hanging ear's front edge in front of the eyes is no longer taken as
   skull (holes in the beagle's and springer's ears); the same mid-scale concavity, and a limit on how far an ear
   reaches, made the ears worse (a beagle's ear reaches further than 0.15 S from its thin edges) and were dropped.
   Ear bits on the skull between upright ears (German shepherd, border collie) and long-haired ears (cocker,
   springer) are left to hand edits. Redrawing every region border along the quad grid's edge loops (a cheapest
   closed path with a cost per turn off a loop) works on test grids but is not finished: it is parked as a git stash
   on poc ("wip: region borders along edge loops") until the regions themselves are right.

163. **The shared head template is fitted by landmarks, not by region borders (Nishant, 2026-12-05).** The border
   collie (step 06's OBJ, so its UVs travel) is fitted to a head by points found the same way on both: step 05's eyes,
   nose tip and stop; the brows' and muzzle's centres; each ear's root and tip (from its largest piece); the crown,
   the back and the chin. A similarity on the skull's points, each ear turned about its root, a smooth landmark warp,
   then non-rigid ICP with an as-similar-as-possible regulariser (neighbourhoods turn and scale, keep their shape).
   No region border is pinned: artwork is authored continuously across the head, so the regions only need to land
   about right. A plain smooth-displacement fit crumpled every ear, because the collie's ear is tipped over and a
   smooth deformation cannot unfold it; the ears are therefore matched intrinsically, each laid on a disc (angle round
   the root from a Tutte map, radius the geodesic distance from the root), which cleaned the basset's, dachshund's,
   chihuahua's and pug's ears. Prototype (`scripts/heads/fit_template.py`, not yet a numbered step) on eight heads:
   the head is covered to within 0.12 to 0.75 mm (p95, head to template) and the self-fit is exact. Open: the
   collie's own ear labels have face-labelled holes (a spiky patch in the shepherd's ear), small rose ears (bulldog)
   and hair ears (cocker) are still ragged, a head without ears (poodles, havanese, labradoodle) leaves the template's
   ears floating, and a few hundred to a thousand faces per head fold. Step 05 was rerun after step 06, so the two
   steps' OBJs list the same faces in different orders; the prototype matches labels by `source_face`.
164. **Region borders run along the head's edge loops (Nishant, 2026-12-06).** Step 05's rules label faces one by
   one, so every border was a staircase (a corner at about every other border vertex). After labelling, each
   region's outline (nose, eyes, ears, crest, brows, muzzle in turn; face is the rest) is replaced by the cheapest
   path along the mesh's edges near it: cost is the turns (a quarter turn at a valence-4 vertex is a corner), the
   length and the distance from the drawn outline, and the path must pass gates across the band in order, so it can
   neither shrink to a small loop nor cut across a thin region. The band widens (4, 6, 8 rings) until the outline has at
   most one step (a turn and a turn back) beyond the corners its enclosed poles force; a region straightened earlier
   is fixed and later ones run along it. On all 129 heads (3.5 s a head): 438 of 658 outlines (67 %) have at most one
   step; the rest are ragged by nature (hair, wiry or rose ears, crests), where the path turns as little as it can
   within 8 rings. Two ear outlines are left as drawn (Lakeland terrier, shar pei: the straightened loop would move
   thousands of faces). Regions whose labels are poor (pekingese, affenpinscher) keep their errors, now with straight
   edges. The first full run crashed Nishant's Mac (out of memory): a vertex that is not one fan of faces (vizsla) sent
   the ring walk round forever. Walks are now bounded, such vertices are never crossed, and a search stops at 300,000
   states, leaving its outline as drawn; a new head pipeline step is tried on one head under a memory watchdog before a
   full run.
165. **Every head gets ear regions, found by a per-breed ear profile (Nishant, 2026-12-06).** Ears covered by coat
   still get an ear region: it is a segment whose colour can differ from the head's (spaniels above all), so "no ears
   found" is never an answer for a breed that has ears. The ear rules will vary with the breed's ear profile
   (`scripts/heads/ear_profiles.py`): carriage (erect, semi_erect, folded, rose, drop) and size from
   `dog_part_sizes.json`, the ear's coat (bare, fringed, covered) and the head's (smooth, ruff, shaggy) from
   `dog_head_notes.json` and `dog_breeds_anatomical.json`. Those describe what the sculpts were asked for, not always
   what they show, so a breed's profile is corrected under its `face_regions` in `dog_head_import.json`. Why: on the
   step 05 contact sheets of 2026-12-06 the ears of smooth heads are mostly right whatever their carriage, while a ruff,
   mane or shaggy coat at the side of the head is taken for ear (affenpinscher, cairn, pomeranian, chow), semi-erect
   ears are found only in part (australian shepherd), and ears covered by coat are found only as strands (cocker,
   cavapoo) or not at all (the poodles); the ear's share of the head ranges 2-58 % within one carriage.
   The first rule is the erect one (`erect_ears` in `pipelines/blender/head_face_regions.py`): from the ear's tip
   (the point behind and above the eye furthest from the head's centre) the thin sheet near it is surely ear, and the
   ear grows over the concavity to the crease at its root, never below the eye (two eye radii lower for a fringed
   ear), in front of it, onto the midline or further from the tip than the eye is. Where that sheet runs at least
   `ear_sheet` (0.45) of the way from the tip to the eye, the ear also stays within `ear_root` (0.12 S) of it in front,
   since a wrinkled forehead (basenji) has creases of its own and spills past 0.18 S, and within `ear_root_back`
   (0.24 S) behind: the back of an erect ear runs into the skull with no crease, and at 0.06 S all round the backs and
   bases of the cattle dog's, boston's, corgis', german shepherd's, malamute's and keeshond's ears were left as face. A
   thick or furry ear has no such sheet and only the crease bounds it. On the 40 erect heads a ruff or shaggy coat is no longer taken for ear (affenpinscher 36 to 11 %, cairn
   42 to 13 %, chow 23 to 6 %, pomeranian 24 to 7 %, keeshond), papillon's fringed ear is whole, and patches on the
   cheek or eye are gone (english toy terrier, miniature pinscher, russian toy). The profiles were corrected where the sculpt differs:
   the spaniels' ears are covered, papillon's fringed, chinese crested's head a ruff, scottish terrier's ears drop.
   Semi-erect ears take the same rule: the folded tip is the same thin flap, and the fold is where the ear reaches
   furthest from the head's centre. On the 13 semi-erect heads it finds the whole ear where the old shared rule found
   a third (australian shepherd, 7 to 21 %) and drops the ruff it took for ear (rough collie, sheltie, whose own ears
   it had missed). Border straightening (decision 164) now leaves an outline as drawn when straightening it would
   take more than `max_loss` (0.6) of its region: an outline that does not part the region from the head (wire fox
   terrier's folded ear, which touches the skull) made the majority rule hand 96 % of the ear to the face, and the
   same happened to goldendoodle's eyes and soft coated wheaten's muzzle (all of them). A brow band can lose 40 %
   to a fair straightening, so the bound sits above that.
   Rose ears take it too: the flap folded back on itself is one thin sheet, and the fold reaches furthest. On the 8
   rose heads it finds bulldog's folded-back outer flap and italian greyhound's fold, which the old rule left as face,
   and leaves the other six within a point or two of what they were.
   Folded ears take it as well, and also take the ear's thick upright base where it stands out from the head at the
   coarse scale (`ear_bulge`, 0.15): the fold is a crease of its own that stopped the ear there (manchester terrier,
   whose old ear spilled over the cheek instead). Bare drop ears keep the old rule, which finds a hanging sheet
   whole, with two additions: nothing nearer the eye than `ear_clear` (1.5) eye radii is ear (brittany, cesky
   terrier, english pointer spilled there; at 2 a beagle's ear lost a notch), and an ear found as less than
   `ear_flat` (4 %) of the half is looked for from its fold instead: a flap lying flat on the skull is neither sheet
   nor bulge, but the crease round its edge bounds it once the ear may hang below the eye and reach twice as far
   from its fold as the eye is, the fold taken where the head is widest (bullmastiff 1 to 13 %, bloodhound 2 to
   21 %; the fold rule alone loses the long hanging ears, beagle 39 to 0.3 %). Coat-covered and fringed drop ears
   are left to their own rule: the coat's edge, not a crease, is their outline.
   Coated drop ears get two rules, and the breed says which (`ear_rule` under its `face_regions`): the old sheet rule
   stays the default, since it finds half of them whole (cavalier, springer, maltese, cockapoo, the doodles,
   japanese chin, lowchen, shihpoo); the lobe rule starts from the fold where the head is widest and takes the lobe
   of coat hanging outside and behind the eye, thinner than the head beside it (`ear_lobe_thin`, 0.45 S), the old
   rule's skull and the cheek beside the eye surely not ear. It is the better one for the poodles and labradoodle,
   whose ears the old rule missed (0 to 31-44 %), and for cocker spaniel, irish setter, phalene and long-haired
   dachshund, whose ears it found only as strands. No one rule served all 29: the lobe rule loses cavalier (47 to
   2 %) and springer, whose lobes the coat's locks cut into grooves, and its first drafts leaked over the head
   (phalene 98 %) or cut the lobes' inner halves away. American cocker, shih tzu, maltipoo and pekingese are still
   found only in part by both rules.
   Havanese's ear is a solid lobe of locks from the topknot's base to the jaw: no thin sheet to start from, and the
   shallow grooves between its locks parted it before the face was kept out, so the face's flood took its upper half
   (0 % by the sheet rule, 10 % by the lobe rule). A breed can give the ear's flood a lead (`ear_lead`, in fine
   relief): it then crosses grooves that much deeper than the face's flood does, and still stops at the deep crease
   round the lobe. At 0.02 havanese's ear is the whole lobe (26 %) and cocker spaniel gains the upper half of its ear
   (36 to 59 %); 0.04 spilled onto the back of the head. It stays per breed: labradoodle's ear then runs onto the
   back of the skull, and the standard and miniature poodles' onto the topknot, which loses the standard its crest.

166. **Face regions from images: the views and the way back first, the segmenter later (Nishant, 2026-12-06).** The
   rules of step 05 find most regions, but coat-covered ears keep needing rules of their own (decision 165). An
   image segmenter on renders of the head, its masks taken back onto the faces, may know an ear from a lobe of coat
   where curvature thresholds do not; the watershed would still put the borders on the creases. The plumbing comes
   first and is checked with no model: `scripts/heads/head_views.py` renders each conditioned head from sixteen
   views (a ring of eight 15 degrees above the eyes, four from 50 degrees above, four from 35 below, perspective
   50 mm, Workbench with the head's texture on a transparent background) and records the face each pixel shows by
   casting a ray through the pixel's centre in Blender (exact, unlike a colour-coded render pass through colour
   management). A segmenter's masks, one grey PNG per view and region, become per face the mean mask over every
   pixel that shows it, NaN where none does. `check` draws the masks from step 05's labels and takes them back: on
   havanese, beagle and german shepherd every face a view shows gets its own label back, the faces' silhouette is
   the render's alpha (IoU 0.999 at worst) and 0.7 to 2.6 % of the surface is in no view (eye sockets, folds);
   without the four views from below it was 20 %, the jaw and throat. The segmenter is Nishant's choice, fetched on
   the GenAI host through scripts/models.py like every other model.

167. **The face-region segmenter is ours, trained from scratch, with the host's torch (Nishant, 2026-12-06).**
   `scripts/heads/face_segmenter.py` is a U-Net (four scales, 32 to 512 channels, 7.8 M parameters) that labels
   every pixel of a view with a face region. No pretrained weights: it learns from the heads' views alone (16 per
   head at 256 px), and sees more than the texture: each pixel's colour on grey, the shown face's normal in the
   camera's frame and its distance, so the shape can tell where the colour cannot. It learns step 05's labels,
   except for the heads whose labels are known wrong (`exclude` in `data/breeds/face_region_training.json`: those
   decision 165 still finds only in part), which it is then asked to label; a holdout of 13 heads, one or more of
   every ear carriage, measures it after every epoch (pixel IoU per region) and the best epoch is kept. Learning
   from rule labels copies the rules where they are right; the hope is that across 120 heads the mistakes do not
   agree with each other and the net learns the common shape of an ear. Training mirrors views at random (a region
   has no side) and drops the colour from 30 % of them; class weights are the inverse square root of each region's
   pixels. Prediction averages a view and its mirror image, and `head_views.py project` takes the masks onto the
   faces; a face no view shows takes its neighbours' region. torch is not added to the project: it runs with the
   GenAI host's shape venv (torch 2.13, MPS), which mac/setup.sh installs, or PETPOP_TORCH_PYTHON, capped at 6 GB
   of GPU memory beside the running ComfyUI and shape servers. A smoke run on 10 heads (8 epochs, 42 s) learnt from
   nothing to a holdout IoU of 0.27.
   The first full run (129 heads rendered in 7 min; 107 learn, 13 holdout, 9 excluded; 40 epochs, 28 min) was made
   twice, with the texture (`--colour texture`) and with the shape only (`--colour none`, no colour at all, as a
   textureless render). They tie: holdout mean IoU 0.77 for both (ears 0.90, crest 0.94, face 0.89, muzzle 0.87,
   nose 0.77, eyes 0.67, brows 0.36 to 0.38), so the shape carries what the colour did, and the shape-only net is
   the one to keep: a head painted differently cannot mislead it. Taken back onto the faces, the holdout heads
   agree with step 05 over 93 % of their surface (ears IoU median 0.95), nearly as well as the heads it learnt
   from (96 %). On the excluded heads it disagrees (76 %), and by eye it is the better one there for american
   cocker (step 05 found no ear; the net finds both long ears), bloodhound and english pointer (the whole flap), and
   shih tzu (the hanging lobes, not strips), as good for manchester terrier, dandie dinmont and pekingese, and no
   better for coton de tulear (almost no ear) or maltipoo. Its faults are its own: per-face votes leave speckle
   along coat fringes and locks, and its eyes are larger than step 05's; both are for the watershed to settle, the
   net's votes as markers and the creases as borders.

168. **Step 05 can label from the segmenter's votes, the rules keeping eyes and nose (Nishant, 2026-12-06).** The
   segmenter's per-face votes (decision 167) are speckled along coat fringes and its eyes are too large, so they go
   through the same watershed as the rules: `group_head_regions.py --votes` (opt-in) passes each head's
   `views/<breed>/votes.npz` to `label()`, which averages a face's votes with its mirror image's, takes the faces
   whose vote for a region reaches 0.8 (`vote_sure`) as surely that region, and floods the rest over the fine
   concavity, so a region ends at a crease as the rules' do. Eyes and nose stay the rules': on shaggy faces
   (coton, dandie dinmont) the net called the shadowed hair round a hidden eye "eye", while the rules find the
   socket and the snout's tip from the shape; they hold their faces in the watershed (a lead of -1e9) without
   growing. The landmarks, tidying and straightening are unchanged. A breed can keep the rules with `"votes":
   false` in its `face_regions`: coton de tulear, whose ears the votes all but lose (26 to 8 %). On 17 trial heads
   the votes are better for american cocker (ears 2 to 39 %), shih tzu (the hanging lobes, not strips), bloodhound
   (21 to 35 %, the whole flap), english pointer and pekingese (clean flaps, no patch at the root) and toy poodle
   (fuller ears), and unchanged for beagle, pug, german shepherd, manchester terrier, papillon, havanese, cocker
   spaniel and wire fox terrier.
   The trials also showed that decision 165's straightening guard (`max_loss`) wrongly held eyes: an eye's first
   mask takes in its socket, and straightening it to the eyeball removes about 70 % of it (shih tzu, maltipoo),
   which is right. `max_loss` can now name regions (`{region: share}`), and step 05 keeps it for every region but
   the eyes (kept for ears only, the first full run lost soft coated wheaten's muzzle, which straightening takes
   whole). The same run found a crash in straightening: a gate's walk across the band reached a vertex that is not
   one fan of faces (lakeland terrier), whose turns cannot be counted; it now stops there.

169. **The segmenter learns from heads corrected by hand, and is measured against them (Nishant, 2026-12-07).** With
   the votes (decision 168) ears, muzzle and nose are nearly right; eyes, brows and crests are not, and the
   segmenter cannot do better there than the labels it learnt from, the rules', which draw brows differently head
   to head (its holdout "IoU" was agreement with the rules, not accuracy: brows 0.36 says the two disagree, not which
   is right). Retraining on step 05's own output would teach the segmenter its own mistakes, so the next model learns
   from heads a person corrected in Blender and takes back with `--take-edit` (decision 157's path, kept under
   `05-face-regions/edits/` and taken in again on every run). `head_views.py dataset` marks each sample `edited`
   when its labels are a person's; a head whose edit changed the shape is left out (the views show the conditioned
   head's faces) and its earlier sample removed. `head_views.py train` first remakes any sample older than its
   labels, so an edit taken in is never trained on stale. In `face_segmenter.py train` a hand-labelled head teaches
   even if `exclude` lists it (exclude was for wrong rule labels), and is drawn `edited_weight` (4) times an epoch to
   the others' once; the holdout's hand-labelled heads are scored apart (`hand_iou`), and once there are any they,
   not the agreement with the rules, pick the best epoch. The other heads still teach, now from the votes' labels
   (better than the rules' for ears); the hand labels outweigh them where they differ. So that eyes learnt from a
   person can reach step 05, the regions the rules keep over the votes are a parameter, `vote_keep` (eyes and nose
   by default, as decision 168 had them): once a retrained model's eyes beat the rules' on the hand-labelled
   holdout, `"vote_keep": ["nose"]` hands it the eyes. The first heads to correct: five of the holdout (miniature
   schnauzer, pug, toy poodle, basenji, chihuahua) to make the hand-labelled measure, then the ear faults seen in
   review (bichon frise, cocker spaniel, bolognese), the excluded heads, and the heads where the segmenter and the
   rules disagreed most on eyes, brows and crest.

170. **Face regions are corrected by painting (Nishant, 2026-12-07).** Moving faces between split objects in Blender
   (decision 158) is slow, and correcting the heads that teach the segmenter (decision 169) means many heads. `05_face_regions.py
   --paint BREED` writes `05-face-regions/paint/<breed>.blend` (`pipelines/blender/paint_regions.py`): the step 05
   head as one mesh, its face corners coloured by region (a colour attribute, `head_face_regions.COLOURS` in sRGB),
   each face's line in the OBJ and its region before painting stored as face attributes, open in Vertex Paint with
   X mirror, a palette of the regions and a note on how to paint. `--take-paint BREED` reads the corner colours back
   in Blender and gives each face the region whose colour most of its corners have. A corner further than 0.1 from
   every region's colour is a soft brush's blend and does not count (halfway between eyes and face is nearest to
   brows). A tie that includes the face's old region keeps it, since a stroke that just reaches a border paints the
   corners the faces beyond it share. The regions are written as a regrouped OBJ and taken in through `--take-edit`,
   so a painting is an edit of the regions like any other: kept under `edits/`, taken in again on every run, trusted
   by the segmenter. The painting is kept beside it as `edits/<breed>.blend`. `--paint` on a painting not yet taken in opens it as it was left and never overwrites
   it. Blender rather than a page in Studio:
   the heads are already edited there, its paint tools, face masking and mirror come free, and the reader is one
   short script. Painting on the sixteen views (decision 166) was the other choice; it leaves out what no view shows.

171. **A painting can fix the head's shape too, keeping its vertices, faces and textures (Nishant, 2026-12-07).**
   Every head is to be painted (decision 170) and its blemishes fixed in the same file, with no change to its
   topology, and the heads then written out again with their original textures. `paint_regions.py` keeps each
   vertex's line in the OBJ (`petpop_vertex`; Blender keeps the OBJ's vertex order and puts the axis turn on the
   object, so the mesh's own coordinates are the OBJ's) and reads the positions back. It refuses a head with
   vertices or faces added or removed, modifiers or shape keys, which would not be read. `--take-paint` writes the
   head's own OBJ with the moved positions in place: the same v, vt and f lines, so the UVs and the original textures
   still fit, and the vn lines round the moves recomputed (area-weighted, from the faces). The heads are mirrored
   about X = 0 and labelled on one half, so the moves are kept mirrored: of a vertex and its twin, the one that moved
   further is mirrored onto the other, and a midline vertex stays on the midline. `take_edit` now recognises an
   edit made of the head's own vertices and faces, only moved, and keeps every face's identity (`changed:
   "vertices"`, `source_face` kept). Before, any moved vertex made it a reshaped head (`source_face` null), which
   the segmenter cannot learn from (decision 169). The conditioned heads in `04-conditioned/` are not touched: the
   fixed head is step 05's output, and kept edits are taken in again on every run, so step 06 and everything after
   it read the fixed heads. `--take-paint all` takes in every painting at once. The segmenter's views are still
   rendered from the conditioned heads; for fixes of a millimetre or less the labels per face are unaffected. The
   same work found that taking any edit in deleted the head's normal map, because the old renders were cleared by
   the pattern `<breed>__*.png`, which also matches `<breed>__head_normal.png`; only the four renders are cleared
   now.

172. **A head painted or edited by hand in step 05 is the source of every later step (Nishant, 2026-12-07).** Its
   regions and shape, kept in `05-face-regions/edits/`, win over everything upstream. Step 05 never relabels it: a
   batch run, `--votes` or `--breed` takes the kept edit in again. A rerun of step 04 cannot replace it: the edit's
   positions and regions are taken in over the new conditioned head, with that head's textures. If the
   re-conditioned head no longer has the edit's vertices and faces, the edit's own mesh is still taken in, as a
   reshaped head (decision 158's path, `source_face` null): the hand work wins, though the segmenter can no longer
   learn from it. Only an edit that no longer sits on the head at all (moved, turned or scaled) is refused, named. Step 06 (unwrap), the template fit and everything after them read step 05's heads, and `run.py status`
   marks step 06 out of date when step 05 changes. The one later reader that used the conditioned heads, the
   segmenter's views (`head_views.py`), now renders a shape-fixed head as fixed: the conditioned OBJ's face order,
   which its face maps and labels use, with step 05's positions and normals (decision 171 keeps the vertex order).
   `train` names any head fixed since its views were rendered.

173. **Once every head is painted by hand, the segmenter and the votes are measured against the hand labels in a
   shadow run (Nishant, 2026-12-07).** The hand-painted heads are the authored result (decision 172); the
   segmenter's value is now for future heads. With every head painted there is no unseen head left to measure on, so
   the measure is cross-validated: `head_views.py train --folds 5` deals the hand-painted heads into five folds in
   name order (`segmenter_data.folds_of`), trains five models, each learning from every head but its fold's (the
   holdout list plays no part), and keeps each model's last epoch, since choosing the best epoch on the heads it is
   measured on would flatter it. `predict --folds 5` labels every head with the model that did not learn from it,
   so the votes are out-of-fold too. Step 05 then labels every head from those votes in a shadow folder:
   `--votes --ignore-edits --out DIR` labels the hand-edited heads afresh as if they were not, and refuses step
   05's own folder, so the hand heads are never touched. `head_views.py score --shadow DIR` measures both the
   segmenter's own labels and the vote-based ones against the hand labels (by area: the share of the surface
   given the same region, and each region's IoU), into `views/eval/`. The order, when the painting is done:
   render the views of the heads whose shape was fixed (`render --breed ...`; `train` names them), `dataset`,
   `train --folds 5 --colour none` (the shape-only net, decision 167), `predict --folds 5`, `05_face_regions.py
   --votes --ignore-edits --out var/imports/dog-heads/views/eval/05-votes --jobs 1`, `score --shadow` that folder.
   A model for future heads is then trained once more on every head (`train --colour none`).

174. **Rules every head's regions keep (Nishant, 2026-12-07).** The muzzle and the nose are each one patch over
   the whole head: no strays, no piece split off (patches joined across edges; touching at a corner is apart). The
   eyes, the brows and the ears are a left and a right: no patch of them runs up to the midline from both sides
   and joins the two. `head_face_regions.rule_breaks` checks a whole head and names each break and where, in
   Blender's frame as a painting shows it. A hand edit or painting that breaks a rule is refused before anything is
   written (`take_edit`), so the painting stays in `paint/` to be fixed; `--paint` lists what the head breaks as it
   stands, so the painting can fix it from the start. The hand heads are authored, and a rule
   they break is a slip to fix, not something to correct silently. Automatic labelling (the rules or the votes)
   reports a break as a note, "rule: ...", on the review page. Of the 129 heads as step 05 left them after the votes
   (decision 168), 98 keep every rule: 25 have brows joined across the midline (mostly shaggy coats), 7 a muzzle in
   pieces (beagle, dandie dinmont, english pointer, german shorthaired pointer, löwchen, toy poodle, portuguese
   water dog), 4 joined eyes (affenpinscher, maltese, old english sheepdog, portuguese water dog) and 2 joined ears
   (cocker spaniel, maltipoo).

175. **The rules count the patches (Nishant, 2026-12-07).** Decision 174 kept the muzzle and the nose from splitting
   and the eyes, brows and ears from joining across the midline, but let a region be missing, or come in any number of
   pieces on one side. Now the muzzle and the nose are exactly one patch each (none is a break), the crest at most one
   (most breeds have none), and the eyes, the brows and the ears exactly two: one on each side of the midline, none
   across it. Any patch counts, however small, as for the muzzle before: a speck the brush left behind is a slip to
   fix, and the message names where it is. A break found on both sides at mirrored places is said once, with X as ±.
   Checked as before: a hand edit or painting is refused before anything is written, `--paint` lists what a head
   breaks as it stands, automatic labelling notes it. The heads already taken in are not re-checked; of the 29, 17
   break the new count (mostly a second brow or eye patch, or a speck of ear), and 26 of the 100 still to paint break
   a rule.

176. **Step 04 closes the cracks it leaves (Nishant, 2026-12-07).** Ten conditioned heads came out of step 04 with
   hair-thin cracks, sides 0.01 to 0.3 mm apart, seven of them holding loose slivers of faces joined to nothing
   (affenpinscher, boxer, dandie dinmont, japanese chin, lakeland terrier, maltese, phalene, rottweiler,
   schipperke, vizsla; the slivers counted as patches of their own under decision 175, out of reach of any brush).
   Nishant: a fault in the mesh is fixed, not worked around. `pipelines/blender/repair_head_mesh.py` deletes the
   loose pieces, cuts out the faces on each open or non-manifold edge with the faces touching them, welds the rim
   within 0.06 mm and fills what is left (triangles joined into quads), wider each round until the mesh is closed;
   then mirrors the half X < 0 onto X > 0, split and welded on the plane, so the head stays symmetric. Step 04 runs it
   on every passed head with a crack (`condition_dog_heads.defects`), and `04_condition.py --repair` on heads already
   filed; a sound head is left untouched. Each repair writes repair.json with face_from, the face each repaired face
   was (-1 for a new one): on the ten, 4 to 50 faces are new and 20 to 282 gone (most of them the slivers), and every
   other face and its UVs are as they were. `05_face_regions.py --follow-repair` carries step 05 over: the
   segmenter's votes move with their faces (a new face has none) and a hand edit's labels too, a new face taking the
   label most of its neighbours have (the old edit kept in edits/before-repair/); then it labels the heads again.
   Each file records the repair it follows, so this happens once. The views are rendered again
   (`head_views.py render`). A hand edit that moved vertices or reshaped the head cannot follow and is refused, to
   be painted again (none of the three painted heads among the ten had).

177. **A passage right through a head is plugged in step 04 (Nishant, 2026-12-07).** Asked for one UV island per head
   (decision 178), eleven heads would not lie flat: their meshes have tunnels (genus 1 or 2, from V - E + F), and no
   tree of seams flattens a surface with a handle. The toy fox terrier's one tunnel is its eye sockets, open right
   through the skull: no eyeballs, a straight line from one socket to the other runs through air. Nishant: cap the
   sockets and fix the mesh. `condition_dog_heads.passage` finds such a passage: the shortest loops round each tunnel
   by tree-cotree (a shortest-path tree from a base point, a cotree by greatest loop length) from 60 base points; a
   loop and its mirror image that cut off a piece holding under a quarter of the faces, with faces on both sides of
   the midline, and with air on the line between the loop's middle and its mirror's, mark that piece as the
   passage's lining (a band of the head itself cut off between two loops is solid there and is left alone).
   `repair_head_mesh.py --plug` deletes the lining and caps each opening: grid-filled with quads (an opening with an
   odd number of sides gets one edge split, leaving one pentagon at its rim), smoothed into a membrane over the rim
   and domed outward by a quarter of its radius, like an eyeball; then the head is mirrored as in decision 176. Step
   04's repair does it to any passed head with a passage, recorded in repair.json like a crack repair (the faces'
   face_from, the genus before and after), and step 05 follows with `--follow-repair`. On the toy fox terrier:
   6284 lining faces gone, two caps of 3.1 mm radius and 1302 faces, genus 1 to 0, still exactly symmetric; its
   old head is kept in 04-conditioned/before-repair/. Step 05 labels the caps muzzle and the inner ear bases eyes:
   they are left to its painting. Four of the ten genus-2 heads have a passage too (the cocker's and the springer's
   mouth, a slit behind the lips from one corner to the other; the lakeland's nose; the soft-coated wheaten's stop),
   and every genus-2 head has tunnels on either side, mostly where an ear meets the face or muzzle, or within an
   ear: those are not plugged until Nishant decides how.

178. **Every head unwraps as one continuous island, onto a handful of shared UV templates (Nishant, 2026-12-07; in
   progress).** Once every head is painted, step 06 runs again, and the ears are no longer cut out (this reverses
   that part of decision 160): continuous artwork across face and ears is what is needed. The heads whose regions lie
   in about the same places in the unwrap (within some standard deviations) share a UV template, their UVs moved onto
   it; as few templates as will do, with one typical layout per ear type standing in for the ear problems that cut
   the ears out before. The back seam (decision 160) may change where a head needs it. Prototype, behind
   `unwrap_head.py --ears` (default `cut`, as before): `attached` keeps the back seam only; `rim` adds per ear one
   seam from the back seam across the nape to the ear's root and along its rim (where its faces turn from one side
   to the other) to its tip, so the ear opens like a book, both sides joined to the head at the root, and the island
   stays one disc. Each unwrap now also measures overlap (the laid-out area covered twice, rasterised), which a fold
   with no flipped face shows. On four heads: pug (rose ears) one clean island with the back seam alone (2 flipped
   faces, 9 % of the area off the mean density by more than two); chihuahua (erect) clean either way, best with rim
   seams (0 flipped, 7.6 %, the ears opening upward like wings); the cocker and beagle (drop) gain a readable face
   with rim seams (89 to 32 % and 82 to 30 % off density) but keep about 600 to 800 flipped faces at the mouth
   corners: their meshes have tunnels (decision 177), which no seam tree can flatten. Minimum Stretch gives the same
   layout at 100 iterations as at 10.
   These shared UV templates replace the border-collie topology template of decision 163 (Nishant, 2026-12-08):
   every head keeps its own mesh (decision 116) and only its UVs move. Where the regions lie in each head's unwrap is
   measured first, and the threshold for sharing a template is chosen from that.
   How a template is used (Nishant, 2026-12-09): the heads are grouped by where their regions lie in the unwrap;
   each group has a representative, the head whose layout is closest to the group's; that representative is itself
   remapped to a simpler, geometric master layout for the group (regions as plain shapes in set places); every head
   in the group, the representative included, then has its UVs remapped onto that master and its artwork baked
   again onto them. Artwork is authored once per master and fits every head of the group.

179. **Every other tunnel in a head is cut out in step 04: no head keeps one (Nishant, 2026-12-08).** After the toy fox
   terrier (decision 177), ten heads still had genus 2: one tunnel on each side, where a drop ear lies fused against
   the cheek or muzzle, or within an ear (basset hound, beagle, boxer, cavalier, cocker spaniel, lakeland terrier,
   shar pei, shih tzu, soft-coated wheaten, springer spaniel). Nishant chose to fix the meshes rather than seam round
   the tunnels, so that every head is a sphere (genus 0) and can unwrap as one island without folds (decision 178).
   None of them has a passage after all: the four named in decision 177 were discs cut off by a loop that crosses
   the midline and its mirror, which take no tunnel away; `passage` now also asks that the lining be a tube (V - E
   + F = 0). `condition_dog_heads.tunnel_bands` finds where else to cut: a band of faces about 0.5 mm each side of
   one of the tunnel's loops and of its mirror image (the head stays symmetric), which must come out leaving the
   head in one piece with two openings per loop. Taking it out and capping the openings, flat this time (an eye's
   dome poked through the walls of the narrow gaps between ear and cheek), either closes a hole (the loop runs round
   it, its middle in air) or cuts a bridge (the loop runs round it, its middle inside the solid), leaving a gap of
   about a millimetre between ear and cheek. The repairer now counts the pairs of faces that pass through each
   other before and after; a cut whose caps cross the head is refused, and the next is tried: the same loop wider
   (0.8, 1.2, 1.6 mm), then the next distinct loop, up to four. Step 04's repair cuts a passage first, then the
   other tunnels, until the head has none, and records each cut in repair.json (kind, loop length, band width,
   crossings, genus before and after). Results: holes closed in the basset hound, boxer, cavalier, cocker and
   springer; bridges cut in the beagle, lakeland, shar pei, shih tzu and wheaten (the beagle's, shar pei's and shih
   tzu's holes are narrow slots no flat cap could span without touching their walls). All ten are genus 0, closed,
   exactly symmetric and crossed by no new face; from outside they look as before, the cuts lying where the ears
   meet the face. Their old heads are kept in 04-conditioned/before-tunnels/, and step 05 follows with
   `--follow-repair`, carrying the beagle's, cocker's and shih tzu's paintings over (their new faces labelled from
   their neighbours). Every head in the library is now genus 0. Closing the springer's hole left a blind pocket
   between ear and cheek, hidden behind the ear, which step 05's rules took for an eye (a deeper bowl than the
   sockets) and so found no nose. Step 05 now takes as the eyes the best bowl with a nose pad below and in front of
   it, falling back to the best bowl as before; of all 129 heads only the springer uses this, and it gets its nose
   back, but its eyes stay in the pocket: they are left to its painting. (The name of the midline mask in the nose's
   fallback no longer shadows the crease measure the muzzle uses, which had stopped the springer with a TypeError.)

180. **Every conditioned head is checked for holes and bad faces, tunnel caps are zipped shut, and step 04 tidies
   degenerate and crossing faces by moving vertices only (Nishant, 2026-12-08).** Nishant saw specks on the shih tzu's
   muzzle side: decision 179's bridge cut left a notch where it reached the surface; the wheaten's showed at the stop.
   He asked for every mesh to be analysed for degenerate faces and holes. `scripts/heads/check_meshes.py` audits each
   conditioned head (04-conditioned/mesh-check.json and .md): open and non-manifold edges, pieces and genus; flipped
   faces; degenerate faces (a corner under 5 degrees, a sliver with less area than 0.05 of its longest edge squared,
   an edge under 0.00001 mm); pairs of faces that pass through each other (`pipelines/blender/mesh_crossings.py`, a
   BVH of the mesh against itself); and, noted only, small faces, flat corners, creases and non-quads. Problems
   within 1 mm make a spot, named by its step 05 region. Of 129 heads none had a hole, a tunnel or a flipped face;
   244 faces in 56 heads were degenerate and 137 pairs in 16 heads crossed. 38 of the degenerate faces and 12 of the
   crossings were decision 179's caps. So the tunnel cuts were redone: a hole is tried before a bridge (a bridge cut
   leaves a nick in the surface); a band is rounded out (faces with two or more sides on it join it); an opening
   narrower than 0.4 of its length (with `--fill auto`), or every opening (`--fill zip`), is zipped shut, its two
   sides joined in quads along a seam relaxed down its middle, which stays between a slot's walls where a membrane
   bulged into them; where a rim turns back sharper than 20 degrees its two sides are welded first; and a cut is
   refused if it adds a degenerate face as well as a crossing. Bands are 0.3, 0.5, 0.8 and 1.2 mm wide. The toy fox
   terrier's eye caps, which crossed the sockets' walls, are flat (dome 0). All eleven heads now close a hole
   (none cuts a bridge), are genus 0, and add no crossing or degenerate face; the wheaten keeps a few small jags deep
   in the V between its brow tufts and the cavalier a small tab deep in the gap between ear and cheek. The repair
   now marks every face smooth, so the OBJ has one "s 1" and only faces after it (step 05 refuses a smoothing switch
   among the faces). A repair of a repaired head maps its faces to the head it replaces, and repair.json keeps the
   earlier repair under "earlier"; the heads before the redo are in 04-conditioned/before-redo/.
   Nishant asked for the sculpts' own defects to be fixed in conditioning too. The last thing step 04's repair does
   is a tidy (`repair_head_mesh.py --tidy`) that moves vertices only, so every face keeps its number and its labels,
   votes and paint stay put: problem faces are grouped into spots (within 1 mm, a face with its mirror image); a
   spot of crossing faces is smoothed (which opens a fold and draws apart two bumps pressed together), then relaxed
   along the surface to even out the slivers that made; a spot of degenerate faces is relaxed along the surface;
   each with one ring of neighbours, then up to four, ten rounds at most, stopping when the spot is clean; the head
   stays exactly mirrored. A spot's mending is kept only if it leaves fewer problem faces, adds none of either kind
   anywhere, and moves the surface (along its normal) no more than 0.5 mm; passes repeat while one mends something.
   On the worst heads it took the shih tzu from 20 degenerate faces and 30 crossing faces to none, the havanese,
   schipperke, norwich terrier and cockapoo to no crossing face, moving the surface at most 0.22 mm; what it leaves
   are thin strips in tight corners (the wheaten's ear base, the affenpinscher's ear tips) where relaxing either does
   nothing or pushes faces into each other. A tidy keeps every face, so `face_map` returns each face as itself when
   the faces are unchanged, and repair.json carries the head's hash (head_sha), which tells a tidy from an earlier
   repair with the same faces when step 05 follows it. It also lists where each vertex it moved was (moved_from):
   six heads have hand edits that moved vertices (pug, cockapoo, maltese, silky terrier, old English sheepdog, shiba
   inu), and the hand's shape is authoritative, so `--follow-repair` keeps every vertex the hand moved where the hand
   put it and takes the tidy's move on every other.
   The hand's shape gets the same tidy: when step 05 takes in an edit that moved vertices (a painting's shape
   fixes or a --take-edit), `group_head_regions.tidy_shape` tidies the hand's shape (the conditioned head's faces,
   the hand's positions) and keeps the tidied positions, in step 05's head and in the kept edit under edits/, and
   regions.json's "edited" says what it mended under "tidied". Of the six hand-shaped heads only the cockapoo had
   anything to mend (10 crossing faces and 2 degenerate ones, none left, the surface moved at most 0.07 mm); the
   other five were clean. Their earlier step 05 heads and edits are in 05-face-regions/before-tidy/.

181. **Step 06 unwraps every head as one island, ears attached; step 04 dissolves doublets and unfolds folded faces
   (Nishant, 2026-12-08).** With every head genus 0 (decisions 179, 180) the one-island unwrap of decision 178 lies
   flat: on the beagle, cocker, springer, basset, pug and chihuahua the flipped faces fell from 600-800 to 0-4.
   Nishant chose `--ears attached` (the back seam only, no seam on an ear) over `rim` (each ear opened along its rim),
   though rim seams stretch far less (1.6 to 5.5 % of the area off the mean texel density against 9 to 28 %); it is
   now step 06's default, `cut` (decision 160) kept as an option, and the earlier output with ears cut is in
   06-unwrapped-ears-cut/. All 129 heads unwrapped, 86 with no flipped face; but on five (norwich terrier, shih tzu,
   maltese, lakeland, schipperke) Minimum Stretch threw a few faces to a point or to the edge of the layout, which
   the overlap check refused, so two fell back to Angle Based (norwich's face shrank to a speck). The faces were
   doublets: a vertex on only two edges, the two faces round it folded onto each other, a pleat no unwrap can lay
   flat. 88 such vertices were in 30 of the conditioned heads, from the sculpts (the backups have them too). Step
   04's repairer now dissolves every doublet (its two edges joined, its faces keeping their numbers but one corner
   fewer) before the head is mirrored, and `repair_head` runs it on a sound head that has any; the tidy gains a pass
   for faces folded over (turned more than 150 degrees from most of their neighbours), smoothed open like crossing
   faces. `check_meshes.py` counts both as degenerate. repair.json now also maps each vertex to the one it was
   (vertex_from), so a hand edit that moved vertices follows a repair that renumbers them: each vertex the hand moved
   keeps the hand's position on the repaired mesh, every other takes the repair's.

182. **Step 04's filed heads were rebuilt from step 05 after they were lost (Nishant, 2026-12-08).** During the
   doublet batch of decision 181, 04-conditioned/passed/ and its backups (before-tidy, before-redo, before-tunnels,
   before-repair) disappeared from the disk, outside the pipeline, and could not be got back. passed/ was rebuilt:
   the 30 heads of the batch from the copy taken just before it (04-conditioned/before-doublets/), every other from
   step 05's head, which holds the same vertices, normals and UVs with its faces gathered by region: the region
   groups dropped and the faces put back in step 04's order by regions.json's source_face, with the MTL and
   textures; grouped again by step 05's labels, each rebuilt head gives step 05's OBJ byte for byte. report.json is
   rebuilt from 04-conditioned/results.jsonl, so it no longer lists every conditioning attempt, and the repair
   history (repair.json) of the earlier decisions is gone; what step 05 holds is unaffected. Where a hand edit had
   moved vertices (cockapoo, old English sheepdog, pug, shiba inu, silky terrier, smooth fox terrier), the rebuilt
   conditioned head is the hand's shape, since the sculpt's own was only in the lost folder; their next take-in
   sees no moved vertex and records the edit as one of regions. A copy of the rebuilt folder is in
   04-conditioned/rebuilt/.
   After the doublet batch ran on the rebuilt heads (no doublet or crossing left, no unwrap on Angle Based, no stray
   island), the superseded data was cleared at Nishant's request: the ears-cut unwrap (06-unwrapped-ears-cut), the
   segmenter experiments' masks, dataset and per-head predictions, the 2026-12-07 paint backups, the old edit copies
   in edits/before-repair (its .json files, which record the repair each edit has followed, are kept), the batch
   backups, and the per-head view renders (views/<breed>/view_NN.png, __faces.npy, __geom.npy; each head's votes.npz
   is kept): `head_views.py render` makes the renders again when the segmenter is retrained.

183. **Step 06 runs Minimum Stretch for 100 iterations and unfolds every flipped triangle that is left (2026-12-08).**
   After decision 181, 38 heads still had flipped faces (boxer 18, lakeland 14, maltipoo 9) and boxer's layout had a
   spike at each end of the back seam: 38 faces of about 0.03 mm2 next to the seam's ends were laid out up to 1,000
   times the head's mean density and took 11 % of the layout (springer, the next worst, 1.2 %). That was Minimum
   Stretch stopping short: at 30 iterations it had not pulled the seam's ends in; at 100 none of the layout is on
   faces more than 20 times the mean (boxer's area off the mean density by more than two falls from 19 to 12 %),
   and 300 adds nothing. 100 is the new default (about 70 s a head instead of 26). The flipped faces stay at 100
   iterations: they come from badly shaped quads (most flips lie within two rings of a corner of 160 degrees or
   more, one of 20 or less, or a vertex whose corners add to 250 degrees or less: boxer's ear has vertices at 70 and
   133) and from the squeezed layout next to the seam's ends. Each unwrap now ends with an untangle in the UVs alone
   (`untangle_uv`): every flipped triangle (on Blender's own split of each quad, as the stretch counts them) gets a
   patch within 2 to 32 rings of it whose inner UVs are placed again as a Tutte embedding with mean-value weights
   from the 3D corner angles, the patch's rim held; where the rim is too far from convex for that, each inner UV near
   a fold is moved on its own to the middle of its kernel (where every triangle round it is the right way up),
   sweep after sweep. A move never turns a triangle over and the island's edge never moves, so the layout cannot lie
   over itself and packing and margins hold; every check is made on the UVs rounded to 32 bits, as Blender keeps
   them. Offline on the 55 heads with flips in their current layouts, every flipped triangle (226) unfolds, 18 s in
   all; boxer in Blender: no flipped face, no overlap, the seam's spikes gone, 3.7 s of untangle. No mesh changes.
   Mending the badly shaped quads in step 04 (vertex moves only, mirrored, so faces, genus and symmetry stay; Nishant
   agreed to that) would give those spots better texel density, but is not needed for zero flips.

184. **The 129 heads share 12 UV templates: heads whose regions lie within two standard deviations of one another
   in the unwrap (Nishant, 2026-12-09).** Measured on step 06's layouts (decision 183), all 129 heads painted and
   unwrapped (`scripts/heads/uv_template_groups.py`): in a common frame (the layout stood up, the origin at the
   island's centroid, the unit the square root of its area), the centroids of the eyes, nose, muzzle, brows and ears
   (the paired ones mirrored onto one side), the ears' share of the layout and their shape in it (spread along and
   across, and the angle they lie at). The ears vary most (height 0.11, share 0.10 of the unit), then the nose and
   muzzle height (0.07). Two heads share a template when every feature is within k standard deviations (over all
   heads) of the other's, a crest only with a crest; a greedy cover picks the fewest representatives. k = 1.5 gives
   18 templates, 2 gives 12, 2.5 gives 7; at 2.5 heads with hanging ears (cavalier, dachshund) join heads without,
   which the ear shape had kept apart, so 2 was chosen, keeping the two single heads (chinese_crested, fu_quan) as
   templates of their own rather than folding them into the crest groups. Representatives (heads): australian_shepherd (42); husky (21); beagle (15); dachshund (15); bolognese (11); maltese (8); border_collie (7); lowchen (4); australian_terrier (2); phalene (2); chinese_crested (1); fu_quan (1). Without
   the ears' shape, centroids and share alone put drop and erect ears together (dachshund with the German shepherd).
   Next, per decision 178: each representative simplified to a geometric master, every head of its group remapped
   onto it and its artwork baked again.
   Addendum (Nishant, 2026-12-09): a template must keep the regions' relations, which regions share a border and
   which are kept apart by face, and every head of a group must have the same ones. Read on all 129 layouts, every
   head has two eyes, two brows, two ears, one nose and one muzzle; every region touches face, the nose lies inside
   the muzzle, and only face and crest reach the island's edge. The rules every template keeps
   (`uv_template_groups.ALLOWED`): eyes and brows ringed by face alone; the nose inside the muzzle; the muzzle
   touching face and nose only; the ears touching face, and the crest where a head has its ears on it. A head's
   variant (no crest; crest, ears on it; crest, ears apart) is now a hard key in the grouping like the crest was:
   the crest groups split (in maltese's, six heads have their ears on the crest and maltese and bernedoodle do not),
   giving 14 templates. 21 heads break a rule: ears touching the muzzle on nine drop-eared heads (52 to 162 UV
   edges: basset, beagle, bloodhound, both cockers, English toy spaniel, springer, havanese, lhasa apso), brows
   touching eyes on five (4 to 36 edges), the nose touching face on two, the muzzle on the seam on three, and brows
   touching ears, crest or muzzle on one each; listed in 06-unwrapped/templates/topology.json.

185. **A hand-moved head's normals are made again round the moves, never copied from the editor's file
   (2026-12-09).** Taking in a hand-shaped head with as many vertices, normals and faces as the head copied the edit's
   vn lines over the head's line for line. An editor numbers its normals in its own order while the head's faces keep
   the head's numbers, so the copied normals landed on the wrong vertices: old_english_sheepdog (54% of its corners
   more than 60 degrees off their face), pug (67%) and cockapoo (2.4%), at steps 04, 05 and 06 alike, while the
   geometry, the regions and the review sheets (which shade from the faces) were right. Blender 5.1 keeps an OBJ's
   normals as custom normals, so the paintings made from those heads showed the broken shading. Now
   `take_edit` makes the normals again from the moved positions (`smooth_normals`), as the tidy already did; the
   three heads' vn lines were made again at steps 04, 05 and 06, in their kept edits and in the views' copies (and
   shiba_inu's stale views copy), only vn lines changing; every head's normals now agree with its faces (at most
   0.02% off, on sharp creases). The painter (`paint_regions.py`) drops the imported custom normals when it makes a
   painting and every time one is opened, so a painting is shaded from its faces as they are, also after a vertex is
   moved; it never reads normals back.

186. **A head keeps only its colour texture (Nishant, 2026-12-09).** Normal, bump, metallic and roughness maps are
   not used for any head. From step 04 on a head's MTL keeps its colour map (`map_Kd`) and no other texture line, and
   only that image is copied (`condition_dog_heads.copy_colour_material`, used by steps 04 and 05; step 06 already
   bakes the colour alone). The 770 maps already at steps 04 and 05 were deleted (0.36 GB) and their 258 MTLs
   rewritten; step 03 keeps the supplied files as supplied. The import still accepts a ZIP with those maps.

187. **Step 06 bakes the colour texture as supplied; no de-lighting (Nishant, 2026-12-09).** Some heads' colour
   maps carry Tripo's lighting (Nishant named petit_brabancon, russian_toy, manchester_terrier, springer_spaniel,
   smooth_fox_terrier, affenpinscher, beagle, cocker_spaniel, cocker_spaniel_american, english_toy_terrier,
   griffon_belge, hairless_dog, lakeland_terrier, norwegian_lundehund, norwich_terrier, phalene, toy_fox_terrier and
   wire_fox_terrier); others are much flatter. No de-lighting model is installed, so a local pass was tried (soft
   coat-colour groups, edge-aware smoothing of the value channel, eyes and noses spared) and rebaked on 26 heads.
   Nishant judged the results bad and rejected it: the pass and its option were removed, and the 26 heads were
   baked again from their colour maps as supplied. Step 06's emission bake stays a faithful copy of map_Kd.

188. **UV template groups: an exact cover, and a floating crest is its own variant (Nishant, 2026-12-09).** The
   greedy cover of decision 184 picked representatives one at a time and could need more than the fewest: it made
   border_collie a representative to take in russian_toy, though seven of its eight heads lay within k of the
   australian_shepherd. `uv_template_groups.cover` is now an exact set cover (a small integer program, scipy's
   `milp`): the fewest representatives that put every head within k = 2 of one, and among those the ones whose heads
   lie nearest them. A head's topology variant also says whether its crest reaches the island's edge (a cap over the
   top of the head) or floats, ringed by face (a topknot: havanese, bernedoodle, maltese, lhasa_apso): the two cannot
   share a template. The 129 heads fall into 15 groups (six without a crest, nine with one, six of them single heads).

189. **Every head gets its own vector map; shared UV templates are dropped (Nishant, 2026-12-09 and 2026-12-10).**
   Remapping heads onto shared masters (decisions 184 and 188, then ear-type masters) left 25 of 129 heads failing
   and squeezed the rest (squeeze p0.1 median 0.41, stretch 3.97). Nishant chose instead one vector map per breed,
   made by script the same way for any breed added later (step 07, `scripts/heads/07_vector_map.py`):
   - the frame: the symmetry axis vertical at x = 0 midway between the eyes, both eyes' centres on one horizontal
     eye-line (y = 0), the island of unit area;
   - the island: a superellipse on the axis with its own a, n and centre, and its heights above and below the
     centre apart (a teardrop island);
   - every region a closed spline through a fixed number of nodes, symmetric across the axis: central regions
     (muzzle, nose, crest) with node 0 and node N / 2 on the axis, paired ones (ears, eyes, brows) drawn on the left
     and mirrored; nodes evenly spaced by arc length from fixed anchors, so node k means the same place on every
     breed and artwork (flash lines, colours) can be drawn on the nodes and carried across breeds; the crest is a
     region again, not an underlay;
   - the regions bent with the rim onto the superellipse, so a region near the edge keeps its band of face.
   The node counts are the fewest that fit all 129 heads (a sweep of every count over every head, then a remap of
   the three worst-fitting heads per region): ears 24, eyes 8, brows 12, muzzle 20, nose 6, crest 40; the island 64.
   The structure is fixed (Nishant): a new breed is held to these counts and fails if its painted borders lie
   further from their splines than `vector_maps.LIMITS` (about 1.15 times the worst of the 129, per region) or its
   regions bend more than 0.035 with the rim; it is then repainted at step 05, never given more nodes.
   Each head's UVs are then moved onto its own map and its colour resampled: border vertices placed in order along
   their splines (ordered nearest points, by dynamic programming; matching by arc length slid them along the curve,
   since a quad border steps where the spline runs smooth), the rim in order round the superellipse (along rays an
   overhanging tab in a layout crossed itself), then progressive SLIM with every step cut short before a triangle
   turns over. All 129 heads map (squeeze p0.1 median 0.66, stretch p99.9 median 1.42, every border within 0.026 of
   its map); australian_terrier needed its crest painted as face (it has none: `crest: false`). The solver uses
   CHOLMOD from scikit-sparse where it is installed (brew's suite-sparse), and scipy's SuperLU otherwise: the same
   result, slower. Decision 188's groups and `06-unwrapped/templates/` are kept for the record only.

190. **Artwork is described once on the vector map's nodes and drawn on every breed (2026-12-10).** Decision 189
   made node k of a region the same place on every breed; an artwork uses that. It is a JSON file in `data/artwork/`
   of features placed by anchors, [region, node] or [region, node, out] (a fractional node lies on the spline
   between two; "R" takes a pair's right side; out is along the outward normal, in units of the region's size,
   decision 191): a region's own shape grown or shrunk, a band through anchors with a width at each (a flash line,
   a blaze), a closed shape through anchors (a patch, mirrored if asked), or a disc round an anchor; each adds
   to the mask or cuts from it, and all of it stays inside the island. `scripts/heads/artwork.py` draws it for every
   step 07 head as a mask on that head's UVs (`var/imports/dog-heads/artwork/<name>/`), with a preview over its
   texture and contact sheets. A feature anchored on a region a breed lacks fails that breed unless it is marked
   optional. Three samples: blaze, eye_patches, tan_points. Masks are grayscale PNGs like decision 151's, so they
   can join a kit's masks; wiring them into kits and Studio is the next step, not done here.

191. **A pair's node 0 sits on an anatomical point; the ears get a tip; artwork offsets scale with the region
   (Nishant, 2026-12-10).** Node 0 of a paired region was the point above its centre, so the same anatomical point
   had different numbers on different breeds: an erect ear's tip near node 0, a drop ear's near node 12. Now node 0
   is the eye's inner corner, the brow's inner end, and the corner of the ear's base nearest the eye in 3D (sharper
   than the front-most point, which slides along a drop ear's upright front edge); then clockwise on the left, as
   before. The remap starts each border's matching at the same point. An ear's outline in the layout is its base
   (front and back of the ear both lie inside it, the tip in the middle), so no node can be the tip: each map gets a
   landmark, `ears_tip`, the ear's point farthest in 3D from its base (mirrored onto the left, bent with the rim).
   An artwork anchor's offset is now along the outward normal in units of the region's size (the square root of its
   area), not an absolute (dx, dy), so it is the same share of a pug's eye as of a bloodhound's; `["ears", "tip"]`
   anchors on the landmark; a new feature kind, disc, and "within" (keep a feature inside a region) make ear tips one
   feature. Map version 2; step 07 run again over all 129 heads. Samples: blaze, eye_patches, tan_points, ear_tips.

192. **The muzzle gets landmark nodes: nose level and widest (Nishant, 2026-12-10).** A fixed node on the muzzle
   outline is not the same anatomical place on every breed: the nose sits near the top of a short face's muzzle and
   halfway down a long one's, so node 4, level with a whippet's nose (4.45), is well below a chihuahua's (1.5), and
   tan cheek spots anchored on fixed nodes drifted down the short faces. Each map now records, per breed, `landmark_nodes.muzzle`: the fractional node where the muzzle's
   outline is level with the nose's centre on the face as laid out (the eye-line level; `nose_level`), and where the
   muzzle is widest across the face in 3D (`widest`), each the mean of the left and right halves. Height in 3D was
   tried first and dropped: a long snout points down by up to 60 degrees, so the nose lies below the whole outline
   (9 breeds had no crossing); height across the snout's own axis put the level by the stop on every breed. An
   anchor may name a landmark in place of a node number, with an optional shift in nodes and the usual offset:
   `["muzzle", "nose_level+0.5", 0.17]`. The node structure (decision 189) is unchanged; landmarks are measured, not
   nodes. Map version 3; step 07 run again over all 129 heads; tan_points' cheek spots anchor on `nose_level`. "R"
   now mirrors any anchor across the axis, central regions included.

193. **An artwork colours a region; nothing floats free of one (Nishant, 2026-12-10).** Tan cheek spots placed off
   the muzzle's outline (decisions 190 to 192) landed on the cheek behind the snout in 3D (the muzzle region already
   covers the snout's top, sides and lips, so its outline is the seam with the cheek): the whippet's by its jaw, the
   dachshund's under its ears. So an artwork is now a colouring option for one of the map's regions, named in
   `"colours"`: brows, ears, ear_tips, eye_patches, muzzle, crest, or the face round them for the blaze. Its
   features are still placed by the map's anchors and landmarks (nodes, `["ears", "tip"]`, `nose_level`), which
   stay; what goes is marks of their own, like the cheek spots. tan_points is gone (its brows are `brows`); `ears`,
   `muzzle` and `crest` are new. A region feature on a region the breed lacks now fails it unless optional (the
   crest), as an anchor on one did. The nose is cut exactly, not grown: a grown cut left a ring of the old coat.
   The blaze's stripe runs inside the muzzle to the top of the nose, so it meets the muzzle's sides with no step
   where the muzzle comes to a point.

194. **The step 07 heads become the kit heads, and each artwork a marking with its own colour (Nishant,
   2026-12-10).** The kits' heads were the supplied Tripo heads with their own UVs (decisions 147, 151); the artwork
   masks (decision 193) are on the step 07 heads, conditioned and on their vector maps. So step 08, kit, makes each
   step 07 head its breed's kit head: the OBJ, its UVs and remapped colour uploaded through the part library
   (protected, so an edited head or a committed kit refuses), its template `dog-<breed>-head-1` cleared of the masks
   drawn on the old UVs, and these uploaded, 1024 px on the new UVs: `markings` and `markings_c` from the coat's
   colours as decision 151 finds them (on the remapped texture; australian_terrier's baked shading is no longer read
   as a second colour), `eye` and `nose` from step 05's labels, checked by hand, so every head has both (colour
   detection had found eyes on 56 and noses on 91), and a mask per artwork the breed has the regions for (no crest,
   no crest artwork). A plain run writes them to `08-kit/` with the UV square painted as the kiosk paints it, by
   default and with every artwork on; `--apply` puts them in the library. The template keeps its name: no kit was
   committed when its UVs changed.
   A marking used to be painted in the secondary colour (B). API 3.24.0 gives a texture `colours`, a marking's own
   colour by its mask's name (part kit and composition 3 schemas too); a marking named there paints in it, the rest
   in B, and its `_c` mask stays C, on screen and in print alike (kit.ts maskLayers, kit_figure.mask_layers). A kit's
   default texture has no artwork on and each artwork's `default_colour` (its JSON's, which the previews use too) as
   its colour; the kiosk shows a colour row for each marking that is on and has its own colour, and the markings
   colour (B) while anything still uses it. Studio's bust regions show each artwork mask's colour, edit it as the
   kit's default, and "Show" one on the bust for review without switching it on in the kit.

195. **A drop ear's tip is its lowest point (Nishant, 2026-12-10).** The ears' tip landmark (decision 191) was the
   ear's point farthest in 3D from the middle of its outline, taken as its base. On a long-coated drop ear (shih
   tzu, lhasa apso, pekingese, coton de tulear, lowchen, havanese, soft coated wheaten) the ear joins the head down
   the whole of its outline, so the outline's middle is halfway down the ear and the farthest point was the root:
   ear_tips coloured the shih tzu's ear at the top. A drop ear's tip (step 05's ear_carriage) is now its lowest point,
   where a hanging ear ends; the rest keep the old rule, which finds an erect ear's top (it agreed with the highest
   point on all 39) and a folded ear's turned-over tip (the eye-farthest point, also tried, took a pug's and a
   rottweiler's back root instead). Map version 4; step 07, ear_tips and step 08 run again.

196. **The kiosk draws the artwork, the print draws it again, byte for byte (Nishant, 2026-12-10).** An artwork was
   a mask drawn once per breed at step 08. The kiosk now draws it itself from the head's vector map, the artwork's
   JSON and a size, so the customer can size each artwork they turn on (one slider each, 0 to 1), and the print draws
   it from the same composition: the mask the customer saw is the mask that prints, to the byte.
   petpop_library/artwork.py is the reference and packages/scene/src/artwork.ts follows it line for line, using
   only + - * / and sqrt (exactly rounded in both languages) in the same order: periodic and natural cubic splines
   solved by hand (the periodic one agrees with scipy's), a circle stepped by a rotation of literal constants, a
   region grown by moving its outline along its normals (no distance transform), and a scanline fill on a 4 x 4
   sub-sample grid, nonzero winding, each texel the share of its sub-samples inside (so edges are shaded, 0 to 255).
   fixtures/artwork/ holds two real heads' maps and the sha256 of every artwork's mask on each at four sizes; the
   Python and TypeScript tests both check against it (scripts/make_artwork_parity.py writes it). Any number of a
   feature (grow, width, radius, an anchor's out) may be {"min", "max"}, and an artwork's "size": {"default"} is
   where its kit starts. Every artwork has a range: brows and ears grow, the crest and the muzzle grow or shrink,
   the ear tips' disc, the eye patches' reach, the blaze's width. The muzzle is only its shape (the nose is a layer
   over it, decision 194's painter), so nothing cuts round the nose or the eyes. scripts/heads/artwork.py and
   step 08 draw with the library now.
   How it reaches the screen and the print: a head template's vector map is uploaded to the part library as
   `<uv_layout>__map.json` (step 08 does it, beside the masks; a table of its own, part_maps), and release 3.2
   carries the maps of its kits' head templates (maps/<uv_layout>.json) and the artwork catalogue (data/artwork,
   inline in the manifest). API 3.25.0 gives a texture `sizes` (an artwork's size, 0 to 1, by name; the kit's default
   texture and the composition alike) and a kit its maps' URLs and the catalogue, for Studio. The rule both painters
   follow: an artwork the release can draw (its template's map and the artwork) is drawn at the texture's size for
   it (its default when unnamed), 1024 px as the masks are, then sampled as they are; anything else is its mask file
   (Release.artwork_mask and kit_figure's `draw`; kitFigure.ts markingMask). The masks step 08 uploads for the
   artworks are the same drawing at the default size, so they still say what a head offers and still paint it
   wherever no map has shipped. The kiosk has a size slider for each artwork that is on, Studio the kit's default.

197. **A breed's coat is vectors, and a region it colours is its own (Nishant, 2026-12-10).** Every breed's step 07
   texture is vectorised (scripts/heads/vector_coat.py, step 08): split into up to four colours, colour A the head
   and up to three layers over it (coat_b, coat_c, coat_d, largest first), each layer's pieces traced as closed
   splines on the vector map (an `outline` feature: an outline and its holes, as many pieces as the coat has, so an
   australian shepherd's merle is many). A piece lying two thirds or more on one region (ears, eyes, brows, muzzle,
   crest; not the nose) is the breed's own artwork for that region: its feature is `when` own_<region>, a marking
   that paints nothing itself and switches those pieces (in every layer) on, on by default; the region's catalogue
   artworks are not offered on that breed. The region's outline is unchanged. Pieces on no region are the breed's
   coat. Each layer is a marking in its own colour (decision 194's `colours`), recoloured everywhere at once, and
   sized by one slider (its pieces grown or shrunk by up to 0.012); a switch has a slider for its region's pieces.
   The coat replaces decision 151's raster `markings` and `markings_c` regions. The painters paint the layers first,
   bottom up, then the other markings; switches are skipped (artwork.paint_order, kit.ts paintOrder). A breed's coat
   never adds to the price (`markings_over` counts neither).
   How a colour is told from light: the bake shaded the sculpt (creases dark, clumps of fur lit, an ear's shadow on
   the cheek), and by colour alone shading looks like a marking. The head's own shape predicts it: from the step 07
   mesh, each texel's depth below the surface round it (five scales), how much sky the surface near it hides (two
   reaches) and its normal; log luminance is fitted on those (Tukey-robust) with a level of its own for each colour of
   a first pass, so the fit learns light within a colour and not the step from coat to marking, and the prediction
   is divided out (one factor for all three channels: light is not a hue). Then Retinex, k-means in Lab and the
   merges (a blend dissolved; colours meeting at a soft edge, close colours at an edge not sharp, colours interleaved
   like fur clumps: one colour), and a piece is dropped when tiny, a hairline, hugging the rim, or darker than colour
   A in deep occlusion (a shadow). On all 129 breeds this took the norwich, australian terrier, poodles and cocker's
   sculpted fur to one colour, and kept the beagle's ears, the boxer's mask, the dalmatian's spots and the merle. A
   breed it gets wrong gets reviewed settings in data/coat/tuning.json (the merle's dark grey is as close to its grey
   as fur's tones are: same_de 12).
   How it ships: the layers are artworks in the head template's map (`artworks`, validated by
   artwork.release_map: coat layer names, outline features, `when` a switch), uploaded by step 08 as before; release
   3.2 carries the map, so no contract change. Release.artwork_mask and kitFigure's markingMask look in the map's own
   artworks first, then the catalogue, and draw with the texture's markings and sizes (`draw(uv_layout, name, size,
   on, sizes)`). fixtures/artwork/ adds the australian shepherd, every fixture map carries its coat, and parity.json's
   `cases` hash each layer with every switch on, none, and one at a size of its own. Step 08 also uploads a mask per
   layer and per switch at the default size, which say what a head offers and paint where no map has shipped.
   Nishant's review (2026-12-10): each eye's and the nose's area takes the colour most of its edge meets (they had
   been filled from the nearest colours, leaving notches and holes: the rottweiler's nose, the lundehund's and the
   old english sheepdog's eyes); a patch of one colour under 120 texels (of 512), or nowhere wider than 9, takes the
   colour round it (the lakeland's light slivers inside its dark ears, the papillon's); colours under 10 apart (Lab)
   are one whatever the edge between them (the papillon's cream muzzle on its white blaze); and a layer's colour is
   its core's, its texels furthest from colour A (the top quarter), not a median that the blur round a small marking
   pulls towards the coat (the dalmatian's spots are black, #343333, not grey). The lakeland's dark ear pieces were
   rightly the breed's own ears (own_ears); a summary called them brows.
198. **Every coat colour is one of 24 master colours, in three rows of eight (Nishant, 2026-12-10).** The vectorised
   coats of the 129 breeds (decision 197) have 211 colours. `scripts/heads/coat_palette.py` gathers them with each
   one's share of its head and proposed the fewest colours such that every coat colour lies within 14 (CIE76 Delta E,
   Lab) of one: a greedy cover, then refined so each master is the mean of the colours it takes, weighted by share (a
   speck's colour counts as 2% of a head, so a rare colour still places a master). That gave 18 (a colour moved 6.0 on
   average, 15.8 at most; 13 gives 21, 10 gives 37, 16 gives 14 with moves up to 17.9). Nishant arranged them into three
   rows of eight, each light to dark: neutrals (white, silver, oatmeal, taupe, grey, blue grey, slate, black), golds and
   creams (cream, apricot, wheaten, marigold, golden, biscuit, fawn, sable) and reds and browns (ginger, flame, tan,
   red, rust, brown, liver, chocolate). Silver, grey and blue grey come from the kiosk's swatches and golden is the
   kiosk's gold; ginger, flame, tan and brown moved to the reds. That left the golds three short: cream, marigold and
   biscuit were fitted to the coat colours with the other 21 fixed. Marigold is the yellow the golden retriever's
   texture has, and is kiosk only (`kiosk_only` in the palette): offered, never a coat's; the golden retriever is
   golden. A colour snaps to its nearest master by CIEDE2000, not Lab distance: Lab distance counts a difference in
   saturation as much as one in hue, and put the retriever's vivid yellow nearer flame (23) than golden (25.7), where
   CIEDE2000 has golden at 7.9 and flame further than ginger. The change moved 18 of the 211 coat colours to a master
   of nearer hue (the rottweiler's and the manchester terrier's points from red to tan among them). Against the 24 a
   colour moves 3.8 on average (CIEDE2000), 7.0 at the 95th percentile, 9.6 at most (`coat_palette.py --against
   data/coat/palette.json`); silver and blue grey are worn by no breed. `data/coat/palette.json` holds them;
   `vector_coat.py` snaps every layer's colour to its nearest master (`de2000`, kiosk-only masters skipped), merges
   layers that snap to the same master, and writes each layer's master name with its colour; step 08's palette names
   are the masters'. A breed's review can name its masters (`masters` in data/coat/tuning.json, colour A first): the
   poodle miniature is flat oatmeal (one colour; its rust arcs are the ear folds' shading, and its coat lies between
   oatmeal and wheaten). Its nose label had covered the underside of the snout's tip as well as the sculpted nose;
   Nishant repainted it at step 05 and steps 06 and 07 ran again for it. The kiosk offers the 24 (Nishant, 2026-12-11): vocab.json's fur palette is the master palette in its rows'
   order, the PetSpec's colour names widen to the 24 (API 3.26.0, vocab 1.1), and the kiosk draws its fur swatches in
   rows of eight (`PALETTE_ORDER`, `PALETTE_ROW`); a phone, too narrow for eight 48 px touch targets, halves each row,
   so a family still starts its own line. The catalogue artworks' default colours are masters too (data/artwork/: the
   blaze and crest white, the brows tan, the ears chocolate, the ear tips, eye patches and muzzle black). The names it shares with the old twelve take the palette's shades
   (white, black, cream, red, tan, fawn, chocolate, ginger), re-saved in the breed data; golden keeps the kiosk's name,
   gold. A design already saved keeps the hex it was saved with. The parser's words follow the colours: rust, liver,
   brown, wheaten and slate are colours of their own now, no longer synonyms of red, chocolate, cream and blue grey.
   Nishant's review of the 3D renders (2026-12-11) pinned three more: the poodle standard is flat oatmeal (its brown
   under the ears is a stray), the cesky terrier grey and slate (not black), the dandie dinmont oatmeal and taupe. On
   the dandie only the ear tips and the underside of the jaw are taupe; the taupe band round its face and over the
   tops of its ears, under the fringe, is light the texture baked in. A review can now keep a breed's layers low:
   `below` in data/coat/tuning.json is a share of the head's height (0 its lowest point; `geometry()` gives each
   texel's), above which the coat is colour A; the dandie's is 0.22, with `min_share` 0.03 folding its two thin dark
   ear-fold stripes into the colour round them. Their kits were applied without their heads (unchanged) and every kit
   committed again, as a mask or map change marks every kit changed; release-dog-3 replaces release-dog-2.
   Two more (2026-12-11): the dachshund is liver with red along its muzzle, and the german shorthaired pointer keeps
   the ticking on its white muzzle. The dachshund's red meets the liver at a soft edge 18 apart, which the default
   `soft_de` (25) reads as light; its tuning lowers `soft_de` and `same_de` to 15, and `regions` (the head regions a
   breed's layers may lie in) keeps the muzzle and drops the light rings round its eyes. The ticking is flecks a few
   texels wide at the coat's resolution, which every clean-up removes (a colour between two others is their edge, a
   small one merges, specks and slivers take the colour round them, pieces under 24 texels are dropped), so `fleck_dl`
   finds them in the source texture at its own resolution: texels that many L* below the lightest colour round them,
   their colour the median of those texels, a layer of their own that skips the clean-up (the pointer's: 7, 43 taupe
   flecks). `blend_share` and `sliver_px` are tunable too. release-dog-4 replaces release-dog-3.
   The coat's vectors are as simple as they can be (Nishant, 2026-12-11): each outline and hole is the periodic spline
   through the fewest nodes, evenly spaced along its traced outline (a search over the count, four starting points
   each), that keeps within a texel at 512 (SIMPLE_PX, about 0.4 mm on a print) of it both ways, where tracing put a
   node every 4 texels. A spline through points on an outline needs its nodes closer where the outline turns sharply,
   so an elongated piece keeps more (an ellipse of 120 by 70 texels: 20, from 77). Every spot is a circle of its area
   round its centre, six nodes, the spline's own area matched: a fleck always, and any piece without holes under 1000
   texels and as round as 0.85 (4 pi area over perimeter squared): the dalmatian's spots, the merle's patches, the
   rottweiler's and doberman's brow dots. A piece on the right that mirrors one on the left (centres within 2 texels,
   areas within 5%) is written as its exact mirror, so a symmetric head keeps a symmetric coat. Step 08's --apply now
   updates a committed kit whose library head is the same step 07 OBJ: its masks, map and texture change and the kit
   is changed, to commit again; a kit whose head differs is still skipped. A spot keeps the region its traced shape
   was in (the doberman's brow dots stay its own brows). Over the 129 coats: the same 247 pieces, 21,503 nodes down to
   11,614, 67 of them circles, all 88 right-hand pieces exact mirrors; release-dog-6 replaces release-dog-4.
199. **Every eye is a circle, in one of three sizes (Nishant, 2026-12-11).** Step 05 takes each eye in as a circle
   centred where it is painted: its axis the painted eye's area vector (the way it looks), its centre and radius those of the largest
   circle that fits inside its silhouette seen along that axis (every face drawn flat, so a bulging eyeball counts to
   its rim and a fold or the groove round it once; a hole filled), its radius then snapped down to the largest size not
   above it (the smallest when every size is). The sizes, as shares of the head's height, are small 0.043, medium 0.058,
   large 0.078: those inscribed radii on the 129 painted heads, clustered in three, each size its cluster's smallest
   (small the 5th percentile: one outlier is below), so a snapped circle fits inside the paint; 53, 55 and 21 heads
   take them, the median eye 0.88 of its inscribed radius, and seven heads painted smaller than small overflow it
   (bloodhound 1.24, sheltie 1.14, standard poodle 1.12, the rest up to 1.10). The first run (2026-12-11) took the
   radius of the silhouette's area and snapped it to the nearest of 0.052, 0.069 and 0.094, and Nishant found the eyes
   almost all oversized; on 2026-12-12 he asked for the circle inside the paint, snapped down (the new eyes are a median
   0.83 of the first run's; the mesh's own eye bowl was measured too, but noisily). The two eyes are one
   circle mirrored (each side the average of its own and the other's mirror image). The eye is the faces whose centres
   lie within the radius of the axis, joined to the face nearest it; the nose keeps its faces. Painted eyes are ringed
   by face, and the circles keep them so: what was eye outside the circle is face, and so is any brow, muzzle, crest or
   ear face near the eye within two faces of the circle (EYE_GAP, a face the square root of the median face's area),
   that shares a corner with it, or that a circle cuts off from its region (a piece elsewhere is left, for rule_breaks
   to name). The band's edge is an arc round the circle: with only the faces sharing its corners given way, the
   affenpinscher's and cesky terrier's brows, crescents hugging the eye, kept the circle's steps and lay off their
   12-node splines by 0.0178 and 0.0193 (limit 0.017); with the band, 0.0143 and 0.0086. The disc gains any face with three or more eye
   neighbours (up to three rounds): where the circle's line runs along a steep socket wall it left single-face
   notches, and the labrador's eye lay off its 8-node spline by 0.0172 (limit 0.017); filled, 0.0151. Dropping the
   single-face teeth as well broke the portuguese water dog's eye (0.017 to 0.0215), so the disc only fills. The old english sheepdog does not comply: its crest wraps round its eyes, which grow 13 % to
   medium, and its 40-node crest lies off its spline by 0.0307 (limit 0.028; 0.0305 whatever the band); its kit keeps
   release-dog-6's head until its painting is changed. Step 06 has `--labels-only` (Nishant, 2026-12-11): rolling the circles out
   took three Blender unwraps of 129, 91 and 54 heads (4 h 45), only to carry labels the UVs do not depend on (ears
   attached); a head whose vertices and faces are unchanged and whose unwrap kept step 05's labels now takes the new
   ones in seconds, each face keeping its UVs (matched by its corners), its texture, renders and unwrap.json.
   The circles change every mapped head's step 07 OBJ (its eyes' outlines are remapped onto their new splines, and
   the faces regrouped), and the new masks fit only those UVs, so step 08 has `--replace-committed` (Nishant,
   2026-12-11): with --apply, a committed kit's head is replaced by step 07's, never a head edited by hand in Studio;
   the committed version stays in the store as it was (a kit document pins its files by key and hash) and the kit
   commits as its next version. The griffon belge's and portuguese water dog's remaps needed `--budget 8000` (3000
   stalled at 85 % and 82 %); the griffon belge squeezes to 0.232 of its share of texture in places (note at 0.25). The sizes are a share of the head's height, since the bust is printed to a set height
   (60 mm): small 0.052, medium 0.069, large 0.094, a radius of 3.1, 4.1 and 5.6 mm on the bust. They are the means of
   the three clusters of the 129 hand-painted eyes' silhouette radii over head height (0.038 to 0.129, median 0.065):
   50 small, 55 medium, 24 large; the median eye's radius moves 6 % to its size, the furthest (the pug's, 0.129 to
   large) 27 %. The painting stays as painted under edits/; every take-in (and the rules' labelling of a new head)
   rounds it again, and regions.json keeps the circle (`eye_circle`: size, radius, painted radius, each side's centre
   and axis), which steps 06 and 07 carry. On the 129 heads the brows keep at least 58 % of their area (manchester
   terrier, whose eyes grow to large) and the muzzle 92 %; no rule breaks. Step 08 draws the eye mask from the circle,
   not the faces: each texel the point of the surface under it, its value the share of the texel inside its side's
   circle seen along the axis, so the painted edge is the circle's, anti-aliased, where the faces' border steps across
   a steep socket wall; drawn on the eye's faces and those within two triangles that face the eye's way (not the
   hollow under a bulging eyeball the circle's line also passes).

200. **A spline that misses its fit is kept, not failed (Nishant, 2026-12-12).** Step 07's per-region fit limits
   (`vector_maps.LIMITS`) become the fit aimed for: a painted border further from its spline than its limit leaves the
   head mapped on the spline (the fixed node counts, simpler than the paint), listed in the map's `loose` and the head's
   step 07 notes, and its pictures say LOOSE. Only the rim's bend onto the superellipse still fails a head. The node
   counts stay fixed (decision 189). The first head it lets through is the Old English sheepdog, whose crest lies
   0.0337 off its 40-node spline (aimed for 0.028), so it gets its own step 07 map and circle eyes.

201. **An OBJ's UV seams stay split in its GLB (2026-12-12).** The part library turned an uploaded OBJ into its GLB
   with trimesh's `maintain_order`, which keeps one vertex per OBJ position: a vertex on a UV seam (a `vt` on each
   side) kept one of the two, so the triangles along the seam took UVs from both sides and stretched across the whole
   texture. Every step 07 head has its cut down the back of the head, and on all 129 in release-dog-9 between 181 and 514
   triangles there bridged the texture: a dark zigzag down the back, in the kiosk, the order's spinning figure and the
   print's `figure_uv.obj` alike (found walking four breeds through the kiosk to an order). The conversion now makes a
   vertex per position and UV (the pug: 45,400 vertices become 45,532; the faces keep their order), and the seam's
   normals still agree within about a degree, so it shades smooth. The few long triangles left (22 on the pug, at most
   14 times the median UV stretch) are at the cut's two ends, where the unwrap pinches. Step 08's `--reupload-heads`
   uploads each head again although its OBJ is unchanged (implying `--replace-committed`), so the library remakes
   every head's GLB; the kits are committed again and packaged as the next release.

202. **A part's texture: 1024 on screen, 2048 in the print (Nishant, 2026-12-13).** The customer app painted each part
   into a 256 px tile and the print into half the quality preset's `albedo_px` (512 on mock, 1024 on the GenAI
   profiles), from masks drawn at 1024: a head's face, in the middle of its UV square, was about 100 texels across on
   screen, and the 1024 masks sampled once per texel left their edges stair-stepped. Every part's tile is now 1024 on
   screen (`kitFigure.ts` TILE), a kit mask's own size, so the masks and the artworks (drawn at 1024) are not
   resampled; and 2048 in the print (`kit_figure.PRINT_TILE`, the cell with its gutter), whatever the profile, the
   masks sampled up bilinearly as before. Gate 7 still bakes the screen's tiles at the print's rules and compares them
   byte for byte. A mask the tile's own size is read pixel for pixel on screen (the bilinear weights are zero there),
   and a layer's empty texels are skipped: a 1024 tile with 22 full-size masks repaints in about 100 ms on an M-series
   Mac (185 ms without), 256 took 12.

203. **The print draws a part's artworks at its own size (Nishant, 2026-12-13).** Decision 202 gave each part 2048 in the
   print, but its artworks (every marking drawn from its head template's vector map, the breed's coat layers among
   them) were still drawn at 1024 and sampled up to the 2040 px painted square, so the print's coat edges were the
   1024 drawing's, blurred. An artwork is now drawn at the size of the tile it paints (`Release.artwork_mask`'s `px`,
   which `kit_figure.slot_tiles` passes): 2040 in the print, 1024 on screen as before, and 128 in gate 7, which still
   compares the two byte for byte. The vector maps are curves, so the finer drawing is sharper, not just bigger;
   drawing one artwork at 2040 takes about 0.1 s in Python. `fixtures/artwork/parity.json` adds every artwork and coat
   layer on the beagle at 2040, which the print's and the kiosk's code both match. The eye and nose stay mask files at
   1024, sampled up: they are not drawn from the map.

204. **A part's texture is 2048 on screen too (Nishant, 2026-12-13).** At 1024 the kiosk's figure still looked
   pixellated. Every part's tile on screen is now 2048 (`kitFigure.ts` TILE), as in the print, and its artworks are
   drawn at it (decision 203); the eye and nose mask files (1024) are sampled up, as in the print. Three more changes
   go with it. The painter reads a mask the tile's own size in place and blends a texel's three channels in one step
   (the same sums, so gate 7 still matches the print byte for byte): a 2048 tile with 22 full-size masks repaints in
   about 185 ms on an M-series Mac (360 ms before this, 95 ms at 1024), and drawing one artwork at 2048 takes about
   0.17 s. The painted textures kept drop from 96 to 24, as a 2048 one is about 22 MB of GPU memory with its
   mipmaps. The textures filter anisotropically (8x, or the GPU's most), so the head's sides stay sharp seen edge
   on, and the 3D view renders at up to 2x the CSS pixels (it was 1.5x), so a Retina screen gets its own pixels
   rather than the browser's enlargement.

205. **The eyes are drawn from the vector map (Nishant, 2026-12-13).** With every part at 2048 (decision 204) the eye
   was the one soft edge left: a 1024 mask, sampled up. Step 08 now traces each eye's circle (decision 199: round seen
   along the eye's axis) where it lies in the head's UVs, the line where the surface under the eye is the circle's
   radius from its axis, at 4096 texels a side, and puts it in the head's vector map as its own artwork `eye`: an
   outline through 32 points evenly along the line (a periodic spline, as a coat layer's), mirrored for the other eye.
   The kiosk and the print then draw it at the tile's size like any artwork (decision 203); the `eye` mask file is the
   same drawing at 1024, for Studio, and a head whose line cannot be traced, or whose drawing's area is more than 5 %
   off the traced mask's with its holes filled, keeps the traced mask (kit.json's `eye` says which). The traced mask
   leaves a hole where a fold or dent inside the circle faces away from the axis (the airedale's, a sixth of its eye);
   the outline fills it, as an eye has no hole. All 129 heads trace, their drawings 0.96 to 1.03 of the filled masks'
   areas (median 1.00). The 32-point spline is within about 1.3 texels at 2048 of the traced line and smooths its
   zigzag where it crosses a fold. A circle in the UVs would have been simpler, but the UVs are not conformal round the
   eye: on eight breeds it lands 0.90 to 1.12 of the radius from the axis, an oval head-on. The flat top on the pug's eye in the print texture is the brow fold seen in UV, not
   a flat eye: on the model the eye is round head-on. The nose stays a mask file. `fixtures/artwork/` is regenerated
   from today's heads, the eye among the parity cases.

206. **The nose is drawn from the vector map, as a simplified spline of its faces (Nishant, 2026-12-14).** After
   decision 205 the nose was the one edge left sampled up from a 1024 mask, stepped on screen and in the print (the
   airedale's top, the husky's). Step 08 now traces the nose's labelled faces (step 05's, checked by hand) at 4096
   texels a side, where a face's edge is about 7 texels, smooths their outline over 6 texels so the steps between
   faces go, and keeps it as the fewest nodes, evenly along it, whose periodic spline stays within 4 texels of it (one
   at 1024), the same search as a coat layer's pieces (vector_coat.fewest_nodes). It goes in the head's vector map as
   its own artwork `nose`: an outline per piece, not mirrored, as the nose spans the middle; a nose has no holes, so
   any are filled. The kiosk and the print draw it at the tile's size like the eyes; the `nose` mask file is the same
   drawing at 1024, for Studio, and a head whose spline's area is more than 5 % off its faces' keeps the faces' mask
   (kit.json's `nose` says which, with the node count). All 129 heads take the spline: one piece each, 6 to 30 nodes
   (median 11), areas 0.97 to 1.01 of the faces' (median 0.995). The faces' outline is the shape: where the labels are
   jagged (the lowchen's, the keeshond's) the spline smooths them; where they have a real notch (the english toy
   terrier's sides) it keeps it, on more nodes. `fixtures/artwork/` is regenerated, the nose among the parity cases.

207. **A region the coat colours is redrawn as its patch (Nishant, 2026-12-14).** Decision 197 made a coat piece lying
   two thirds or more on a region the breed's own artwork for it (own_<region>) but left the region's outline as step
   05's labels drew it, so the catalogue artworks placed on it (the blaze into the muzzle) missed the colour the
   breed has there. Step 08 now redraws such a region in the head's released map as the patch, on its fixed nodes
   (vector_maps.central and paired, as step 07 fits a region): the brows and crest take the patch as it is, one piece
   a side for the brows and one across the middle for the crest; the muzzle takes the patch's part inside its old
   outline, so a blaze's stripe up the forehead or a pug's mask round its eyes never becomes muzzle, and only when
   that part covers two thirds of the old muzzle and holds the nose (95 %), so a chin spot does not shrink the muzzle
   to it. The ears, eyes and nose are never redrawn from the coat: their regions are step 05's labels. A redrawn
   region may overlap another region at most 2 % more of its area than the old one did; the muzzle's landmarks are
   found again on its new outline (nose_level level with the nose's centre, widest the point nearest the old one,
   which was found in 3D). A region that fails a test keeps its outline, and kit.json's `regions` says which and why.
   Only the released map changes: the head's UVs and step 07's map stay, as the map's frame is the UV square. On
   today's heads: 11 brows and 23 muzzles redrawn; six muzzles kept (the border terrier's chin, the petit
   brabançon's, the cesky's and dalmatian's spots miss the nose; the dachshund's and sheltie's patches cover 0.61
   and 0.34 of their muzzles). Where the paint has a notch (the doberman's and miniature pinscher's black bridge
   down to the nose) the muzzle keeps it. The catalogue's muzzle and brows artworks stay withheld where the breed
   has its own (decision 197); the blaze follows the new muzzle. `fixtures/artwork/` is regenerated: its three
   heads' muzzles are redrawn.

208. **A breed's review can turn the coat's shading fit off (reported by Nishant, 2026-12-14).** The russian toy's muzzle, redrawn
   from its coat (decision 207), ended at the nose although its texture's flame runs up the bridge to a point between
   the eyes. The coat vectoriser divides out the light the head's shape predicts before it finds the colours; the
   bridge is a ridge the texture lights brightly, so the fit took its colour for light (L* 71 to 43), the flame there
   fell between the chocolate and the flame, and the blend rule gave it to the chocolate. A new setting in
   data/coat/tuning.json, `unshade` (1 by default, 0 off), skips the fit for a breed; the russian toy has it off with
   two colours (the lit tan on the bridge and in the ears is then one with the flame) and its masters pinned, so its
   colour stays flame; its muzzle now follows the whole shield (cover 0.83 of the old). A sweep of every head for
   marking the fit turns to colour A inside the muzzle and brows found ten; the others are the fur's and the ear
   folds' shading the fit is there to remove (australian terrier, cocker spaniel, norwich terrier), label order
   (silky terrier), reviewed settings (dandie dinmont), or the dachshund's liver stripe down the bridge, which is
   paint; the maltipoo's pale face and the petit brabançon's dark lower face are left as they are, for review.

209. **The breeds table follows data/breeds on every start (reported by Nishant, 2026-12-15).** The kiosk's breed list
   is the backend's breeds table, which `seed_breeds` filled from data/breeds/{species}.json only when it was empty,
   so a database made before the library grew kept its first list: the local one had 62 dogs while the file, and the
   library, has 129 heads and mixed. The API now makes the table match the file whenever it starts: a breed the file
   adds is added, a changed label, preset or prompt hint is updated, and a breed the file drops is removed (no other
   table points at it; a composition keeps its breed id as text).

210. **Each breed's thumbnail is rendered when a release is packed (Nishant, 2026-12-15).** The kiosk's breed index
   showed a generic dog on every tile. Each release now carries a thumbnail per kit (release 3.3: the kit entry's
   `thumbnail`, thumbs/kits/<breed_id>-<the first 12 of its sha256>.png, named by content as the kiosk caches a release
   file as immutable), and the breed list gives each breed its `thumbnail_url` from the active release (API 3.27.0;
   null for a breed without one, which keeps the silhouette, as Mixed does). A thumbnail is the kit's default design
   (composition.sample_kit) composed and painted as the print is (kit_figure.build, the texture gate 7 checks against
   the screen), its texture at 1024, rendered in Python (petpop_library.thumbnails) at a three-quarter view from a
   little above, 256 square on a transparent ground: a z-buffer over every triangle at once (a head's triangles cover
   a few pixels each at that size), the texture sampled per pixel, lit by interpolated normals, drawn at twice the size
   and scaled down. No browser or Blender in the publish path, so the Studio host needs nothing new. It takes about
   half a second a head; Studio keeps each thumbnail in its store under a hash of everything it is drawn from (the
   renderer's version, the kit, its part files, its templates' masks and maps, the artworks), so a publish draws only
   the kits that changed. The proxy releases in fixtures/library carry theirs too (make_proxy_library.py); rebuilding
   the dog one also brought the shiba bust's map and masks up to the head pipeline's current output (decisions
   205 to 207).
