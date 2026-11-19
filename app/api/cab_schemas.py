"""Request and small response bodies of the CAB Studio API.

The portal has always been lenient about value shapes (a missing text field is empty, a number is text), and
business rules answer 400/409 with messages the UI shows. These models keep that: they declare the contract and
reject malformed JSON (422), while the handlers keep their existing checks and messages.
"""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class PortalBody(BaseModel):
    model_config = ConfigDict(extra="ignore")

    @field_validator("*", mode="before")
    @classmethod
    def _lenient_text(cls, value, info):
        if cls.model_fields[info.field_name].annotation is str:
            if value is None:
                return ""
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                return str(value)
        return value


class ImportMopRequest(PortalBody):
    filename: str = ""
    title: str = ""
    content: str = ""          # base64 of the .xlsx file
    creator: str = ""
    cab_user: str = ""
    unit: str = ""


class EnqueueJobRequest(PortalBody):
    source_revision: str | None = None
    rerun: bool = False


class CorrectionRequest(PortalBody):
    snapshot_id: str | None = None
    expected_revision: Any = None
    actor: Any = None
    reason: Any = None
    kind: str | None = None
    target: Any = None
    value: Any = None


class SimulateRequest(PortalBody):
    file_hash: str | None = None
    scenario: str = "normal"


class ReviewRequest(PortalBody):
    decision: str | None = None
    note: str = ""
    reason_codes: Any = None   # validated against REJECT_REASONS in the handler
    file_hash: str | None = None
    run_id: str | None = None
    advisory_id: str | None = None
    source_revision: str | None = None


class CriteriaVoteRequest(PortalBody):
    criterion_id: str = ""
    choice: str = ""
    actor: str = ""
    advisory_id: str = ""


class AIFeedbackRequest(PortalBody):
    advisory_id: str = ""
    finding_id: str = ""
    verdict: str | None = None
    actor: str = ""
    note: str = ""


class Saved(BaseModel):
    saved: bool


class OutboxRetry(BaseModel):
    results: list[dict[str, Any]]


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=4000)


class ChatRequest(BaseModel):
    messages: list[ChatTurn] = Field(min_length=1, max_length=30)


class ScenarioReviewStart(BaseModel):
    unit_ids: list[str] | None = None
    refresh: bool = False


class NetChatMessage(BaseModel):
    """Inbound bot message: '/autocab <CR_ID> [question]'."""
    text: str = Field(min_length=1, max_length=4000)
    user: str = ""


class ImpactSimulation(BaseModel):
    """Demo stand-in for a DCIM/NMS change."""
    action: Literal["device_down", "device_up", "add_device", "reset"]
    device: str = Field(default="", max_length=120)


class KBVerdictRequest(PortalBody):
    bo_verdict: str = ""
    reason: str = ""
    advisory_id: str = ""
    actor: str = ""


class KBApplicabilityRequest(PortalBody):
    choice: str = ""
    depends_on: list[str] = Field(default_factory=list)
    reason: str = ""
    actor: str = ""


class KBFeedbackSaved(BaseModel):
    saved: bool
    buckets: list[str]
