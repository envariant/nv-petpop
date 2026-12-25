# PetPop

Touch-first kiosk that turns a description of a dog or cat into a chibi vinyl-collectible-style figurine:
a textured GLB preview, a watertight print mesh and a fixed-layout UV atlas for the inkjet painter. Two apps on
one core (BRIEF Section 17): the **PetPop customer app** (library mode: assemble, customise, order), a Vue app
for phones, tablets and desktops that runs in kiosk mode on the in-store touchscreen and ships to the app stores
with Capacitor, and
**PetPop Studio** for staff (generate, curate, publish). The kiosk never depends on the GenAI host.
The spec is [docs/BRIEF.md](docs/BRIEF.md). The GenAI stages run on a remote host chosen by `GENAI_PROFILE`
(see [config/genai/](config/genai/README.md) and [docs/HANDOFF.md](docs/HANDOFF.md)). Progress is tracked in [docs/PROGRESS.md](docs/PROGRESS.md),
standing constraints in [docs/DECISIONS.md](docs/DECISIONS.md), and the GPU bring-up in [docs/HANDOFF.md](docs/HANDOFF.md).
Running it locally: [docs/LOCAL.md](docs/LOCAL.md); deploying the cloud (AWS) and the studio (in the shop): [docs/DEPLOY.md](docs/DEPLOY.md).

```bash
make setup          # .venv (Python 3.12) + npm workspaces (packages/*, apps/customer, apps/studio)
make dev            # API + studio and kiosk workers + both SPAs on CPU (GENAI_PROFILE=mock):
                    #   customer app http://127.0.0.1:5173 (?mode=kiosk), studio http://127.0.0.1:5174/studio/ (logins operator,
                    #   curator, admin; password in var/.petpop_studio_password)
make mock           # standalone mock server on :8000 (the frozen contract)
make test           # Python and web tests
make gate-0         # acceptance gates 0..8 (3-6 and the parts of 8 that need one print "SKIPPED (needs a GenAI host)" on mock)
make smoke-stack    # build the Compose stack here, push one job through it, tear it down
make regress        # 30-pet regression set -> tests/regression/metrics.md
```

| Path | What |
| --- | --- |
| `apps/customer/` | customer app (Svelte 5, Capacitor): library mode, kiosk and app modes, phone result page, Storybook, Playwright on kiosk, phone, tablet and desktop |
| `apps/studio/` | staff app (Svelte 5, desktop first): sign-in, batches, review, library, releases, manual inbox, one-off figurines, Storybook, Playwright |
| `packages/core/` | `@petpop/core` (generated API client, PetSpec helpers) and `petpop_core` (schemas, vocab, breeds, parser, manifest, prompt compiler) |
| `packages/scene/` | `@petpop/scene`: framework-free three.js (release loading, composed figure, pattern material, stamps, stage) |
| `packages/ui-svelte/` | `@petpop/ui-svelte`: Svelte components (frame, tiles, swatches, keyboard, text entry, 3D views), kiosk/app mode, screen transitions, theme CSS |
| `packages/library/` | `petpop_library`: base-mesh geometry, accessories, colouring; delta extraction, QC, releases |
| `mock-server/` | standalone OpenAPI mock with scripted jobs |
| `backend/api/` | FastAPI app: contract routers (`/kiosk`, `/studio`), auth, DB, artefact store, queue/event bus |
| `backend/core/` | runtime settings and GenAI profiles |
| `backend/worker/` | workers for the `studio` and `kiosk` queues, StageRunner, `stage_a.py` to `stage_f.py`, adapters |
| `pipelines/blender/` | bpy scripts: control renders, UV unwrap, bake, print export, paint check, preview |
| `pipelines/comfy/` | workflow manifests for the GPU host (S3) |
| `assets/` | proxy base meshes, accessory library, selector tiles, LoRA tooling |
| `data/` | JSON Schemas, vocab, OpenAPI, breed presets |
| `fixtures/pets/` | 10-pet fixture pack produced by the pipeline |
| `fixtures/library/` | proxy library releases (`release-dog-1.tar`, `release-cat-1.tar`) built from the proxy base meshes |
| `config/genai/` | GenAI profiles (`mock`, `mac-m4pro`, `nvidia-24gb`): every model, host and timing |
| `mac/` | Mac GenAI host kit: setup, launchd units, shape server, tunnel, runbook |
| `infra/` | Docker Compose (stack + NVIDIA override) and Dockerfiles |

**Library mode (M7).** The kiosk loads a signed release bundle (families, region deltas, shell parts, pattern
masks) at start, keeps the last two and switches atomically. The Design screen assembles and paints the figurine
in the browser. Ordering saves a composition JSON (`data/schema/composition.schema.json`, the order record), and
the kiosk worker exports it with Stage F only: no GenAI host, under 60 s on CPU. Rebuild the proxy releases with
`python scripts/make_proxy_library.py`. Studio publishes real ones from M8.

The Blender stages run under a Python 3.11 interpreter with the `bpy` wheel (`PETPOP_BPY_PYTHON`,
default `/opt/bpy/bin/python`). Without it the pipeline falls back to a trimesh stand-in, marked
`fidelity: low`.
