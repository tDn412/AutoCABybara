"""HTTP plumbing shared by every route: request id, request log line, CSRF guard, ROOT_PATH.

``install_http(app)`` adds one middleware that, for every request:

1. takes ``x-request-id`` from the request when it matches ``^[A-Za-z0-9._-]{1,64}$``,
   else makes one, and returns it on the response;
2. answers 403/415 to a write that may come from another site (CSRF guard);
3. writes exactly ONE INFO line ``event=http_request`` with ``method``, ``route`` (the
   path template such as ``/api/v1/notes/{note_id}``, never the query string),
   ``status``, ``duration_ms``, ``request_id`` and ``username`` when known. An
   unexpected exception becomes a 500 ``internal`` problem and still one line.

uvicorn's own access log is turned off in main.py, so this is the only line per request.
"""

import logging
import time
from collections.abc import Awaitable, Callable, Iterable
from typing import Any
from urllib.parse import urlsplit

from fastapi import APIRouter, FastAPI, Request, Response

from autocab.core.deps import REQUEST_ID_HEADER, ensure_request_id
from autocab.core.problems import internal_error_response, problem_response

logger = logging.getLogger(__name__)

API_PREFIX = "/api/v1"
UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
SAFE_FETCH_SITES = frozenset({"same-origin", "none"})


def csrf_problem(request: Request) -> Response | None:
    """403/415 for a write that may come from another site (CSRF guard).

    Applies to every POST/PUT/PATCH/DELETE on any path (an unknown path is blocked
    before its 404/405): ``Sec-Fetch-Site`` must be same-origin or none when present;
    ``Origin`` when present must have the host of the request (``Host``); a body must be
    JSON, which a cross-site HTML form cannot send without a CORS preflight. Copied from
    the portal.
    """
    if request.method not in UNSAFE_METHODS:
        return None
    site = request.headers.get("sec-fetch-site")
    if site is not None and site.lower() not in SAFE_FETCH_SITES:
        return problem_response(request, 403, "csrf", f"cross-site write (sec-fetch-site {site})")
    origin = request.headers.get("origin")
    if origin is not None:
        host = (request.headers.get("host") or "").lower()
        try:
            origin_host = (urlsplit(origin).netloc or "").lower()
        except ValueError:
            origin_host = ""
        if not origin_host or origin_host != host:
            return problem_response(request, 403, "csrf", "origin does not match host")
    has_body = (request.headers.get("content-length") or "0") != "0" or (
        "transfer-encoding" in request.headers
    )
    if has_body:
        ctype = (request.headers.get("content-type") or "").split(";", 1)[0].strip().lower()
        if ctype != "application/json":
            return problem_response(
                request, 415, "unsupported-media-type", "request body must be application/json"
            )
    return None


def register_route_templates(app: FastAPI, prefix: str, routers: Iterable[APIRouter]) -> None:
    """Remember the full template (``prefix`` + route path) of every route of ``routers``.

    FastAPI 0.162 includes routers lazily: ``scope["route"]`` is the route of the module
    router, whose ``path`` lacks the include prefix (``/notes/{note_id}``). Older versions
    put a copy with the full path there. Keyed by route object, so both work.
    """
    templates: dict[int, str] = getattr(app.state, "route_templates", {})
    for router in routers:
        for route in router.routes:
            path = getattr(route, "path", None)
            if isinstance(path, str):
                templates[id(route)] = prefix + path
    app.state.route_templates = templates


# Unmatched paths are logged as sent by the client: cut them to keep lines small.
MAX_LOGGED_PATH = 200


def _route_template(request: Request) -> str:
    """Path template of the matched route; the bare path (no query, at most
    MAX_LOGGED_PATH characters) when nothing matched."""
    route = request.scope.get("route")
    templates: dict[int, str] = getattr(request.app.state, "route_templates", {})
    template = templates.get(id(route), getattr(route, "path", None)) if route else None
    return template if isinstance(template, str) else request.url.path[:MAX_LOGGED_PATH]


def _log_request(request: Request, status: int, started: float) -> None:
    fields: dict[str, Any] = {
        "event": "http_request",
        "method": request.method,
        "route": _route_template(request),
        "status": status,
        "duration_ms": round((time.perf_counter() - started) * 1000, 1),
        "request_id": ensure_request_id(request),
    }
    identity = getattr(request.state, "identity", None)
    if identity is not None:
        fields["username"] = identity.username
    logger.info("%s %s %s", request.method, fields["route"], status, extra=fields)


def install_http(app: FastAPI) -> None:
    @app.middleware("http")
    async def _http(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        started = time.perf_counter()
        rid = ensure_request_id(request)
        try:
            blocked = csrf_problem(request)
            response = blocked if blocked is not None else await call_next(request)
        except Exception as exc:
            response = internal_error_response(request, exc)
        response.headers[REQUEST_ID_HEADER] = rid
        _log_request(request, response.status_code, started)
        return response


class PathPrefix:
    """Serve under ``prefix`` whether or not the gateway strips it.

    ``/a/autocab/api/v1/me`` and ``/api/v1/me`` both reach the route; ``root_path``
    is set so URLs built by the app (problem ``instance``) carry the prefix. uvicorn's own
    ``--root-path`` is not used: it prepends the prefix even when the path has it.
    Copied from the portal.
    """

    def __init__(self, app: Any, prefix: str) -> None:
        self.app = app
        self.prefix = prefix.rstrip("/")

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if self.prefix and scope["type"] in ("http", "websocket"):
            scope = dict(scope)
            path: str = scope["path"]
            if path != self.prefix and not path.startswith(self.prefix + "/"):
                scope["path"] = self.prefix + path
                if scope.get("raw_path"):
                    scope["raw_path"] = self.prefix.encode() + scope["raw_path"]
            scope["root_path"] = self.prefix
        await self.app(scope, receive, send)
