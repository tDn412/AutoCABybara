---
name: aiops-orchestrator-hatchet
description: Run an aiops worker on Hatchet - one shared client, overlap policy on tasks, schedules kept as code in deploy/env/schedules.yaml and applied by schedules-sync, dependency pings in the lifespan, Hatchet telemetry, worker loop with clean shutdown. Use when adding or changing a Hatchet task, a schedule, the worker run command or schedules-sync.
metadata:
  library: aiops-orchestrator-hatchet
  version: "0.1.1"
---

# aiops-orchestrator-hatchet

The only place a worker touches Hatchet outside its task decorators. Business code (service, repository) never imports it.

## When to use

- A task module: `hatchet = hatchet_client()` then `@hatchet.task(..., concurrency=overlap_policy(name, "skip"))`.
- `src/<pkg>/core/workflows.py`: `workflows()` imports the task modules inside the function and returns the tasks.
- `main.py`: `run_worker(...)` in the `run` command, `schedules_sync_command(workflows)` for `schedules-sync`.
- Deploy: the `schedules-sync` command runs from a PostSync Job (or `make schedules-sync ENV=dev DRY_RUN=1` by hand).

## Install

```sh
uv add aiops-orchestrator-hatchet
```

## Required environment

| Variable | Meaning |
| --- | --- |
| `HATCHET_CLIENT_TOKEN` | API token (secret) |
| `HATCHET_CLIENT_HOST_PORT` | engine gRPC address |
| `HATCHET_CLIENT_SERVER_URL` | REST API address (schedules-sync, crons); set it explicitly, never empty: otherwise it comes from the token, which may say `localhost` |
| `HATCHET_CLIENT_TLS_STRATEGY` | `none`, `tls` or `mtls` |
| `HATCHET_CLIENT_NAMESPACE` | prefix of every workflow name, one per environment |
| `HATCHET_CLIENT_WORKER_HEALTHCHECK_ENABLED` | keep `false`: the worker serves its own `/livez` and `/readyz` |

Names are fixed by hatchet-sdk; the library has no prefix of its own.

## Use

```python
from aiops_orchestrator_hatchet import hatchet_client, overlap_policy

hatchet = hatchet_client()  # after the config is loaded


@hatchet.task(
    name="alarm-digest",
    input_validator=DigestInput,
    concurrency=overlap_policy("alarm-digest", "skip"),
)
def alarm_digest(input: DigestInput, ctx: Context) -> DigestOutput: ...
```

Worker loop:

```python
run_worker(
    name=settings.worker_name,
    slots=settings.worker_slots,
    workflows=workflows(),
    lifespan=make_lifespan(
        resources.checks(), strict=settings.worker_strict_startup, value=resources
    ),
    health=HealthServer(settings.worker_health_port, resources.checks()),
    on_stop=resources.close,
)
```

Schedule file (`deploy/<env>/schedules.yaml`, cron in UTC, 5 fields):

```yaml
schedules:
  - name: alarm-digest-every-15m
    task: alarm-digest
    cron: "1,16,31,46 * * * *"
    on_overlap: skip        # must equal the policy declared on the task
    input: {}
```

## Errors

- `sync_schedules` raises `ValueError` listing every problem (unknown task, overlap mismatch) and changes nothing.
- `make_lifespan(..., strict=True)` raises `DependencyUnavailableError` naming the failing checks: the worker stops before taking work.
- Hatchet crons are UTC and missed runs are not backfilled; use a rerun task.

## Testing code that uses it

- `Hatchet()` needs a JWT-shaped `HATCHET_CLIENT_TOKEN` with `sub`, `server_url`, `grpc_broadcast_address`; an unsigned fake works (see `tests/conftest.py`).
- `task.mock_run(...)` does not resolve `Depends`: pass `dependencies={...}`; pass the input as a pydantic model, not a dict.
- Replace the engine in `run_worker` tests by patching `aiops_orchestrator_hatchet.worker.hatchet_client`.

## Observability

- Loggers `aiops_orchestrator_hatchet.*`: `worker_starting`, `worker_stopped`, `dependency_unavailable`, `schedule_create`, `schedule_delete`, `schedules_synced`.
- `setup_telemetry` traces Hatchet runs into the aiops-observability provider (`enable_hatchet_otel_collector=False`: one Collector receives everything) and routes the `hatchet` logger through the JSON handler.
