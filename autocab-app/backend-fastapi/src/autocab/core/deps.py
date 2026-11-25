"""FastAPI dependencies: resources, settings, the OpenFGA client and the request id.

The caller comes from aiops-auth (``app.py`` calls ``aiops_auth.fastapi.install``):

    from aiops_auth.fastapi import AuthConfigDep, CurrentUser, require_group

    @router.get("/things")
    def things(user: CurrentUser, authz: AuthzDep) -> ...:
        if not authz.check(user, "can_view", f"thing:{thing_id}"): ...

No ``from __future__ import annotations`` in modules that use ``Depends``.
"""

import re
import uuid
from typing import Annotated

from aiops_auth.authz import AuthzLike
from fastapi import Depends, Request

from autocab.core.config import Settings
from autocab.core.resources import Resources

REQUEST_ID_HEADER = "x-request-id"
# A client request id is kept only in this shape (it goes to logs and response headers).
_REQUEST_ID_RE = re.compile(r"[A-Za-z0-9._-]{1,64}")


def _resources(request: Request) -> Resources:
    return request.app.state.resources


# Dependencies that only read memory are ``async def``: FastAPI runs a plain ``def``
# dependency in the anyio threadpool (40 threads), a needless hop for these. Anything that
# blocks (database, HTTP clients) stays ``def`` so it does run in the threadpool.


async def get_resources(request: Request) -> Resources:
    return _resources(request)


async def get_settings(request: Request) -> Settings:
    return _resources(request).settings


async def get_authz(request: Request) -> AuthzLike:
    """The process-wide OpenFGA client. Its calls block: use it in ``def`` routes."""
    return _resources(request).authz


async def request_id(request: Request) -> str:
    """Dependency form of ``ensure_request_id``."""
    return ensure_request_id(request)


def ensure_request_id(request: Request) -> str:
    """ID of this request: ``x-request-id`` when it matches ``^[A-Za-z0-9._-]{1,64}$``,
    else a new uuid4 hex (set once by the middleware)."""
    value = getattr(request.state, "request_id", None)
    if not value:
        sent = request.headers.get(REQUEST_ID_HEADER) or ""
        value = sent if _REQUEST_ID_RE.fullmatch(sent) else uuid.uuid4().hex
        request.state.request_id = value
    return value


SettingsDep = Annotated[Settings, Depends(get_settings)]
AuthzDep = Annotated[AuthzLike, Depends(get_authz)]
RequestId = Annotated[str, Depends(request_id)]
