# Commands of the app. The backend part lives in mk/<backend>.mk (same target names for
# every backend); this file holds what is common: web, OpenAPI, compose, make init.
#
#   make install check     install from the lock files, then everything CI runs
#   make up migrate seed   PostgreSQL + OpenFGA in Docker (store ids into configs/.env.local),
#                          tables, sample notes
#   make run               API + Vite (Ctrl C stops both)
.DEFAULT_GOAL := help
SHELL := bash
.SHELLFLAGS := -eu -o pipefail -c
MAKEFLAGS += --no-print-directory

# The backend is the one backend-* directory of the repo (make init keeps one).
# The starter itself has more than one: BACKEND defaults to fastapi there.
BACKENDS    := $(patsubst backend-%,%,$(notdir $(wildcard backend-*)))
BACKEND     ?= $(if $(filter 1,$(words $(BACKENDS))),$(BACKENDS),fastapi)
BACKEND_DIR := backend-$(BACKEND)

UV        ?= uv
NPM       ?= npm
PYTHON    ?= python3
# Outside the company network: make install check WHEELHOUSE=<dir with the aiops-* wheels>.
# A relative WHEELHOUSE is taken from the repo root.
WHEELHOUSE ?=
WHEELHOUSE_FROM_BACKEND = $(if $(filter /%,$(WHEELHOUSE)),$(WHEELHOUSE),../$(WHEELHOUSE))
UV_FLAGS  ?= $(if $(WHEELHOUSE),--default-index https://pypi.org/simple --find-links $(WHEELHOUSE_FROM_BACKEND))
# Registry prefix of the images in deploy/compose*.yml. Outside the company network: docker.io/
REGISTRY_PREFIX ?=
APP_ENV   ?= local
# OpenFGA of deploy/compose.yml, used by make fga-init (trivial local key, as in compose).
FGA_URL ?= http://127.0.0.1:8095
FGA_KEY ?= autocab-dev-key
# Backend mk files may add compose files (COMPOSE_EXTRA) and processes for make run (RUN_TARGETS).
COMPOSE_EXTRA ?=
RUN_TARGETS   ?= run-api
COMPOSE    = $(if $(REGISTRY_PREFIX),REGISTRY_PREFIX=$(REGISTRY_PREFIX)) docker compose -f deploy/compose.yml $(COMPOSE_EXTRA)
# In the starter every backend keeps its own OpenAPI and TS types; make init moves the kept
# backend's files to openapi.json and web/src/api/schema.d.ts.
ifneq ($(wildcard .starter),)
OPENAPI_FILE := $(BACKEND_DIR)/openapi.json
TS_SCHEMA    := web/src/api/schema.$(BACKEND).d.ts
else
OPENAPI_FILE := openapi.json
TS_SCHEMA    := web/src/api/schema.d.ts
endif

ifeq ($(wildcard mk/$(BACKEND).mk),)
$(error BACKEND=$(BACKEND): mk/$(BACKEND).mk not found (backends here: $(BACKENDS)))
endif
include mk/$(BACKEND).mk

.PHONY: help init install fmt lint test test-int check openapi openapi-check bundle-check \
        up down fga-init run run-web dist

help: ## List targets
	@grep -hE '^[a-zA-Z_-]+:.*## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*## "}; {printf "  %-15s %s\n", $$1, $$2}'

init: ## Make this starter your app: make init BACKEND=fastapi|django NAME=<id> [DEST=<dir>]
	@test -f .starter || { echo "init: already done (no .starter file)"; exit 2; }
	$(PYTHON) scripts/init.py --backend="$(BACKEND)" --name="$(NAME)" $(if $(DEST),--dest="$(DEST)")

# make dist (AIOps team, starter only, needs Internet): manual copied into docs/ of the zip.
DIST_DOCS ?= ../../docs/guide/lap-trinh-vien

dist: ## Pack the starter into dist/aiops-app-starter-<version>.zip [DIST_DOCS=<dir>]
	@test -f .starter || { echo "dist: only the starter can be packed"; exit 2; }
	$(PYTHON) scripts/dist.py --docs "$(DIST_DOCS)" --libs ../../libs --out dist

install: be-install ## Install Python (uv) and npm dependencies from the lock files
	cd web && $(NPM) ci

fmt: be-fmt ## Format and apply safe lint fixes (backend + web)
	cd web && npx eslint . --fix

lint: be-lint ## Backend lint and types; web: eslint + vue-tsc
	cd web && $(NPM) run --silent lint
	cd web && $(NPM) run --silent typecheck

test: be-test ## Unit tests (no network, no database): backend + web
	@if [ -d scripts/tests ]; then $(PYTHON) -m unittest discover -s scripts/tests -q; fi
	cd web && $(NPM) run --silent test

test-int: be-test-int ## Integration tests against make up (PostgreSQL, OpenFGA: a new store per run)

openapi: ## Regenerate openapi.json and web/src/api/schema.d.ts after an API change
	($(OPENAPI_DUMP)) > $(OPENAPI_FILE)
	cd web && npx openapi-typescript ../$(OPENAPI_FILE) -o ../$(TS_SCHEMA)

openapi-check: ## Fail when the committed OpenAPI or TS types differ from the code
	@tmp=$$(mktemp -d); \
	 ($(OPENAPI_DUMP)) > $$tmp/openapi.json; \
	 diff -q $$tmp/openapi.json $(OPENAPI_FILE) || { echo "openapi-check: $(OPENAPI_FILE) is stale, run make openapi"; exit 1; }; \
	 (cd web && npx openapi-typescript $$tmp/openapi.json -o $$tmp/schema.d.ts >/dev/null 2>&1); \
	 diff -q $$tmp/schema.d.ts $(TS_SCHEMA) || { echo "openapi-check: $(TS_SCHEMA) is stale, run make openapi"; exit 1; }; \
	 echo "openapi-check: ok"

bundle-check: ## Build the web bundle and fail on any external http(s) URL in it
	cd web && $(NPM) run --silent build
	cd web && $(NPM) run --silent check:urls

check: lint test openapi-check bundle-check ## Everything CI runs; must be green before handover
	@echo "check: ok"

up: ## Start PostgreSQL, OpenFGA (+ Redis for Django) in Docker, then make fga-init
	$(COMPOSE) up -d --wait
	@test -f configs/.env.local || { cp configs/.env.local.example configs/.env.local; \
	   echo "up: configs/.env.local created from configs/.env.local.example"; }
	@$(MAKE) fga-init

fga-init: ## OpenFGA store + model + seed tuples (idempotent); ids into configs/.env.local
	@test -f configs/.env.local || { echo "fga-init: configs/.env.local missing (make up creates it)"; exit 1; }
	cd $(BACKEND_DIR) && AUTHZ_API_URL=$(FGA_URL) AUTHZ_API_KEY=$(FGA_KEY) \
	  $(UV) run $(UV_FLAGS) python -m aiops_auth.authz bootstrap --store-name autocab \
	  --model authz/model.json --seed authz/seed.yaml --env-file ../configs/.env.local

down: ## Stop the containers (volumes kept)
	$(COMPOSE) down

run: ## Backend processes + Vite together (Ctrl C stops all); open the URL Vite prints
	@trap 'kill 0' EXIT; for t in $(RUN_TARGETS) run-web; do $(MAKE) $$t & done; wait

run-web: ## Vite dev server on http://127.0.0.1:5173/ (proxies /api to the backend)
	cd web && $(NPM) run dev
