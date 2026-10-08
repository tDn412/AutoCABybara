# ARCHITECTURE.md — AutoCAB / Cloud Impact Lab

> Status: as-built description (2026-10-07), produced by a read-only scan. No code was changed.
> Method: five parallel scans (API/wiring, persistence/advisor, graph/impact/rules/MOP, frontend, scripts/tests/deploy) plus spot-checks. File:line references are from the scans and may drift; items marked **(unverified)** were not read in full.
> **2026-10-07 update:** `/` is now the Executive Dashboard (`app/static/dashboard/`); the graph viewer moved to `/topology`; `/monitoring` and `/dcim` redirect to `/`; Hyperscale Lab tab and graph-seed button removed from the UI. Sections below describing `/` as the Main UI predate this change.
> Paths are relative to `cloud-impact-lab/` unless noted. `AGENTS.md` lives one level up (`../AGENTS.md`), outside this git repo.

---

## 1. System Overview

AutoCAB automates **Change Advisory Board (CAB) review** of network change requests (CRs) for a hyperscale/telecom network. A CR arrives as a package (MOP Excel/Word, checklist, KPI sheets), is parsed into a canonical snapshot, checked against deterministic rules and internal policy, simulated against a topology graph for blast radius, and summarized by an LLM for a human CAB engineer, who records the final decision.

### Core domains

| Domain | Purpose | Main code |
|---|---|---|
| **CR intake & parsing** | Receive CR packages, classify artifacts, parse MOP/xlsx/docx into a canonical model | `app/intake/`, `app/parsers/`, `app/compat/bo_parser.py`, `app/compat/bo_canonical.py` |
| **CAB Studio (review UI backend)** | Human review workflow: import/sync CRs, corrections, run advisor, record decision | `app/api/cab_compat.py`, `app/compat/`, `app/static/cab/` |
| **Advisor pipeline** | Async job queue that evaluates a snapshot in 7 steps (INTAKE, POLICY, CAB_RULES, MOP, IMPACT, COORDINATION, SUMMARY) | `app/advisor/` |
| **Rules engine** | Deterministic CAB rules (time windows, blackout days, concurrency, rollback SLA, OCS checklist) | `app/rules/`, `app/mop/ocs_*` |
| **MOP linting** | 5-layer lint of MOP command steps (sanitize, syntax, destructive commands, placeholders, rollback pairing) | `app/mop/` |
| **Topology / blast radius** | Neo4j graph of hosts/VMs/services (Cloud V1) and devices/circuits (Telecom V2); propagation, conflict detection, scheduling, GraphRAG | `app/graph/`, `app/impact/` |
| **Test-evaluation** | LLM-judged evidence capture/replay for contextual test steps | `app/advisor/test_*.py`, `app/api/test_evaluations.py` |
| **Ops tooling** | Midnight batch, backup/restore, NetBox extraction, corpus builders | `scripts/` |

### Runtime topology

```
Browser ─┬─ /            Main UI (app/static/index.html + app.js)        ── /api/cr, /api/graph, /api/v1/cr-packages, /api/impact, /api/mop ...
         ├─ /cab         CAB Studio (app/static/cab/*)                     ── /api/crs, /api/autocab/*, /api/sync, /api/import
         └─ /dcim        Static dashboard mock (dcim_dashboard.html)       ── no fetch calls

FastAPI (app/main.py, uvicorn)  ──►  SQLite x4  (autocab.db, advisor.db, test_evaluations.db, cab/cab.sqlite3)
   │  lifespan: AdvisorWorker (3-4 threads)  ──►  JSON files (cr.json, processed_cr_packages.json)
   │                                         ──►  Artifact store (content-addressed .bin)
   │                                         ──►  Neo4j 5 (optional, "degraded mode" if down)
   │                                         ──►  External LLM (OpenAI-style /chat/completions)
   └─ second entry point: app/advisor_main.py (advisor API only)

docker-compose: neo4j, cab-impact-api, cab-impact-batch (midnight POST /api/batches/run)
```

---

## 2. Tech Stack & Inventory

### Backend (Python 3.12)
| Item | Version / notes |
|---|---|
| FastAPI | 0.116.1, Uvicorn[standard] 0.35.0, GZip middleware, custom `request_context` middleware (X-Request-ID, JSON access log) |
| Pydantic | 2.11.7 |
| Neo4j driver | 5.28.2, **synchronous** `GraphDatabase.driver` |
| SQLite | stdlib `sqlite3`, raw SQL, WAL mode, no ORM |
| Document parsing | openpyxl 3.1.5, python-docx 1.2.0, plus raw `zipfile` + `xml.etree` in `app/mop/parser.py` |
| HTTP | httpx 0.28.1 (LLM calls, tests) |
| LLM | OpenAI-style HTTP API via `LLM_BASE_URL`; also `langchain_openai` / `langchain_core` in `app/parsers/bo_ip_extractor.py:10-13` |
| Policy retrieval | In-house BM25 over `docs/QUY_DINH_CAB_1703_VTNET.md` (`app/advisor/policy.py`) |
| Test | pytest 8.4.1 (runtime dependency, no dev/prod split) |

### Frontend
Vanilla JS + hand-written CSS, no bundler, no npm. Vendored `cytoscape.min.js` (main UI). Google Fonts / Material Symbols loaded from CDN. Three UIs:
- **Main UI** `/` — `app/static/index.html`, `app.js` (2247 lines), `style.css` (1819), `impact_animation.js`.
- **CAB Studio** `/cab` — `app/static/cab/` (`app.js` 368, `autocab-ui.js`, `review-ui.js`, `review-inputs.js`, `management.js`, `bundle-ui.js`, `saas_theme.css` 1242, `review.css`, `styles.css`).
- **`/dcim`, `/monitoring`** — `dcim_dashboard.html` (1303 lines, inline script, no API calls). `slides.html` is a standalone deck.

### Infra
Docker (`python:3.12-slim`, uid 10001), docker-compose with `neo4j:5.26-community`, API, and batch services. Vendored `netbox-3.1.7/` (16 MB, 1051 tracked files) and a NetBox adapter (`app/adapters/netbox317.py`, `netbox_webhook.py`).

### Dependencies used but **not** in requirements.txt
- `langchain_core`, `langchain_openai` — imported by app code (`bo_ip_extractor.py`); the Docker image would fail on import unless guarded **(unverified)**.
- `pptx`, `matplotlib`, `PIL` — only `scripts/generate_*` (dev only).

---

## 3. Component Architecture & Data Flow

### 3.1 Package layout (actual)

```
app/
  main.py            app factory, lifespan, health, page routes, middleware
  advisor_main.py    second entry point (advisor-only API)
  config.py          Settings (Neo4j, LLM) — other AUTOCAB_* env vars read ad hoc elsewhere
  api/               routers (see 3.2)
  advisor/           job queue store, worker, service, llm, policy, progress, versions, test_evaluation*
  compat/            CAB Studio support: bo_parser, bo_canonical, bo_bundles, bo_review_store, bo_snapshot_store
  intake/            CR package intake (in-memory), classifier
  parsers/           manual_contract, manual_package, package_llm, bo_ip_extractor
  cr/                CRRepository (autocab.db), workflow
  storage/           ArtifactStore (content-addressed), sqlite_transaction helper
  graph/             Neo4j repository, analysis store, seed, schema, contracts (V1 + V2)
  impact/            propagation, change_effect, conflict_detector, scheduler, contingency, graph_rag, batch, audit, models
  rules/             cab_deterministic_engine, cab_models, bo_ip_models
  mop/               parser, linter, ocs_evaluator, copilot
  adapters/          NetBox
  static/            main UI, /cab UI, vendor/
```
Note: `app/graph/client.py` (referenced by AGENTS.md §4.3) **does not exist**.

### 3.2 Route inventory (condensed)

| Router | Prefix | Auth | `response_model` | Notes |
|---|---|---|---|---|
| `main.py` | `/api/health*`, `/`, `/dcim` | none | none | `/api/health` leaks workspace path |
| `advisories.py` | `/api/v1` | Bearer token (`AUTOCAB_ADVISOR_TOKEN`; 503 if unset) | mostly yes | `/validate-review` takes raw `dict` |
| `test_evaluations.py` | `/api/v1` | Bearer token | yes | builds its own `EvaluationStore` fallback |
| `cab_workflow.py` | `/api/workflow` | none | yes except `/status` | snapshots, jobs, synchronous `/evaluate` |
| `cab_compat.py` | `/api/crs`, `/api/sync`, `/api/import`, `/api/autocab/*`, `/cab*` | origin/host heuristic on POST | mostly none | 980 lines, raw SQL |
| `review_queue.py` | `/api` | none | yes except `/cr/submit` | cr.json + inline Cypher |
| `cr_packages.py` | `/api/v1/cr-packages` | none | yes | in-memory singleton, 100 MB base64 uploads |
| `hyperscale.py` | `/api` | none (503 if no graph) | mostly yes | contingency, preflight, NetBox webhook, GraphRAG, OCS |
| `impact.py` | `/api` | none (503 if no graph) | yes | CRs, analyze, schedules, batches |
| `blast_radius.py` | `/api/v1/cr/{id}/blast-radius` | none | yes | |
| `graph.py` | `/api/graph` | **none** | none | `/reset` wipes Neo4j; `/seed`, `/master` |

### 3.3 Primary data flow A — CAB Studio → Advisor (the main product path)

```
xlsx upload (/api/import, 8 MB) or folder scan (/api/sync)
   → compat.bo_parser.parse_mop / bo_bundles.load_bundle
   → row in cab.sqlite3 `cr`  (+ file in data/cab/uploads)
GET /api/crs/{id}
   → _build_detail: RE-PARSES the MOP every request → bo_canonical.build_snapshot
   → bo_snapshot_store.save_snapshot (cab_source_snapshot)
   → merges review state, latest evaluation, staleness vs current_versions()
POST /api/crs/{id}/autocab/corrections  → append-only cab_review_events (optimistic revision, 409)
POST /api/crs/{id}/autocab/jobs
   → AdvisorStore.put_snapshot → enqueue_job (BEGIN IMMEDIATE, idempotency key, queue cap 100)
   → mirror to autocab_job_ref
AdvisorWorker thread (claim_job w/ 30 s lease, 5 s heartbeat)
   → AdvisorService.evaluate: MOP lint → cab_adapter/rules → topology → BM25 policy → coordination → LLM summary
   → ProgressReporter writes events/step rows + checkpoints
   → finish_owned (lease-fenced) → advisories table
UI polls GET .../autocab/jobs/{id}/events every 1 s (autocab-ui.js)
POST /api/crs/{id}/review → decision + review_advisory link
```
Retries: up to 3 attempts, then FAILED with pending steps BLOCKED. LLM: 3 tries, 90 s timeout; with no LLM config the summary is `NOT_EVALUABLE`. Citations are validated as substrings of source text.

### 3.4 Data flow B — Package intake (`/api/v1/cr-packages`) — **dead end**

```
POST (base64 files) → classify_artifact → dedupe/sha256 → in-memory dict `_packages`
POST /{id}/process → parsers.manual_package → reconcile → (optional blocking LLM annotate)
   → metadata only to data/processed_cr_packages.json
   → ready_for_review_queue always False
```
Never touches `CRRepository`, `ArtifactStore`, snapshots or the advisor. A permanent blocker string ("Node đích chưa được đối soát với Master Graph") means no package can become ready.

### 3.5 Data flow C — Graph impact (`/api/cr`, `/api/impact`, `/api/review-queue`)

```
POST /api/cr/submit → writes data/cr.json (unlocked) + inline Cypher MERGE
GET /api/review-queue → reads cr.json → ImpactPropagationEngine.analyze per CR
   → ConflictDetector (O(n²) pairwise) → analyze_combined per group
Propagation: BFS worklist, state only escalates (priority in impact/rules.py);
   each expansion = 1+ synchronous Neo4j round trips (get_vms_on_host, get_dependents, ...)
GraphRAG/contingency: get_master_graph() (full graph) per request
```

### 3.6 Datastores

| Store | Owner | Contents |
|---|---|---|
| `data/autocab.db` | `CRRepository` | `cr_records`, `cr_artifacts`, `cr_source_snapshots`, `cr_review_events`, `cr_frozen_exports`, `cr_legacy_id_map`, `schema_migrations` |
| `data/advisor.db` (26 MB) | `AdvisorStore` | `snapshots`, `advisories`, `advisory_jobs`, `advisory_step_progress`, `advisory_events`, `advisory_checkpoints` |
| `data/test_evaluations.db` | `EvaluationStore` | `test_evaluations`, `test_evaluation_reviews` |
| `data/cab/cab.sqlite3` (195 MB) | `cab_compat.py` + `bo_review_store.py` | `cr`, `run`, `review`, `review_advisory`, `autocab_evaluation`, `cab_source_snapshot`, `autocab_job_ref`, `cab_frozen_export`, `cab_review_events` (append-only triggers) |
| `data/artifacts/<aa>/<bb>/<sha>.bin` | `ArtifactStore` | content-addressed, atomic writes |
| `data/cr.json` | `review_queue.py` | CRs for the graph queue (also tracked in git) |
| `data/processed_cr_packages.json` | `CRPackageService` | package metadata |
| `data/{hosts,vms,services,extended_topology}.json` (+ duplicates in `data/extracted/`) | `graph/seed.py` | Neo4j seed input |
| `data/cab_rules_1703.{json,yaml}` | `advisor/versions.py` | rules, two copies that can drift |
| Neo4j | `Neo4jGraphRepository`, `Neo4jAnalysisStore` | topology projection, CRs, analyses, batch runs |

Foreign keys exist only inside `autocab.db` and `advisor.db`. Cross-DB links (`snapshot_id`, `job_id`, `advisory_id`) are by convention only.

### 3.7 Frontend → API data flow

- **Main UI:** one `api()` wrapper (`app.js:98`), 18 call sites; responses are rendered by building template-literal HTML and assigning `innerHTML` (29 sites). Initial load is `Promise.all` with per-call `.catch` returning empty fallbacks. No polling.
- **CAB Studio:** a different `api()` (`cab/app.js:24`, sends `X-CAB-Demo: 1`), a third `request()` in `autocab-ui.js`. `innerHTML` rendering (15 sites in app.js). Polling: advisor events every 1 s, folder sync POST every 60 s (`management.js:84`).
- **State:** module-level `const state` in each app; no store, no localStorage. DOM is partly state (button labels, inline styles). CAB Studio files are not modules — they share globals (`api`, `e`, `$`, `state`) and rely on `defer` order.

---

## 4. Anti-patterns & Tech Debt

Severity: **P0** security/data-loss, **P1** correctness/architecture, **P2** maintainability/perf.

### 4.1 Security

| Sev | Finding | Where |
|---|---|---|
| P0 | `POST /api/graph/reset` wipes Neo4j (`MATCH (n) DETACH DELETE n`) with no auth; `/seed` likewise | `api/graph.py:23-29`, `neo4j_repository.py:348` |
| P0 | Most routers unauthenticated (`/api/workflow`, `/cr-packages`, `/cr/submit`, impact, hyperscale); NetBox webhook has no signature check | `api/*` |
| P1 | CAB Studio "guard" (`Host` + `X-Cab-Demo: 1` + local Origin) is spoofable by any non-browser client; no CORS config | `cab_compat.py:156-176` |
| P1 | Stored-XSS risk: ~60 `innerHTML` template sites, escaping by convention; unescaped interpolations seen (`app.js:820`, `app.js:991` partial). No CSP. **Needs a full audit.** | `app/static/app.js`, `cab/*.js` |
| P1 | 100 MB base64 uploads held in memory; `xml.etree`/`zipfile` on user uploads (XXE/zip-bomb exposure **unverified**) | `intake/service.py`, `mop/parser.py` |
| P2 | Default Neo4j password `change-me`; `/api/health` exposes workspace path; `b64decode(validate=True)` unguarded → 500 | `config.py`, `main.py:225`, `cab_compat.py:~520` |

### 4.2 Architectural boundaries

1. **Four CR registries.** `cab.sqlite3`, `autocab.db`, `data/cr.json`, Neo4j all hold CRs. `cab.sqlite3` duplicates `autocab.db` (`cr`/`cr_records`, `cab_source_snapshot`/`cr_source_snapshots`, `cab_frozen_export`/`cr_frozen_exports`, `cab_review_events`/`cr_review_events`) with drifted columns and defaults. `autocab_job_ref` duplicates `advisory_jobs` state. This is the central structural problem.
2. **Two products in one repo.** Main UI (`/api/cr`, `/api/v1/cr-packages`, graph) and CAB Studio (`/api/crs`, advisor) have separate APIs, JS, CSS and data models. A router called `cab_compat` is the real product backend (transition cruft from an earlier `cab_mock/server.py`).
3. **Two parallel advisor entry paths** with duplicated logic: `cab_workflow.py` and `cab_compat.py` each implement snapshot→hash→put_snapshot→idempotency→enqueue with different default stages (LINT/CAB_RULES vs +LLM/IMPACT/coordination). FIELD_CONFIRM/TOPOLOGY_IMPORT validation duplicated in `advisories.py` and `cab_compat.py`.
4. **Package intake is disconnected** from the advisor (see 3.4).
5. **Two entry points** (`main.py`, `advisor_main.py`) both construct `AdvisorStore`, `EvaluationStore`, `AdvisorWorker` on the same files; two workers would compete. `api/test_evaluations.py:28` and `scripts/evaluate_checklist_replay.py:22` are further independent writers.
6. **Routers contain data access.** Raw SQL in `cab_compat.py` (schema DDL created at *import time*, line ~149); inline Cypher in `review_queue.py:~460`; routers call `graph_repository.*` directly; `neo4j_analysis_store.py:140,165` reaches into `repository.driver.session()`.
7. **Layering cycles.** graph↔impact (deferred import `neo4j_repository.py:283`), impact→mop (`ConflictDetector` instantiates `MOPLinter`/`MOPParser`), mop→impact (`copilot.py`), rules→mop (`cab_deterministic_engine.py:6-7`), impact→advisor (deferred `bo_adapter.py:264`).
8. **Four overlapping CR models + two `RiskLevel` enums.** `impact.ChangeRequest`, `rules.CREvaluationRequest`, `BOIPNormalizedCR`, `graph.CRContract`. `RiskLevel` is LOW..CRITICAL in `impact/models.py:107` but R1..R4 in `rules/cab_models.py:11`. `TimeWindow` vs `TimeWindowModel`. Cloud V1 vs Telecom V2 contract hierarchies run in parallel and **V2 types have no propagation branches**.
9. **Config is scattered.** `config.py` covers Neo4j/LLM only; `AUTOCAB_*` vars, DB paths (`Path(__file__).parents[1]`), size limits (8/15/100 MB) are defined ad hoc. `llm.py` re-reads `.env` into `os.environ` on every call.

### 4.3 Deviations from AGENTS.md (the "contract")

| AGENTS.md says | Reality |
|---|---|
| Neo4j: async driver, all queries via `app/graph/client.py` | Sync driver; no `client.py`; queries in `neo4j_repository.py`, `neo4j_analysis_store.py`, and a router |
| `response_model=` on every endpoint | Missing on health, `/validate-review`, `/review-schema`, `/cr/submit`, `/graph/*`, most of `cab_compat.py`, `/cab/ocs/presets` |
| Schemas in `schemas.py` next to router | Single `api/schemas.py` with request models only; models scattered |
| Tests use shared `httpx.AsyncClient(app=app)` `client` fixture in `conftest.py` | No `client` or `db` fixture; ~10 files build `TestClient` inline; one uses `AsyncClient`. (`app=` is also deprecated in httpx 0.28) |
| No inline style in frontend | 80 `style=` in `index.html`, 39 in `cab/index.html`, 35 in `slides.html`, plus JS-set styles |
| Raw SQL, no connection leaks, context manager | Mostly OK via `sqlite_transaction`, but `cab_compat._connect` is a copy-pasted variant |

### 4.4 Persistence & concurrency

- **Schema evolution is not possible.** Every DB uses `CREATE TABLE IF NOT EXISTS`; only `CRRepository` records a version (`INSERT OR IGNORE`, no ALTER path); `AdvisorStore` has a `schema_migrations` table that is never populated; `EvaluationStore` has none. Any column change silently won't apply to existing DBs.
- **JSON files as databases.** `cr.json` and `processed_cr_packages.json` are rewritten without locking; a failed `cr.json` write is swallowed yet success is returned (`review_queue.py:~436`). `cr.json` is tracked in git and mutated by the app and tests. Hardcoded `/workspace/data/cr.json` path.
- **Connection churn.** A new connection plus 5 PRAGMAs per call; `_job_from_row` opens 2–3 connections; `enqueue_job` calls nested getters while a `BEGIN IMMEDIATE` is open. Python-level `RLock` held across DB transactions serializes threads in-process only.
- **Worker polling.** Up to 4 threads × 10 polls/s on `claim_job`; the `OR` predicate may defeat the `(status, created_at)` index.
- **Dead/unsafe store methods.** `complete_job`/`fail_job` have no owner fence and look superseded by `finish_owned`/`fail_owned`; `fail_owned` doesn't truncate `error_code`; `LeaseLost` is swallowed.
- **Missing indexes:** `advisory_jobs(snapshot_id, request_hash)`, `advisory_jobs(advisory_id)`, `cr_frozen_exports(cr_id)`, `cr_legacy_id_map(cr_id)`, every `cr_id` column in `cab.sqlite3`; no pruning of `advisory_events`. Step progress rows are reset on every claim, losing earlier attempts.
- **Backups incomplete.** `backup_restore.py` omits `test_evaluations.db` and JSON files; WAL-safe copying **(unverified, check `backup_restore.py:76`)**.
- **cab.sqlite3 is 195 MB** — likely large `bundle`/`payload` blobs repeated per request/snapshot (unmeasured; `sqlite3` CLI not installed).

### 4.5 Performance bottlenecks (ranked)

1. **Sync Neo4j and SQLite inside `async def` handlers.** `cab_compat` async routes (`sync_folders`, `import_mop`, `enqueue_autocab_job`, `submit_correction`, `simulate_cr`, `submit_review`) run sqlite, openpyxl parsing and file IO on the event loop; `_try_connect_graph` runs sync `ping()` in the lifespan (up to 5–30 retries).
2. **N+1 graph queries in propagation.** One or more round trips per node expansion, replica logic re-fetches service instances per instance; path/evidence lists copied per hop.
3. **Full-graph loads per request** — `graph_rag.py:41`, `contingency.py:132` call `get_master_graph()` (no limit) and then O(R²) / O(N×CR) loops.
4. **Path explosion** — `get_cr_blast_radius` uses `*1..8` over 9 relationship types with `collect(path)` and an untyped, undirected `OPTIONAL MATCH` for context.
5. **O(n²) conflict detection** — pairwise checks each re-fetch entities/dependents; `scheduler.py` duplicates the logic.
6. **Label-less `MATCH ({id: $id})`** in `get_entity`, `get_dependents`, `get_dependencies` — needs a cross-label index or scans.
7. **No caching anywhere** in graph/impact; README claims an in-memory impact graph, but propagation re-queries Neo4j.
8. **`GET /api/crs/{id}` re-parses the MOP workbook on every call** and re-builds the snapshot.
9. **Policy retrieval** re-reads and re-chunks the policy markdown per job; `.env` re-read per LLM call.
10. **Blocking LLM calls** (90 s) inside `CRPackageService.process`.
11. **Frontend:** wholesale `innerHTML` re-render on each poll/action; 1 s polling; `dcim_dashboard` `setInterval(update, 1000)`; 60 s mutating `POST /api/sync` on a timer.

### 4.6 Rules engine & domain logic

- `cab_deterministic_engine.py` (734 lines) is ~10 imperative checks in one class; rules are code, not data. Hardcoded: `BLACKOUT_DAYS = {10,15,20,21,25,28}`, the 10 % concurrency limit (duplicated, lines ~354/370), node-type detection by substring (`"AGG"`, `"CT"`, `"BSC"`, `"RNC"`), 15-min / 900 s buffers, 30-min default durations, `or 2` multipath default, Vietnamese strings embedded in logic.
- `datetime.now()` called directly → non-deterministic and hard to test despite the "deterministic" name.
- `data/cab_rules_1703.{json,yaml}` exist beside hardcoded rules; unclear which is authoritative.
- `mop/copilot.py` is named "LLM semantic copilot" but is regex/template logic with no model call.
- `graph_rag.py` contains magic IDs (`"cr-001"`, `"cr-002"`) and `getattr` fallbacks for two relationship shapes.
- God files: `cab_deterministic_engine.py` 734, `ocs_evaluator.py` 651, `linter.py` 608 (`_lint_syntax` ~150 lines), `impact/models.py` 508 (40+ classes), `propagation.analyze_combined` ~130 lines with nested closure/`nonlocal`, `cab_compat.py` 980, `review_queue.standardize_cr` ~250 lines, `submit_cr` ~100 lines doing file IO + Cypher + queue rebuild.

### 4.7 Error handling

- `except Exception: pass` in `cab_workflow.py:119,241,262-268` and `review_queue.py:91,106,420,436,486`.
- `cab_compat._build_detail`/`_current_mop` raise `ValueError`, routes catch only `KeyError` → unhandled 500s.
- Some routes return bare `Response(content=json.dumps(...))` instead of typed models.
- Mixed Vietnamese/English error messages; 409 vs 422 used inconsistently for conflicts; `cr_packages.process` doesn't catch exceptions.
- Frontend: main-UI initial load swallows failures into empty data; CAB `api()` calls `response.json()` before checking `ok`, so non-JSON error bodies (e.g. 502 HTML) give opaque parse errors.

### 4.8 Frontend

- Three divergent `api()` wrappers, duplicated `escapeHtml`/`$`/toast/blob-download helpers.
- Script coupling by globals and `defer` order; `autocab-ui.js`, `review-inputs.js`, `review-ui.js` load before `app.js` and resolve its helpers at call time.
- Cache busting by hand-bumped `?v=` strings in three styles (date, hash, label); several CAB scripts have none, so they can go stale. HTML served `no-store`; JS/CSS get no cache headers.
- Orphans: top-level `frontend/` (one `.jsx`, no package.json, unreferenced), `style.css.dark.bak`, a `.pptx` under `static/`.
- External CDN dependencies (Google Fonts, Material Symbols) break air-gapped use; hardcoded Vietnamese strings with no i18n; emoji as icons; inline `onclick` in `slides.html` blocks any CSP.
- `/cab` assets served by hand-written routes with no cache headers, not a `StaticFiles` mount.

### 4.9 Naming & module hazards

- Six non-test modules named `test_*.py` inside `app/` (`app/advisor/test_{evaluation,evaluation_service,evaluation_store,replay,capture}.py`, `app/api/test_evaluations.py`). `pytest.ini` restricts `testpaths = tests`, so `pytest app/` would collect them as tests. Close in name to `tests/test_contextual_test_*.py`.
- `app/advisor/logging.py` shadows stdlib `logging` if its directory ever lands on `sys.path`.
- `scripts/test_all_mock_parsers.py` is a script named like a test.

### 4.10 Testing

- ~43 pytest files / ~284 test functions; the last recorded review reports 291 passed, 1 skipped; 5 JS test files. JS tests are not wired into pytest/CI/Docker; one needs a browser.
- Neo4j is only ever faked (`InMemoryGraphRepository` in `conftest.py`); no real-Neo4j integration test, no LLM-client test, no tests for `run_midnight_batch.py`, `extract_netbox_data.py`, `build_cr_corpus_topology.py` (**not exhaustively verified**).
- Some tests depend on workspace `data/` files (`data/cr.json` fixed in one test only).

### 4.11 Deployment & repo hygiene

- Docker image bakes in `data/` (229 MB local, incl. `data/cab` 195 MB, `advisor.db` 26 MB); `.dockerignore` is thin. Bind mounts mask it at runtime.
- **Clean-clone breakage:** compose mounts `../cab-assistant` (sibling dir outside the repo), and `cab_compat.py:186-205,213` hardcodes `/home/tu/Documents/AutoCAB/cab-assistant` plus `/workspace/cab-assistant`.
- uid 10001 vs host-owned `./data` (host dir is currently 0777, suggesting a workaround).
- `.env.example` has `NEO4J_URI=bolt://neo4j:7687` (wrong for host-run `start_autocab.sh`); compose doesn't pass `AUTOCAB_ADVISOR_TOKEN`/`AUTOCAB_ADVISOR_DB`, relying on the `.env` bind mount. No compose service for `advisor_main`.
- Tracked bloat: `netbox-3.1.7/` (vendored, 16 MB), `backup_data.xml` (1.3 MB stray NetBox dump), `BO_IP/` (6.3 MB), ~24 binary-ish files, mutable `data/cr.json` + duplicate `data/extracted/cr.json`.
- `scripts/` mixes operational tools (midnight batch, backup, start/stop, validate, evaluation) with one-off report/slide generators (`build_dcim_dashboard.py` 1570 lines, `generate_pptx.py`, ...). `start_autocab.sh` copies also exist in `../scripts/` and may have drifted.
- NetBox → Neo4j sync is manual (`extract_netbox_data.py`), not scheduled.
- Open items already acknowledged in `../docs/CODE_REVIEW_2026_10_07.md`: unauthenticated reset/seed (P1), sync Neo4j in async startup (P2), intake in RAM (P2), missing `response_model` (P2), two CAB Studio implementations (P2).

---

## 5. Suggested Boundaries (direction, not a plan)

Not implementation; a target to measure future work against.

1. **One CR system of record.** Choose `CRRepository`/`autocab.db` (it has FKs, versioning, artifacts) and retire `cab.sqlite3` duplicates, `cr.json`, `processed_cr_packages.json`. Neo4j stays a derived projection.
2. **Layers:** `api` (HTTP only) → `services` (use-cases: import CR, build snapshot, start advisory, record review) → `stores`/`repositories` (SQL, Cypher). Collapse `cab_workflow` and `cab_compat` job-creation into one service.
3. **Domain models in one package** with a single `RiskLevel` and one `CR` aggregate; adapters map from BO/VIPA/manual formats.
4. **Dependency direction:** `rules`, `mop` ← `impact` ← `advisor` ← `api`; remove graph→impact and mop→impact imports.
5. **Real migrations** (versioned, ALTER-capable) per SQLite DB; `schema_migrations` actually populated.
6. **Auth by default** (deny-by-default dependency on routers; separate admin scope for reset/seed/webhooks).
7. **Neo4j access:** either async driver or `def` (threadpool) handlers consistently; targeted/batched queries and a per-analysis topology snapshot instead of per-node queries and full-graph loads.
8. **Rules as data** (versioned file + schema) with an injected clock.
9. **Frontend:** a shared `api`/`escape`/`toast` module (ES modules, still no bundler), one CSS system, retire `/dcim` mock and `frontend/` or move them out; add CSP once inline handlers/styles are gone.
10. **Repo hygiene:** move vendored NetBox, report generators and sample binaries out of the app repo; untrack mutable data; make compose self-contained (no `../cab-assistant`).

## 6. Known Gaps in This Document

- Not run: no app execution, no row counts, no `sqlite3`/Neo4j inspection.
- Frontend XSS audit, XXE/zip-bomb exposure, backup WAL safety, langchain import guard, and which `cab_compat` GET routes lack origin checks were **not** verified line by line.
- `app/adapters/`, `app/impact/{audit,batch,telemetry_gate,action_registry}.py`, `app/parsers/bo_ip_extractor.py` and `app/compat/*` internals were only skimmed.
- `docs/AUTOCAB_SYSTEM_ARCHITECTURE_AND_BOTTLENECKS.md` (Vietnamese) covers a complementary set of operational bottlenecks (Modal proxy token, merged cells in MOP Excel, no NetBox→Neo4j pipeline, split UIs, VIPA parsing); this file does not replace it.

---

## 7. Diagrams (Mermaid)

> Derived from sections 3 and 4 above, so they carry the same verification limits: schemas come from `CREATE TABLE` statements in code, not from live databases. Render in any Mermaid-enabled viewer (GitHub, VS Code Markdown preview with a Mermaid extension, mermaid.live).

### 7.1 Entity-Relationship Diagram

The system has **four SQLite databases** with no cross-database foreign keys. Solid lines are real `FOREIGN KEY` constraints inside one database. Dotted lines are references that exist only by convention (same value copied between databases or tables, nothing enforces it). The `cab_` prefix on `cab_cr`, `cab_run` and `cab_review` is added here to avoid name clashes: the real table names in `cab.sqlite3` are `cr`, `run` and `review`.

Dotted lines inside `cab.sqlite3` mean "no FK declared", not "relationship absent". Fields are abbreviated to the core ones.

```mermaid
erDiagram
    %% ===== autocab.db (CRRepository) - real foreign keys =====
    cr_records {
        TEXT cr_id PK
        TEXT source_system
        TEXT source_cr_id
        TEXT title
        TEXT status
        TEXT cr_type
        TEXT unit
        TEXT start_at
        TEXT end_at
        TEXT updated_at
    }
    cr_artifacts {
        TEXT artifact_id PK
        TEXT cr_id FK
        TEXT filename
        TEXT sha256
        INTEGER size_bytes
        TEXT purpose
        TEXT storage_path
    }
    cr_source_snapshots {
        TEXT snapshot_id PK
        TEXT cr_id FK
        INTEGER source_revision
        TEXT parse_id
        TEXT payload_hash
        TEXT payload
    }
    cr_review_events {
        TEXT event_id PK
        TEXT snapshot_id FK
        TEXT cr_id FK
        INTEGER revision
        TEXT kind
        TEXT actor
        TEXT target
        TEXT value
    }
    cr_frozen_exports {
        TEXT export_id PK
        TEXT cr_id FK
        TEXT snapshot_id
        INTEGER review_revision
        TEXT payload
        TEXT payload_hash
    }
    cr_legacy_id_map {
        TEXT legacy_system PK
        TEXT legacy_id PK
        TEXT cr_id FK
    }

    cr_records ||--o{ cr_artifacts : "has"
    cr_records ||--o{ cr_source_snapshots : "has"
    cr_records ||--o{ cr_review_events : "has"
    cr_records ||--o{ cr_frozen_exports : "has"
    cr_records ||--o{ cr_legacy_id_map : "maps"
    cr_source_snapshots ||--o{ cr_review_events : "reviewed by"

    %% ===== advisor.db (AdvisorStore) - real foreign keys =====
    snapshots {
        TEXT snapshot_id PK
        TEXT source_cr_id
        INTEGER source_revision
        TEXT payload_hash
        TEXT payload
    }
    advisories {
        TEXT advisory_id PK
        TEXT snapshot_id FK
        TEXT idempotency_key UK
        TEXT request_hash
        TEXT payload
    }
    advisory_jobs {
        TEXT job_id PK
        TEXT snapshot_id FK
        TEXT idempotency_key UK
        TEXT request_hash
        TEXT status
        INTEGER attempts
        TEXT lease_owner
        TEXT lease_until
        TEXT advisory_id
        TEXT error_code
    }
    advisory_step_progress {
        TEXT job_id PK
        TEXT step PK
        INTEGER position
        TEXT status
        TEXT outcome
        INTEGER evaluated
        INTEGER total
    }
    advisory_events {
        INTEGER seq PK
        TEXT job_id FK
        INTEGER attempt
        TEXT step
        TEXT level
        TEXT code
        TEXT message
    }
    advisory_checkpoints {
        TEXT job_id PK
        TEXT cache_key PK
        TEXT payload
    }

    snapshots ||--o{ advisories : "evaluated into"
    snapshots ||--o{ advisory_jobs : "queued for"
    advisory_jobs ||--o{ advisory_step_progress : "tracks"
    advisory_jobs ||--o{ advisory_events : "logs"
    advisory_jobs ||--o{ advisory_checkpoints : "caches"
    advisory_jobs }o..o| advisories : "advisory_id by convention"

    %% ===== test_evaluations.db (EvaluationStore) =====
    test_evaluations {
        TEXT evaluation_id PK
        TEXT cr_id
        INTEGER source_revision
        TEXT step_uid
        TEXT evaluated_at
        TEXT payload
    }
    test_evaluation_reviews {
        TEXT review_id PK
        TEXT evaluation_id FK
        TEXT cr_id
        INTEGER source_revision
        TEXT payload
    }
    test_evaluations ||--o{ test_evaluation_reviews : "reviewed by"

    %% ===== cab/cab.sqlite3 (cab_compat + bo_review_store) - NO foreign keys =====
    cab_cr {
        TEXT id PK
        TEXT title
        TEXT filename
        TEXT origin
        TEXT status
        TEXT bundle
        TEXT sync_error
    }
    cab_run {
        TEXT id PK
        TEXT cr_id
        TEXT payload
    }
    cab_review {
        TEXT id PK
        TEXT cr_id
        TEXT file_hash
        TEXT run_id
        TEXT decision
        TEXT note
    }
    cab_review_advisory {
        TEXT review_id PK
        TEXT advisory_id
        INTEGER source_revision
        TEXT snapshot_id
    }
    cab_autocab_evaluation {
        TEXT id PK
        TEXT cr_id
        INTEGER source_revision
        TEXT parse_id
        TEXT result_hash
        TEXT payload
    }
    cab_source_snapshot {
        TEXT snapshot_id PK
        TEXT cr_id
        INTEGER source_revision
        TEXT payload_hash
        TEXT payload
    }
    cab_autocab_job_ref {
        TEXT job_id PK
        TEXT cr_id
        TEXT snapshot_id
        INTEGER source_revision
        TEXT status
    }
    cab_frozen_export {
        TEXT id PK
        TEXT cr_id
        TEXT snapshot_id
        INTEGER review_revision
        TEXT payload
    }
    cab_review_events {
        TEXT snapshot_id PK
        INTEGER revision PK
        TEXT actor
        TEXT actor_type
        TEXT kind
        TEXT target
        TEXT previous_value
        TEXT new_value
    }

    cab_cr ||..o{ cab_run : "cr_id no FK"
    cab_cr ||..o{ cab_review : "cr_id no FK"
    cab_cr ||..o{ cab_autocab_evaluation : "cr_id no FK"
    cab_cr ||..o{ cab_source_snapshot : "cr_id no FK"
    cab_cr ||..o{ cab_autocab_job_ref : "cr_id no FK"
    cab_cr ||..o{ cab_frozen_export : "cr_id no FK"
    cab_review ||..o| cab_review_advisory : "review_id no FK"
    cab_source_snapshot ||..o{ cab_review_events : "snapshot_id no FK"

    %% ===== Cross-database references by convention only =====
    cab_autocab_job_ref }o..o| advisory_jobs : "job_id mirrors"
    cab_review_advisory }o..o| advisories : "advisory_id"
    cab_review_advisory }o..o| snapshots : "snapshot_id"
    cab_source_snapshot }o..o{ snapshots : "same CR revision, duplicated"
    cab_source_snapshot }o..o{ cr_source_snapshots : "duplicate store"
    cab_frozen_export }o..o{ cr_frozen_exports : "duplicate store"
    cab_review_events }o..o{ cr_review_events : "duplicate store"
    cab_cr }o..o{ cr_records : "duplicate registry"
    test_evaluations }o..o{ cab_cr : "cr_id by convention"
```

Not shown: Neo4j (nodes for hosts, VMs, services, devices, circuits and CRs, a derived projection), `data/cr.json` and `data/processed_cr_packages.json` (JSON files used as stores), and the content-addressed artifact directory.

### 7.2 System Architecture / Data Flow

```mermaid
flowchart LR
    User(["CAB engineer / operator"])

    subgraph FE["Frontend - vanilla JS, served by FastAPI"]
        MainUI["Main UI at /<br/>app.js, cytoscape"]
        CabUI["CAB Studio at /cab<br/>app.js, autocab-ui.js,<br/>review-ui.js, management.js"]
        Dcim["Dashboard mock at /dcim<br/>no API calls"]
    end

    subgraph API["FastAPI app - app/main.py"]
        direction TB
        RCompat["cab_compat router<br/>/api/crs, /api/import,<br/>/api/sync, /api/autocab/*"]
        RWorkflow["cab_workflow router<br/>/api/workflow/*"]
        RAdvisor["advisories + test_evaluations<br/>/api/v1/* with bearer token"]
        RQueue["review_queue + impact +<br/>hyperscale + blast_radius<br/>/api/*"]
        RPkg["cr_packages router<br/>/api/v1/cr-packages"]
        RGraph["graph router<br/>/api/graph/reset, seed, master"]
        Worker["AdvisorWorker<br/>3 to 4 threads"]
        Service["AdvisorService<br/>lint, rules, policy BM25,<br/>topology, coordination"]
    end

    subgraph STORE["Local storage"]
        CabDB[("cab/cab.sqlite3")]
        AutoDB[("autocab.db")]
        AdvDB[("advisor.db")]
        EvalDB[("test_evaluations.db")]
        Artifacts[["artifact store<br/>content-addressed .bin"]]
        Json[["cr.json and<br/>processed_cr_packages.json"]]
    end

    subgraph EXT["External services"]
        Neo[("Neo4j 5<br/>optional, degraded mode if down")]
        LLM["LLM endpoint<br/>OpenAI-style /chat/completions"]
        NetBox["NetBox<br/>manual extraction script"]
        CabAssist[["../cab-assistant folders<br/>CR_* bundles"]]
    end

    Batch["cab-impact-batch<br/>midnight loop"]

    User --> MainUI
    User --> CabUI
    User --> Dcim

    CabUI -->|"fetch"| RCompat
    CabUI -.->|"poll events every 1 s,<br/>sync every 60 s"| RCompat
    MainUI -->|"fetch"| RQueue
    MainUI -->|"fetch"| RPkg
    MainUI -->|"fetch"| RGraph

    RCompat --> CabDB
    RCompat -->|"enqueue job,<br/>put snapshot"| AdvDB
    RCompat -->|"read bundles"| CabAssist
    RWorkflow --> AdvDB
    RWorkflow --> AutoDB
    RAdvisor --> AdvDB
    RAdvisor --> EvalDB
    RPkg --> Json
    RQueue --> Json
    RQueue --> Neo
    RGraph --> Neo

    Worker -->|"claim_job, lease,<br/>progress, finish"| AdvDB
    Worker --> Service
    Service -->|"summary, 90 s timeout"| LLM
    Service -.->|"topology queries"| Neo
    RAdvisor --> Service

    NetBox -.->|"extracted JSON,<br/>seed"| Neo
    Batch -->|"POST /api/batches/run"| RQueue

    classDef risk fill:#fde8e8,stroke:#c0392b,color:#000
    class RGraph,RPkg,CabDB,Json risk
```

Red nodes mark the main structural problems from section 4: an unauthenticated destructive router, an intake pipeline that never reaches the advisor, and the two CR registries that duplicate each other (`cab.sqlite3`, `cr.json`).

### 7.3 Core Sequence: CAB Studio review, from import to decision

This is the main product journey (flow A in section 3.3): import a MOP, correct extracted fields, run the advisor, and record a human decision.

```mermaid
sequenceDiagram
    autonumber
    actor Eng as CAB engineer
    participant UI as CAB Studio (/cab)
    participant API as cab_compat router
    participant CabDB as cab.sqlite3
    participant AdvDB as advisor.db
    participant W as AdvisorWorker
    participant Svc as AdvisorService
    participant Neo as Neo4j
    participant LLM as LLM endpoint

    Note over Eng,CabDB: 1. Import a CR
    Eng->>UI: Choose MOP xlsx
    UI->>API: POST /api/import (base64 xlsx, max 8 MB)
    API->>API: parse_mop validation
    API->>CabDB: INSERT cr row, save file to data/cab/uploads
    API-->>UI: 200 CR id

    Note over Eng,CabDB: 2. Open the CR
    UI->>API: GET /api/crs/{id}
    API->>API: re-parse MOP and build_snapshot (every request)
    API->>CabDB: save cab_source_snapshot
    API->>CabDB: read review state and latest evaluation
    API-->>UI: detail with source_revision and staleness

    Note over Eng,CabDB: 3. Human corrections
    Eng->>UI: Confirm or fix extracted fields
    UI->>API: POST /api/crs/{id}/autocab/corrections
    API->>CabDB: append cab_review_events (revision check)
    alt revision conflict
        API-->>UI: 409 conflict
    else accepted
        API-->>UI: 200 new review state
    end

    Note over Eng,LLM: 4. Run the advisor
    Eng->>UI: Start AutoCAB review
    UI->>API: POST /api/crs/{id}/autocab/jobs
    API->>AdvDB: put_snapshot
    API->>AdvDB: enqueue_job (idempotency key, queue cap 100)
    API->>CabDB: mirror to autocab_job_ref
    API-->>UI: 202 job_id

    loop worker poll every 0.1 s
        W->>AdvDB: claim_job (30 s lease, attempts + 1)
    end
    W->>Svc: evaluate(snapshot, review state)
    Svc->>Svc: INTAKE, POLICY (BM25), CAB_RULES, MOP lint
    Svc->>Neo: IMPACT topology queries
    Neo-->>Svc: dependents and blast radius
    Svc->>Svc: COORDINATION
    Svc->>LLM: SUMMARY (3 tries, 90 s timeout)
    LLM-->>Svc: summary with cited quotes
    Svc->>AdvDB: progress events, step rows, checkpoints
    W->>AdvDB: finish_owned (lease-fenced) writes advisory, job COMPLETE
    Note right of W: Heartbeat renews the lease every 5 s.<br/>After 3 failed attempts the job is FAILED.

    loop UI polling every 1 s
        UI->>API: GET /api/crs/{id}/autocab/jobs/{job_id}/events?after_seq=N
        API->>AdvDB: read events and step progress
        API-->>UI: new events, status
    end

    Note over Eng,CabDB: 5. Decision
    Eng->>UI: Approve, reject or escalate
    UI->>API: POST /api/crs/{id}/review
    API->>CabDB: INSERT review and review_advisory (links advisory_id and snapshot_id)
    API-->>UI: 200 decision recorded
```

Neo4j is optional. When it is unreachable the app runs in degraded mode and the IMPACT step cannot use topology data. If no LLM is configured the SUMMARY step returns `NOT_EVALUABLE`.
