from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field

from app.mop.ocs_models import OCSCabChecklistRequest, OCSCabChecklistResponse


class RiskLevel(str, Enum):
    R1_VERY_HIGH = "R1_VERY_HIGH"  # Level 1: Very high (chaired/approved by the Board of CEOs)
    R2_HIGH = "R2_HIGH"            # Level 2: High (chaired by the Center's Board of Directors)
    R3_MEDIUM = "R3_MEDIUM"        # Level 3: Medium (chaired by the BO room lead/deputy)
    R4_LOW = "R4_LOW"              # Level 4: Low (approved via the standing list)


class DomainType(str, Enum):
    IT_SYSTEMS = "IT_SYSTEMS"                # IT applications & infrastructure (OCS, Billing, Payment...)
    MOBILE_CORE = "MOBILE_CORE"              # Mobile core network (MSC, SGSN, HLR, IMS...)
    IP_BROADBAND = "IP_BROADBAND"            # IP network, fixed broadband (AGG, CT, PE, BRAS, SRT...)
    TRANSMISSION = "TRANSMISSION"            # Transmission network (SDH/DWDM, ROADM, trunk cable, microwave...)
    WIRELESS = "WIRELESS"                    # Wireless network (BTS, Node B, BSC, RNC...)
    ELECTRO_MECHANICAL = "ELECTRO_MECHANICAL"  # Electro-mechanical (station power, generator, air conditioning...)
    TELEVISION = "TELEVISION"                # Television (HE, MSN, OTT, IPTV...)


class CABDecision(str, Enum):
    APPROVED = "APPROVED"                                      # Passed - approved to schedule execution
    REJECTED = "REJECTED"                                      # Failed - the change is rejected
    REQUIRES_ROOM_LEAD = "REQUIRES_ROOM_LEAD"                  # Needs the room lead's approval (BO room lead/deputy)
    REQUIRES_CENTER_DIR = "REQUIRES_CENTER_DIR"                # Needs the Center's Board of Directors to approve
    REQUIRES_DEPUTY_GD = "REQUIRES_DEPUTY_GD"                  # Needs the Corporation's Board of CEOs to approve


class RuleSeverity(str, Enum):
    BLOCKING = "BLOCKING"  # Hard stop violation (cannot be approved)
    WARNING = "WARNING"    # High-risk warning (needs justification or higher-level approval)
    INFO = "INFO"          # Operational note


class TimeWindow(BaseModel):
    """
    The 4 standard time milestones of the CAB regulation:
    T0: when the CR's execution can be scheduled
    T1: when execution of the CR starts
    T2: when the post-check on the MOP is completed
    T3: when the work finishes (including rollback, if any)
    """
    t0_schedulable: datetime = Field(..., description="T0: time the CR's execution can be scheduled")
    t1_execution_start: datetime = Field(..., description="T1: time the CR's execution starts")
    t2_post_check_done: datetime = Field(..., description="T2: time the post-execution check is completed")
    t3_work_end: datetime = Field(..., description="T3: time the work ends (including test & rollback)")


class CoreSafeguards(BaseModel):
    """
    Core evaluation items shared by all CRs (Appendix II, items 9-13).
    """
    # Item 9: contingency (UCTT) plan & LLD design
    uses_uctt_resources: bool = Field(False, description="Does the change use contingency (UCTT) resources?")
    has_wo_for_central_station: bool = Field(False, description="Is there a work order for the central station (if UCTT resources are used)?")
    changes_dba_uctt_plan: bool = Field(False, description="Does it change the DBA's contingency (UCTT) plan?")

    changes_device_location: bool = Field(False, description="Does it change the device's installation location?")
    changes_ip_addressing: bool = Field(False, description="Does it add/remove connecting IP addresses?")
    changes_rack_info: bool = Field(False, description="Does an upgrade/downgrade change the rack information?")

    # Item 10: system sizing
    changes_sizing: bool = Field(False, description="Does it change sizing (configuration, node, cluster)?")
    has_signed_planning_doc: bool = Field(False, description="Is there a signed-off planning document between the dev unit and TTKTTC - VTNet?")

    # Item 11: OpenStack cloud infrastructure
    openstack_impacts: List[str] = Field(
        default_factory=list,
        description="List of OpenStack impacts: Controller, Database, Network, cluster expansion, new install"
    )

    # Item 12: CRs that must succeed
    is_mandatory_success_cr: bool = Field(False, description="Is this a CR that must succeed (incident handling, directive...)")
    ecab_contact_assigned: Optional[str] = Field(None, description="BO ECAB on-call contact for support if an error occurs")


class RuleViolation(BaseModel):
    rule_id: str = Field(..., description="Violated rule code (e.g. RULE-TIME-CORE-HIGH)")
    severity: RuleSeverity = Field(..., description="Severity of the violation")
    message: str = Field(..., description="Message explaining the violation")
    evidence: str = Field(..., description="Evidence / specific figures behind the violation")
    regulatory_ref: str = Field(..., description="Referenced clause in Decision 1703/QD-VTNet")


class CREvaluationRequest(BaseModel):
    """
    Full CR evaluation request under Decision 1703/QD-VTNet.
    """
    cr_id: str = Field(..., description="Change request (CR) code")
    title: str = Field(..., description="Change title")
    domain: DomainType = Field(..., description="Business domain")
    target_nodes: List[str] = Field(..., description="Network nodes/devices affected")
    target_region: Optional[str] = Field(None, description="Geographic region / province / serving area")
    risk_level: RiskLevel = Field(..., description="CR's self-declared risk level (Level 1-4)")
    time_window: TimeWindow = Field(..., description="T0-T3 time progression")
    core_safeguards: CoreSafeguards = Field(default_factory=CoreSafeguards, description="Core checks, items 9-13")

    # Additional metadata for deeper rule checks
    is_first_node_or_pilot: bool = Field(False, description="First-time / trial / pilot change")
    has_lab_verification: bool = Field(False, description="Confirmed successful LAB testing")
    is_isolated_no_load: bool = Field(False, description="Node is fully isolated, carrying no load")
    is_active_standby_pair: bool = Field(False, description="Change affects an Active/Standby redundant pair")
    simultaneous_active_standby: bool = Field(False, description="Does it affect both the Active and Standby nodes at once?")
    switchover_tested: bool = Field(False, description="Has a switchover test confirmed the redundancy works?")

    affected_subscribers: int = Field(0, description="Estimated number of subscribers affected")
    is_core_rehearsal: bool = Field(False, description="Core network rehearsal/drill")
    is_billing_cutover_service: bool = Field(False, description="CR belongs to a cutover-blocked system: AAA, BRAS, Payment, Bankplus")

    concurrent_nodes_in_region: int = Field(1, description="Number of same-type nodes changed concurrently in the region tonight")
    total_nodes_in_region: int = Field(10, description="Total number of same-type nodes in the region")

    rollback_duration_minutes: int = Field(0, description="Estimated rollback duration (minutes)")
    domain_specific_data: Dict[str, Any] = Field(default_factory=dict, description="Detailed domain-specific checklist data")
    ocs_checklist: Optional[OCSCabChecklistRequest] = Field(
        None, description="Item 6.1 deep checklist: new OCS rollout (case 1 rating / case 2 traffic migration)"
    )


class CREvaluationResult(BaseModel):
    """
    Result of a CR evaluation by the Deterministic CAB Engine.
    """
    cr_id: str
    decision: CABDecision
    is_blocked: bool
    approval_level_required: str
    violations: List[RuleViolation] = Field(default_factory=list)
    passed_rules: List[str] = Field(default_factory=list)
    recommendations: List[str] = Field(default_factory=list)
    ocs_checklist_response: Optional[OCSCabChecklistResponse] = Field(
        None, description="Detailed evaluation result of the item 6.1 OCS checklist"
    )
    cab_minutes_text: Optional[str] = Field(
        None, description="Auto-generated, standardized CAB meeting minutes excerpt"
    )
    timestamp: datetime = Field(default_factory=datetime.now)
