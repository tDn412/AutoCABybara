---
name: aiops-observability
description: Configure structured logs, OpenTelemetry traces and metrics for an aiops worker in one call, and attach business IDs to every log line. Use when creating a worker entrypoint, adding logs to a task, service or repository, or when writing a library that must emit telemetry.
metadata:
  library: aiops-observability
  version: "0.1.0"
---

# aiops-observability

Base library for every aiops worker and library. The app configures telemetry once; libraries only use the standard `logging` and OpenTelemetry API.

## When to use

- Worker entrypoint (`src/<pkg>/main.py`): call `setup()` once, before anything logs.
- Any task, service or repository: use `logging.getLogger(__name__)` and `bind()`.
- A library (`aiops-*`): never call `setup()`; only `logging.getLogger(__name__)` and `opentelemetry.trace.get_tracer(...)`.

## Install

```sh
uv add "aiops-observability[httpx,postgres]"   # extras auto-instrument httpx and psycopg
```

## Environment

| Variable | Default | Meaning |
| --- | --- | --- |
| `LOG_LEVEL` | INFO | Root level |
| `LOG_FORMAT` | json | `json` (dev/prod) or `console` (local) - same fields |
| `LOG_LEVELS` | | Per-logger override, e.g. `aiops_postgres=DEBUG,httpx=WARNING` |
| `OTEL_SDK_DISABLED` | false | `true` turns off trace and metric export (local, tests) |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | | OTel Collector address |
| `OTEL_EXPORTER_OTLP_PROTOCOL` | grpc | `grpc` or `http/protobuf` |

Standard `OTEL_*` variables are read by the OpenTelemetry SDK itself.

## Use

Entrypoint:

```python
import aiops_observability as obs

obs.setup(service="worker-alarm-digest", version=__version__, env=settings.app_env)
try:
    run_worker()
finally:
    obs.shutdown()  # flush spans and metrics; safe to call twice
```

Business IDs on every line inside a block (and on the current span as `aiops.<key>`):

```python
with obs.bind(digest_id=digest_id, window_start=start.isoformat()):
    log.debug("alarms loaded", extra={"event": "alarms_loaded", "count": len(rows)})
```

Name IDs by domain (`alarm_id`, `digest_id`, `complaint_id`), never generic (`uid`, `id`).

## Log line contract

Every line has `ts, level, service, version, env, logger, layer, event, msg, trace_id, span_id`, plus bound IDs and `extra=` fields. Errors logged with `log.exception` add `error.type`, `error.message`, `error.stack`.

- `layer` comes from the module path: `...task` -> task, `...service` -> service, `...repo` / `...repositories...` / `*_repo` -> repository, `aiops_*` -> lib, else app. Pass `extra={"layer": ...}` only to override.
- `event` is a snake_case name that never changes (`digest_sent`); `msg` is for humans.
- An `extra` key that collides with a required field is dropped, with one `log_field_conflict` WARNING.
- One canonical summary line per task run at INFO; step details at DEBUG.
- Never log secrets, tokens, full payloads or personal data. `SecretStr` values print masked.

## Thread pools

Context does not cross threads by itself: `pool.submit(contextvars.copy_context().run, fn, *args)`.

## Metric names

Libraries: `aiops_<lib>_requests_total{operation,status}`, `aiops_<lib>_request_duration_seconds`. Pipelines: `aiops_pipeline_step_duration_seconds{stage,step,status}`, `aiops_pipeline_items_total`. Keep label values low-cardinality (no IDs in labels).

## Testing

Set `OTEL_SDK_DISABLED=true` and `LOG_FORMAT=json`, call `obs.reset_for_tests()` before and after each test, and parse `capsys` output as JSON lines.
