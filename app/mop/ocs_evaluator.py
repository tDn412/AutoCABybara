from __future__ import annotations

from datetime import datetime, timezone
from app.mop.ocs_models import (
    AuditFinding,
    AuditStatus,
    CABConclusion,
    OCSCabChecklistRequest,
    OCSCabChecklistResponse,
    OCSScenarioType,
    RatingConfigChecklist,
    TrafficMigrationChecklist,
    QualityEvidenceChecklist,
    ServiceCoverageStatus,
    TimeWindowModel,
)
from app.text import msg


class OCSCabEvaluator:
    """
    Automated Evaluation Engine for Viettel IT Application - OCS New Deployment CAB Checklist
    (Item 6.1: OCS New Deployment - TH1 Rating & TH2 Traffic Offload/Cutover classification).
    """

    @classmethod
    def evaluate(cls, req: OCSCabChecklistRequest) -> OCSCabChecklistResponse:
        findings: list[AuditFinding] = []
        is_blocked = False
        requires_lead_approval = False

        # ----------------------------------------------------------------------
        # 1. TEMPORAL GATE: T0, T1, T2, T3
        # ----------------------------------------------------------------------
        tw = req.time_window
        t0, t1, t2, t3 = tw.t0_schedulable, tw.t1_execution_start, tw.t2_post_check_done, tw.t3_work_end

        delta_window = int((t3 - t1).total_seconds() / 60)
        delta_exec = int((t2 - t1).total_seconds() / 60)
        delta_rollback = int((t3 - t2).total_seconds() / 60)

        # Check time ordering
        if not (t0 <= t1 < t2 < t3):
            findings.append(
                AuditFinding(
                    item=msg("mop.ocs_evaluator.item_time_sequence"),
                    status=AuditStatus.FAIL,
                    message=msg("mop.ocs_evaluator.time_sequence_fail_message"),
                    evidence=f"T0: {t0.strftime('%H:%M')}, T1: {t1.strftime('%H:%M')}, T2: {t2.strftime('%H:%M')}, T3: {t3.strftime('%H:%M')}",
                )
            )
            is_blocked = True
        else:
            findings.append(
                AuditFinding(
                    item=msg("mop.ocs_evaluator.item_time_sequence"),
                    status=AuditStatus.PASS,
                    message=msg("mop.ocs_evaluator.time_sequence_pass_message"),
                    evidence=msg(
                        "mop.ocs_evaluator.time_sequence_pass_evidence",
                        delta_window=delta_window, delta_exec=delta_exec, delta_rollback=delta_rollback,
                    ),
                )
            )

        # Check off-peak maintenance window (recommended 00:00 - 05:00)
        if t1.hour >= 5 and t1.hour < 23:
            findings.append(
                AuditFinding(
                    item=msg("mop.ocs_evaluator.item_offpeak"),
                    status=AuditStatus.WARNING,
                    message=msg("mop.ocs_evaluator.offpeak_fail_message", t1=t1.strftime('%H:%M')),
                    evidence=msg("mop.ocs_evaluator.offpeak_fail_evidence"),
                )
            )
        else:
            findings.append(
                AuditFinding(
                    item=msg("mop.ocs_evaluator.item_offpeak"),
                    status=AuditStatus.PASS,
                    message=msg("mop.ocs_evaluator.offpeak_pass_message", t1=t1.strftime('%H:%M')),
                )
            )

        # Check rollback buffer time
        if delta_rollback < 10:
            findings.append(
                AuditFinding(
                    item=msg("mop.ocs_evaluator.item_rollback_buffer"),
                    status=AuditStatus.FAIL,
                    message=msg("mop.ocs_evaluator.rollback_buffer_fail_message", delta_rollback=delta_rollback),
                    evidence=msg(
                        "mop.ocs_evaluator.rollback_buffer_fail_evidence",
                        t2=t2.strftime('%H:%M'), t3=t3.strftime('%H:%M'), delta_rollback=delta_rollback,
                    ),
                )
            )
            is_blocked = True
        else:
            findings.append(
                AuditFinding(
                    item=msg("mop.ocs_evaluator.item_rollback_buffer"),
                    status=AuditStatus.PASS,
                    message=msg("mop.ocs_evaluator.rollback_buffer_pass_message", delta_rollback=delta_rollback),
                )
            )

        # ----------------------------------------------------------------------
        # 2. SCENARIO EVALUATION (TH1 vs TH2)
        # ----------------------------------------------------------------------
        if req.scenario == OCSScenarioType.TH1_RATING_CONFIG:
            cls._evaluate_th1_rating(req, findings)
        elif req.scenario == OCSScenarioType.TH2_TRAFFIC_MIGRATION:
            cls._evaluate_th2_migration(req, findings)

        # ----------------------------------------------------------------------
        # 3. QUALITY & SERVICE IMPACT EVALUATION (Page 8)
        # ----------------------------------------------------------------------
        cls._evaluate_quality_evidence(req, findings)

        # Aggregate overall status
        lead_approval_prefix = msg("mop.ocs_evaluator.requires_lead_approval_prefix")
        for f in findings:
            if f.status == AuditStatus.FAIL:
                is_blocked = True
            elif f.message.startswith(lead_approval_prefix):
                requires_lead_approval = True

        if is_blocked:
            conclusion = CABConclusion.REJECTED
            conclusion_label = msg("mop.ocs_evaluator.conclusion_label_rejected")
            can_execute = False
            summary_reason = msg("mop.ocs_evaluator.summary_reason_rejected")
        elif requires_lead_approval:
            conclusion = CABConclusion.REQUIRES_ROOM_LEAD_APPROVAL
            conclusion_label = msg("mop.ocs_evaluator.conclusion_label_requires_lead")
            can_execute = False
            summary_reason = msg("mop.ocs_evaluator.summary_reason_requires_lead")
        else:
            conclusion = CABConclusion.APPROVED
            conclusion_label = msg("mop.ocs_evaluator.conclusion_label_approved")
            can_execute = True
            summary_reason = msg("mop.ocs_evaluator.summary_reason_approved")

        # Generate CAB minutes content
        cab_minutes_text = cls._generate_cab_minutes(
            req, conclusion, conclusion_label, delta_window, delta_exec, delta_rollback, findings
        )

        return OCSCabChecklistResponse(
            cr_id=req.cr_id,
            title=req.title,
            subsystem=req.subsystem,
            scenario=req.scenario,
            conclusion=conclusion,
            conclusion_label=conclusion_label,
            can_execute=can_execute,
            summary_reason=summary_reason,
            delta_window_minutes=delta_window,
            delta_exec_minutes=delta_exec,
            delta_rollback_minutes=delta_rollback,
            audit_findings=findings,
            cab_minutes_text=cab_minutes_text,
        )

    @classmethod
    def _evaluate_th1_rating(cls, req: OCSCabChecklistRequest, findings: list[AuditFinding]):
        rc = req.rating_checklist
        if not rc:
            findings.append(
                AuditFinding(
                    item=msg("mop.ocs_evaluator.item_th1_checklist"),
                    status=AuditStatus.FAIL,
                    message=msg("mop.ocs_evaluator.th1_checklist_fail_message"),
                )
            )
            return

        # 1. Do the changed objects affect other packages?
        if rc.affects_other_packages:
            findings.append(
                AuditFinding(
                    item=msg("mop.ocs_evaluator.item_th1_cross_impact"),
                    status=AuditStatus.FAIL,
                    message=msg("mop.ocs_evaluator.th1_cross_impact_fail_message"),
                    evidence=msg(
                        "mop.ocs_evaluator.th1_cross_impact_fail_evidence",
                        shared_objects=", ".join(rc.shared_objects) if rc.shared_objects else msg("mop.ocs_evaluator.unspecified_objects"),
                    ),
                )
            )
        else:
            findings.append(
                AuditFinding(
                    item=msg("mop.ocs_evaluator.item_th1_cross_impact"),
                    status=AuditStatus.PASS,
                    message=msg("mop.ocs_evaluator.th1_cross_impact_pass_message"),
                )
            )

        # 2. Does the declared logic meet the requirement?
        if not rc.logic_meets_requirement:
            findings.append(
                AuditFinding(
                    item=msg("mop.ocs_evaluator.item_th1_logic"),
                    status=AuditStatus.FAIL,
                    message=msg("mop.ocs_evaluator.th1_logic_fail_message"),
                )
            )
        else:
            findings.append(
                AuditFinding(
                    item=msg("mop.ocs_evaluator.item_th1_logic"),
                    status=AuditStatus.PASS,
                    message=msg("mop.ocs_evaluator.th1_logic_pass_message"),
                )
            )

        # 3. Was the business test team notified of the changed package?
        if not rc.business_test_notified:
            findings.append(
                AuditFinding(
                    item=msg("mop.ocs_evaluator.item_th1_business_test"),
                    status=AuditStatus.FAIL,
                    message=msg("mop.ocs_evaluator.th1_business_test_fail_message"),
                )
            )
        else:
            findings.append(
                AuditFinding(
                    item=msg("mop.ocs_evaluator.item_th1_business_test"),
                    status=AuditStatus.PASS,
                    message=msg("mop.ocs_evaluator.th1_business_test_pass_message"),
                )
            )

        # 4. Operating guideline
        if not rc.followed_guideline:
            findings.append(
                AuditFinding(
                    item=msg("mop.ocs_evaluator.item_th1_guideline"),
                    status=AuditStatus.WARNING,
                    message=msg("mop.ocs_evaluator.th1_guideline_fail_message"),
                )
            )
        else:
            findings.append(
                AuditFinding(
                    item=msg("mop.ocs_evaluator.item_th1_guideline"),
                    status=AuditStatus.PASS,
                    message=msg("mop.ocs_evaluator.th1_guideline_pass_message"),
                )
            )

        # 5. Is the rollback plan complete and doable within 10 minutes?
        if not rc.rollback_ready_under_10min or rc.rollback_duration_minutes > 10:
            findings.append(
                AuditFinding(
                    item=msg("mop.ocs_evaluator.item_th1_rollback"),
                    status=AuditStatus.FAIL,
                    message=msg("mop.ocs_evaluator.th1_rollback_fail_message", minutes=rc.rollback_duration_minutes),
                    evidence=msg("mop.ocs_evaluator.th1_rollback_fail_evidence"),
                )
            )
        else:
            findings.append(
                AuditFinding(
                    item=msg("mop.ocs_evaluator.item_th1_rollback"),
                    status=AuditStatus.PASS,
                    message=msg("mop.ocs_evaluator.th1_rollback_pass_message", minutes=rc.rollback_duration_minutes),
                )
            )

    @classmethod
    def _evaluate_th2_migration(cls, req: OCSCabChecklistRequest, findings: list[AuditFinding]):
        mc = req.migration_checklist
        if not mc:
            findings.append(
                AuditFinding(
                    item=msg("mop.ocs_evaluator.item_th2_checklist"),
                    status=AuditStatus.FAIL,
                    message=msg("mop.ocs_evaluator.th2_checklist_fail_message"),
                )
            )
            return

        # 1. Is there a rollback plan?
        if not mc.has_rollback_plan:
            findings.append(
                AuditFinding(
                    item=msg("mop.ocs_evaluator.item_th2_rollback_plan"),
                    status=AuditStatus.FAIL,
                    message=msg("mop.ocs_evaluator.th2_rollback_plan_fail_message"),
                )
            )
        else:
            findings.append(
                AuditFinding(
                    item=msg("mop.ocs_evaluator.item_th2_rollback_plan"),
                    status=AuditStatus.PASS,
                    message=msg("mop.ocs_evaluator.th2_rollback_plan_pass_message"),
                )
            )

        # 2. Has it been piloted?
        if not mc.is_piloted:
            findings.append(
                AuditFinding(
                    item=msg("mop.ocs_evaluator.item_th2_pilot"),
                    status=AuditStatus.WARNING,
                    message=msg("mop.ocs_evaluator.th2_pilot_fail_message"),
                )
            )
        else:
            findings.append(
                AuditFinding(
                    item=msg("mop.ocs_evaluator.item_th2_pilot"),
                    status=AuditStatus.PASS,
                    message=msg("mop.ocs_evaluator.th2_pilot_pass_message"),
                )
            )

        # 3. Was it tested on a testbed?
        if not mc.tested_on_testbed:
            findings.append(
                AuditFinding(
                    item=msg("mop.ocs_evaluator.item_th2_testbed"),
                    status=AuditStatus.FAIL,
                    message=msg("mop.ocs_evaluator.th2_testbed_fail_message"),
                )
            )
        else:
            findings.append(
                AuditFinding(
                    item=msg("mop.ocs_evaluator.item_th2_testbed"),
                    status=AuditStatus.PASS,
                    message=msg("mop.ocs_evaluator.th2_testbed_pass_message"),
                    evidence=mc.testbed_report_url or msg("mop.ocs_evaluator.th2_testbed_pass_evidence_fallback"),
                )
            )

        # 4. Cross-system coordination runbook
        if not mc.has_cross_system_runbook:
            findings.append(
                AuditFinding(
                    item=msg("mop.ocs_evaluator.item_th2_runbook"),
                    status=AuditStatus.FAIL,
                    message=msg("mop.ocs_evaluator.th2_runbook_fail_message"),
                )
            )
        else:
            findings.append(
                AuditFinding(
                    item=msg("mop.ocs_evaluator.item_th2_runbook"),
                    status=AuditStatus.PASS,
                    message=msg("mop.ocs_evaluator.th2_runbook_pass_message"),
                    evidence=msg(
                        "mop.ocs_evaluator.th2_runbook_pass_evidence",
                        cr_ids=", ".join(mc.cross_system_cr_ids) if mc.cross_system_cr_ids else msg("mop.ocs_evaluator.th2_runbook_matched"),
                    ),
                )
            )

        # 5. Does the plan ensure no service impact?
        if not mc.service_impact_prevented:
            findings.append(
                AuditFinding(
                    item=msg("mop.ocs_evaluator.item_th2_service_impact"),
                    status=AuditStatus.FAIL,
                    message=msg("mop.ocs_evaluator.th2_service_impact_fail_message"),
                )
            )
        else:
            findings.append(
                AuditFinding(
                    item=msg("mop.ocs_evaluator.item_th2_service_impact"),
                    status=AuditStatus.PASS,
                    message=msg("mop.ocs_evaluator.th2_service_impact_pass_message"),
                )
            )

        # 6. CAB with the room lead
        if not mc.room_lead_cab_approved:
            findings.append(
                AuditFinding(
                    item=msg("mop.ocs_evaluator.item_th2_room_lead"),
                    status=AuditStatus.WARNING,
                    message=msg("mop.ocs_evaluator.th2_room_lead_warn_message"),
                    evidence=msg("mop.ocs_evaluator.th2_room_lead_warn_evidence"),
                )
            )
        else:
            findings.append(
                AuditFinding(
                    item=msg("mop.ocs_evaluator.item_th2_room_lead"),
                    status=AuditStatus.PASS,
                    message=msg("mop.ocs_evaluator.th2_room_lead_pass_message"),
                )
            )

    @classmethod
    def _evaluate_quality_evidence(cls, req: OCSCabChecklistRequest, findings: list[AuditFinding]):
        qe = req.quality_checklist

        # 1. Is there an error-code fluctuation checklist?
        if not qe.has_error_code_baseline:
            findings.append(
                AuditFinding(
                    item=msg("mop.ocs_evaluator.item_quality_error_code"),
                    status=AuditStatus.FAIL,
                    message=msg("mop.ocs_evaluator.quality_error_code_fail_message"),
                )
            )
        else:
            findings.append(
                AuditFinding(
                    item=msg("mop.ocs_evaluator.item_quality_error_code"),
                    status=AuditStatus.PASS,
                    message=msg("mop.ocs_evaluator.quality_error_code_pass_message"),
                    evidence=msg("mop.ocs_evaluator.quality_error_code_pass_evidence", rate=qe.diameter_baseline_error_rate) if qe.diameter_baseline_error_rate is not None else msg("mop.ocs_evaluator.quality_error_code_evidence_fallback"),
                )
            )

        # 2. Determine service impact
        if qe.service_impact_identified and qe.service_impact_detail:
            findings.append(
                AuditFinding(
                    item=msg("mop.ocs_evaluator.item_quality_service_detail"),
                    status=AuditStatus.WARNING,
                    message=msg("mop.ocs_evaluator.quality_service_detail_warn_message", detail=qe.service_impact_detail),
                )
            )
        else:
            findings.append(
                AuditFinding(
                    item=msg("mop.ocs_evaluator.item_quality_service_detail"),
                    status=AuditStatus.PASS,
                    message=msg("mop.ocs_evaluator.quality_service_detail_pass_message"),
                )
            )

        # 3. Does the change affect design/sizing? (Must be proven with a measurement/test result)
        if qe.sizing_capacity_affected:
            if not qe.sizing_proven_by_test:
                findings.append(
                    AuditFinding(
                        item=msg("mop.ocs_evaluator.item_quality_sizing"),
                        status=AuditStatus.FAIL,
                        message=msg("mop.ocs_evaluator.quality_sizing_fail_message"),
                        evidence=msg("mop.ocs_evaluator.quality_sizing_fail_evidence"),
                    )
                )
            else:
                findings.append(
                    AuditFinding(
                        item=msg("mop.ocs_evaluator.item_quality_sizing"),
                        status=AuditStatus.PASS,
                        message=msg("mop.ocs_evaluator.quality_sizing_pass_message"),
                        evidence=qe.sizing_evidence_summary or msg("mop.ocs_evaluator.quality_sizing_pass_evidence_fallback"),
                    )
                )
        else:
            findings.append(
                AuditFinding(
                    item=msg("mop.ocs_evaluator.item_quality_sizing"),
                    status=AuditStatus.PASS,
                    message=msg("mop.ocs_evaluator.quality_sizing_notaffected_message"),
                )
            )

        # 4. Impact on service, monitoring, KPI, error-handling guide
        if not qe.ops_kpi_monitoring_assured:
            findings.append(
                AuditFinding(
                    item=msg("mop.ocs_evaluator.item_quality_kpi"),
                    status=AuditStatus.FAIL,
                    message=msg("mop.ocs_evaluator.quality_kpi_fail_message"),
                )
            )
        else:
            findings.append(
                AuditFinding(
                    item=msg("mop.ocs_evaluator.item_quality_kpi"),
                    status=AuditStatus.PASS,
                    message=msg("mop.ocs_evaluator.quality_kpi_pass_message"),
                )
            )

        # 5. Test scenario covers enough services per the testcase appendix
        if qe.test_scenario_coverage != ServiceCoverageStatus.ASSURED:
            findings.append(
                AuditFinding(
                    item=msg("mop.ocs_evaluator.item_quality_test_coverage"),
                    status=AuditStatus.FAIL,
                    message=msg("mop.ocs_evaluator.quality_test_coverage_fail_message"),
                )
            )
        else:
            findings.append(
                AuditFinding(
                    item=msg("mop.ocs_evaluator.item_quality_test_coverage"),
                    status=AuditStatus.PASS,
                    message=msg("mop.ocs_evaluator.quality_test_coverage_pass_message"),
                )
            )

    @classmethod
    def _generate_cab_minutes(
        cls,
        req: OCSCabChecklistRequest,
        conclusion: CABConclusion,
        conclusion_label: str,
        delta_window: int,
        delta_exec: int,
        delta_rollback: int,
        findings: list[AuditFinding],
    ) -> str:
        scenario_name = (
            msg("mop.ocs_evaluator.scenario_name_th1")
            if req.scenario == OCSScenarioType.TH1_RATING_CONFIG
            else msg("mop.ocs_evaluator.scenario_name_th2")
        )
        passed_count = sum(1 for f in findings if f.status == AuditStatus.PASS)
        fail_count = sum(1 for f in findings if f.status == AuditStatus.FAIL)
        warn_count = sum(1 for f in findings if f.status == AuditStatus.WARNING)

        text = [
            msg("mop.ocs_evaluator.minutes_header"),
            msg("mop.ocs_evaluator.minutes_cr_info", cr_id=req.cr_id, title=req.title),
            msg("mop.ocs_evaluator.minutes_subsystem", subsystem=req.subsystem, scenario_name=scenario_name),
            msg(
                "mop.ocs_evaluator.minutes_window",
                t1=req.time_window.t1_execution_start.strftime('%H:%M'),
                t3=req.time_window.t3_work_end.strftime('%H:%M'),
                delta_window=delta_window, delta_exec=delta_exec, delta_rollback=delta_rollback,
            ),
            msg(
                "mop.ocs_evaluator.minutes_safety_index",
                passed_count=passed_count, total=len(findings), warn_count=warn_count, fail_count=fail_count,
            ),
            msg("mop.ocs_evaluator.minutes_conclusion", conclusion_label=conclusion_label),
        ]
        if fail_count > 0:
            text.append(msg("mop.ocs_evaluator.minutes_fail_header"))
            for f in findings:
                if f.status == AuditStatus.FAIL:
                    text.append(msg(
                        "mop.ocs_evaluator.minutes_fail_line",
                        item=f.item, message=f.message,
                        evidence=f.evidence or msg("mop.ocs_evaluator.minutes_fail_evidence_fallback"),
                    ))
        elif conclusion == CABConclusion.REQUIRES_ROOM_LEAD_APPROVAL:
            text.append(msg("mop.ocs_evaluator.minutes_lead_note"))

        return "\n".join(text)

    # --------------------------------------------------------------------------
    # PRESETS FOR QUICK DEMONSTRATION
    # --------------------------------------------------------------------------
    @classmethod
    def get_presets(cls) -> dict[str, OCSCabChecklistRequest]:
        now = datetime(2026, 9, 10, 1, 0, tzinfo=timezone.utc)
        t0 = datetime(2026, 9, 10, 0, 30, tzinfo=timezone.utc)
        t1 = datetime(2026, 9, 10, 1, 0, tzinfo=timezone.utc)
        t2 = datetime(2026, 9, 10, 1, 40, tzinfo=timezone.utc)
        t3 = datetime(2026, 9, 10, 2, 0, tzinfo=timezone.utc)  # delta_rollback = 20m >= 10m

        # Preset 1: TH1 Rating - PASSES
        p1 = OCSCabChecklistRequest(
            cr_id="CR-OCS-2026-081",
            title=msg("mop.ocs_evaluator.preset1_title"),
            subsystem=msg("mop.ocs_models.subsystem_label"),
            scenario=OCSScenarioType.TH1_RATING_CONFIG,
            time_window=TimeWindowModel(
                t0_schedulable=t0,
                t1_execution_start=t1,
                t2_post_check_done=t2,
                t3_work_end=t3,
            ),
            rating_checklist=RatingConfigChecklist(
                affects_other_packages=False,
                shared_objects=[],
                logic_meets_requirement=True,
                business_test_notified=True,
                followed_guideline=True,
                rollback_ready_under_10min=True,
                rollback_duration_minutes=8,
            ),
            quality_checklist=QualityEvidenceChecklist(
                has_error_code_baseline=True,
                diameter_baseline_error_rate=0.08,
                service_impact_identified=False,
                service_impact_detail=None,
                sizing_capacity_affected=False,
                sizing_proven_by_test=True,
                sizing_evidence_summary=msg("mop.ocs_evaluator.preset1_sizing_evidence"),
                ops_kpi_monitoring_assured=True,
                test_scenario_coverage=ServiceCoverageStatus.ASSURED,
            ),
        )

        # Preset 2: TH1 Rating - VIOLATION (rollback > 10m, shares an object with package V90, business test not notified)
        t2_bad = datetime(2026, 9, 10, 1, 55, tzinfo=timezone.utc)
        t3_bad = datetime(2026, 9, 10, 2, 0, tzinfo=timezone.utc)  # rollback only 5 min!
        p2 = OCSCabChecklistRequest(
            cr_id="CR-OCS-2026-082",
            title=msg("mop.ocs_evaluator.preset2_title"),
            subsystem=msg("mop.ocs_models.subsystem_label"),
            scenario=OCSScenarioType.TH1_RATING_CONFIG,
            time_window=TimeWindowModel(
                t0_schedulable=t0,
                t1_execution_start=t1,
                t2_post_check_done=t2_bad,
                t3_work_end=t3_bad,
            ),
            rating_checklist=RatingConfigChecklist(
                affects_other_packages=True,
                shared_objects=["TARIFF_TIME_POLICY_V90", "BALANCE_DISCOUNT_MATRIX"],
                logic_meets_requirement=True,
                business_test_notified=False,  # not yet notified
                followed_guideline=True,
                rollback_ready_under_10min=False,  # rollback takes too long
                rollback_duration_minutes=18,
            ),
            quality_checklist=QualityEvidenceChecklist(
                has_error_code_baseline=False,  # missing error-code baseline
                diameter_baseline_error_rate=None,
                service_impact_identified=True,
                service_impact_detail=msg("mop.ocs_evaluator.preset2_service_impact_detail"),
                sizing_capacity_affected=True,
                sizing_proven_by_test=False,  # no sizing test measurement
                sizing_evidence_summary=None,
                ops_kpi_monitoring_assured=False,
                test_scenario_coverage=ServiceCoverageStatus.NOT_ASSURED,
            ),
        )

        # Preset 3: TH2 traffic offload/cutover - AWAITING ROOM LEAD APPROVAL
        p3 = OCSCabChecklistRequest(
            cr_id="CR-OCS-2026-095",
            title=msg("mop.ocs_evaluator.preset3_title"),
            subsystem=msg("mop.ocs_models.subsystem_label"),
            scenario=OCSScenarioType.TH2_TRAFFIC_MIGRATION,
            time_window=TimeWindowModel(
                t0_schedulable=t0,
                t1_execution_start=t1,
                t2_post_check_done=t2,
                t3_work_end=t3,
            ),
            migration_checklist=TrafficMigrationChecklist(
                has_rollback_plan=True,
                is_piloted=True,
                tested_on_testbed=True,
                testbed_report_url="http://jira.viettel.vn/browse/TEST-9921",
                has_cross_system_runbook=True,
                cross_system_cr_ids=["CR-DRA-102", "CR-BSS-504", "CR-F5-08"],
                service_impact_prevented=True,
                room_lead_cab_approved=False,  # no room-lead signature yet
            ),
            quality_checklist=QualityEvidenceChecklist(
                has_error_code_baseline=True,
                diameter_baseline_error_rate=0.12,
                service_impact_identified=False,
                service_impact_detail=None,
                sizing_capacity_affected=True,
                sizing_proven_by_test=True,
                sizing_evidence_summary=msg("mop.ocs_evaluator.preset3_sizing_evidence"),
                ops_kpi_monitoring_assured=True,
                test_scenario_coverage=ServiceCoverageStatus.ASSURED,
            ),
        )

        return {
            "th1_pass": p1,
            "th1_violation": p2,
            "th2_migration": p3,
        }
