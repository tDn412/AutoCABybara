---
name: aiops-core
description: Load and validate a worker config from configs/.env and library configs, log it with secrets masked, check configs against the Kubernetes manifests, serve liveness and readiness, write one summary log line per task run, and bootstrap the worker command line. Use when writing or changing the entrypoint, config, health or run logging of an aiops worker.
metadata:
  library: aiops-core
  version: "0.1.0"
---

# aiops-core

Orchestrator-neutral runtime helpers for aiops workers. A worker keeps only its own settings, the table of library configs it uses and its command list.

## When to use

- `src/<pkg>/core/config.py`: `load_app_config` with the worker `Settings` and a `LibConfig` per library.
- `src/<pkg>/main.py`: `run_cli(CliApp(...))` with the worker commands.
- Readiness: `HealthServer(port, checks)` where each check is a client `ping`.
- Every task: `with task_run(task, run_id=...) as run:` and `run.finish(status=..., reason_code=...)`.
- `make env-check`: `aiops_core.env_check.main(config_dir, manifests)`.

## Install

```sh
uv add aiops-core
```

## Required environment

| Variable | Default | Meaning |
| --- | --- | --- |
| `APP_ENV` | local | `local`, `dev` or `prod`; selects `configs/.env.<APP_ENV>` |

Everything else belongs to the worker settings or to a library prefix (`POSTGRES_*`, `NETCHAT_*`...).

## Use

```python
import aiops_netchat, aiops_postgres
from aiops_core import LibConfig, load_app_config

LIBS = {
    "postgres": LibConfig(prefix="POSTGRES_", load=aiops_postgres.Config.load),
    "netchat": LibConfig(prefix="NETCHAT_", load=aiops_netchat.Config.load),
}
REQUIRED_ENV = {"hatchet": ("HATCHET_CLIENT_TOKEN",)}

config = load_app_config(Settings, libs=LIBS, required_env=REQUIRED_ENV, needs=("postgres",))
db_config = config.lib("postgres", aiops_postgres.Config)
```

Command line:

```python
from aiops_core import CliApp, Command, run_cli

run_cli(
    CliApp(
        usage="usage: python -m worker_x [run | migrate | env-check]",
        commands={
            "run": Command(needs=("postgres", "hatchet"), run=run),
            "migrate": Command(needs=("postgres",), run=migrate),
        },
        load_config=lambda needs: load_app_config(
            Settings, libs=LIBS, required_env=REQUIRED_ENV, needs=needs
        ),
        start_telemetry=start,
        stop_telemetry=stop,
        env_check=lambda: env_check.main(),
    )
)
```

Exit codes: 0 ok, 1 the command raised (`command_failed` logged), 2 usage or config error (every bad variable printed to stderr).

## Errors

- `ConfigError.problems`: one `"<VAR>: <why>"` per bad variable; print them all.
- `AppConfig.lib()` raises `RuntimeError` when the command did not list that need.
- `load_app_config` raises `ValueError` for a need that is in neither `libs` nor `required_env` (a code bug).

## Testing code that uses it

- Wrap tests that call `load_app_config` in a fixture that restores `os.environ`: it loads the env file into the process environment.
- `HealthServer(0, checks, host="127.0.0.1")` takes a free port; `stop()` is safe before `start()`.
- Assert the run summary with `caplog`: one record with `event == "task_run_finished"`. Set `caplog.set_level(logging.DEBUG)` so `extra` key clashes surface.

## Observability

- Loggers: `aiops_core.cli` (`config_loaded`, `command_failed`), `aiops_core.health` (`dependency_not_ready`), `aiops_core.run_log` (`task_run_finished`, layer `task`).
- No spans or metrics of its own; telemetry is configured by `aiops-observability`.
