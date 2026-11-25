---
name: aiops-postgres
description: Read and write PostgreSQL from Python through the aiops-postgres library (pooled connections, per-call statement timeout, tracing) and apply forward-only SQL migrations. Use when a worker, script or agent needs to query or update a PostgreSQL database, or to add or apply a migration for the tables it owns.
metadata:
  library: aiops-postgres
  version: "0.2.1"
---

# aiops-postgres

## When to use

- A worker or script must read from or write to PostgreSQL.
- Do not open raw `psycopg.connect()` calls or write a new pool; use this library.
- Call it only from the repository layer (`src/shared/repositories/` or `src/modules/<feature>/repo.py`), never from a task or service.

## Install

```sh
uv add aiops-postgres
```

## Required environment

| Variable | Required | Meaning |
| --- | --- | --- |
| `POSTGRES_HOST` | yes | Server host |
| `POSTGRES_PORT` | no (5432) | Server port |
| `POSTGRES_DB` | yes | Database name |
| `POSTGRES_USER` | yes | Login role |
| `POSTGRES_PASSWORD` | yes in dev/prod | Password (secret, from K8s Secret, never commit) |
| `POSTGRES_SSLMODE` | no (prefer) | disable, allow, prefer, require, verify-ca, verify-full |
| `POSTGRES_APPLICATION_NAME` | no | Shown in `pg_stat_activity`; set it to the worker name |
| `POSTGRES_POOL_MIN` / `POSTGRES_POOL_MAX` | no (1 / 5) | Pool size per process |
| `POSTGRES_CONNECT_TIMEOUT_S` | no (5) | Connect and pool-wait timeout |
| `POSTGRES_TIMEOUT_S` | no (30) | Statement timeout per call |

A second database uses an alias: `POSTGRES_REPORT_HOST`, `POSTGRES_REPORT_DB`... read with `alias="REPORT"`.

Add the keys to the app's `configs/.env.example`. The library reads environment variables only; it never reads `.env` from the current directory. Stray `PG*` variables are ignored because the connection string is built explicitly.

## Use

One-off script:

```python
from aiops_postgres import Client

with Client.from_env("configs/.env.dev") as db:
    rows = db.fetch_all("SELECT id, severity FROM alarms WHERE site = %(site)s", {"site": "HN"})
```

Long-running worker: one shared client per process, closed at shutdown.

```python
from aiops_postgres import close_all, get_client

db = get_client()  # POSTGRES_*
report_db = get_client("REPORT")  # POSTGRES_REPORT_*
...
close_all()  # in the worker lifespan teardown
```

API:

- `fetch_all(sql, params=None, *, timeout_s=None) -> list[dict]`
- `fetch_one(sql, params=None, *, timeout_s=None) -> dict | None`
- `execute(sql, params=None, *, timeout_s=None) -> int` (affected rows)
- `with db.transaction(timeout_s=None) as cur:` several statements, commit or roll back together
- `ping() -> bool` for readiness, never raises

Always pass values through `params` (`%(name)s` or `%s`). Never build SQL with f-strings or `%` formatting.

## Migrations

A worker owns its tables and ships their schema as forward-only SQL files inside its package: `src/<pkg>/migrations/NNNN_<name>.sql`.

```python
from aiops_postgres import Client, migrate

with Client(config) as db:
    applied = migrate(db, component="worker-alarm-digest", package="worker_alarm_digest")
```

- Files run in name order, each once, all in one transaction under `pg_advisory_xact_lock` (two pods starting together are safe). On any error nothing is applied.
- Applied versions are recorded in `aiops_schema_migrations(component, version, applied_at)`. `component` is a fixed name: changing it re-applies every file.
- Never edit a file that was applied: a change is a new file. A file may hold several statements without parameters.
- Run it before the worker takes work (Kubernetes initContainer `migrate`). Log line: `event=migrations_applied` with `component` and `applied`.

## Timeout override

`POSTGRES_TIMEOUT_S` is the default. Pass `timeout_s=` to change it for one call only (for example a heavy report query). The override is logged at DEBUG as `event=postgres_timeout_override` with `config_timeout_s` and `override_timeout_s`, and set on the span as `aiops.timeout_s`.

## Errors

- `PostgresConnectionError`: server unreachable, pool exhausted, connection lost. Retry is safe.
- `PostgresQueryError`: the server rejected the statement. `.sqlstate` holds the code; retry only when `.retryable` (serialization failure, deadlock). `.timed_out` is True for a statement timeout.
- `pydantic.ValidationError` at startup: a variable is missing or invalid. Fix the config.

Let the orchestrator own retries: raise the error out of the task instead of looping.

## Testing code that uses it

- Unit tests: give the repository a fake object with the same methods (`fetch_all`, `execute`...) instead of a real client.
- Integration tests: point `POSTGRES_*` at a disposable database and mark the tests so they are skipped when it is unreachable.

## Observability

Span `postgres.<operation>` (`fetch_all`, `fetch_one`, `execute`, `transaction`) with `db.system.name`, `db.namespace`, `aiops.timeout_s`; metrics `aiops_postgres_requests_total{operation,status}` and `aiops_postgres_request_duration_seconds`. Visible once the app calls `aiops_observability.setup()`. Install `aiops-observability[postgres]` to also get one span per SQL statement.
