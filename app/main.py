from __future__ import annotations

import asyncio
import json
import threading
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.api.blast_radius import router as blast_radius_router
from app.api.cab_import import router as cab_import_router
from app.api.overview import router as overview_router
from app.api.cab_compat import router as cab_compat_router
from app.api.cab_workflow import router as cab_workflow_router
from app.api.cr_packages import router as cr_packages_router
from app.api.graph import router as graph_router
from app.api.hyperscale import router as hyperscale_router
from app.api.impact import router as impact_router
from app.api.review_queue import router as review_queue_router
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

logger = logging.getLogger("uvicorn.error")
access_logger = logging.getLogger("uvicorn.access")
if not any(isinstance(f, ProgressAccessFilter) for f in access_logger.filters):
    access_logger.addFilter(ProgressAccessFilter())

# ---------------------------------------------------------------------------
# Graph capability — optional: startup succeeds even without Neo4j.
# Routes that depend on Neo4j should read request.app.state.graph_available.
# ---------------------------------------------------------------------------

_GRAPH_UNAVAILABLE_DETAIL = (
    "Graph topology service is not available. "
    "Start with Neo4j enabled (AUTOCAB_GRAPH_ENABLED=true) for this feature."
)


def _flag(name: str, default: str = "true") -> bool:
    return os.getenv(name, default).lower() not in {"false", "0", "no", "off"}


def _graph_enabled() -> bool:
    return _lab_enabled() and _flag("AUTOCAB_GRAPH_ENABLED")


def _lab_enabled() -> bool:
    """The cloud-VM topology lab (Neo4j graph, blast radius, impact batches, hyperscale demos, /topology UI).
    CAB Studio does not use it; AUTOCAB_LAB_ENABLED=false serves the CAB review product only."""
    return _flag("AUTOCAB_LAB_ENABLED")


async def _try_connect_graph(app: FastAPI, settings) -> bool:
    """Attempt Neo4j connection; return True on success, False on degraded mode."""
    from app.graph.neo4j_repository import Neo4jGraphRepository
    from app.graph.schema import constraint_queries
    from app.graph.neo4j_analysis_store import Neo4jAnalysisStore

    repository = Neo4jGraphRepository.from_settings(settings)
    last_error: Exception | None = None
    retries = int(os.getenv("AUTOCAB_NEO4J_RETRIES", "5"))
    retry_interval = float(os.getenv("AUTOCAB_NEO4J_RETRY_INTERVAL", "1.0"))
    for _ in range(retries):
        try:
            repository.ping()
            last_error = None
            break
        except Exception as error:
            last_error = error
            await asyncio.sleep(retry_interval)
    if last_error is not None:
        repository.close()
        logger.warning(
            json.dumps(
                {"event": "graph_unavailable", "reason": str(last_error)},
                separators=(",", ":"),
            )
        )
        return False

    app.state.graph_repository = repository
    for query in constraint_queries():
        repository.execute_write(query)
    app.state.analysis_store = Neo4jAnalysisStore(repository)
    return True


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
        """5W1H brief of the CR's GNOC general information, for the "Hồ sơ" step of the evaluation job."""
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

    # ---- Graph topology (optional) ----------------------------------------
    app.state.graph_available = False
    app.state.graph_repository = None
    app.state.analysis_store = None
    if _graph_enabled():
        app.state.graph_available = await _try_connect_graph(app, settings)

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
            {"event": "startup_complete", "graph_available": app.state.graph_available},
            separators=(",", ":"),
        )
    )

    yield

    # ---- Shutdown ----------------------------------------------------------
    app.state.advisor_worker.stop()
    if app.state.graph_repository is not None:
        app.state.graph_repository.close()


app = FastAPI(
    title="AutoCAB",
    version="1.0.0",
    description=(
        "Unified BO CAB review and deterministic impact analysis. "
        "BO workflow (hồ sơ, lint, CAB rules, review) always available; "
        "graph topology features require Neo4j."
    ),
    lifespan=lifespan,
)

app.add_middleware(GZipMiddleware, minimum_size=1000)

# CAB review product — always available
app.include_router(advisories_router)    # /api/v1/bo-snapshots, advisories, jobs (service token)
app.include_router(test_evaluations_router)  # /api/v1/test-evaluations (service token)
app.include_router(cab_workflow_router)  # /api/workflow/* — unified pipeline
app.include_router(cab_compat_router)    # /api/crs, /api/sync, /api/import, /cab/ — CAB Studio
app.include_router(overview_router)      # /api/overview
app.include_router(cab_import_router)    # /api/import/inspect, /api/import/package

# Topology lab — cloud-VM demo graph; not used by CAB Studio. Graph routes return 503 without Neo4j.
LAB_ENABLED = _lab_enabled()
if LAB_ENABLED:
    app.include_router(review_queue_router)  # /api/review-queue, /api/mop/lint, /api/cr/standardize, …
    app.include_router(cr_packages_router)   # /api/v1/cr-packages
    app.include_router(hyperscale_router)    # /api/impact/contingency-analysis, /api/graphrag/query, …
    app.include_router(graph_router)
    app.include_router(blast_radius_router)
    app.include_router(impact_router)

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
# Health endpoints — three levels per plan §5
# ---------------------------------------------------------------------------

@app.get("/api/health/live", tags=["health"])
def liveness() -> dict[str, str]:
    """App process is alive."""
    return {"status": "ok"}


@app.get("/api/health/ready", tags=["health"])
def readiness(request: Request) -> dict:
    """Core workflow (advisor) ready; graph status reported separately."""
    return {
        "status": "ok",
        "advisor": "ready",
        "graph": "ready" if request.app.state.graph_available else "unavailable",
    }


@app.get("/api/health", tags=["health"])
def health(request: Request) -> dict:
    from app.api.cab_common import _workspace_root
    root = _workspace_root()
    graph_avail = getattr(request.app.state, "graph_available", False)
    from app.connectors import embedding
    return {
        "status": "ok",
        "embedding": embedding.status(),
        "mode": "AUTOCAB_UNIFIED",
        "advisor": "ready",
        "graph": "ready" if graph_avail else "unavailable",
        "graph_available": graph_avail,
        "lab_enabled": LAB_ENABLED,
        "network_execution": False,
        "advisor_integrated": True,
        "workspace": str(root),
    }


@app.get("/api/health/llm", tags=["health"])
def llm_health() -> dict:
    """LLM gateway configuration and counters since start (no credentials)."""
    from app.llm.gateway import stats
    return stats()


@app.get("/api/health/graph", tags=["health"])
def graph_health(request: Request) -> JSONResponse:
    """Graph-specific health. Returns 503 when unavailable."""
    if not request.app.state.graph_available:
        return JSONResponse(
            {"status": "unavailable", "detail": _GRAPH_UNAVAILABLE_DETAIL},
            status_code=503,
        )
    try:
        request.app.state.graph_repository.ping()
        return JSONResponse({"status": "ok", "neo4j": "connected"})
    except Exception as exc:
        return JSONResponse({"status": "error", "detail": str(exc)}, status_code=503)


# ---------------------------------------------------------------------------
# Static / UI
# ---------------------------------------------------------------------------

@app.get("/favicon.ico", include_in_schema=False)
def favicon() -> FileResponse:
    return FileResponse(STATIC_DIR / "images" / "viettel_logo.png")


_NO_CACHE = {"Cache-Control": "no-cache, no-store, must-revalidate", "Pragma": "no-cache"}


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    """Tổng quan: workspace chat over all CRs, DCIM and QĐ 1703 (default landing page)."""
    return FileResponse(STATIC_DIR / "dashboard" / "chat.html", headers=_NO_CACHE)


@app.get("/queue", include_in_schema=False)
def queue() -> FileResponse:
    """Action-first CR queue (the former landing page)."""
    return FileResponse(STATIC_DIR / "dashboard" / "index.html", headers=_NO_CACHE)


@app.get("/topology", include_in_schema=False)
def topology() -> FileResponse:
    """Topology graph / blast-radius deep-dive (lab). Accepts ?cr=<id> to focus a CR."""
    if not LAB_ENABLED:
        raise HTTPException(status_code=404, detail="Topology lab is disabled (AUTOCAB_LAB_ENABLED=false).")
    return FileResponse(STATIC_DIR / "index.html", headers=_NO_CACHE)


@app.get("/monitoring", include_in_schema=False)
@app.get("/dcim", include_in_schema=False)
def legacy_dcim_redirect() -> RedirectResponse:
    """The static DCIM mock was retired; send old bookmarks to the dashboard."""
    return RedirectResponse("/", status_code=301)
