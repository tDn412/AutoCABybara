"""CAB Studio response contracts over the unified CR registry."""
from typing import Any

from pydantic import BaseModel, Field

from app.advisor.models import AdvisoryJob


class CRSummary(BaseModel):
    id: str
    title: str
    filename: str
    origin: str
    created_at: str
    creator: str
    cab_user: str
    unit: str
    scope: str
    cr_type: str
    status: str
    sync_error: str
    synced_at: str
    start_at: str
    end_at: str


class CRDetail(BaseModel):
    cr: dict[str, Any]
    mop: dict[str, Any]
    mops: list[dict[str, Any]]
    latest: dict[str, Any] | None
    history: list[dict[str, Any]]
    reviews: list[dict[str, Any]]
    guides: list[dict[str, Any]]
    tests: list[dict[str, Any]]
    gnoc: dict[str, Any] | None
    attachments: list[dict[str, Any]]
    snapshot: dict[str, Any]
    gnoc_documents: list[dict[str, Any]]
    autocab: dict[str, Any]
    test_evaluations: dict[str, Any] = Field(default_factory=dict)
    test_evaluation_reviews: dict[str, Any] = Field(default_factory=dict)


class PortalJob(AdvisoryJob):
    stale: bool = False
    queue: dict[str, Any] | None = None


class JobHistory(BaseModel):
    jobs: list[PortalJob]


class JobEvents(BaseModel):
    events: list[dict[str, Any]]
    next_seq: int
    has_more: bool


class SyncResult(BaseModel):
    mode: str
    synced_at: str
    results: list[dict[str, Any]]
    gnoc_connected: bool


class RecordCreated(BaseModel):
    id: str


class ReviewSaved(BaseModel):
    saved: bool
    gnoc_updated: bool
