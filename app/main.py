from __future__ import annotations

import json
import threading
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.api.cab_import import router as cab_import_router
from app.api.overview import router as overview_router
from app.api.cab_compat import router as cab_compat_router
from app.api.cab_workflow import router as cab_workflow_router
from app.api.advisories import router as advisories_router
from app.api.test_evaluations import router as test_evaluations_router
from app.advisor.store import AdvisorStore
from app.advisor.test_evaluation_store import EvaluationStore
from app.advisor.service import AdvisorService
from app.advisor.worker import AdvisorWorker
from app.cr.repository import CRRepository
from app.storage.artifact_store import ArtifactStore
from app.config import get_settings


from app.advisor.logging import ProgressAccessFilter, is_progress_poll
from app.text import msg

logger = logging.getLogger("uvicorn.error")
access_logger = logging.getLogger("uvicorn.access")
if not any(isinstance(f, ProgressAccessFilter) for f in access_logger.filters):
    access_logger.addFilter(ProgressAccessFilter())

@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    app.state.settings = settings

    # ---- CR Repository (always-on, single business DB) --------------------
    default_cr_db = Path(__file__).resolve().parents[1] / "data" / "autocab.db"
    cr_db_path = Path(os.getenv("AUTOCAB_CR_DB", str(default_cr_db)))
    app.state.cr_repository = CRRepository(cr_db_path)

    # ---- Artifact Storage (always-on, content-addressable) -----------------
    default_artifact_root = Path(__file__).resolve().parents[1] / "data" / "artifacts"
    artifact_root = Path(os.getenv("AUTOCAB_ARTIFACT_DIR", str(default_artifact_root)))
    app.state.artifact_store = ArtifactStore(artifact_root)

    # ---- Advisor (always-on, no Neo4j required) ---------------------------
    default_advisor_db = Path(__file__).resolve().parents[1] / "data" / "advisor.db"
    advisor_db_path = Path(os.getenv("AUTOCAB_ADVISOR_DB", str(default_advisor_db)))
    app.state.advisor_store = AdvisorStore(advisor_db_path)
    default_test_db = Path(__file__).resolve().parents[1] / "data" / "test_evaluations.db"
    app.state.test_evaluation_store = EvaluationStore(
        Path(os.getenv("AUTOCAB_TEST_EVALUATIONS_DB", str(default_test_db)))
    )
    def folder_for(cr_id: str):
        """Original Office files of a CR, for the AI review (None for CRs that only exist as parser output)."""
        try:
            cr = app.state.cr_repository.get_studio_cr(cr_id)
        except KeyError:
            return None
        folder = Path(cr["path"]) if cr.get("path") else None
        return folder if cr.get("origin") == "LOCAL_FOLDER" and folder and folder.is_dir() else None

    from app.advisor.criteria import CriteriaStore
    app.state.criteria_store = CriteriaStore(cr_db_path)
    def brief_for(cr_id: str):
        """5W1H brief of the CR's GNOC general information, for the "Docs" step of the evaluation job."""
        from app.api.cab_brief import brief_for as build
        from app.api.cab_common import _locator
        try:
            return build(cr_id, app.state.cr_repository, _locator())[0]
        except KeyError:
            return None

    app.state.advisor_service = AdvisorService(folder_resolver=folder_for, criteria_store=app.state.criteria_store,
                                               review_db=cr_db_path, brief_provider=brief_for)
    app.state.advisor_worker = AdvisorWorker(app.state.advisor_store, app.state.advisor_service)
    app.state.advisor_worker.start()

    if os.getenv("AUTOCAB_IMPACT_MAP_WARMUP") == "1":
        # parse the scheduled CRs once in the background so the impact map opens instantly
        def _warm():
            try:
                from app.api.cab_common import _locator
                from app.capabilities import impact_map
                impact_map.build(app.state.cr_repository, _locator())
            except Exception as exc:  # noqa: BLE001 - warm-up is best effort
                logger.warning("impact map warm-up failed: %s", exc)
        threading.Thread(target=_warm, name="impact-map-warmup", daemon=True).start()

    logger.info(
        json.dumps(
            {"event": "startup_complete"},
            separators=(",", ":"),
        )
    )

    yield

    # ---- Shutdown ----------------------------------------------------------
    app.state.advisor_worker.stop()


app = FastAPI(
    title="AutoCAB",
    version="1.0.0",
    description=msg("main.app_description"),
    lifespan=lifespan,
)

app.add_middleware(GZipMiddleware, minimum_size=1000)

# CAB review product
app.include_router(advisories_router)    # /api/v1/bo-snapshots, advisories, jobs (service token)
app.include_router(test_evaluations_router)  # /api/v1/test-evaluations (service token)
app.include_router(cab_workflow_router)  # /api/workflow/* - unified pipeline
app.include_router(cab_compat_router)    # /api/crs, /api/sync, /api/import, /cab/ - CAB Studio
app.include_router(overview_router)      # /api/overview
app.include_router(cab_import_router)    # /api/import/inspect, /api/import/package

STATIC_DIR = Path(__file__).resolve().parent / "static"
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


# ---------------------------------------------------------------------------
# Middleware
# ---------------------------------------------------------------------------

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
        log_request = logger.debug if is_progress_poll(request.method, request.url.path, status_code) else logger.info
        log_request(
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


# ---------------------------------------------------------------------------
# Health endpoints - three levels per plan section 5
# ---------------------------------------------------------------------------

@app.get("/api/health/live", tags=["health"])
def liveness() -> dict[str, str]:
    """App process is alive."""
    return {"status": "ok"}


@app.get("/api/health/ready", tags=["health"])
def readiness(request: Request) -> dict:
    """Core workflow (advisor) ready."""
    return {"status": "ok", "advisor": "ready"}


@app.get("/api/health", tags=["health"])
def health(request: Request) -> dict:
    from app.api.cab_common import _workspace_root
    root = _workspace_root()
    from app.connectors import embedding
    return {
        "status": "ok",
        "embedding": embedding.status(),
        "mode": "AUTOCAB_UNIFIED",
        "advisor": "ready",
        "network_execution": False,
        "advisor_integrated": True,
        "workspace": str(root),
    }


@app.get("/api/health/llm", tags=["health"])
def llm_health() -> dict:
    """LLM gateway configuration and counters since start (no credentials)."""
    from app.llm.gateway import stats
    return stats()


# ---------------------------------------------------------------------------
# Static / UI
# ---------------------------------------------------------------------------

@app.get("/favicon.ico", include_in_schema=False)
def favicon() -> FileResponse:
    return FileResponse(STATIC_DIR / "images" / "viettel_logo.png")


_NO_CACHE = {"Cache-Control": "no-cache, no-store, must-revalidate", "Pragma": "no-cache"}


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    """Overview: workspace chat over all CRs, DCIM and QD 1703 (default landing page)."""
    return FileResponse(STATIC_DIR / "dashboard" / "chat.html", headers=_NO_CACHE)


@app.get("/queue", include_in_schema=False)
def queue() -> FileResponse:
    """Action-first CR queue (the former landing page)."""
    return FileResponse(STATIC_DIR / "dashboard" / "index.html", headers=_NO_CACHE)


@app.get("/monitoring", include_in_schema=False)
@app.get("/dcim", include_in_schema=False)
def legacy_dcim_redirect() -> RedirectResponse:
    """The static DCIM mock was retired; send old bookmarks to the dashboard."""
    return RedirectResponse("/", status_code=301)
