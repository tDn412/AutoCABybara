"""GET /api/overview — action-first summary of CAB Studio CRs."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request

from app.advisor.store import AdvisorStore
from app.api.cab_common import _advisor_store, _check_origin, _cr_repository
from app.overview.schemas import OverviewResponse
from app.overview.service import build_overview

router = APIRouter(prefix="/api", tags=["overview"])


@router.get("/overview", response_model=OverviewResponse)
def get_overview(request: Request, advisor_store: AdvisorStore = Depends(_advisor_store)) -> OverviewResponse:
    _check_origin(request)
    state = request.app.state
    sources = {
        "advisor": "ready" if getattr(state, "advisor_worker", None) else "unavailable",
        "graph": "ready" if getattr(state, "graph_available", False) else "unavailable",
    }
    return build_overview(_cr_repository(request), advisor_store, sources)
