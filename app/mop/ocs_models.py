from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field

from app.text import msg

# Eager, not default_factory: a plain default also shows up in the OpenAPI schema.
_SUBSYSTEM_DEFAULT = msg("mop.ocs_models.subsystem_label")


class OCSScenarioType(str, Enum):
    TH1_RATING_CONFIG = "TH1_RATING_CONFIG"          # TH1: Rating configuration declaration
    TH2_TRAFFIC_MIGRATION = "TH2_TRAFFIC_MIGRATION"  # TH2: Traffic offload / cutover


class ServiceCoverageStatus(str, Enum):
    ASSURED = "DAM_BAO"              # Assured
    NOT_ASSURED = "KHONG_DAM_BAO"    # Not assured


class CABConclusion(str, Enum):
    APPROVED = "APPROVED"                                      # Pass - Ready to execute
    REQUIRES_ROOM_LEAD_APPROVAL = "REQUIRES_ROOM_LEAD_APPROVAL"# Technically passed - Awaiting room lead approval
    REJECTED = "REJECTED"                                      # Fail - Change rejected


class AuditStatus(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    WARNING = "WARNING"


class TimeWindowModel(BaseModel):
    t0_schedulable: datetime = Field(..., description="T0: Time the CR change can be scheduled")
    t1_execution_start: datetime = Field(..., description="T1: Time the CR change starts")
    t2_post_check_done: datetime = Field(..., description="T2: Post-change check done (post-check sheet on the MOP finished)")
    t3_work_end: datetime = Field(..., description="T3: Work end time (test and rollback, if any, completed)")


class RatingConfigChecklist(BaseModel):
    affects_other_packages: bool = Field(..., description="Do the changed objects affect other packages?")
    shared_objects: list[str] = Field(default_factory=list, description="List of shared objects, if any")
    logic_meets_requirement: bool = Field(..., description="Does the declared logic meet the requirement?")
    business_test_notified: bool = Field(..., description="Was the business test team notified of the changed package?")
    followed_guideline: bool = Field(..., description="If a guideline exists, was it followed correctly?")
    rollback_ready_under_10min: bool = Field(..., description="Is the rollback plan complete and doable within 10 minutes?")
    rollback_duration_minutes: int = Field(default=8, description="Estimated rollback duration (minutes)")


class TrafficMigrationChecklist(BaseModel):
    has_rollback_plan: bool = Field(..., description="Is there a rollback plan?")
    is_piloted: bool = Field(..., description="Has it been piloted?")
    tested_on_testbed: bool = Field(..., description="Was it tested on a testbed?")
    testbed_report_url: Optional[str] = Field(None, description="Testbed test report")
    has_cross_system_runbook: bool = Field(..., description="Is there a runbook coordinating the systems and CRs involved?")
    cross_system_cr_ids: list[str] = Field(default_factory=list, description="List of coordinating CRs (DRA, BSS, CRM)")
    service_impact_prevented: bool = Field(..., description="Does the plan ensure no service impact?")
    room_lead_cab_approved: bool = Field(..., description="CAB with the room lead")


class QualityEvidenceChecklist(BaseModel):
    has_error_code_baseline: bool = Field(..., description="Is there an error-code fluctuation checklist?")
    diameter_baseline_error_rate: Optional[float] = Field(None, description="Diameter error-code rate before the change (%)")
    service_impact_identified: bool = Field(..., description="Was it determined whether the change affects service?")
    service_impact_detail: Optional[str] = Field(None, description="Service impact detail, if any")
    sizing_capacity_affected: bool = Field(..., description="Does the change affect design or sizing?")
    sizing_proven_by_test: bool = Field(..., description="Must be proven with a specific measurement/test result")
    sizing_evidence_summary: Optional[str] = Field(None, description="Sizing evidence summary (TPS, response time, CPU)")
    ops_kpi_monitoring_assured: bool = Field(..., description="Does it affect service, monitoring, KPI, or error-handling guides? A mitigation plan is required")
    test_scenario_coverage: ServiceCoverageStatus = Field(..., description="Test scenario covers enough services per the testcase appendix")


class OCSCabChecklistRequest(BaseModel):
    cr_id: str
    title: str
    subsystem: str = _SUBSYSTEM_DEFAULT
    scenario: OCSScenarioType
    time_window: TimeWindowModel
    rating_checklist: Optional[RatingConfigChecklist] = None
    migration_checklist: Optional[TrafficMigrationChecklist] = None
    quality_checklist: QualityEvidenceChecklist


class AuditFinding(BaseModel):
    item: str
    status: AuditStatus
    message: str
    evidence: Optional[str] = None


class OCSCabChecklistResponse(BaseModel):
    cr_id: str
    title: str
    subsystem: str
    scenario: OCSScenarioType
    conclusion: CABConclusion
    conclusion_label: str
    can_execute: bool
    summary_reason: str
    delta_window_minutes: int
    delta_exec_minutes: int
    delta_rollback_minutes: int
    audit_findings: list[AuditFinding] = Field(default_factory=list)
    cab_minutes_text: str
