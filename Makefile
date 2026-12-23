# PetPop PoC. GENAI_PROFILE=mock is the default everywhere (config/genai/<profile>.yaml; BRIEF Section 13).
SHELL := /bin/bash
export GENAI_PROFILE ?= mock
export PETPOP_MOCK_SPEED ?= 0.1
PY ?= .venv/bin/python
KIOSK := apps/customer
STUDIO := apps/studio
export PYTHONPATH := $(CURDIR):$(CURDIR)/mock-server:$(CURDIR)/packages/core/python:$(CURDIR)/packages/library/python

.PHONY: help setup dev stop mock api worker kiosk studio test test-py test-web openapi client proxies fixtures tiles \
        regress up down smoke-stack workflows models compose-parts draft-parts part-sizes breed-parts part-prompts part-prompts-serve body-editor body-editor-start body-editor-user body-editor-reset-user heads heads-status gate-0 gate-1 gate-2 gate-3 gate-4 gate-5 gate-6 gate-7 gate-8 gate-9 clean

help:
	@grep -E '^[a-z0-9-]+:.*?## ' $(MAKEFILE_LIST) | sed 's/:.*## /\t/'

setup: ## create .venv, install Python and the npm workspaces (packages/*, apps/customer, apps/studio)
	uv venv .venv --python 3.12 -q || python3 -m venv .venv
	uv pip install --python $(PY) -q -e '.[dev]' || $(PY) -m pip install -e '.[dev]'
	npm install --no-audit --no-fund

dev: ## API + studio and kiosk workers + both SPAs (no Docker): kiosk :5173, studio :5174/studio/; Ctrl-C stops all
	scripts/dev.sh

stop: ## stop every make dev / make mock process of this checkout, including ones a crashed run left behind
	scripts/stop.sh

mock: ## standalone mock server on :8000 (frozen contract)
	$(PY) -m mock_server --port 8000

api: ## backend API only on :8000 (reads the logins from .env, as make dev does)
	scripts/dev_env.sh $(PY) -m backend.api

worker: ## studio worker only (QUEUE=kiosk for the kiosk worker)
	scripts/dev_env.sh $(PY) -m backend.worker --queue $${QUEUE:-studio}

kiosk: ## customer app dev server on :5173 (?mode=kiosk for kiosk mode) (proxies /api to :8000); VITE_MOCK=1 for no backend at all
	cd $(KIOSK) && npm run dev

studio: ## studio SPA dev server on :5174/studio/ (proxies /api to :8000, which checks the logins)
	cd $(STUDIO) && npm run dev

test: test-py test-web ## all fast tests

test-py:
	PETPOP_MOCK_SPEED=0 $(PY) -m pytest

test-web:
	npx vitest run packages/   # the shared scene code, the artwork's byte-for-byte parity with print among it
	for a in $(KIOSK) $(STUDIO); do (cd $$a && npx vitest run && npm run -s typecheck) || exit 1; done
	cd apps/body-editor && npx vitest run && npm run -s check

openapi: ## regenerate data/schema/openapi.json and the TypeScript client (packages/core)
	$(PY) scripts/export_openapi.py
	npm run -s gen:client

client:
	npm run -s gen:client

proxies: ## rebuild the proxy base meshes (bpy)
	$(PY) scripts/make_proxy_base.py
	$(PY) scripts/check_base_mesh.py

fixtures: ## rebuild the fixture pack from the mock-mode pipeline
	$(PY) scripts/make_fixtures.py

workflows: ## regenerate the ComfyUI workflow JSONs (node ids are generated, never hand-edited)
	$(PY) scripts/make_comfy_workflows.py

tiles: ## re-render pattern and marking tiles from the base mesh
	$(PY) scripts/make_tiles.py

regress: ## run the 30-pet regression set and write tests/regression/metrics.md
	$(PY) scripts/regress.py

COMPOSE_FILES := -f infra/docker-compose.yml $(if $(filter nvidia-24gb,$(GENAI_PROFILE)),-f infra/docker-compose.nvidia.yml)
ENV_FILE ?= .env
COMPOSE := PETPOP_ENV_FILE=../$(ENV_FILE) docker compose $(COMPOSE_FILES) --env-file $(ENV_FILE)

up: ## Docker Compose for this box's PETPOP_DEPLOY role (all | cloud | studio, docs/DEPLOY.md) and GENAI_PROFILE
	ENV_FILE=$(ENV_FILE) scripts/compose.sh up

down: ## stop the Compose stack, whatever its role
	ENV_FILE=$(ENV_FILE) scripts/compose.sh down

smoke-stack: ## build and run the stack here on the mock profile, push one job through it, tear it down
	scripts/smoke_stack.sh

models: ## NVIDIA host: fetch the pinned weights, each checked against models.lock.json (the Mac: make -C mac models)
	$(PY) scripts/models.py --fetch --dest $${PETPOP_MODELS:-/srv/models} --profile $(GENAI_PROFILE)

compose-parts: ## compose figures from a committed part kit: KIT=kit.json FILES=dir OUT=dir [ARGS="--all-poses --fuse"]
	$(PY) scripts/compose_parts.py --kit $(KIT) --files $(FILES) --out $(or $(OUT),var/composed) $(ARGS)

draft-parts: ## draft a breed from parts exported one at a time: FILES=dir OUT=dir [ARGS="--shared dir --front -x --fuse"] (docs/PARTS.md 1a)
	$(PY) scripts/draft_parts.py --files $(FILES) --out $(or $(OUT),var/drafts) $(ARGS)

part-sizes: ## regenerate the guessed part sizes from the breed database (data/breeds/dog_part_sizes.json)
	$(PY) scripts/guess_part_sizes.py

part-prompts: ## a page of every breed's part prompts in both styles (anatomical, pebbles), to copy into Tripo Studio and check off -> var/part-prompts.html [PART=head]
	$(PY) scripts/part_prompts.py --part $(or $(PART),head)

body-editor: ## the body editor in development: app at http://127.0.0.1:5176 (hot reload), API on :8766
	npm run dev -w @petpop/body-editor

body-editor-start: ## the body editor built and served from one port: http://127.0.0.1:8766 [PORT=...]
	BODY_EDITOR_PORT=$(or $(PORT),8766) npm run start -w @petpop/body-editor

body-editor-user: ## add a body editor reviewer, or change their password (asks for it) NAME=...
	$(PY) apps/body-editor/server/body_editor.py adduser "$(NAME)"

body-editor-reset-user: ## take every body editor version and draft by one reviewer out (lists them, asks first) NAME=...
	$(PY) apps/body-editor/server/body_editor.py reset-user "$(NAME)"

part-prompts-serve: ## the same page at http://127.0.0.1:8765, ticks and notes saved to data/breeds/dog_part_prompts.progress.json [PORT=...]
	$(PY) scripts/part_prompts.py --serve --part $(or $(PART),head) $(if $(PORT),--port $(PORT))

breed-parts: ## add new breeds to the per-breed parts file (data/breeds/dog_breed_parts.json); existing entries are kept
	$(PY) scripts/make_breed_parts.py

heads: ## dog-head preparation (scripts/heads/): list the steps, or run them: STEP=4, STEP=condition or STEP=3-5 [ARGS="--breed pug"]; also make heads-04, heads-condition, heads-3-5
	$(PY) scripts/heads/run.py $(STEP) $(ARGS)

heads-status: ## where every head stands in each preparation step: done, failed, not run, out of date [ARGS="--breed pug"]
	$(PY) scripts/heads/run.py status $(ARGS)

heads-%:
	$(PY) scripts/heads/run.py $* $(ARGS)

gate-0 gate-1 gate-2 gate-3 gate-4 gate-5 gate-6 gate-7 gate-8 gate-9: ## run acceptance gate N
	scripts/gates/$@

clean:
	rm -rf var $(KIOSK)/dist $(KIOSK)/storybook-static $(KIOSK)/test-results $(STUDIO)/dist $(STUDIO)/storybook-static $(STUDIO)/test-results
