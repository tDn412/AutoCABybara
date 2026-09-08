import base64
import json
from pathlib import Path
from typing import Any
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel

from app.graph.neo4j_repository import Neo4jGraphRepository
from app.graph.repository import GraphRepository
from app.impact.conflict_detector import ConflictDetector
from app.impact.models import (
    ConflictGroup,
    ProductionChangeRequest,
    ReviewQueueResponse,
)
from app.impact.propagation import ImpactPropagationEngine
from app.mop.models import MOPLintResult
from app.mop.linter import MOPLinter
from app.mop.parser import MOPParser

router = APIRouter(prefix="/api", tags=["review-queue"])


def get_repository(request: Request) -> GraphRepository:
    return request.app.state.graph_repository


class LintMOPRequest(BaseModel):
    mop_id: str = "MOP-USER-SUBMITTED"
    raw_text: str | None = None
    file_base64: str | None = None
    filename: str | None = None
    title: str | None = None


@router.get("/review-queue", response_model=ReviewQueueResponse)
def get_review_queue(
    repository: GraphRepository = Depends(get_repository),
) -> ReviewQueueResponse:
    """Returns triaged BO review queue with smart conflict groups."""
    engine = ImpactPropagationEngine(repository)
    detector = ConflictDetector(repository, engine)

    # Load CRs from database or seed
    cr_path = Path("/workspace/data/cr.json")
    if not cr_path.exists():
        cr_path = Path("data/cr.json")

    crs: list[ProductionChangeRequest] = []
    if cr_path.exists():
        try:
            with open(cr_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                for item in data:
                    crs.append(ProductionChangeRequest.model_validate(item))
        except Exception:
            pass

    # If repository has operational CRs, include them
    if isinstance(repository, Neo4jGraphRepository):
        try:
            stored = repository.list_change_requests()
            if stored:
                allowed = set(ProductionChangeRequest.model_fields)
                crs = [
                    ProductionChangeRequest.model_validate(
                        {k: v for k, v in item.items() if k in allowed}
                    )
                    for item in stored
                ]
        except Exception:
            pass

    return detector.build_review_queue(crs)


@router.get("/conflict-groups", response_model=list[ConflictGroup])
def get_conflict_groups(
    repository: GraphRepository = Depends(get_repository),
) -> list[ConflictGroup]:
    """Returns detected conflict groups requiring BO intervention."""
    queue = get_review_queue(repository)
    return queue.conflict_groups


@router.post("/mop/lint", response_model=MOPLintResult)
def lint_mop(payload: LintMOPRequest) -> MOPLintResult:
    """Performs deep 5-layer linting on raw MOP document text or base64-encoded file."""
    parser = MOPParser()
    linter = MOPLinter()

    if payload.file_base64:
        content = base64.b64decode(payload.file_base64)
        filename = payload.filename or "uploaded.docx"
        if filename.endswith(".docx"):
            bundle = parser.parse_docx(content, mop_id=payload.mop_id, title=payload.title)
        else:
            text = content.decode("utf-8", errors="ignore")
            bundle = parser.parse_text(text, mop_id=payload.mop_id, title=payload.title)
    else:
        raw_text = payload.raw_text or ""
        bundle = parser.parse_text(raw_text, mop_id=payload.mop_id, title=payload.title)

    return linter.lint_bundle(bundle)

