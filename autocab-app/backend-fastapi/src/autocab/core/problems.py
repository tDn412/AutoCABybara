"""Errors as RFC 9457 ``application/problem+json``.

Raise ``Problem`` anywhere in a request; the handlers installed by ``install_handlers``
turn it, FastAPI validation errors, unknown routes and unexpected exceptions into:

    {"type": "urn:aiops:problem:forbidden", "title": "<from messages.vi.toml>", "status": 403,
     "detail": "...", "instance": "/api/v1/notes"}

``type`` is ``urn:aiops:problem:<slug>``; the title comes from messages.vi.toml so the
code stays ASCII. Extensions (for example ``source``) are extra top-level members.
A 500 never carries the exception text or a stack trace: those go to the log.
"""

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict
from starlette.exceptions import HTTPException as StarletteHTTPException

from autocab.core.messages import problem_title

logger = logging.getLogger(__name__)

PROBLEM_MEDIA_TYPE = "application/problem+json"
TYPE_PREFIX = "urn:aiops:problem:"

STATUS_SLUGS = {
    400: "bad-request",
    401: "unauthenticated",
    403: "forbidden",
    404: "not-found",
    405: "method-not-allowed",
    409: "conflict",
    415: "unsupported-media-type",
    422: "validation-error",
    503: "source-unavailable",
}


class ProblemError(BaseModel):
    """One invalid field of a 422: ``loc`` is the path of the value (``["body", "title"]``)."""

    loc: list[str | int]
    msg: str


class ProblemBody(BaseModel):
    """OpenAPI shape of an error body. Extensions are allowed (``extra``)."""

    type: str
    title: str
    status: int
    detail: str | None = None
    instance: str | None = None
    # 422: one item per invalid field, {"loc": ["body", "title"], "msg": "..."}.
    errors: list[ProblemError] | None = None
    # 503 source-unavailable: which source failed, for example "postgres".
    source: str | None = None

    model_config = ConfigDict(extra="allow")


class Problem(Exception):
    """An error answer. ``slug`` must have a title in messages.vi.toml."""

    def __init__(self, status: int, slug: str, detail: str | None = None, **extensions: Any):
        super().__init__(f"{status} {slug}: {detail or ''}")
        self.status = status
        self.slug = slug
        self.detail = detail
        self.extensions = extensions

    @classmethod
    def unauthenticated(cls, detail: str = "missing x-aiops-username") -> "Problem":
        return cls(401, "unauthenticated", detail)

    @classmethod
    def forbidden(cls, detail: str) -> "Problem":
        return cls(403, "forbidden", detail)

    @classmethod
    def not_found(cls, detail: str) -> "Problem":
        return cls(404, "not-found", detail)

    @classmethod
    def invalid(cls, loc: list[str], msg: str) -> "Problem":
        """422 with the same ``errors`` member as a pydantic validation error."""
        return cls(422, "validation-error", "1 invalid field(s)", errors=[{"loc": loc, "msg": msg}])

    @classmethod
    def source_unavailable(cls, source: str, detail: str) -> "Problem":
        """A call whose required source failed: 503 with extension ``source``."""
        return cls(503, "source-unavailable", detail, source=source)


def _instance(request: Request) -> str:
    """Path as the browser sees it (with the ROOT_PATH prefix)."""
    root, path = request.scope.get("root_path", ""), request.url.path
    return path if not root or path == root or path.startswith(root + "/") else root + path


def problem_response(
    request: Request,
    status: int,
    slug: str,
    detail: str | None = None,
    extensions: dict[str, Any] | None = None,
) -> JSONResponse:
    body: dict[str, Any] = {
        "type": f"{TYPE_PREFIX}{slug}",
        "title": problem_title(slug),
        "status": status,
    }
    if detail:
        body["detail"] = detail
    body["instance"] = _instance(request)
    for key, value in (extensions or {}).items():
        if key not in body:
            body[key] = value
    headers = {"WWW-Authenticate": 'Bearer realm="aiops"'} if status == 401 else None
    return JSONResponse(body, status_code=status, media_type=PROBLEM_MEDIA_TYPE, headers=headers)


def internal_error_response(request: Request, exc: BaseException) -> JSONResponse:
    """500 ``internal``: the exception goes to the log (with its trace), not to the client."""
    logger.error(
        "unhandled error",
        exc_info=exc,
        extra={"event": "request_failed", "path": request.url.path},
    )
    return problem_response(request, 500, "internal", "unexpected error, see the app log")


async def _on_problem(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, Problem)
    return problem_response(request, exc.status, exc.slug, exc.detail, exc.extensions)


async def _on_http(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, StarletteHTTPException)
    slug = STATUS_SLUGS.get(
        exc.status_code, "internal" if exc.status_code >= 500 else "bad-request"
    )
    detail = exc.detail if isinstance(exc.detail, str) else None
    return problem_response(request, exc.status_code, slug, detail)


async def _on_validation(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)
    errors = [
        {"loc": [str(p) for p in err.get("loc", ())], "msg": str(err.get("msg", ""))}
        for err in exc.errors()
    ]
    return problem_response(
        request, 422, "validation-error", f"{len(errors)} invalid field(s)", {"errors": errors}
    )


async def _on_unexpected(request: Request, exc: Exception) -> JSONResponse:
    return internal_error_response(request, exc)


def install_handlers(app: FastAPI) -> None:
    app.add_exception_handler(Problem, _on_problem)
    app.add_exception_handler(StarletteHTTPException, _on_http)
    app.add_exception_handler(RequestValidationError, _on_validation)
    app.add_exception_handler(Exception, _on_unexpected)


def _problem_responses(*statuses: int) -> dict[int | str, dict[str, Any]]:
    return {
        status: {"model": ProblemBody, "content": {PROBLEM_MEDIA_TYPE: {}}} for status in statuses
    }


# Responses to declare on routers so OpenAPI documents the problem body.
PROBLEM_RESPONSES = _problem_responses(401, 403, 404, 422, 500, 503)
# Extra responses of routes that take a body: 415 when the body is not JSON (CSRF guard).
WRITE_PROBLEM_RESPONSES = _problem_responses(415)
