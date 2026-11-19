from __future__ import annotations

import calendar
from datetime import datetime
from typing import List, Tuple, Optional
from app.mop.ocs_models import AuditStatus, OCSScenarioType, OCSCabChecklistResponse
from app.mop.ocs_evaluator import OCSCabEvaluator
from app.rules.cab_models import (
    CREvaluationRequest,
    CREvaluationResult,
    CABDecision,
    DomainType,
    RiskLevel,
    RuleSeverity,
    RuleViolation,
    TimeWindow,
)
from app.text import msg, term


class DeterministicCABEngine:
    """
    Automated network change evaluation system (Deterministic CAB Engine).
    Follows 100% of the clauses and business rules of Decision No.
    1703/QD-VTNet (2026-06-30).
    """

    BLACKOUT_DAYS = {10, 15, 20, 21, 25, 28}

    @classmethod
    def evaluate(cls, req: CREvaluationRequest) -> CREvaluationResult:
        violations: List[RuleViolation] = []
        passed_rules: List[str] = []
        recommendations: List[str] = []

        # 1. Check the basic time progression (T0 <= T1 < T2 < T3)
        cls._verify_time_sequence(req.time_window, violations, passed_rules)

        # 2. Check daytime change restrictions (curfew window 05:00 - 23:00)
        cls._check_daytime_restrictions(req, violations, passed_rules, recommendations)

        # 3. Check per-domain curfew/deadline windows
        cls._check_domain_time_windows(req, violations, passed_rules, recommendations)

        # 4. Check billing blackout dates
        cls._check_billing_blackout_dates(req, violations, passed_rules, recommendations)

        # 5. Check region/concurrency ratio rules (< 10%)
        cls._check_concurrency_and_blast_radius(req, violations, passed_rules)

        # 6. Check Active/Standby redundant pair rules (1 node & switchover)
        cls._check_active_standby_rules(req, violations, passed_rules)

        # 7. Check first-time trial rules & risk level classification
        cls._check_first_node_and_scale(req, violations, passed_rules)

        # 8. Check rollback time SLA
        cls._check_rollback_sla(req, violations, passed_rules)

        # 9. Check core safeguards, items 9-13 (UCTT, sizing, OpenStack, ECAB)
        cls._check_core_safeguards(req, violations, passed_rules, recommendations)

        # 10. Check the item 6.1 checklist in depth (new OCS rollout - case 1 rating & case 2 traffic migration)
        ocs_res, cab_minutes = cls._evaluate_ocs_checklist_6_1(
            req, violations, passed_rules, recommendations
        )

        # 11. Determine the conclusion and required approval level (Appendix IV & Article 5.2)
        is_blocked = any(v.severity == RuleSeverity.BLOCKING for v in violations)
        decision, approval_level = cls._determine_decision_and_level(req, is_blocked, ocs_res)

        if not cab_minutes:
            cab_minutes = cls._generate_general_cab_minutes(
                req, decision, approval_level, is_blocked, violations, passed_rules
            )

        return CREvaluationResult(
            cr_id=req.cr_id,
            decision=decision,
            is_blocked=is_blocked,
            approval_level_required=approval_level,
            violations=violations,
            passed_rules=passed_rules,
            recommendations=recommendations,
            ocs_checklist_response=ocs_res,
            cab_minutes_text=cab_minutes,
            timestamp=datetime.now(),
        )

    # --------------------------------------------------------------------------
    # 1. VERIFY THE T0 - T3 TIME PROGRESSION
    # --------------------------------------------------------------------------
    @classmethod
    def _verify_time_sequence(
        cls, tw: TimeWindow, violations: List[RuleViolation], passed: List[str]
    ):
        t0, t1, t2, t3 = (
            tw.t0_schedulable,
            tw.t1_execution_start,
            tw.t2_post_check_done,
            tw.t3_work_end,
        )
        if not (t0 <= t1 < t2 < t3):
            violations.append(
                RuleViolation(
                    rule_id="RULE-TIME-SEQ-01",
                    severity=RuleSeverity.BLOCKING,
                    message=msg("rule.time_seq_01.message"),
                    evidence=f"T0: {t0.strftime('%Y-%m-%d %H:%M')}, T1: {t1.strftime('%H:%M')}, T2: {t2.strftime('%H:%M')}, T3: {t3.strftime('%H:%M')}",
                    regulatory_ref=msg("rule.time_seq_01.ref"),
                )
            )
        else:
            passed.append(msg("rule.time_seq_01.passed"))

    # --------------------------------------------------------------------------
    # 2. CHECK DAYTIME CHANGE RESTRICTIONS
    # --------------------------------------------------------------------------
    @classmethod
    def _check_daytime_restrictions(
        cls,
        req: CREvaluationRequest,
        violations: List[RuleViolation],
        passed: List[str],
        recs: List[str],
    ):
        t1 = req.time_window.t1_execution_start
        is_daytime = 5 <= t1.hour < 23

        # Electro-mechanical changes (station power): MUST be 100% at night, no exceptions
        if req.domain == DomainType.ELECTRO_MECHANICAL:
            if is_daytime:
                violations.append(
                    RuleViolation(
                        rule_id="RULE-ELECTRO-POWER-NIGHT",
                        severity=RuleSeverity.BLOCKING,
                        message=msg("rule.electro_power_night.message"),
                        evidence=msg("rule.electro_power_night.evidence", t1=t1.strftime('%H:%M')),
                        regulatory_ref=msg("rule.electro_power_night.ref"),
                    )
                )
            else:
                passed.append(msg("rule.electro_power_night.passed"))

        # PE Juniper 2G: MUST be at night
        if req.domain == DomainType.IP_BROADBAND and any("PE" in n for n in req.target_nodes):
            if "2G" in req.title and is_daytime:
                violations.append(
                    RuleViolation(
                        rule_id="RULE-IP-PE-JUNIPER-2G",
                        severity=RuleSeverity.BLOCKING,
                        message=msg("rule.ip_pe_juniper_2g.message"),
                        evidence=msg("evidence.t1_start", t1=t1.strftime('%H:%M')),
                        regulatory_ref=msg("rule.ip_pe_juniper_2g.ref"),
                    )
                )

        # General rule: daytime changes are only allowed on devices already isolated (no load)
        if is_daytime:
            if not req.is_isolated_no_load:
                violations.append(
                    RuleViolation(
                        rule_id="RULE-GEN-03",
                        severity=RuleSeverity.BLOCKING,
                        message=msg("rule.gen_03.message"),
                        evidence=msg("rule.gen_03.evidence_fail", t1=t1.strftime('%H:%M')),
                        regulatory_ref=msg("rule.gen_03.ref"),
                    )
                )
            else:
                passed.append(msg("rule.gen_03.passed_isolated"))
                recs.append(msg("rule.gen_03.rec_isolated"))
        else:
            passed.append(msg("rule.gen_03.passed_nighttime", t1=t1.strftime('%H:%M')))

    # --------------------------------------------------------------------------
    # 3. CHECK CURFEW & CUTOFF WINDOWS
    # --------------------------------------------------------------------------
    @classmethod
    def _check_domain_time_windows(
        cls,
        req: CREvaluationRequest,
        violations: List[RuleViolation],
        passed: List[str],
        recs: List[str],
    ):
        t1 = req.time_window.t1_execution_start
        t3 = req.time_window.t3_work_end

        # Core network rehearsal: must happen after 01:00
        if req.domain == DomainType.MOBILE_CORE and req.is_core_rehearsal:
            if t1.hour == 0:
                violations.append(
                    RuleViolation(
                        rule_id="RULE-TIME-CORE-REHEARSAL",
                        severity=RuleSeverity.BLOCKING,
                        message=msg("rule.time_core_rehearsal.message"),
                        evidence=msg("evidence.t1_start", t1=t1.strftime('%H:%M')),
                        regulatory_ref=msg("rule.time_core_rehearsal.ref"),
                    )
                )
            else:
                passed.append(msg("rule.time_core_rehearsal.passed"))

        # High-risk Core maintenance (node restart, DB restart, control card restart): must finish before 01:30
        if req.domain == DomainType.MOBILE_CORE and req.risk_level in (
            RiskLevel.R1_VERY_HIGH,
            RiskLevel.R2_HIGH,
        ):
            if (t3.hour > 1) or (t3.hour == 1 and t3.minute > 30):
                violations.append(
                    RuleViolation(
                        rule_id="RULE-TIME-CORE-HIGH",
                        severity=RuleSeverity.BLOCKING,
                        message=msg("rule.time_core_high.message"),
                        evidence=msg("rule.time_core_high.evidence", t3=t3.strftime('%H:%M')),
                        regulatory_ref=msg("rule.time_core_high.ref"),
                    )
                )
            else:
                passed.append(msg("rule.time_core_high.passed"))

        # Nokia vendor devices (BSC/RNC and above): must finish before 01:00
        if req.domain == DomainType.WIRELESS and any(
            "NOKIA" in n.upper() for n in req.target_nodes
        ):
            if (t3.hour > 1) or (t3.hour == 1 and t3.minute > 0):
                violations.append(
                    RuleViolation(
                        rule_id="RULE-VENDOR-NOKIA-BSC",
                        severity=RuleSeverity.BLOCKING,
                        message=msg("rule.vendor_nokia_bsc.message"),
                        evidence=msg("rule.vendor_nokia_bsc.evidence", t3=t3.strftime('%H:%M')),
                        regulatory_ref=msg("rule.vendor_nokia_bsc.ref"),
                    )
                )

        # OCS system: maintenance must finish before 01:30
        if req.domain == DomainType.IT_SYSTEMS and any("OCS" in n.upper() for n in req.target_nodes):
            if term("keyword.maintenance") in req.title.lower() or "baoduong" in req.title.lower():
                if (t3.hour > 1) or (t3.hour == 1 and t3.minute > 30):
                    violations.append(
                        RuleViolation(
                            rule_id="RULE-TIME-OCS-MAINTENANCE",
                            severity=RuleSeverity.BLOCKING,
                            message=msg("rule.time_ocs_maintenance.message"),
                            evidence=msg("rule.time_ocs_maintenance.evidence", t3=t3.strftime('%H:%M')),
                            regulatory_ref=msg("rule.time_ocs_maintenance.ref"),
                        )
                    )
                else:
                    passed.append(msg("rule.time_ocs_maintenance.passed"))

        # Mission-critical IT systems: must finish before 03:30
        if req.domain == DomainType.IT_SYSTEMS and req.risk_level in (
            RiskLevel.R1_VERY_HIGH,
            RiskLevel.R2_HIGH,
        ):
            if (t3.hour > 3) or (t3.hour == 3 and t3.minute > 30):
                violations.append(
                    RuleViolation(
                        rule_id="RULE-TIME-IT-CRITICAL",
                        severity=RuleSeverity.BLOCKING,
                        message=msg("rule.time_it_critical.message"),
                        evidence=msg("rule.time_it_critical.evidence", t3=t3.strftime('%H:%M')),
                        regulatory_ref=msg("rule.time_it_critical.ref"),
                    )
                )
            else:
                passed.append(msg("rule.time_it_critical.passed"))

        # Television (HE, MSN, OTT): must run within 01:00 - 02:30
        if req.domain == DomainType.TELEVISION:
            if t1.hour == 0 or (t3.hour > 2) or (t3.hour == 2 and t3.minute > 30):
                violations.append(
                    RuleViolation(
                        rule_id="RULE-TIME-TV-REBOOT",
                        severity=RuleSeverity.BLOCKING,
                        message=msg("rule.time_tv_reboot.message"),
                        evidence=msg("rule.time_tv_reboot.evidence", t1=t1.strftime('%H:%M'), t3=t3.strftime('%H:%M')),
                        regulatory_ref=msg("rule.time_tv_reboot.ref"),
                    )
                )
            else:
                passed.append(msg("rule.time_tv_reboot.passed"))

    # --------------------------------------------------------------------------
    # 4. CHECK BILLING BLACKOUT DATES
    # --------------------------------------------------------------------------
    @classmethod
    def _check_billing_blackout_dates(
        cls,
        req: CREvaluationRequest,
        violations: List[RuleViolation],
        passed: List[str],
        recs: List[str],
    ):
        t1 = req.time_window.t1_execution_start
        day = t1.day
        last_day = calendar.monthrange(t1.year, t1.month)[1]
        penultimate_day = last_day - 1

        is_blackout_night = (day in cls.BLACKOUT_DAYS) or (day == penultimate_day)

        if is_blackout_night:
            # Absolute block on AAA, BRAS changes
            if req.domain == DomainType.IP_BROADBAND and any(
                term_ in n.upper() for n in req.target_nodes for term_ in ("AAA", "BRAS")
            ):
                violations.append(
                    RuleViolation(
                        rule_id="RULE-BLACKOUT-BILLING",
                        severity=RuleSeverity.BLOCKING,
                        message=msg("rule.blackout_billing.message"),
                        evidence=msg("rule.blackout_billing.evidence", date=t1.strftime('%Y-%m-%d'), day=day),
                        regulatory_ref=msg("rule.blackout_billing.ref"),
                    )
                )
            # Warning restricting changes to Bankplus, Payment, ProBSS, Toll, DCN
            elif req.is_billing_cutover_service or any(
                term_ in req.title.upper()
                for term_ in ("BANKPLUS", "PAYMENT", "PROBSS", "TOLL", "DCN")
            ):
                violations.append(
                    RuleViolation(
                        rule_id="RULE-BLACKOUT-BILLING-WARNING",
                        severity=RuleSeverity.WARNING,
                        message=msg("rule.blackout_billing_warning.message"),
                        evidence=msg("rule.blackout_billing_warning.evidence", date=t1.strftime('%Y-%m-%d')),
                        regulatory_ref=msg("rule.blackout_billing_warning.ref"),
                    )
                )
            else:
                recs.append(msg("rule.blackout_billing.rec", day=day))
        else:
            passed.append(msg("rule.blackout_billing.passed"))

    # --------------------------------------------------------------------------
    # 5. CHECK THE CONCURRENCY RATIO RULE (< 10%)
    # --------------------------------------------------------------------------
    @classmethod
    def _check_concurrency_and_blast_radius(
        cls, req: CREvaluationRequest, violations: List[RuleViolation], passed: List[str]
    ):
        # Decide applicability before reading the region counts: they are only needed for AGG/CT or BSC/RNC changes.
        scopes = []
        if req.domain == DomainType.IP_BROADBAND and any(
            term_ in n.upper() for n in req.target_nodes for term_ in ("AGG", "CT")
        ):
            scopes.append(("RULE-CONCURRENCY-AGG-CT", msg("rule.concurrency_agg_ct.message_base"),
                           msg("rule.concurrency_agg_ct.ref"), "AGG/CT"))
        if req.domain == DomainType.WIRELESS and any(
            term_ in n.upper() for n in req.target_nodes for term_ in ("BSC", "RNC")
        ):
            scopes.append(("RULE-CONCURRENCY-WIRELESS-BSC", msg("rule.concurrency_wireless_bsc.message_base"),
                           msg("rule.concurrency_wireless_bsc.ref"), "BSC/RNC"))
        if not scopes or req.total_nodes_in_region <= 0:
            return
        ratio = (req.concurrent_nodes_in_region / req.total_nodes_in_region) * 100.0
        for rule_id, message, ref, label in scopes:
            if ratio >= 10.0:
                violations.append(
                    RuleViolation(
                        rule_id=rule_id,
                        severity=RuleSeverity.BLOCKING,
                        message=f"{message} ({ratio:.1f}% >= 10.0%)!",
                        evidence=msg(
                            "rule.concurrency.evidence",
                            concurrent=req.concurrent_nodes_in_region,
                            total=req.total_nodes_in_region,
                            region=req.target_region,
                        ),
                        regulatory_ref=ref,
                    )
                )
            else:
                passed.append(msg("rule.concurrency.passed", rule_id=rule_id, label=label, ratio=ratio))

    # --------------------------------------------------------------------------
    # 6. CHECK ACTIVE / STANDBY REDUNDANT PAIR RULES
    # --------------------------------------------------------------------------
    @classmethod
    def _check_active_standby_rules(
        cls, req: CREvaluationRequest, violations: List[RuleViolation], passed: List[str]
    ):
        if req.is_active_standby_pair:
            # Forbid changing both nodes at once
            if req.simultaneous_active_standby:
                violations.append(
                    RuleViolation(
                        rule_id="RULE-GEN-01-PAIR",
                        severity=RuleSeverity.BLOCKING,
                        message=msg("rule.gen_01_pair.message"),
                        evidence=msg("rule.gen_01_pair.evidence", nodes=req.target_nodes),
                        regulatory_ref=msg("rule.gen_01_pair.ref"),
                    )
                )
            else:
                passed.append(msg("rule.gen_01_pair.passed"))

            # Switchover test is mandatory
            if not req.switchover_tested:
                violations.append(
                    RuleViolation(
                        rule_id="RULE-GEN-01-SWITCHOVER",
                        severity=RuleSeverity.WARNING,
                        message=msg("rule.gen_01_switchover.message"),
                        evidence=msg("rule.gen_01_switchover.evidence"),
                        regulatory_ref=msg("rule.gen_01_switchover.ref"),
                    )
                )
            else:
                passed.append(msg("rule.gen_01_switchover.passed"))

    # --------------------------------------------------------------------------
    # 7. CHECK FIRST-TIME TRIAL & LARGE-SCALE RULES
    # --------------------------------------------------------------------------
    @classmethod
    def _check_first_node_and_scale(
        cls, req: CREvaluationRequest, violations: List[RuleViolation], passed: List[str]
    ):
        # First-time/pilot changes must have a LAB verification record
        if req.is_first_node_or_pilot:
            if not req.has_lab_verification:
                violations.append(
                    RuleViolation(
                        rule_id="RULE-GEN-02",
                        severity=RuleSeverity.BLOCKING,
                        message=msg("rule.gen_02.message"),
                        evidence=msg("rule.gen_02.evidence", cr_id=req.cr_id),
                        regulatory_ref=msg("rule.gen_02.ref"),
                    )
                )
            else:
                passed.append(msg("rule.gen_02.passed"))

        # First-time Core network trials must not affect more than 1 million subscribers, risk level >= 3
        if req.domain == DomainType.MOBILE_CORE and req.is_first_node_or_pilot:
            if req.affected_subscribers > 1_000_000:
                violations.append(
                    RuleViolation(
                        rule_id="RULE-CORE-FIRST-SCALE",
                        severity=RuleSeverity.BLOCKING,
                        message=msg("rule.core_first_scale.message", subs=f"{req.affected_subscribers:,}"),
                        evidence=msg("rule.core_first_scale.evidence", subs=f"{req.affected_subscribers:,}"),
                        regulatory_ref=msg("rule.core_first_scale.ref"),
                    )
                )

        # Core network changes or changes affecting > 1 million subscribers must be risk level >= 3 (R3, R2, R1)
        if req.domain == DomainType.MOBILE_CORE or req.affected_subscribers > 1_000_000:
            if req.risk_level == RiskLevel.R4_LOW:
                violations.append(
                    RuleViolation(
                        rule_id="RULE-SCALE-RISK-LEVEL",
                        severity=RuleSeverity.BLOCKING,
                        message=msg("rule.scale_risk_level.message"),
                        evidence=msg("rule.scale_risk_level.evidence", level=req.risk_level.value),
                        regulatory_ref=msg("rule.scale_risk_level.ref"),
                    )
                )
            else:
                passed.append(msg("rule.scale_risk_level.passed"))

    # --------------------------------------------------------------------------
    # 8. CHECK THE ROLLBACK TIME SLA
    # --------------------------------------------------------------------------
    @classmethod
    def _check_rollback_sla(
        cls, req: CREvaluationRequest, violations: List[RuleViolation], passed: List[str]
    ):
        # OCS Rating & pricing policy: rollback <= 10 minutes
        if req.domain == DomainType.IT_SYSTEMS and any(
            t in req.title.upper() for t in ("RATING", term("keyword.pricing_policy"), "GOI CUOC")
        ):
            if req.rollback_duration_minutes > 10:
                violations.append(
                    RuleViolation(
                        rule_id="RULE-ROLLBACK-OCS-RATING",
                        severity=RuleSeverity.BLOCKING,
                        message=msg("rule.rollback_ocs_rating.message", minutes=req.rollback_duration_minutes),
                        evidence=msg("rule.rollback_ocs_rating.evidence", minutes=req.rollback_duration_minutes),
                        regulatory_ref=msg("rule.rollback_ocs_rating.ref"),
                    )
                )
            else:
                passed.append(msg("rule.rollback_ocs_rating.passed"))

        # Bankplus, VTPay: rollback <= 30 minutes
        if req.domain == DomainType.IT_SYSTEMS and any(
            t in req.title.upper() for t in ("BANKPLUS", "VTPAY")
        ):
            if req.rollback_duration_minutes > 30:
                violations.append(
                    RuleViolation(
                        rule_id="RULE-ROLLBACK-BANKPLUS",
                        severity=RuleSeverity.BLOCKING,
                        message=msg("rule.rollback_bankplus.message", minutes=req.rollback_duration_minutes),
                        evidence=msg("rule.rollback_bankplus.evidence", minutes=req.rollback_duration_minutes),
                        regulatory_ref=msg("rule.rollback_bankplus.ref"),
                    )
                )
            else:
                passed.append(msg("rule.rollback_bankplus.passed"))

    # --------------------------------------------------------------------------
    # 9. CHECK CORE SAFEGUARDS, ITEMS 9-13 (UCTT, SIZING, OPENSTACK, ECAB)
    # --------------------------------------------------------------------------
    @classmethod
    def _check_core_safeguards(
        cls,
        req: CREvaluationRequest,
        violations: List[RuleViolation],
        passed: List[str],
        recs: List[str],
    ):
        cs = req.core_safeguards

        # Item 9: UCTT contingency resources require a work order for the central station
        if cs.uses_uctt_resources and not cs.has_wo_for_central_station:
            violations.append(
                RuleViolation(
                    rule_id="RULE-CORE-UCTT-WO",
                    severity=RuleSeverity.BLOCKING,
                    message=msg("rule.core_uctt_wo.message"),
                    evidence="uses_uctt_resources = True, has_wo_for_central_station = False",
                    regulatory_ref=msg("rule.core_uctt_wo.ref"),
                )
            )
        elif cs.uses_uctt_resources:
            passed.append(msg("rule.core_uctt_wo.passed"))

        # Item 10: system sizing changes require a sign-off document from TTKTTC - VTNet
        if cs.changes_sizing and not cs.has_signed_planning_doc:
            violations.append(
                RuleViolation(
                    rule_id="RULE-CORE-SIZING-DOC",
                    severity=RuleSeverity.BLOCKING,
                    message=msg("rule.core_sizing_doc.message"),
                    evidence="changes_sizing = True, has_signed_planning_doc = False",
                    regulatory_ref=msg("rule.core_sizing_doc.ref"),
                )
            )
        elif cs.changes_sizing:
            passed.append(msg("rule.core_sizing_doc.passed"))

        # Item 11: OpenStack cloud infrastructure
        if cs.openstack_impacts:
            recs.append(msg("rule.core_openstack.rec", impacts=', '.join(cs.openstack_impacts)))

        # Item 12: CRs that must succeed must have a BO ECAB contact assigned
        if cs.is_mandatory_success_cr and not cs.ecab_contact_assigned:
            violations.append(
                RuleViolation(
                    rule_id="RULE-CORE-ECAB-CONTACT",
                    severity=RuleSeverity.BLOCKING,
                    message=msg("rule.core_ecab_contact.message"),
                    evidence="is_mandatory_success_cr = True, ecab_contact_assigned = None",
                    regulatory_ref=msg("rule.core_ecab_contact.ref"),
                )
            )
        elif cs.is_mandatory_success_cr:
            passed.append(msg("rule.core_ecab_contact.passed", contact=cs.ecab_contact_assigned))

    # --------------------------------------------------------------------------
    # 10. DEEP EVALUATION OF THE ITEM 6.1 CHECKLIST (NEW OCS ROLLOUT)
    # --------------------------------------------------------------------------
    @classmethod
    def _evaluate_ocs_checklist_6_1(
        cls,
        req: CREvaluationRequest,
        violations: List[RuleViolation],
        passed: List[str],
        recs: List[str],
    ) -> Tuple[Optional[OCSCabChecklistResponse], Optional[str]]:
        if req.ocs_checklist is None:
            return None, None

        ocs_res = OCSCabEvaluator.evaluate(req.ocs_checklist)

        # Map each audit finding to a RuleViolation
        for f in ocs_res.audit_findings:
            rule_key = f.item.strip().upper().replace(" ", "-").replace("(", "").replace(")", "").replace("/", "-")
            if f.status == AuditStatus.FAIL:
                violations.append(
                    RuleViolation(
                        rule_id=f"RULE-OCS-6.1-{rule_key}",
                        severity=RuleSeverity.BLOCKING,
                        message=f.message,
                        evidence=f.evidence or msg("rule.ocs_6_1.evidence_fallback", item=f.item),
                        regulatory_ref=msg("rule.ocs_6_1.ref"),
                    )
                )
            elif f.status == AuditStatus.WARNING:
                violations.append(
                    RuleViolation(
                        rule_id=f"RULE-OCS-6.1-{rule_key}",
                        severity=RuleSeverity.WARNING,
                        message=f.message,
                        evidence=f.evidence or msg("rule.ocs_6_1.evidence_fallback", item=f.item),
                        regulatory_ref=msg("rule.ocs_6_1.ref"),
                    )
                )
            elif f.status == AuditStatus.PASS:
                passed.append(msg("rule.ocs_6_1.passed", item=f.item, message=f.message))

        if ocs_res.scenario == OCSScenarioType.TH2_TRAFFIC_MIGRATION:
            recs.append(msg("rule.ocs_6_1.rec_th2"))

        return ocs_res, ocs_res.cab_minutes_text

    # --------------------------------------------------------------------------
    # 11. DETERMINE THE CONCLUSION & REQUIRED APPROVAL LEVEL (ARTICLE 5.2 & APPENDIX IV)
    # --------------------------------------------------------------------------
    @classmethod
    def _determine_decision_and_level(
        cls,
        req: CREvaluationRequest,
        is_blocked: bool,
        ocs_res: Optional[OCSCabChecklistResponse] = None,
    ) -> Tuple[CABDecision, str]:
        if is_blocked:
            return (
                CABDecision.REJECTED,
                msg("decision.rejected_level"),
            )

        # Approval level by risk level and network element type:
        # Level 1: Corporation's Board of CEOs
        # - National/international trunk transmission cable/devices
        # - Regional central station electro-mechanical
        # - IP core layer P, IGW, POP, RR
        # - CS, PS, mission-critical IT systems (Level 1)
        if (
            req.risk_level == RiskLevel.R1_VERY_HIGH
            or any(
                term_ in n.upper() for n in req.target_nodes for term_ in ("IGW", "POP", "CORE P", "RR")
            )
            or (req.domain == DomainType.TRANSMISSION and term("keyword.national_backbone") in req.title.upper())
        ):
            return (
                CABDecision.REQUIRES_DEPUTY_GD,
                msg("decision.level1"),
            )

        # Level 2: Center's Board of Directors (Operations center / technical center)
        # - District/province DWDM transmission, inter-province trunk cable
        # - Province/international/satellite central station electro-mechanical
        # - IP from AGG, CT, PE, BRAS, broadband DNS, FW, CGNAT, BSC, RNC
        # - Very important IT systems (Level 2)
        if (
            req.risk_level == RiskLevel.R2_HIGH
            or any(
                term_ in n.upper()
                for n in req.target_nodes
                for term_ in ("AGG", "CT", "PE", "BRAS", "CGNAT", "BSC", "RNC", "DWDM")
            )
        ):
            return (
                CABDecision.REQUIRES_CENTER_DIR,
                msg("decision.level2"),
            )

        # OCS case 2 traffic migration/cutover CRs require room-lead-or-above approval
        if ocs_res and ocs_res.scenario == OCSScenarioType.TH2_TRAFFIC_MIGRATION:
            return (
                CABDecision.REQUIRES_ROOM_LEAD,
                msg("decision.room_lead_ocs_th2"),
            )

        # Level 3: Room lead (BO room lead/deputy)
        # - Level 3: Medium
        if req.risk_level == RiskLevel.R3_MEDIUM:
            return (
                CABDecision.REQUIRES_ROOM_LEAD,
                msg("decision.room_lead"),
            )

        # Level 4: Low
        return (
            CABDecision.APPROVED,
            msg("decision.approved"),
        )

    # --------------------------------------------------------------------------
    # 12. GENERATE THE GENERAL CAB MEETING MINUTES (PER DECISION 1703)
    # --------------------------------------------------------------------------
    @classmethod
    def _generate_general_cab_minutes(
        cls,
        req: CREvaluationRequest,
        decision: CABDecision,
        approval_level: str,
        is_blocked: bool,
        violations: List[RuleViolation],
        passed: List[str],
    ) -> str:
        status_str = msg("minutes.status_blocked") if is_blocked else msg("minutes.status_ok")
        tw = req.time_window
        region = req.target_region or msg("minutes.default_region")
        lines = [
            "================================================================================",
            msg("minutes.header_title"),
            msg("minutes.header_subtitle"),
            "================================================================================",
            msg("minutes.line_cr_info", cr_id=req.cr_id, title=req.title),
            msg("minutes.line_domain", domain=req.domain.value),
            msg("minutes.line_nodes", nodes=', '.join(req.target_nodes)),
            msg("minutes.line_region", region=region),
            msg("minutes.line_risk", risk=req.risk_level.value),
            msg("minutes.line_section2"),
            msg("minutes.line_t0", t0=tw.t0_schedulable.strftime('%Y-%m-%d %H:%M')),
            msg("minutes.line_t1", t1=tw.t1_execution_start.strftime('%Y-%m-%d %H:%M')),
            msg("minutes.line_t2", t2=tw.t2_post_check_done.strftime('%Y-%m-%d %H:%M')),
            msg("minutes.line_t3", t3=tw.t3_work_end.strftime('%Y-%m-%d %H:%M')),
            msg("minutes.line_conclusion", decision=decision.value, status=status_str),
            msg("minutes.line_approval_level", level=approval_level),
        ]
        if violations:
            lines.append(msg("minutes.line_violations_header"))
            for v in violations:
                lines.append(f"   [-] [{v.severity.value}] {v.rule_id}: {v.message}")
                lines.append(msg("minutes.line_evidence", evidence=v.evidence, ref=v.regulatory_ref))
        else:
            lines.append(msg("minutes.line_all_passed"))

        lines.append("================================================================================")
        return "\n".join(lines)
