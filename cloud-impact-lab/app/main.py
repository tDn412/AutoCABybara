from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
import json
import logging
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.blast_radius import router as blast_radius_router
from app.api.cr_packages import router as cr_packages_router
from app.api.graph import router as graph_router
from app.api.hyperscale import router as hyperscale_router
from app.api.impact import router as impact_router
from app.api.review_queue import router as review_queue_router
from app.config import get_settings
from app.graph.neo4j_analysis_store import Neo4jAnalysisStore
from app.graph.neo4j_repository import Neo4jGraphRepository
from app.graph.schema import constraint_queries


logger = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    repository = Neo4jGraphRepository.from_settings(settings)
    last_error: Exception | None = None
    for _ in range(30):
        try:
            repository.ping()
            last_error = None
            break
        except Exception as error:  # Neo4j may still be applying startup migrations.
            last_error = error
            await asyncio.sleep(2)
    if last_error is not None:
        repository.close()
        raise RuntimeError("Neo4j did not become ready") from last_error
    app.state.settings = settings
    app.state.graph_repository = repository
    for query in constraint_queries():
        repository.execute_write(query)
    app.state.analysis_store = Neo4jAnalysisStore(repository)
    yield
    repository.close()


app = FastAPI(
    title="Cloud Change Impact Lab",
    version="0.3.0",
    description="Deterministic multi-change CR/CAB blast-radius and scheduling over a Neo4j knowledge graph.",
    lifespan=lifespan,
)
app.include_router(graph_router)
app.include_router(blast_radius_router)
app.include_router(cr_packages_router)
app.include_router(impact_router)
app.include_router(review_queue_router)
app.include_router(hyperscale_router)

STATIC_DIR = Path(__file__).resolve().parent / "static"
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.middleware("http")
async def request_context(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID") or str(uuid4())
    request.state.request_id = request_id
    started = perf_counter()
    status_code = 500
    try:
        response = await call_next(request)
        status_code = response.status_code
        response.headers["X-Request-ID"] = request_id
        return response
    finally:
        logger.info(
            json.dumps(
                {
                    "event": "http_request",
                    "request_id": request_id,
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": status_code,
                    "duration_ms": round((perf_counter() - started) * 1000, 2),
                },
                separators=(",", ":"),
            )
        )


@app.get("/api/health/live")
def liveness() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/health/ready")
def readiness(request: Request) -> dict[str, str]:
    request.app.state.graph_repository.ping()
    return {"status": "ok", "neo4j": "connected"}


@app.get("/api/health")
def health(request: Request) -> dict[str, str]:
    return readiness(request)


@app.get("/favicon.ico", include_in_schema=False)
def favicon() -> FileResponse:
    return FileResponse(STATIC_DIR / "images" / "viettel_logo.png")


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/monitoring", include_in_schema=False)
@app.get("/dcim", include_in_schema=False)
def dcim_dashboard() -> FileResponse:
    return FileResponse(STATIC_DIR / "dcim_dashboard.html")
