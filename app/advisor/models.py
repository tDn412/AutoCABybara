from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from app.advisor.topology import OfflineTopology
from app.advisor.coordination import OfflineCoordination
from app.text import msg


class BOSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: str
    snapshot_id: str = Field(pattern=r"^snapshot-[a-f0-9]{24}$")
    source_system: str
    source_cr_id: str
    source_revision: str
    parse_id: str
    captured_at: datetime
    cr: dict[str, Any]
    manifest: list[dict[str, Any]]
    parsed: dict[str, Any]

    @model_validator(mode="after")
    def validate_contract(self) -> "BOSnapshot":
        if self.schema_version != "cab-document-snapshot/1.0":
            raise ValueError("Unsupported BO snapshot schema_version")
        scripts = self.parsed.get("scripts")
        if not isinstance(scripts, list) or not scripts:
            raise ValueError("Snapshot must contain at least one parsed script")
        step_ids: set[str] = set()
        for script in scripts:
            if not isinstance(script, dict) or not script.get("artifact_uid"):
                raise ValueError("Every script must have artifact_uid")
            for step in script.get("steps", []):
                uid = step.get("uid")
                if not uid or uid in step_ids:
                    raise ValueError("Every step uid must be present and unique in the snapshot")
                step_ids.add(uid)
        return self


class AdvisoryCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    snapshot_id: str
    expected_source_revision: str
    review_revision: int = Field(default=0, ge=0)
    confirmed_fields: dict[str, dict[str, Any]] = Field(default_factory=dict)
    step_corrections: dict[str, dict[str, str]] = Field(default_factory=dict)
    topology: OfflineTopology | None = None
    confirmed_effects: dict[str, dict[str, Any]] = Field(default_factory=dict)
    coordination: OfflineCoordination | None = None
    # DCIM/NIMS inventory document (app/connectors/dcim.py); used for impact when no BO topology is given
    inventory: dict[str, Any] | None = None
    evaluation_versions: dict[str, str] = Field(default_factory=dict)
    stages: list[Literal["DOCS", "LINT", "CAB_RULES", "LLM", "IMPACT", "UNIT_REVIEW", "AI_REVIEW"]] = Field(default_factory=lambda: ["LINT", "CAB_RULES"])


class AdvisoryFinding(BaseModel):
    id: str
    origin: Literal["BO_RULE", "AUTOCAB_DOCS", "AUTOCAB_LINT", "AUTOCAB_CAB", "AUTOCAB_LLM", "AUTOCAB_AI"]
    code: str
    severity: str
    title: str
    detail: str
    step_uid: str | None = None
    evidence_refs: list[str] = Field(default_factory=list)
    criterion_id: str | None = None   # canonical criterion this finding is an instance of (see app/advisor/criteria.py)


class StageResult(BaseModel):
    stage: str
    status: Literal["COMPLETE", "PARTIAL", "NOT_EVALUABLE", "DISABLED", "FAILED"]
    evaluated_units: int = 0
    eligible_units: int = 0
    reasons: list[str] = Field(default_factory=list)


class AdvisoryResult(BaseModel):
    advisory_id: str
    snapshot_id: str
    source_cr_id: str
    source_revision: str
    parse_id: str
    review_revision: int
    status: Literal["COMPLETE", "PARTIAL", "FAILED"]
    created_at: datetime
    stages: list[StageResult]
    findings: list[AdvisoryFinding]
    result_hash: str
    cab_evaluation: dict[str, Any] = Field(default_factory=dict)
    impact_evaluation: list[dict[str, Any]] = Field(default_factory=list)
    policy_evaluation: dict[str, Any] = Field(default_factory=dict)
    coordination_evaluation: dict[str, Any] = Field(default_factory=dict)
    blast_radius: dict[str, Any] = Field(default_factory=dict)
    summary: dict[str, Any] = Field(default_factory=dict)
    ai_review: dict[str, Any] = Field(default_factory=dict)
    # five steps, problems merged by cause and the suggested conclusion (app/advisor/evaluation.py)
    evaluation: dict[str, Any] = Field(default_factory=dict)
    evaluation_versions: dict[str, str] = Field(default_factory=dict)
    engine_code: str | None = None  # audit: hash of the evaluation code that produced this result (not used for staleness)
    message: str = msg("advisor.models.disclaimer_message")


class AdvisoryJob(BaseModel):
    job_id: str
    snapshot_id: str
    status: Literal["QUEUED", "RUNNING", "COMPLETE", "FAILED"]
    attempts: int = 0
    advisory_id: str | None = None
    error_code: str | None = None
    created_at: datetime
    updated_at: datetime
    advisory: AdvisoryResult | None = None
    progress: list[dict[str, Any]] = Field(default_factory=list)
    last_event_seq: int = 0
