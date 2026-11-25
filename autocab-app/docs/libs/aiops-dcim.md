---
name: aiops-dcim
description: Fetch BCCS customer complaints from DCIM (call-task API) in Python through aiops-dcim. Use when a worker or script needs the complaints created in a time window, one minute per request.
metadata:
  library: aiops-dcim
  version: "0.1.0"
---

# aiops-dcim

## When to use

- Read the BCCS complaints DCIM received in a window (`get_complaints`, at most one minute per call).
- Check that DCIM is reachable from a script (`ping`). DCIM has no health endpoint: keep `ping` out of a worker's `/readyz`.
- Do not write a new client for dcim; use this library.

## Install

```sh
uv add aiops-dcim
```

## Required environment

| Variable | Required | Default | Meaning |
| --- | --- | --- | --- |
| `DCIM_BASE_URL` | yes |  | DCIM server URL, e.g. http://dcim.viettel.vn |
| `DCIM_TOKEN` | yes |  | DCIM API token (sent as Authorization: Token <value>) (secret) |
| `DCIM_TIMEOUT_S` | no | `30.0` | Request timeout in seconds |
| `DCIM_CONNECT_RETRIES` | no | `2` | Retries on connection errors only |

Add the keys to the app's `configs/.env.example`. The library does not read `.env` files itself.

## Use

```python
from datetime import UTC, datetime, timedelta

from aiops_dcim import Client

start = datetime(2026, 10, 27, 4, 28, tzinfo=UTC)  # 11:28 Vietnam time
with Client.from_env() as client:
    complaints = client.get_complaints(start, start + timedelta(minutes=1))
    for c in complaints:
        print(c.problem_id, c.created_at, c.province, c.content)  # c.raw: the whole record
    client.ping()  # reachability only
```

Rules worth knowing:

- The window is `[start, end)`, at most one minute (DCIM refuses longer). For a longer span,
  call once per minute.
- `start`/`end` must be timezone-aware; the library sends them in Vietnam time.
- `created_at` is Vietnam time: DCIM writes `2026-10-27T11:28:59Z` for 11:28:59 in Vietnam,
  the `Z` is wrong and the library ignores it.
- `[]` means DCIM answered and the window has no complaint; every failure raises.

## Errors

- `DcimConnectionError`: network failure or timeout. Retry is safe.
- `DcimHTTPError`: unexpected status. Retry only when `.retryable` (429, 5xx).
- `DcimTaskError`: HTTP 200 but the task failed (`success: false`, not JSON, record without `problemId`/`createDate`). Not an empty window. Retry is safe.
- `ValueError`: naive datetimes or a window that is empty or longer than one minute. A caller bug.
- `pydantic.ValidationError`: invalid input, a caller bug. Do not retry.

## Testing code that uses it

```python
import httpx
from aiops_dcim import Client

client = Client(config, transport=httpx.MockTransport(lambda req: httpx.Response(200)))
```

## Observability

Spans `dcim.<operation>`; metrics `aiops_dcim_requests_total{operation,status}` and `aiops_dcim_request_duration_seconds`.
