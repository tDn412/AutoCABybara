"""Request schemas for the draft contextual test-evaluation API."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.advisor.test_evaluation import EvidenceCapture


class EvaluationCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    snapshot_id: str = Field(min_length=1)
    expected_source_revision: str = Field(min_length=1)
    step_uid: str = Field(min_length=1)
    captures: list[EvidenceCapture] = Field(min_length=1, max_length=8)


class EvaluationReviewCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    snapshot_id: str = Field(min_length=1)
    expected_source_revision: str = Field(min_length=1)
    evaluation_id: str = Field(min_length=1)
    decision: Literal["ACCEPT", "REJECT"]
    actor: str = Field(min_length=1, max_length=120)
    reason: str = Field(min_length=3, max_length=2000)
