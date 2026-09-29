from typing import Annotated

from fastapi import APIRouter, Header, HTTPException, Query, Request, Response

from app.impact.models import (
    AnalysisSummary,
    BatchRunRequest,
    BatchRunSummary,
    ChangeRequest,
    ChangeTypeCapability,
    ChangeValidationResult,
    SchedulePreviewRequest,
    ScheduleResult,
    ImpactResult,
    ProductionChangeRequest,
    ProductionCombinedChangeRequest,
)
from app.impact.action_registry import list_capabilities, validate_change
from app.impact.change_effect import TARGET_ENTITY_TYPES
from app.impact.service import IdempotencyConflict, ImpactAnalysisService
from app.impact.scheduler import ChangeScheduler
from app.impact.batch import BatchRunner


router = APIRouter(prefix="/api", tags=["impact"])

_GRAPH_503 = "Graph topology service is unavailable. Set AUTOCAB_GRAPH_ENABLED=true and ensure Neo4j is running."


def _require_graph(request: Request) -> None:
    if not getattr(request.app.state, "graph_available", False):
        raise HTTPException(status_code=503, detail=_GRAPH_503)


def _service(request: Request) -> ImpactAnalysisService:
    _require_graph(request)
    return ImpactAnalysisService(
        request.app.state.graph_repository,
        request.app.state.analysis_store,
    )


@router.get("/cr", response_model=list[ProductionChangeRequest])
def list_change_requests(request: Request) -> list[ProductionChangeRequest]:
    _require_graph(request)
    allowed = set(ProductionChangeRequest.model_fields)
    return [
        ProductionChangeRequest.model_validate(
            {key: value for key, value in item.items() if key in allowed}
        )
        for item in request.app.state.graph_repository.list_change_requests()
    ]


@router.post("/cr", response_model=ProductionChangeRequest)
def create_change_request(cr: ProductionChangeRequest, request: Request) -> ProductionChangeRequest:
    validation = validate_change(cr)
    if not validation.valid:
        raise HTTPException(
            status_code=422,
            detail=[item.model_dump(mode="json") for item in validation.issues],
        )
    target = request.app.state.graph_repository.get_entity(cr.target_id)
    expected = TARGET_ENTITY_TYPES[cr.target_type]
    if target is None:
        raise HTTPException(status_code=422, detail=f"Target entity not found: {cr.target_id}")
    if target.type != expected:
        raise HTTPException(
            status_code=422,
            detail=f"Target {cr.target_id} is {target.type}, not {expected}",
        )
    request.app.state.graph_repository.upsert_change_request(cr.model_dump(mode="json"))
    return cr


@router.get("/change-types", response_model=list[ChangeTypeCapability])
def get_change_types() -> list[ChangeTypeCapability]:
    return list_capabilities()


@router.post("/impact/validate", response_model=ChangeValidationResult)
def validate_impact_request(cr: ChangeRequest) -> ChangeValidationResult:
    return validate_change(cr)


@router.post("/schedules/preview", response_model=ScheduleResult)
def preview_schedule(payload: SchedulePreviewRequest, request: Request) -> ScheduleResult:
    try:
        return ChangeScheduler(request.app.state.graph_repository).schedule(
            payload.crs,
            payload.window_start,
            payload.window_end,
            payload.recovery_buffer_seconds,
        )
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.post("/batches/run", response_model=BatchRunSummary)
def run_batch(payload: BatchRunRequest, request: Request) -> BatchRunSummary:
    try:
        return BatchRunner(request.app.state.graph_repository).run(payload)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.get("/batches/{batch_id}", response_model=BatchRunSummary)
def get_batch(batch_id: str, request: Request) -> BatchRunSummary:
    summary = request.app.state.graph_repository.get_batch_run(batch_id)
    if summary is None:
        raise HTTPException(status_code=404, detail="Batch not found")
    return summary


@router.post("/impact/analyze", response_model=ImpactResult)
def analyze_impact(
    cr: ProductionChangeRequest,
    request: Request,
    response: Response,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key", max_length=200)] = None,
) -> ImpactResult:
    try:
        result, replayed = _service(request).analyze(
            [cr],
            idempotency_key=idempotency_key,
            request_id=request.state.request_id,
        )
        response.headers["Idempotency-Replayed"] = str(replayed).lower()
        return result
    except IdempotencyConflict as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.post("/impact/analyze-combined", response_model=ImpactResult)
def analyze_combined(
    payload: ProductionCombinedChangeRequest,
    request: Request,
    response: Response,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key", max_length=200)] = None,
) -> ImpactResult:
    try:
        result, replayed = _service(request).analyze(
            payload.crs,
            idempotency_key=idempotency_key,
            request_id=request.state.request_id,
        )
        response.headers["Idempotency-Replayed"] = str(replayed).lower()
        return result
    except IdempotencyConflict as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.get("/impact/analyses", response_model=list[AnalysisSummary])
def list_analyses(
    request: Request,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> list[AnalysisSummary]:
    return request.app.state.analysis_store.list(limit=limit)


@router.get("/impact/analyses/{analysis_id}", response_model=ImpactResult)
def get_analysis(analysis_id: str, request: Request) -> ImpactResult:
    stored = request.app.state.analysis_store.get(analysis_id)
    if stored is None:
        raise HTTPException(status_code=404, detail="Analysis not found")
    return stored.result


@router.get("/impact/{analysis_id}", response_model=ImpactResult, include_in_schema=False)
def get_analysis_alias(analysis_id: str, request: Request) -> ImpactResult:
    return get_analysis(analysis_id, request)
