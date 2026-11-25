---
name: aiops-netchat
description: Send messages to a Netchat (Mattermost) channel from Python through the aiops-netchat library. Use when a worker, script or agent needs to notify, report or alert into Netchat.
metadata:
  library: aiops-netchat
  version: "0.4.0"
---

# aiops-netchat

## When to use

- A worker or script must post a message, report or alert to a Netchat channel.
- Do not write a new HTTP client for Netchat; use this library.

## Install

```sh
uv add aiops-netchat
```

## Required environment

| Variable | Required | Meaning |
| --- | --- | --- |
| `NETCHAT_BASE_URL` | yes | Server URL |
| `NETCHAT_CHANNEL_ID` | yes | Default channel |
| `NETCHAT_BOT_TOKEN` | yes | Bot token (secret, never commit) |
| `NETCHAT_TIMEOUT_S` | no (10) | Timeout in seconds |
| `NETCHAT_CONNECT_RETRIES` | no (2) | Retries on connection errors only |

Add the keys to the app's `configs/.env.example`. The library does not read `.env` files itself.

## Use

One-off script:

```python
from aiops_netchat import Client

with Client.from_env("configs/.env.dev") as client:
    client.send("deploy finished")
```

Long-running worker: open the shared client at startup, close it at shutdown.

```python
from aiops_netchat import MessageFormat
from aiops_netchat.deps import client_scope, get_client

with client_scope():
    get_client().send("**3** alerts", fmt=MessageFormat.MARKDOWN)
```

Formats: `MessageFormat.MARKDOWN` (default), `PLAIN` (escape Markdown), `CODE` (fenced block for logs).

## Timeout override

`NETCHAT_TIMEOUT_S` is the default. Pass `timeout_s=` to `send` to change it for one call only. The override is logged at DEBUG as `event=netchat_timeout_override` with `config_timeout_s` and `override_timeout_s`, and set on the span as `aiops.timeout_s`.

## Errors

- `NetchatConnectionError`: network failure or timeout. Retry is safe.
- `NetchatHTTPError`: non-201 response. Retry only when `.retryable` (429, 5xx).
- `pydantic.ValidationError`: empty message or channel, a caller bug. Do not retry.

Let the orchestrator own retries: raise the error out of the task instead of looping.

## Testing code that uses it

Inject a mock transport instead of calling the real server:

```python
import httpx
from aiops_netchat import Client

client = Client(
    config,
    transport=httpx.MockTransport(lambda req: httpx.Response(201, json={"id": "p"})),
)
```

## Observability

Span `netchat.send` / `netchat.ping`; metrics `aiops_netchat_requests_total{operation,status}` and `aiops_netchat_request_duration_seconds`. Visible once the app calls `aiops_observability.setup()`.
