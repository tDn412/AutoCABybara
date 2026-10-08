"""Authenticated API for evidence-grounded checklist test assessments."""
from __future__ import annotations

from pathlib import Path
import os

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from app.advisor.store import AdvisorStore
from app.advisor.test_evaluation import from_checklist_record
from app.advisor.test_evaluation_service import evaluate_checklist_record
from app.advisor.test_evaluation_store import EvaluationStore, StoredEvaluation
from app.api.advisories import require_service_token
from app.api.schemas import EvaluationCreateRequest


router = APIRouter(prefix="/api/v1", tags=["test-evaluations"])


def get_advisor_store(request: Request) -> AdvisorStore:
    return request.app.state.advisor_store


def get_evaluation_store(request: Request) -> EvaluationStore:
    store = getattr(request.app.state, "test_evaluation_store", None)
    if store is not None:
        return store
    default_path = Path(__file__).resolve().parents[2] / "data" / "test_evaluations.db"
    return EvaluationStore(Path(os.getenv("AUTOCAB_TEST_EVALUATIONS_DB", str(default_path))))


@router.post("/test-evaluations", response_model=StoredEvaluation, status_code=201,
             dependencies=[Depends(require_service_token)])
def create_test_evaluation(
    body: EvaluationCreateRequest,
    advisor_store: AdvisorStore = Depends(get_advisor_store),
    evaluation_store: EvaluationStore = Depends(get_evaluation_store),
) -> StoredEvaluation:
    snapshot = advisor_store.get_snapshot(body.snapshot_id)
    if snapshot is None:
        raise HTTPException(status_code=404, detail="BO snapshot not found")
    if snapshot.source_revision != body.expected_source_revision:
        raise HTTPException(status_code=409, detail="BO source revision changed")
    documents = snapshot.parsed.get("tests")
    matches = [record for document in documents if isinstance(document, dict)
               and document.get("purpose") == "CHECKLIST"
               for record in (document.get("records") or [])
               if isinstance(record, dict) and record.get("uid") == body.step_uid] if isinstance(documents, list) else []
    if len(matches) != 1:
        raise HTTPException(status_code=404, detail="Checklist step not found uniquely in snapshot")
    record = matches[0]
    try:
        source = from_checklist_record(
            record, cr_id=snapshot.source_cr_id,
            source_revision=snapshot.source_revision, captures=body.captures,
        )
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    if source.node and any(capture.node and capture.node != source.node for capture in body.captures):
        raise HTTPException(status_code=422, detail="Capture target does not match checklist node")
    if source.command and any(capture.kind == "SSH_OUTPUT" and capture.command != source.command
                              for capture in body.captures):
        raise HTTPException(status_code=422, detail="Capture command does not match checklist command")
    return evaluate_checklist_record(
        record, cr_id=snapshot.source_cr_id,
        source_revision=snapshot.source_revision,
        captures=body.captures, store=evaluation_store,
    )


@router.get("/test-evaluations", response_model=list[StoredEvaluation],
            dependencies=[Depends(require_service_token)])
def list_test_evaluations(
    cr_id: str, step_uid: str, source_revision: str,
    limit: int = Query(default=20, ge=1, le=100),
    store: EvaluationStore = Depends(get_evaluation_store),
) -> list[StoredEvaluation]:
    return store.for_step(cr_id, step_uid, source_revision, limit)


@router.get("/test-evaluations/{evaluation_id}", response_model=StoredEvaluation,
            dependencies=[Depends(require_service_token)])
def get_test_evaluation(
    evaluation_id: str,
    store: EvaluationStore = Depends(get_evaluation_store),
) -> StoredEvaluation:
    saved = store.get(evaluation_id)
    if saved is None:
        raise HTTPException(status_code=404, detail="Test evaluation not found")
    return saved
