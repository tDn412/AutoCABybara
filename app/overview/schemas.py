"""Response models for the Overview page."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Bucket = Literal[
    "NOT_EVALUATED", "RUNNING", "JOB_FAILED", "STALE", "RETURNED",
    "BLOCKED", "INCOMPLETE", "READY", "CLOSED",
]


class GateStatus(BaseModel):
    stage: str
    status: str


class OverviewItem(BaseModel):
    cr_id: str
    title: str
    creator: str = ""
    unit: str = ""
    cr_type: str = ""
    gnoc_status: str = ""
    start_at: str = ""
    end_at: str = ""
    bucket: Bucket
    bucket_label: str
    reason: str = ""
    gates: list[GateStatus] = Field(default_factory=list)
    high_findings: int = 0
    findings_count: int = 0
    evaluated_at: str | None = None
    job_id: str | None = None


class BucketCount(BaseModel):
    bucket: Bucket
    label: str
    count: int


class OverviewResponse(BaseModel):
    total: int
    open_total: int
    needs_action: int
    buckets: list[BucketCount]
    items: list[OverviewItem]
    sources: dict[str, str]
