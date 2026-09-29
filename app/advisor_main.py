from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI

from app.advisor.service import AdvisorService
from app.advisor.store import AdvisorStore
from app.advisor.worker import AdvisorWorker
from app.api.advisories import router as advisories_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    default_path = Path(__file__).resolve().parents[1] / "data" / "advisor.db"
    app.state.advisor_store = AdvisorStore(Path(os.getenv("AUTOCAB_ADVISOR_DB", str(default_path))))
    app.state.advisor_service = AdvisorService()
    app.state.advisor_worker = AdvisorWorker(app.state.advisor_store, app.state.advisor_service)
    app.state.advisor_worker.start()
    try:
        yield
    finally:
        app.state.advisor_worker.stop()


app = FastAPI(
    title="AutoCAB BO Advisor",
    version="0.1.0",
    description="Evidence-preserving advisory service for the BO CAB review flow.",
    lifespan=lifespan,
)
app.include_router(advisories_router)


@app.get("/api/health/live")
def liveness() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/health/ready")
def readiness() -> dict[str, str]:
    return {"status": "ok", "store": "connected", "graph": "optional", "llm": "optional"}
