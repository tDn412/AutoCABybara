from __future__ import annotations

from datetime import date, datetime, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ChangeAction(str, Enum):
    REBOOT = "REBOOT"
    SHUTDOWN = "SHUTDOWN"
    PATCH = "PATCH"
    DRAIN = "DRAIN"
    RESTART = "RESTART"
    STOP = "STOP"
    RESIZE = "RESIZE"
    MIGRATE = "MIGRATE"
    REMOVE = "REMOVE"
    REPLACE = "REPLACE"
    ROLLING_DEPLOY = "ROLLING_DEPLOY"
    SCALE_UP = "SCALE_UP"
    SCALE_DOWN = "SCALE_DOWN"
    BLUE_GREEN_SWITCH = "BLUE_GREEN_SWITCH"
    FAILOVER = "FAILOVER"
    PARAMETER_CHANGE = "PARAMETER_CHANGE"
    SCHEMA_MIGRATION = "SCHEMA_MIGRATION"
    RESTART_NODE = "RESTART_NODE"
    SCALE = "SCALE"
    FLUSH = "FLUSH"
    RESTART_BROKER = "RESTART_BROKER"
    PATCH_BROKER = "PATCH_BROKER"
    SCALE_BROKER = "SCALE_BROKER"
    TOPIC_CONFIG_CHANGE = "TOPIC_CONFIG_CHANGE"
    REGISTER = "REGISTER"
    DEREGISTER = "DEREGISTER"
    CHANGE_WEIGHT = "CHANGE_WEIGHT"
    UPDATE_LISTENER = "UPDATE_LISTENER"
    UPDATE_HEALTH_CHECK = "UPDATE_HEALTH_CHECK"
    ADD_ROUTE = "ADD_ROUTE"
    REPLACE_ROUTE = "REPLACE_ROUTE"
    DELETE_ROUTE = "DELETE_ROUTE"
    ADD_RULE = "ADD_RULE"
    REMOVE_RULE = "REMOVE_RULE"
    REPLACE_POLICY = "REPLACE_POLICY"
    UPDATE_RECORD = "UPDATE_RECORD"
    ATTACH = "ATTACH"
    DETACH = "DETACH"
    UPDATE_POLICY = "UPDATE_POLICY"
    ROTATE = "ROTATE"
    REVOKE = "REVOKE"
    EXPIRE = "EXPIRE"
    UPDATE_CONFIG = "UPDATE_CONFIG"
    ENABLE = "ENABLE"
    DISABLE = "DISABLE"
    CHANGE_PERCENTAGE = "CHANGE_PERCENTAGE"


class TargetType(str, Enum):
    HOST = "HOST"
    VM = "VM"
    SERVICE_INSTANCE = "SERVICE_INSTANCE"
    SERVICE = "SERVICE"
    DATABASE = "DATABASE"
    DATABASE_SCHEMA = "DATABASE_SCHEMA"
    CACHE = "CACHE"
    MESSAGE_QUEUE = "MESSAGE_QUEUE"
    LOAD_BALANCER_TARGET = "LOAD_BALANCER_TARGET"
    LOAD_BALANCER_LISTENER = "LOAD_BALANCER_LISTENER"
    ROUTE_TABLE = "ROUTE_TABLE"
    FIREWALL_POLICY = "FIREWALL_POLICY"
    DNS_RECORD = "DNS_RECORD"
    IAM_POLICY = "IAM_POLICY"
    SECRET = "SECRET"
    CONFIG = "CONFIG"
    FEATURE_FLAG = "FEATURE_FLAG"
    STORAGE_PORT = "STORAGE_PORT"
    FC_SWITCH = "FC_SWITCH"
    STORAGE_ARRAY = "STORAGE_ARRAY"
    LUN = "LUN"


class ChangePriority(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    EMERGENCY = "EMERGENCY"


class ChangeStatus(str, Enum):
    DRAFT = "DRAFT"
    SUBMITTED = "SUBMITTED"
    PENDING = "PENDING"
    SCHEDULED = "SCHEDULED"
    APPROVED = "APPROVED"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


class ApprovalStatus(str, Enum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


class RiskLevel(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class ImpactState(str, Enum):
    HEALTHY = "HEALTHY"
    UNAFFECTED = "UNAFFECTED"
    POTENTIAL = "POTENTIAL"
    AT_RISK = "AT_RISK"
    DEGRADED = "DEGRADED"
    UNAVAILABLE = "UNAVAILABLE"
    UNKNOWN = "UNKNOWN"


class AnalysisStatus(str, Enum):
    COMPLETE = "COMPLETE"
    PARTIAL = "PARTIAL"
    UNSUPPORTED = "UNSUPPORTED"


class CapabilityStatus(str, Enum):
    SUPPORTED = "SUPPORTED"
    PARTIAL = "PARTIAL"
    PLANNED = "PLANNED"


class EffectType(str, Enum):
    AVAILABILITY_LOSS = "AVAILABILITY_LOSS"
    CAPACITY_CHANGE = "CAPACITY_CHANGE"
    CONNECTIVITY_CHANGE = "CONNECTIVITY_CHANGE"
    LEADER_TRANSITION = "LEADER_TRANSITION"
    VERSION_TRANSITION = "VERSION_TRANSITION"
    AUTHORIZATION_CHANGE = "AUTHORIZATION_CHANGE"
    STATE_CHANGE = "STATE_CHANGE"
    RECOVERY_CONSTRAINT = "RECOVERY_CONSTRAINT"


class ChangeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    id: str = Field(min_length=1)
    action: ChangeAction
    target_type: TargetType
    target_id: str = Field(min_length=1)
    parameters: dict[str, Any] = Field(default_factory=dict)
    start_time: datetime | None = None
    end_time: datetime | None = None
    environment: str = "production"
    requested_by: str | None = None
    owner_team: str | None = None
    priority: ChangePriority = ChangePriority.MEDIUM
    risk_level: RiskLevel = RiskLevel.MEDIUM
    status: ChangeStatus = ChangeStatus.APPROVED
    approval_status: ApprovalStatus = ApprovalStatus.APPROVED
    reason: str | None = None
    rollback_plan: str | None = None
    created_at: datetime | None = None
    correlation_id: str | None = None

    @model_validator(mode="after")
    def validate_window(self) -> "ChangeRequest":
        if self.start_time and self.end_time and self.end_time <= self.start_time:
            raise ValueError("end_time must be later than start_time")
        return self


class CombinedChangeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    crs: list[ChangeRequest] = Field(min_length=1, max_length=20)

    @model_validator(mode="after")
    def unique_ids(self) -> "CombinedChangeRequest":
        ids = [cr.id for cr in self.crs]
        if len(ids) != len(set(ids)):
            raise ValueError("Combined analysis requires unique CR ids")
        return self


class ProductionChangeRequest(ChangeRequest):
    start_time: datetime
    end_time: datetime
    environment: str = Field(min_length=1)
    requested_by: str = Field(min_length=3)
    owner_team: str = Field(min_length=2)
    priority: ChangePriority
    risk_level: RiskLevel
    status: ChangeStatus
    approval_status: ApprovalStatus
    reason: str = Field(min_length=10)
    rollback_plan: str = Field(min_length=10)
    created_at: datetime
    correlation_id: str = Field(min_length=3)


class ProductionCombinedChangeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    crs: list[ProductionChangeRequest] = Field(min_length=1, max_length=20)

    @model_validator(mode="after")
    def unique_ids(self) -> "ProductionCombinedChangeRequest":
        ids = [cr.id for cr in self.crs]
        if len(ids) != len(set(ids)):
            raise ValueError("Combined analysis requires unique CR ids")
        return self


class InitialEffect(BaseModel):
    entity_id: str
    state: ImpactState
    reason: str
    cr_id: str
    effect_type: EffectType = EffectType.AVAILABILITY_LOSS
    details: dict[str, Any] = Field(default_factory=dict)


class ChangeEffectSet(BaseModel):
    effects: list[InitialEffect] = Field(min_length=1)
    analysis_status: AnalysisStatus = AnalysisStatus.COMPLETE
    missing_inputs: list[str] = Field(default_factory=list)
    unsupported_assumptions: list[str] = Field(default_factory=list)
    recovery_seconds: int = Field(default=0, ge=0)


class ValidationIssue(BaseModel):
    field: str
    code: str
    message: str


class ChangeValidationResult(BaseModel):
    valid: bool
    action: ChangeAction
    target_type: TargetType
    capability_status: CapabilityStatus
    issues: list[ValidationIssue] = Field(default_factory=list)
    normalized_parameters: dict[str, Any] = Field(default_factory=dict)


class ChangeTypeCapability(BaseModel):
    action: ChangeAction
    target_types: list[TargetType]
    status: CapabilityStatus
    effect_types: list[EffectType]
    required_parameters: dict[str, str] = Field(default_factory=dict)
    optional_parameters: dict[str, Any] = Field(default_factory=dict)
    rollback_required: bool = False
    description: str


class Evidence(BaseModel):
    rule: str
    from_entity: str | None = None
    to_entity: str
    relationship: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)


class ImpactStep(BaseModel):
    sequence: int = Field(ge=0)
    phase: str
    cr_id: str | None = None
    rule_id: str
    from_entity: str | None = None
    to_entity: str
    state: ImpactState
    offset_seconds: int = Field(default=0, ge=0)
    reason: str
    stop_condition: str | None = None


class AffectedEntity(BaseModel):
    id: str
    name: str
    type: str
    impact: ImpactState
    reason: str
    path: list[str]
    evidence: list[Evidence]
    source: str | None = None
    criticality: str | None = None


class ImpactResult(BaseModel):
    analysis_id: str
    cr_ids: list[str]
    affected_entities: list[AffectedEntity]
    analysis_status: AnalysisStatus = AnalysisStatus.COMPLETE
    impact_state: ImpactState = ImpactState.HEALTHY
    missing_inputs: list[str] = Field(default_factory=list)
    unsupported_assumptions: list[str] = Field(default_factory=list)
    effects: list[InitialEffect] = Field(default_factory=list)
    steps: list[ImpactStep] = Field(default_factory=list)
    topology_version: str = "unknown"
    adapter_version: str = "core-1.0"
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    engine_version: str = "0.3.0"
    rule_set_version: str = "2026-08-28.1"


class AnalysisSummary(BaseModel):
    analysis_id: str
    created_at: datetime
    cr_ids: list[str]
    affected_count: int
    engine_version: str
    rule_set_version: str
    request_id: str | None = None


class SchedulePreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    crs: list[ProductionChangeRequest] = Field(min_length=1, max_length=500)
    window_start: datetime
    window_end: datetime
    recovery_buffer_seconds: int = Field(default=900, ge=0, le=86400)

    @model_validator(mode="after")
    def validate_window(self) -> "SchedulePreviewRequest":
        if self.window_end <= self.window_start:
            raise ValueError("window_end must be later than window_start")
        return self


class ConflictEdge(BaseModel):
    cr_id: str
    other_cr_id: str
    hard: bool
    reason: str
    keys: list[str] = Field(default_factory=list)


class ScheduledChange(BaseModel):
    cr_id: str
    scheduled_start: datetime | None = None
    scheduled_end: datetime | None = None
    slot_id: str | None = None
    schedule_state: str
    triage_state: ImpactState
    conflict_cr_ids: list[str] = Field(default_factory=list)
    reason: str


class ScheduleResult(BaseModel):
    window_start: datetime
    window_end: datetime
    recovery_buffer_seconds: int
    entries: list[ScheduledChange]
    conflicts: list[ConflictEdge]
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    algorithm_version: str = "scheduler-0.1"


class BatchRunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    batch_date: date
    include_statuses: list[str] = Field(default_factory=lambda: ["SUBMITTED", "PENDING"])
    dry_run: bool = False
    window_start_hour: int = Field(default=0, ge=0, le=23)
    window_duration_hours: int = Field(default=6, ge=1, le=24)
    recovery_buffer_seconds: int = Field(default=900, ge=0, le=86400)


class BatchRunSummary(BaseModel):
    batch_id: str
    batch_date: date
    status: str
    cr_ids: list[str]
    green_count: int = 0
    yellow_count: int = 0
    red_count: int = 0
    schedule: ScheduleResult | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    replayed: bool = False


class ConflictGroup(BaseModel):
    group_id: str
    title: str
    risk_level: str = "HIGH"
    cr_ids: list[str]
    single_states: dict[str, ImpactState]
    combined_state: ImpactState
    conflict_reasons: list[str]
    shared_entities: list[str] = Field(default_factory=list)
    recommended_action: str = "STAGGER"
    recommended_buffer_minutes: int = 15
    staggered_schedule: dict[str, Any] | None = None


class ReviewQueueItem(BaseModel):
    cr_id: str
    title: str
    action: str
    target_type: str
    target_id: str
    start_time: datetime | None = None
    end_time: datetime | None = None
    priority: str
    risk_level: str
    single_impact: ImpactState
    triage_status: str  # "GREEN", "YELLOW", "RED"
    conflict_group_id: str | None = None
    mop_status: str = "PASS"  # "PASS", "WARNING", "REJECT"
    mop_findings_count: int = 0
    recommendation: str


class ReviewQueueResponse(BaseModel):
    queue_date: date = Field(default_factory=date.today)
    total_count: int
    green_count: int
    yellow_count: int
    red_count: int
    conflict_groups: list[ConflictGroup] = Field(default_factory=list)
    items: list[ReviewQueueItem] = Field(default_factory=list)
    notice: str | None = None


# ==============================================================================
# HYPERSCALE CAPABILITIES: N-1 CONTINGENCY, PRE-FLIGHT TELEMETRY & EVENT SYNC
# ==============================================================================

class ContingencyFailure(BaseModel):
    failed_entity_id: str
    entity_type: str
    failure_type: str = "SPONTANEOUS_FAILURE"  # CABLE_CUT, HARDWARE_FAULT, POWER_LOSS
    description: str


class ContingencyScenario(BaseModel):
    scenario_id: str
    description: str
    spontaneous_failure: ContingencyFailure
    combined_impact_state: ImpactState
    outage_caused: bool
    impacted_services: list[str] = Field(default_factory=list)
    fragility_details: str


class ContingencyAnalysisResult(BaseModel):
    cr_id: str
    target_id: str
    nominal_impact_state: ImpactState
    is_n_minus_one_safe: bool
    fragility_verdict: str  # "N-1 ROBUST", "N-1 FRAGILE"
    vulnerable_scenarios: list[ContingencyScenario] = Field(default_factory=list)
    safe_scenarios_count: int
    total_scenarios_evaluated: int
    mitigation_advice: list[str] = Field(default_factory=list)


class OpticalTelemetryData(BaseModel):
    port_id: str
    rx_power_dbm: float
    tx_power_dbm: float
    temperature_celsius: float
    crc_errors_delta: int = 0
    link_state: str = "UP"


class PreflightCheckResult(BaseModel):
    cr_id: str
    target_id: str
    gate_passed: bool
    decision: str  # "ALLOW_MAINTENANCE", "ABORT_PREFLIGHT_FAILED"
    reasons: list[str] = Field(default_factory=list)
    telemetry_findings: list[dict[str, Any]] = Field(default_factory=list)


class NetBoxWebhookPayload(BaseModel):
    event: str  # "created", "updated", "deleted"
    model: str  # "device", "virtualmachine", "interface", "cable"
    data: dict[str, Any]
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class NetBoxSyncResult(BaseModel):
    event_type: str
    model: str
    entity_id: str
    graph_updated: bool
    action_taken: str
    drift_detected: bool = False
    details: str = ""


class ExplainRiskResponse(BaseModel):
    analysis_id: str
    summary_vi: str
    technical_root_cause_vi: str
    quorum_evaluation_vi: str
    storage_multipath_evaluation_vi: str
    bo_action_recommendation_vi: str
    suggested_rollback_plan_vi: str

