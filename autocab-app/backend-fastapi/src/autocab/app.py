"""FastAPI application of autocab.

Every module router is included here once, under /api/v1. The gateway serves the app
under ROOT_PATH (for example /a/autocab); /livez and /readyz are on HEALTH_PORT
(``aiops_core.HealthServer``), not here. The health server starts in the app lifespan,
so it runs in the process that serves requests and pings that process's pool (with
``api --reload`` that is the reloader's child, not the parent).
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from aiops_auth.authz import AuthzRequestError, AuthzUnavailableError
from aiops_auth.fastapi import install as install_auth
from aiops_core import HealthServer
from aiops_postgres import PostgresConnectionError, PostgresQueryError
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from autocab import __version__
from autocab.core.authz import AUTHZ_SOURCE
from autocab.core.config import auth_config
from autocab.core.http import API_PREFIX, PathPrefix, install_http, register_route_templates
from autocab.core.problems import install_handlers, internal_error_response, problem_response
from autocab.core.resources import Resources
from autocab.modules.me.router import router as me_router
from autocab.modules.notes.router import router as notes_router

ROUTERS = (me_router, notes_router)


async def _on_db_down(request: Request, exc: Exception) -> JSONResponse:
    return problem_response(
        request, 503, "source-unavailable", "database is not reachable", {"source": "postgres"}
    )


async def _on_query_error(request: Request, exc: Exception) -> JSONResponse:
    """statement_timeout (database overloaded or locked): 503, the client may try again.
    Any other rejected statement is a bug of the app: 500 internal, logged with its trace."""
    if isinstance(exc, PostgresQueryError) and exc.timed_out:
        return problem_response(
            request, 503, "source-unavailable", "database query timed out", {"source": "postgres"}
        )
    return internal_error_response(request, exc)


async def _on_authz_down(request: Request, exc: Exception) -> JSONResponse:
    """OpenFGA did not answer: a write that needs a permission cannot go on (503)."""
    return problem_response(
        request,
        503,
        "source-unavailable",
        "permission service is not reachable",
        {"source": AUTHZ_SOURCE},
    )


async def _on_authz_refused(request: Request, exc: Exception) -> JSONResponse:
    """OpenFGA refused the request (tuple outside the model): a bug of the app. 500, and
    the error goes to the log at ERROR with its trace (never to the client)."""
    return internal_error_response(request, exc)


def create_app(
    resources: Resources | None = None,
    *,
    root_path: str = "",
    include_docs: bool | None = None,
    health_port: int | None = None,
) -> FastAPI:
    """The API, served under ``root_path`` (ROOT_PATH).

    ``/api/v1/docs`` and ``/api/v1/openapi.json`` are served only with ``APP_ENV=local``
    (without resources, as in ``make openapi``, they are on). ``app.openapi()`` works
    either way. With ``health_port`` the lifespan serves /livez and /readyz on that port
    with ``resources.checks()``: once per serving process, stopped with the server. The
    resources are closed when the server stops.
    """
    if include_docs is None:
        include_docs = resources is None or resources.settings.app_env == "local"

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        health = None
        try:
            if resources is not None and health_port is not None:
                health = HealthServer(health_port, resources.checks())
                health.start()
            yield
        finally:
            if health is not None:
                health.stop()
            if resources is not None:
                resources.close()

    app = FastAPI(
        title="autocab API",
        version=__version__,
        openapi_url=f"{API_PREFIX}/openapi.json" if include_docs else None,
        docs_url=f"{API_PREFIX}/docs" if include_docs else None,
        redoc_url=None,
        lifespan=lifespan,
    )
    if resources is not None:
        app.state.resources = resources
        install_auth(app, auth_config(resources.settings))
    install_handlers(app)
    app.add_exception_handler(PostgresConnectionError, _on_db_down)
    app.add_exception_handler(PostgresQueryError, _on_query_error)
    app.add_exception_handler(AuthzUnavailableError, _on_authz_down)
    app.add_exception_handler(AuthzRequestError, _on_authz_refused)
    install_http(app)
    for router in ROUTERS:
        app.include_router(router, prefix=API_PREFIX)
    register_route_templates(app, API_PREFIX, ROUTERS)
    app.add_middleware(PathPrefix, prefix=root_path)
    return app
