from enum import Enum
from typing import Any, Optional
from pydantic import BaseModel, Field


class LinterSeverity(str, Enum):
    ERROR = "ERROR"
    WARNING = "WARNING"
    INFO = "INFO"


class LinterCategory(str, Enum):
    LEXICAL_FORMATTING = "LEXICAL_FORMATTING"
    SYNTAX_GRAMMAR = "SYNTAX_GRAMMAR"
    DESTRUCTIVE_GUARDRAIL = "DESTRUCTIVE_GUARDRAIL"
    OPERATIONAL_COMPLETENESS = "OPERATIONAL_COMPLETENESS"
    ROLLBACK_FEASIBILITY = "ROLLBACK_FEASIBILITY"


class MOPStepType(str, Enum):
    PRE_CHECK = "PRE_CHECK"
    EXECUTION = "EXECUTION"
    POST_CHECK = "POST_CHECK"
    ROLLBACK = "ROLLBACK"


class LinterFinding(BaseModel):
    id: str
    category: LinterCategory
    severity: LinterSeverity
    step_number: Optional[int] = None
    command: Optional[str] = None
    line_number: Optional[int] = None
    message: str
    suggestion: Optional[str] = None
    evidence: Optional[str] = None


class MOPStep(BaseModel):
    step_no: int
    step_type: MOPStepType = MOPStepType.EXECUTION
    title: str
    command: Optional[str] = None
    target: Optional[str] = None
    expected_output: Optional[str] = None
    rollback_step_no: Optional[int] = None
    notes: Optional[str] = None


class MOPBundle(BaseModel):
    mop_id: str
    title: str
    cr_id: Optional[str] = None
    target_device: Optional[str] = None
    target_ip: Optional[str] = None
    action_type: Optional[str] = None
    pre_checks: list[MOPStep] = Field(default_factory=list)
    execution_steps: list[MOPStep] = Field(default_factory=list)
    post_checks: list[MOPStep] = Field(default_factory=list)
    rollback_steps: list[MOPStep] = Field(default_factory=list)
    raw_content: Optional[str] = None


class MOPLintResult(BaseModel):
    mop_id: str
    title: str
    is_valid: bool
    error_count: int
    warning_count: int
    info_count: int
    findings: list[LinterFinding] = Field(default_factory=list)
    recommendation: str = Field(
        ...,
        description="AUTO_APPROVAL_RECOMMENDED, REQUIRES_BO_REVIEW, or REJECT_AND_FIX"
    )
    sanitized_commands: dict[int, str] = Field(
        default_factory=dict,
        description="Auto-corrected command versions for steps with typographical errors"
    )


class PairedCommand(BaseModel):
    step_no: int
    phase: str = "EXECUTE"  # PRE_CHECK, EXECUTE, POST_CHECK, ROLLBACK
    node: str = ""
    description: str = ""
    command: str = ""
    expected_output: str = ""
    rollback_command: Optional[str] = None
    rollback_expected: Optional[str] = None
    source_ref: Optional[str] = None
    is_symmetric: bool = True
    execution_seconds: int = 3


class KPICheck(BaseModel):
    metric: str
    target_node: str = ""
    command: str = ""
    threshold: str = ""
    baseline: Optional[str] = None


class CRStandardizeStage(BaseModel):
    stage_no: int
    name: str
    status: str = "SUCCESS"  # SUCCESS, WARNING, FAILED
    duration_ms: float = 0.0
    details: str = ""


class CRStandardizeResponse(BaseModel):
    cr_id: str
    title: str
    stages: list[CRStandardizeStage] = Field(default_factory=list)
    is_valid: bool = True
    error_count: int = 0
    warning_count: int = 0
    rollback_time_minutes: int = 10
    risk_level: str = "MEDIUM"
    domain: str = "IP"
    action: str = "REBOOT"
    target_nodes: list[dict[str, Any]] = Field(default_factory=list)
    paired_commands: list[PairedCommand] = Field(default_factory=list)
    kpi_metrics: list[KPICheck] = Field(default_factory=list)
    standardized_cr: dict[str, Any] = Field(default_factory=dict)
    lint_findings: list[LinterFinding] = Field(default_factory=list)
    recommendation: str = "REQUIRES_BO_REVIEW"
