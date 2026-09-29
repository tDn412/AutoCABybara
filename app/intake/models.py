from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ArtifactPurpose(StrEnum):
    MOP = "MOP"
    GUIDE = "GUIDE"
    KPI = "KPI"
    FORM_TEST = "FORM_TEST"
    CHECKLIST = "CHECKLIST"
    WORK_ORDER = "WORK_ORDER"
    CR_EXPORT = "CR_EXPORT"
    VIPA_SCRIPT = "VIPA_SCRIPT"
    ROLLBACK_SCRIPT = "ROLLBACK_SCRIPT"
    PACKAGE = "PACKAGE"
    UNKNOWN = "UNKNOWN"


class ArtifactSupport(StrEnum):
    READY = "READY"
    PARTIAL = "PARTIAL"
    UNSUPPORTED = "UNSUPPORTED"
    IGNORED = "IGNORED"
    INVALID = "INVALID"


class CRPackageStatus(StrEnum):
    DISCOVERED = "DISCOVERED"
    READY = "READY"
    PARTIAL = "PARTIAL"
    PROCESSING = "PROCESSING"
    PROCESSED = "PROCESSED"
    FAILED = "FAILED"
    REQUIRES_REVIEW = "REQUIRES_REVIEW"


class FileArtifactUpload(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    relative_path: str = Field(min_length=1, max_length=500)
    filename: str = Field(min_length=1, max_length=255)
    size_bytes: int = Field(ge=0)
    sha256: str | None = Field(default=None, pattern=r"^[a-fA-F0-9]{64}$")
    content_base64: str = Field(min_length=1)


class CRPackageCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    package_name: str = Field(min_length=1, max_length=255)
    source_system: str = Field(default="LOCAL_FOLDER", min_length=1, max_length=80)
    files: list[FileArtifactUpload] = Field(min_length=1, max_length=200)


class FileArtifact(BaseModel):
    id: str
    relative_path: str
    filename: str
    extension: str
    size_bytes: int
    sha256: str
    purpose: ArtifactPurpose
    purpose_label: str
    parser: str | None = None
    support_status: ArtifactSupport
    reasons: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class CRPackage(BaseModel):
    package_id: str
    package_name: str
    source_system: str
    status: CRPackageStatus
    inferred_cr_id: str | None = None
    package_kind: str
    artifacts: list[FileArtifact]
    counts: dict[str, int]
    completeness_percent: int = Field(ge=0, le=100)
    missing_components: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    created_at: datetime
    processed_at: datetime | None = None


class ArtifactProcessResult(BaseModel):
    artifact_id: str
    filename: str
    status: str
    extracted: dict[str, int] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)


class LLMStepAnnotation(BaseModel):
    source_ref: str
    action_kind: str
    phase_suggestion: str | None = None
    action_description: str
    confidence: float = Field(ge=0, le=1)
    evidence_quote: str


class LLMParseResult(BaseModel):
    status: str = "SKIPPED"
    model: str | None = None
    total_steps: int = 0
    annotated_steps: int = 0
    annotations: list[LLMStepAnnotation] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class CRPackageProcessResponse(BaseModel):
    package: CRPackage
    metadata: dict[str, Any] = Field(default_factory=dict)
    target_nodes: list[dict[str, Any]] = Field(default_factory=list)
    paired_commands: list[dict[str, Any]] = Field(default_factory=list)
    kpi_metrics: list[dict[str, Any]] = Field(default_factory=list)
    llm_parse: LLMParseResult = Field(default_factory=LLMParseResult)
    file_results: list[ArtifactProcessResult] = Field(default_factory=list)
    provenance: dict[str, Any] = Field(default_factory=dict)
    ready_for_review_queue: bool = False
    review_blockers: list[str] = Field(default_factory=list)
