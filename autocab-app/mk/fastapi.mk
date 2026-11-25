# Backend FastAPI + Hatchet worker. Included by the Makefile when BACKEND=fastapi.
# Every backend mk defines: be-install be-fmt be-lint be-test be-test-int migrate seed run-api
# and OPENAPI_DUMP (a command printing the OpenAPI JSON on stdout).

PKG     := autocab
BE_RUN   = cd $(BACKEND_DIR) && APP_ENV=$(APP_ENV) $(UV) run $(UV_FLAGS)
RUN_TARGETS := run-api
OPENAPI_DUMP = cd $(BACKEND_DIR) && $(UV) run $(UV_FLAGS) python -m $(PKG).openapi_dump

HATCHET_COMPOSE_FILE := deploy/compose.hatchet.yml
HATCHET_LITE_DIGEST  := sha256:e134a102ef79cbc9f7d03aff8f895869bed37b86d0def75425307238c333ec24
# Default tenant of hatchet-lite (created on first start).
HATCHET_TENANT_ID ?= 707d0855-80ab-4e1f-a156-f1c4546cbf52
HATCHET_ENV_FILE  := .run/hatchet.env
ifeq ($(REGISTRY_PREFIX),docker.io/)
HATCHET_IMAGES = HATCHET_LITE_IMAGE=ghcr.io/hatchet-dev/hatchet/hatchet-lite:v0.110.8@$(HATCHET_LITE_DIGEST) \
  MONACO_TGZ_URL=https://registry.npmjs.org/monaco-editor/-/monaco-editor-0.52.2.tgz
endif
HATCHET_COMPOSE = $(if $(REGISTRY_PREFIX),REGISTRY_PREFIX=$(REGISTRY_PREFIX)) $(HATCHET_IMAGES) \
  docker compose -f $(HATCHET_COMPOSE_FILE)
# Schedules of the worker (cron in UTC): deploy/<ENV>/schedules.yaml
ENV ?= local
DRY_RUN ?=

.PHONY: be-install be-fmt be-lint be-test be-test-int migrate seed run-api run-worker \
        hatchet-up hatchet-down hatchet-token schedules-sync

be-install:
	cd $(BACKEND_DIR) && $(UV) sync $(UV_FLAGS)

be-fmt:
	$(BE_RUN) ruff format .
	$(BE_RUN) ruff check --fix .

be-lint:
	$(BE_RUN) ruff check .
	$(BE_RUN) ruff format --check .
	$(BE_RUN) basedpyright

be-test:
	$(BE_RUN) pytest tests/unit

be-test-int:
	$(BE_RUN) pytest -m integration tests/integration

migrate: ## Apply the SQL migrations to the database of APP_ENV
	$(BE_RUN) python -m $(PKG) migrate

seed: ## Load sample notes (fake data) into the database of APP_ENV
	$(BE_RUN) python -m $(PKG) seed

run-api: ## API on http://127.0.0.1:8000 (+ /livez /readyz on HEALTH_PORT) with reload
	$(BE_RUN) python -m $(PKG) api --reload

run-worker: ## Hatchet worker (needs make hatchet-up); health on port 8082
	@test -s $(HATCHET_ENV_FILE) || { echo "run-worker: no token, run make hatchet-up first"; exit 1; }
	set -a; . ./$(HATCHET_ENV_FILE); set +a; export HEALTH_PORT=8082; $(BE_RUN) python -m $(PKG) worker

hatchet-up: ## Start hatchet-lite (gRPC :7277, UI :8288) and write a token to .run/hatchet.env
	$(HATCHET_COMPOSE) up -d
	@for i in $$(seq 1 60); do \
	   curl -fs -o /dev/null http://127.0.0.1:8288/api/ready && break; sleep 2; \
	 done; curl -fsS -o /dev/null http://127.0.0.1:8288/api/ready || { echo "hatchet-up: not ready"; exit 1; }
	@$(MAKE) hatchet-token
	@echo "hatchet-up: UI http://localhost:8288 (admin@example.com / Admin123!!), token in $(HATCHET_ENV_FILE)"

hatchet-token: ## Create a Hatchet API token (never printed) in .run/hatchet.env
	@mkdir -p .run
	@test -s $(HATCHET_ENV_FILE) || { \
	   umask 077; \
	   token=$$($(HATCHET_COMPOSE) exec -T hatchet-lite /hatchet-admin token create \
	     --config /config --tenant-id $(HATCHET_TENANT_ID) 2>/dev/null | tail -n 1); \
	   test -n "$$token" || { echo "hatchet-token: token create failed"; exit 1; }; \
	   printf 'HATCHET_CLIENT_TOKEN=%s\n' "$$token" > $(HATCHET_ENV_FILE); \
	   echo "hatchet-token: written to $(HATCHET_ENV_FILE)"; }

hatchet-down: ## Stop the local Hatchet (volumes kept; the token stays valid)
	$(HATCHET_COMPOSE) down

schedules-sync: ## Apply deploy/$(ENV)/schedules.yaml to Hatchet (DRY_RUN=1 to preview)
	@test -s $(HATCHET_ENV_FILE) || { echo "schedules-sync: no token, run make hatchet-up first"; exit 1; }
	set -a; . ./$(HATCHET_ENV_FILE); set +a; \
	 $(BE_RUN) python -m $(PKG) schedules-sync ../deploy/$(ENV)/schedules.yaml $(if $(DRY_RUN),--dry-run)
