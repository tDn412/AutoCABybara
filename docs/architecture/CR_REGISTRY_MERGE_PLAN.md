# CR Registry Merge Plan

Status: **not started** — written 2026-10-07, to be implemented later (after n8n router setup).

## Problem

AutoCAB has two separate CR registries today:

| Store | CRs (at time of writing) | Used by |
|---|---|---|
| `data/cab/cab.sqlite3` (8 hand-rolled tables inside `app/api/cab_compat.py`) | 15 | CAB Studio UI, the Overview page, the folder import, reviews, advisor job mapping — this is what the UI actually shows |
| `data/autocab.db` (`app/cr/repository.py`, `CRRepository`) | 22, all `source_system=CAB_STUDIO_LEGACY` | Only `app/api/cab_workflow.py` (`/api/workflow/*`), which nothing in the UI calls today |

A third file, `data/cr.json`, feeds `/topology` and the impact engine and is unrelated — out of scope for this merge.

Consequences of the split:
- The two stores have already drifted (different snapshot and CR counts).
- A CR created through one path (e.g. the folder import) is invisible to the other.
- Review/audit trail is ambiguous — there is no single answer to "what was reviewed, by whom, on which file version", which matters for Decision 1703 auditability.
- `cab_workflow.py` writes into `CRRepository` inside a swallowed `try/except` and nothing ever reads it back — pure write-only dead weight.

## Decision

Keep **`app/cr/repository.py` (`CRRepository`, backed by `autocab.db`)** as the single source of truth. It already has the right shape: versioned schema, foreign keys, content-addressed artifacts, immutable snapshots, append-only review events, frozen exports, legacy ID mapping.

Retire the 8 ad-hoc tables in `cab_compat.py` (`cr`, `run`, `review`, `review_advisory`, `autocab_evaluation`, `cab_source_snapshot`, `autocab_job_ref`, `cab_frozen_export`) and its ~22 raw-SQL call sites (`_connect()`, `_get_cr_row`, `_current_mop`, `_build_detail`, `_build_report`, etc).

Delete `app/api/cab_workflow.py` (`/api/workflow/*`) once `cab_compat.py` writes to `CRRepository` directly — it becomes redundant, not merged.

## Steps

1. **Extend `CRRepository`** with whatever `cab.sqlite3` has that it doesn't yet:
   - A job-ref equivalent (`autocab_job_ref` → cr_id/job_id/snapshot_id/status mapping) for the advisor-job-to-CR lookup CAB Studio needs.
   - `sync_error` is already a column on `cr_records` — reuse it, don't recreate `run`.
   - Check whether `review` fields (`file_hash`, `run_id`, `decision`, `note`) map cleanly onto `cr_review_events` (`kind`, `actor`, `reason`, `target`, `value`) or need a new `kind` value.
   - `cab_frozen_export` → already covered by `cr_frozen_exports`, just needs the write path switched over.

2. **Write a one-time migration script** (`scripts/migrate_cab_sqlite_to_cr_repository.py` or similar):
   - Back up `data/cab/cab.sqlite3` and `data/autocab.db` first (hard requirement, not optional).
   - Read every row out of the 8 `cab.sqlite3` tables, write it into `autocab.db` via `CRRepository` methods (not raw SQL, so validation/hashing logic runs).
   - Verify row counts and content hashes match after migration, for every table.
   - Make it safe to re-run (idempotent) in case it needs a second pass.
   - Keep `cab.sqlite3` untouched/read-only after migration, for rollback, until the cutover is confirmed stable.

3. **Rewrite `cab_compat.py` endpoint by endpoint**, not all at once:
   - Same HTTP contract in/out, so the frontend (`app/static/cab/*.js`) does not need to change.
   - Swap each handler's raw SQL for the equivalent `CRRepository` call.
   - Suggested order (lowest risk first): `GET /api/crs`, `GET /api/crs/{id}`, then write paths (`/sync`, `/import`, `/review`, `/autocab/jobs`), then `/report` and frozen exports last (most audit-sensitive).

4. **Point the folder-import code (`app/compat/package_import.py`, `app/api/cab_import.py`)** at `CRRepository` instead of `cab.sqlite3` — this was built in the prior session against the old store, so it needs to move too.

5. **Delete `cab_workflow.py` and the 8 old `cab.sqlite3` tables/schema** once everything reads and writes through `CRRepository` only.

6. **One full test run at the end** of each endpoint-rewrite batch, not after every tiny change (cost control).

## Size and risk

Multi-day effort. Touches review/audit data people rely on for CAB decisions. Requires a full backup, a staged cutover (old store stays readable until confirmed), and real before/after verification — not just "tests pass".

## Prerequisite noted by user

User wants to set up the n8n router first; implement this plan after that.
