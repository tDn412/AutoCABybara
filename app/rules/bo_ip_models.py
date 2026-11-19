from __future__ import annotations

import re
from datetime import datetime, timedelta
from enum import Enum
from typing import List, Optional, Any
from pydantic import BaseModel, Field, field_validator

from app.rules.cab_models import (
    CREvaluationRequest,
    DomainType,
    RiskLevel,
    TimeWindow,
    CoreSafeguards,
)
from app.text import msg, term

_EXECUTOR_ROLE_DEFAULT = msg("role.executor_default")


class StepActionType(str, Enum):
    CHECK = "CHECK"             # generic show/display check command
    PRE_CHECK = "PRE_CHECK"     # show/display check before the change
    POST_CHECK = "POST_CHECK"   # check confirming the change afterwards
    CONFIG = "CONFIG"           # configuration/parameter change command
    ISOLATION = "ISOLATION"     # shutdown port/uplink command to isolate
    RESTORE = "RESTORE"         # no-shutdown command restoring the link
    REBOOT = "REBOOT"           # reload/reboot command for node or card
    OTHER = "OTHER"


class CommandStep(BaseModel):
    step_index: int = Field(..., description="Step number")
    node_ip_or_name: str = Field("N/A", description="IP or device name affected")
    action_desc: str = Field(default="", description="Description of the step's action")
    action_type: StepActionType = Field(StepActionType.CONFIG, description="Action category")
    command: str = Field(default="", description="CLI command run on the device")
    rollback_command: Optional[str] = Field(None, description="Matching 1:1 rollback command")
    is_isolation: bool = Field(False, description="True if this step isolates an uplink/shifts load")
    has_unfilled_placeholder: bool = Field(False, description="True if the command still has an unfilled placeholder like <...>, x.x.x.x")
    unfilled_placeholders: List[str] = Field(default_factory=list, description="List of unfilled placeholder variables")

    @field_validator("action_type", mode="before")
    @classmethod
    def normalize_action_type(cls, v: Any) -> StepActionType:
        if isinstance(v, StepActionType):
            return v
        if not v:
            return StepActionType.CONFIG
        v_str = str(v).strip().upper()
        if v_str in ["PRE", "PRECHECK", "PRE-CHECK", "PRE_CHECK", "BEFORE"]:
            return StepActionType.PRE_CHECK
        if v_str in ["POST", "POSTCHECK", "POST-CHECK", "POST_CHECK", "AFTER"]:
            return StepActionType.POST_CHECK
        if v_str in ["CHECK", "VERIFY", "SHOW", "DISPLAY"]:
            return StepActionType.CHECK
        if v_str in ["ISOLATION", "SHUTDOWN", "ISOLATE"]:
            return StepActionType.ISOLATION
        if v_str in ["RESTORE", "NOSHUTDOWN", "NO_SHUTDOWN", "UNSHUT"]:
            return StepActionType.RESTORE
        if v_str in ["REBOOT", "RELOAD", "RESTART"]:
            return StepActionType.REBOOT
        if v_str in ["CONFIG", "CONFIGURE", "CFG", "SET"]:
            return StepActionType.CONFIG
        try:
            return StepActionType(v_str)
        except ValueError:
            return StepActionType.OTHER


class AffectedNodeInfo(BaseModel):
    stt: Optional[int] = None
    node_name: str = Field(..., description="Network node name (hostname)")
    ip_address: Optional[str] = Field(None, description="Node management IP address")
    region: str = Field("KV1", description="Service region: KV1, KV2, KV3, VNM")
    related_node: Optional[str] = None


class ChangeExecutorInfo(BaseModel):
    stt: Optional[int] = None
    full_name: str = Field(..., description="Full name of the staff member")
    specialty: Optional[str] = Field(None, description="Specialty")
    unit: Optional[str] = Field(None, description="Work unit")
    role: str = Field(_EXECUTOR_ROLE_DEFAULT, description="Role: Executor, Supervisor, Support, Test")
    contact: Optional[str] = None


class MaterialInfo(BaseModel):
    device_name: str = Field(..., description="Device / module / card name")
    vendor: Optional[str] = None
    quantity: Optional[str] = None
    purpose: Optional[str] = None


class BOIPNormalizedCR(BaseModel):
    """
    Intermediate normalized schema for a BO IP domain Change Request (CR).
    Hardened against 12 edge cases:
      - Handles unmerged cells, drops broken Excel formulas.
      - Guards against hallucinated approver names (approver_lead is Optional,
        hallucination is forbidden).
      - Detects missing pre-check/post-check steps and unfilled placeholders.
      - Extracts the real execution time window to evaluate the gold window.
    """
    mop_name: str = Field(..., description="Standard MOP name: VNM.BO.<DOMAIN>.<DEVICE>.<VENDOR>.<ACTION>")
    domain: Optional[str] = Field(None, description="Domain: DCN, INTRANET, IPBN, METRO, IP")
    device_role: Optional[str] = Field(None, description="Device role: SW, FW, LB, PE, GW, CORE")
    vendor: Optional[str] = Field(None, description="Vendor: CISCO, JUNIPER, HUAWEI, F5, FORTINET")
    action_type: Optional[str] = Field(None, description="Action category: REBOOT, ROUTING, ACL, SWAP...")

    # Business semantics normalized by the LLM
    has_service_impact: bool = Field(False, description="Whether there is service impact/disruption")
    service_impact_detail: str = Field("", description="Detailed description of the service impact")
    approver_lead: Optional[str] = Field(None, description="Username of the approving room lead (None if the document has none)")
    cross_check_person: Optional[str] = Field(None, description="Staff member who cross-checks at the unit")
    test_case_summary: Optional[str] = Field(None, description="Summary of the acceptance test case")
    kpi_summary: Optional[str] = Field(None, description="KPI indicators to check")

    # Safety assessment for sensitive actions
    has_reboot: bool = Field(False, description="Whether the CR reboots a network node or card")
    has_isolation_before_reboot: bool = Field(False, description="Whether there is a shutdown/isolation step before the reboot")

    # Pre-check / post-check process and template completeness
    has_pre_check: bool = Field(False, description="Has a pre-check command (show/display healthcheck) before the config change")
    has_post_check: bool = Field(False, description="Has a post-check command confirming the change")
    has_unfilled_placeholders: bool = Field(False, description="True if a placeholder variable like <IP_GATEWAY>, x.x.x.x is still unfilled")
    unfilled_placeholders_list: List[str] = Field(default_factory=list, description="List of unfilled placeholders")

    # Actual execution time window
    planned_start_time: Optional[str] = Field(None, description="Planned start time (e.g. '00:00:00')")
    planned_end_time: Optional[str] = Field(None, description="Planned end time (e.g. '04:30:00')")
    actual_duration_minutes: Optional[int] = Field(None, description="Planned execution duration in minutes")

    # List of CLI command steps (from the LLM)
    execute_steps: List[CommandStep] = Field(default_factory=list, description="List of execution and rollback steps")

    # Data extracted from the MOP's management/logistics sheets (by Python)
    affected_nodes: List[AffectedNodeInfo] = Field(default_factory=list, description="List of network nodes affected")
    executors: List[ChangeExecutorInfo] = Field(default_factory=list, description="List of staff performing the change")
    tools: List[str] = Field(default_factory=list, description="Tools used: GatePro, IPMS...")
    materials: List[MaterialInfo] = Field(default_factory=list, description="Spare materials used for the change")
    kpi_thresholds: List[str] = Field(default_factory=list, description="Network KPI thresholds to evaluate")

    # Source file paths
    raw_mop_path: Optional[str] = Field(None, description="Path to the MOP Excel file")
    raw_guide_path: Optional[str] = Field(None, description="Path to the GUIDE Word file")

    def to_cr_evaluation_request(
        self,
        cr_id: Optional[str] = None,
        target_region: Optional[str] = None,
        t1_start_hour: Optional[int] = None,
        t1_start_minute: Optional[int] = None,
        duration_minutes: Optional[int] = None,
    ) -> CREvaluationRequest:
        """
        Convert a normalized BO IP object into a CREvaluationRequest for
        CABDeterministicEngine to evaluate under Decision 1703. Uses the real
        execution time extracted from the document instead of defaults.
        """
        now = datetime.now()

        # 1. Determine the actual start time (T1)
        start_h = t1_start_hour if t1_start_hour is not None else 0
        start_m = t1_start_minute if t1_start_minute is not None else 0
        if self.planned_start_time:
            time_match = re.search(r"(\d{1,2})[:h](\d{2})", self.planned_start_time)
            if time_match:
                start_h = int(time_match.group(1))
                start_m = int(time_match.group(2))

        t1_execution_start = now.replace(hour=start_h, minute=start_m, second=0, microsecond=0)
        t0_schedulable = t1_execution_start - timedelta(hours=6)

        # 2. Determine the actual end time (T3)
        if self.planned_end_time:
            end_match = re.search(r"(\d{1,2})[:h](\d{2})", self.planned_end_time)
            if end_match:
                end_h = int(end_match.group(1))
                end_m = int(end_match.group(2))
                t3_work_end = now.replace(hour=end_h, minute=end_m, second=0, microsecond=0)
                # Handle a change that spans past midnight into the next day
                if t3_work_end < t1_execution_start:
                    t3_work_end += timedelta(days=1)
                dur = int((t3_work_end - t1_execution_start).total_seconds() / 60)
            else:
                dur = duration_minutes or self.actual_duration_minutes or 60
                t3_work_end = t1_execution_start + timedelta(minutes=dur)
        else:
            dur = duration_minutes or self.actual_duration_minutes or 60
            t3_work_end = t1_execution_start + timedelta(minutes=dur)

        t2_post_check_done = max(t1_execution_start, t3_work_end - timedelta(minutes=15))

        # 3. Default risk level assessment
        if self.has_unfilled_placeholders or not self.has_pre_check:
            # High technical risk: incomplete template or missing pre-check
            risk_level = RiskLevel.R1_VERY_HIGH
        elif self.has_service_impact or (self.has_reboot and not self.has_isolation_before_reboot):
            risk_level = RiskLevel.R2_HIGH
        else:
            risk_level = RiskLevel.R3_MEDIUM

        # 4. Pull target nodes and region from affected_nodes
        region = target_region or "KV1"
        nodes: List[str] = []
        if self.affected_nodes:
            nodes = [n.node_name for n in self.affected_nodes]
            if not target_region and self.affected_nodes[0].region:
                region = self.affected_nodes[0].region
        else:
            found_nodes = set()
            general_label = term("label.executor_general")
            for s in self.execute_steps:
                if s.node_ip_or_name and s.node_ip_or_name not in [general_label, "N/A"]:
                    found_nodes.add(s.node_ip_or_name)
            nodes = list(found_nodes) or ["BO_IP_NODE_TARGET"]

        return CREvaluationRequest(
            cr_id=cr_id or f"CR_AUTO_{self.mop_name.replace(' ', '_')[:30]}",
            title=f"[BO IP] {self.mop_name}",
            domain=DomainType.IP_BROADBAND,
            target_nodes=nodes,
            target_region=region,
            risk_level=risk_level,
            time_window=TimeWindow(
                t0_schedulable=t0_schedulable,
                t1_execution_start=t1_execution_start,
                t2_post_check_done=t2_post_check_done,
                t3_work_end=t3_work_end,
            ),
            core_safeguards=CoreSafeguards(
                is_mandatory_success_cr=False,
                changes_ip_addressing=False,
                changes_device_location=False,
            ),
            is_isolated_no_load=self.has_isolation_before_reboot if self.has_reboot else True,
            is_billing_cutover_service=False,
            rollback_duration_minutes=15,
        )
