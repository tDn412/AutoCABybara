---
name: aiops-auth
description: Read the caller of an AIOps app from the gateway headers (x-aiops-*) and check fine-grained permissions with OpenFGA through the aiops-auth library, in FastAPI, Django REST Framework, Hatchet or Celery code. Use when a backend needs the current user, a group check, an OpenFGA check/list_objects/write, or a test fake for them.
metadata:
  library: aiops-auth
  version: "0.1.0"
---

# aiops-auth

## When to use

- A backend route needs to know who is calling, or to refuse a caller (401/403).
- A route or a task needs a fine-grained permission ("may an edit note n1?") from OpenFGA.
- Do not parse `x-aiops-*` headers yourself and do not write an OpenFGA client: use this library.

## Install

```sh
uv add "aiops-auth[fastapi,authz]"     # FastAPI + Hatchet
uv add "aiops-auth[django,authz]"      # Django REST Framework + Celery
```

The core (`aiops_auth`) has no framework dependency. Extras: `[fastapi]`, `[django]` (DRF authentication class only, no middleware), `[authz]` (OpenFGA, sync and async clients).

## Required environment

| Variable | Required | Meaning |
| --- | --- | --- |
| `APP_ENV` | yes | `local`, `dev` or `prod`. No default. |
| `DEV_IDENTITY` | no | `"an,team-aiops;aiops-users"`: stands in for the headers, only with `APP_ENV=local`. Quote it in `.env` files. |
| `AUTH_ADMIN_GROUPS` | no (`aiops-admins`) | Admins of the platform, comma-separated. They pass every group check and every `check()`. |
| `AUTHZ_API_URL` | with `[authz]` | OpenFGA URL |
| `AUTHZ_STORE_ID` | with `[authz]` | The app's store |
| `AUTHZ_MODEL_ID` | no | Empty: latest model |
| `AUTHZ_API_KEY` | no | Preshared key (secret, never commit) |
| `AUTHZ_TIMEOUT_S` | no (3) | Timeout in seconds |
| `AUTHZ_CHECK_CACHE_TTL_S` | no (5) | Cache of `check()` results per process; `0` turns it off |

The library does not read `.env` files.

## Use

The caller (FastAPI):

```python
from aiops_auth import AuthConfig
from aiops_auth.fastapi import AuthConfigDep, CurrentUser, install, require_group

install(app, AuthConfig())  # at startup


@router.post("/notes")
def create(user: CurrentUser, auth: AuthConfigDep):
    require_group(user, "team-aiops", auth)  # 403 unless member or admin
```

Errors are `fastapi.HTTPException` (401 with `WWW-Authenticate: Bearer realm="aiops"`, 403); the app's own handler formats them.

The caller (Django REST Framework):

```python
# settings.py: APP_ENV, DEV_IDENTITY, AUTH_ADMIN_GROUPS
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["aiops_auth.django.AiopsHeaderAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "UNAUTHENTICATED_USER": None,
}

from aiops_auth.django import InGroup


class NoteWriter(InGroup):
    group = "team-aiops"
    safe_methods_pass = True  # GET/HEAD/OPTIONS: any Identity (anonymous refused)
```

`request.user` is an `aiops_auth.Identity(username, groups, sub)`.

Permissions with OpenFGA:

```python
from aiops_auth.authz import Authz, AuthzConfig, TupleKey

authz = Authz(AuthzConfig(), admin_groups=AuthConfig().admin_groups)  # one per process
authz.check(user, "can_edit", "note:0c9e")  # -> bool
authz.list_objects(user, "can_edit", "note")  # -> ["note:0c9e", ...]
authz.write(writes=[TupleKey("user:an", "owner", "note:0c9e")], deletes=[])
authz.ping()  # readiness, never raises
```

`AsyncAuthz` has the same methods, awaitable. Type dependencies with the Protocols `AuthzLike` / `AsyncAuthzLike` (`from aiops_auth.authz import AuthzLike`): `Authz` and `FakeAuthz` satisfy `AuthzLike`, `AsyncAuthz` and `AsyncFakeAuthz` satisfy `AsyncAuthzLike`. `list_objects` gets at most 1000 objects per request from OpenFGA (server default, cut silently); a request that reaches 1000 logs WARNING `authz_list_objects_truncated`. Groups go to OpenFGA as contextual tuples `(user:<u>, member, group:<g>)`; never write group membership as tuples. Pass `store=` to use another store, `timeout_s=` to change the timeout of one call.

Workers have no headers: send `user.to_dict()` in the task payload, rebuild with `Identity.from_dict(payload)` (same checks as the headers, `ValueError` on bad data), then check again with `authz`.

Model files: keep `authz/model.fga` and `authz/model.json` (`fga model transform`) in the app; a test calls `aiops_auth.authz.fga_dsl.assert_same(fga_path, json_path)`. The model must not use `but not` or `and` (the library splits big group lists into several calls).

Local store: `python -m aiops_auth.authz bootstrap --store-name <app> --model authz/model.json --seed authz/seed.yaml --env-file configs/.env.local` (reads `AUTHZ_API_URL`, `AUTHZ_API_KEY`; prints one JSON line).

## Errors

- `NotAuthenticatedError` (401): `missing x-aiops-username`, `invalid x-aiops-username`, `invalid x-aiops-groups`, `invalid x-aiops-sub`.
- `AuthzUnavailableError` (`source="openfga"`): network, timeout, 5xx, wrong key. HTTP 401/403/404 (wrong key or store) also log ERROR `authz_config_error` with `status` (never the key). Writes answer 503; reads report the source as failed (never as "no permission").
- `AuthzRequestError`: OpenFGA refused the request (tuple against the model). A caller bug; do not retry.

## Testing code that uses it

```python
from aiops_auth.authz.testing import FakeAuthz

authz = FakeAuthz(
    json.loads(Path("authz/model.json").read_text()),
    admin_groups=("aiops-admins",),
    tuples=[("group:team-aiops#member", "writer", "app:my-app")],
)
authz.set_unavailable()  # every call raises AuthzUnavailableError
```

`FakeAuthz` evaluates the model and refuses tuples the real OpenFGA would refuse. Like `Authz`, `timeout_s <= 0` raises `ValueError` and calls after `close()` raise `AuthzError`. It does not simulate the 5 s check cache, the 1000-object cut of `list_objects`, or the 100-page limit of the admin listing. Run the app's integration tests against a real OpenFGA as well.

## Observability

Spans `aiops.authz.check`, `aiops.authz.list_objects`, `aiops.authz.write` with `aiops.timeout_s`; metrics `aiops_authz_requests_total`, `aiops_authz_request_duration_seconds`. DEBUG log `authz_check` (relation, object, allowed, cached, admin; never the groups), `authz_group_skipped`, `authz_timeout_override`.
