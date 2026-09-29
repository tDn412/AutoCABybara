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


class DeterministicCABEngine:
    """
    Hệ thống đánh giá và thẩm định thay đổi mạng lưới tự động (Deterministic CAB Engine)
    Tuân thủ 100% các điều khoản và quy tắc nghiệp vụ của Quyết định số 1703/QĐ-VTNet (30/06/2026).
    """

    BLACKOUT_DAYS = {10, 15, 20, 21, 25, 28}

    @classmethod
    def evaluate(cls, req: CREvaluationRequest) -> CREvaluationResult:
        violations: List[RuleViolation] = []
        passed_rules: List[str] = []
        recommendations: List[str] = []

        # 1. Kiểm tra tiến trình thời gian cơ bản (T0 <= T1 < T2 < T3)
        cls._verify_time_sequence(req.time_window, violations, passed_rules)

        # 2. Kiểm tra giới hạn tác động ban ngày (Khung giờ giới nghiêm 05:00 - 23:00)
        cls._check_daytime_restrictions(req, violations, passed_rules, recommendations)

        # 3. Kiểm tra khung giờ đóng cửa (Curfew & Deadlines) theo từng mảng
        cls._check_domain_time_windows(req, violations, passed_rules, recommendations)

        # 4. Kiểm tra các ngày chặn cắt cước (Blackout Dates)
        cls._check_billing_blackout_dates(req, violations, passed_rules, recommendations)

        # 5. Kiểm tra quy tắc phân vùng & tỷ lệ đồng thời (< 10%)
        cls._check_concurrency_and_blast_radius(req, violations, passed_rules)

        # 6. Kiểm tra quy tắc cặp dự phòng Active/Standby (1 node & switchover)
        cls._check_active_standby_rules(req, violations, passed_rules)

        # 7. Kiểm tra quy tắc thử nghiệm lần đầu & phân loại mức rủi ro
        cls._check_first_node_and_scale(req, violations, passed_rules)

        # 8. Kiểm tra SLA thời gian Rollback
        cls._check_rollback_sla(req, violations, passed_rules)

        # 9. Kiểm tra các điểm kiểm soát cốt lõi Mục 9-13 (ỨCTT, Sizing, OpenStack, ECAB)
        cls._check_core_safeguards(req, violations, passed_rules, recommendations)

        # 10. Kiểm tra chuyên sâu Checklist Mục 6.1 (OCS Triển khai mới - TH1 Rating & TH2 Đổ tải)
        ocs_res, cab_minutes = cls._evaluate_ocs_checklist_6_1(
            req, violations, passed_rules, recommendations
        )

        # 11. Xác định kết luận và cấp phê duyệt bắt buộc (Phụ lục IV & Điều 5.2)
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
    # 1. KIỂM TRA TIẾN TRÌNH THỜI GIAN T0 - T3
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
                    message="Sai lệch thứ tự thời gian mốc tác động! Bắt buộc: T0 <= T1 < T2 < T3.",
                    evidence=f"T0: {t0.strftime('%Y-%m-%d %H:%M')}, T1: {t1.strftime('%H:%M')}, T2: {t2.strftime('%H:%M')}, T3: {t3.strftime('%H:%M')}",
                    regulatory_ref="Phụ lục II, Mục 6 & Mục 3",
                )
            )
        else:
            passed.append("RULE-TIME-SEQ-01 (Tiến trình thời gian T0 <= T1 < T2 < T3 hợp lệ)")

    # --------------------------------------------------------------------------
    # 2. KIỂM TRA GIỚI HẠN TÁC ĐỘNG BAN NGÀY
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

        # Tác động Cơ điện (nguồn tổng trạm): BẮT BUỘC 100% BAN ĐÊM, KHÔNG NGOẠI LỆ
        if req.domain == DomainType.ELECTRO_MECHANICAL:
            if is_daytime:
                violations.append(
                    RuleViolation(
                        rule_id="RULE-ELECTRO-POWER-NIGHT",
                        severity=RuleSeverity.BLOCKING,
                        message="Tác động nguồn tại tổng trạm bắt buộc phải thực hiện ban đêm, không có ngoại lệ cho bất cứ trường hợp nào!",
                        evidence=f"Thời gian bắt đầu T1: {t1.strftime('%H:%M')} (nằm trong khung giờ ban ngày 05:00 - 23:00)",
                        regulatory_ref="Phụ lục III, Mục 1 (Gạch đầu dòng 10) & Mục 7 (STT 1)",
                    )
                )
            else:
                passed.append("RULE-ELECTRO-POWER-NIGHT (Tác động cơ điện thực hiện ban đêm)")

        # PE Juniper 2G: BẮT BUỘC BAN ĐÊM
        if req.domain == DomainType.IP_BROADBAND and any("PE" in n for n in req.target_nodes):
            if "2G" in req.title and is_daytime:
                violations.append(
                    RuleViolation(
                        rule_id="RULE-IP-PE-JUNIPER-2G",
                        severity=RuleSeverity.BLOCKING,
                        message="Khai báo mới trên PE Juniper làm nháy toàn bộ dịch vụ 2G, bắt buộc phải thực hiện ban đêm!",
                        evidence=f"Thời gian bắt đầu T1: {t1.strftime('%H:%M')}",
                        regulatory_ref="Phụ lục III, Mục 4, STT 3",
                    )
                )

        # Quy tắc chung: Tác động ban ngày chỉ áp dụng cho thiết bị đã cô lập (không tải)
        if is_daytime:
            if not req.is_isolated_no_load:
                violations.append(
                    RuleViolation(
                        rule_id="RULE-GEN-03",
                        severity=RuleSeverity.BLOCKING,
                        message="Tác động vào ban ngày chỉ cho phép khi node mạng đã được cô lập hoàn toàn khỏi mạng lưới (không tải)!",
                        evidence=f"T1: {t1.strftime('%H:%M')} nhưng is_isolated_no_load = False",
                        regulatory_ref="Phụ lục III, Mục 1, Gạch đầu dòng 7",
                    )
                )
            else:
                passed.append("RULE-GEN-03 (Tác động ban ngày trên thiết bị đã cô lập không tải)")
                recs.append("Lưu ý: CR thực hiện ban ngày trên node mạng đã cô lập không tải.")

    # --------------------------------------------------------------------------
    # 3. KIỂM TRA KHUNG GIỜ GIỚI NGHIÊM (CURFEW & CUTOFF)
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

        # Diễn tập mạng Core: Bắt buộc sau 01:00
        if req.domain == DomainType.MOBILE_CORE and req.is_core_rehearsal:
            if t1.hour == 0:
                violations.append(
                    RuleViolation(
                        rule_id="RULE-TIME-CORE-REHEARSAL",
                        severity=RuleSeverity.BLOCKING,
                        message="Diễn tập mạng Core bắt buộc phải thực hiện sau 01:00 sáng!",
                        evidence=f"Thời gian bắt đầu T1: {t1.strftime('%H:%M')}",
                        regulatory_ref="Phụ lục III, Mục 1, Gạch đầu dòng 5",
                    )
                )
            else:
                passed.append("RULE-TIME-CORE-REHEARSAL (Diễn tập mạng Core sau 01:00)")

        # Bảo dưỡng Core Nguy cơ cao (Restart node, restart DB, restart card ĐK): Xong trước 01:30
        if req.domain == DomainType.MOBILE_CORE and req.risk_level in (
            RiskLevel.R1_VERY_HIGH,
            RiskLevel.R2_HIGH,
        ):
            if (t3.hour > 1) or (t3.hour == 1 and t3.minute > 30):
                violations.append(
                    RuleViolation(
                        rule_id="RULE-TIME-CORE-HIGH",
                        severity=RuleSeverity.BLOCKING,
                        message="Bảo dưỡng Core nguy cơ cao bắt buộc phải hoàn thành trước 01:30 sáng!",
                        evidence=f"Thời gian hoàn thành T3: {t3.strftime('%H:%M')} vượt quá mốc 01:30",
                        regulatory_ref="Phụ lục III, Mục 3, STT 1.1",
                    )
                )
            else:
                passed.append("RULE-TIME-CORE-HIGH (Core nguy cơ cao hoàn thành trước 01:30)")

        # Thiết bị vendor Nokia (BSC/RNC trở lên): Xong trước 01:00
        if req.domain == DomainType.WIRELESS and any(
            "NOKIA" in n.upper() for n in req.target_nodes
        ):
            if (t3.hour > 1) or (t3.hour == 1 and t3.minute > 0):
                violations.append(
                    RuleViolation(
                        rule_id="RULE-VENDOR-NOKIA-BSC",
                        severity=RuleSeverity.BLOCKING,
                        message="Tác động phần cứng/node Nokia BSC/RNC bắt buộc hoàn thành trước 01:00 sáng do thời gian ỨCTT kéo dài!",
                        evidence=f"Thời gian kết thúc T3: {t3.strftime('%H:%M')} vượt quá mốc 01:00",
                        regulatory_ref="Phụ lục III, Mục 3, STT 10",
                    )
                )

        # Hệ thống OCS: Bảo dưỡng hoàn thành trước 01:30 sáng
        if req.domain == DomainType.IT_SYSTEMS and any("OCS" in n.upper() for n in req.target_nodes):
            if "bảo dưỡng" in req.title.lower() or "baoduong" in req.title.lower():
                if (t3.hour > 1) or (t3.hour == 1 and t3.minute > 30):
                    violations.append(
                        RuleViolation(
                            rule_id="RULE-TIME-OCS-MAINTENANCE",
                            severity=RuleSeverity.BLOCKING,
                            message="Bảo dưỡng thiết bị hệ thống OCS bắt buộc phải hoàn thành trước 01:30 sáng!",
                            evidence=f"Thời gian kết thúc T3: {t3.strftime('%H:%M')} vượt quá mốc 01:30",
                            regulatory_ref="Phụ lục III, Mục 2, STT 1",
                        )
                    )
                else:
                    passed.append("RULE-TIME-OCS-MAINTENANCE (Bảo dưỡng OCS xong trước 01:30)")

        # Hệ thống CNTT đặc biệt quan trọng: Hoàn thành trước 03:30 sáng
        if req.domain == DomainType.IT_SYSTEMS and req.risk_level in (
            RiskLevel.R1_VERY_HIGH,
            RiskLevel.R2_HIGH,
        ):
            if (t3.hour > 3) or (t3.hour == 3 and t3.minute > 30):
                violations.append(
                    RuleViolation(
                        rule_id="RULE-TIME-IT-CRITICAL",
                        severity=RuleSeverity.BLOCKING,
                        message="Tác động vào hệ thống CNTT đặc biệt quan trọng bắt buộc hoàn thành trước 03:30 sáng!",
                        evidence=f"Thời gian kết thúc T3: {t3.strftime('%H:%M')} vượt quá mốc 03:30",
                        regulatory_ref="Phụ lục III, Mục 1 (Gạch 6) & Mục 2 (Dòng cuối)",
                    )
                )
            else:
                passed.append("RULE-TIME-IT-CRITICAL (CNTT quan trọng hoàn thành trước 03:30)")

        # Truyền hình (HE, MSN, OTT): Thực hiện trong khung 01:00 - 02:30
        if req.domain == DomainType.TELEVISION:
            if t1.hour == 0 or (t3.hour > 2) or (t3.hour == 2 and t3.minute > 30):
                violations.append(
                    RuleViolation(
                        rule_id="RULE-TIME-TV-REBOOT",
                        severity=RuleSeverity.BLOCKING,
                        message="Reboot thiết bị truyền hình phải bắt đầu từ 01:00 và hoàn thành trước 02:30 sáng!",
                        evidence=f"Khung giờ: {t1.strftime('%H:%M')} - {t3.strftime('%H:%M')}",
                        regulatory_ref="Phụ lục III, Mục 4, STT 2",
                    )
                )
            else:
                passed.append("RULE-TIME-TV-REBOOT (Khung giờ truyền hình 01:00 - 02:30 chuẩn)")

    # --------------------------------------------------------------------------
    # 4. KIỂM TRA NGÀY CHẶN CẮT CƯỚC (BLACKOUT DATES)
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
            # Chặn tuyệt đối tác động vào AAA, BRAS
            if req.domain == DomainType.IP_BROADBAND and any(
                term in n.upper() for n in req.target_nodes for term in ("AAA", "BRAS")
            ):
                violations.append(
                    RuleViolation(
                        rule_id="RULE-BLACKOUT-BILLING",
                        severity=RuleSeverity.BLOCKING,
                        message="Đêm chặn cắt cước (ngày 10, 15, 20, 21, 25, 28, áp chót): Nghiêm cấm tác động vào hệ thống AAA, BRAS!",
                        evidence=f"Ngày tác động: {t1.strftime('%Y-%m-%d')} (Ngày {day} của tháng)",
                        regulatory_ref="Phụ lục III, Mục 4, STT 22",
                    )
                )
            # Cảnh báo hạn chế tác động vào Bankplus, Payment, ProBSS, Toll, DCN
            elif req.is_billing_cutover_service or any(
                term in req.title.upper()
                for term in ("BANKPLUS", "PAYMENT", "PROBSS", "TOLL", "DCN")
            ):
                violations.append(
                    RuleViolation(
                        rule_id="RULE-BLACKOUT-BILLING-WARNING",
                        severity=RuleSeverity.WARNING,
                        message="Đêm chặn cắt cước: Hạn chế tác động vào Bankplus, Payment, ProBSS, Toll, DCN. Bắt buộc xin phép Lãnh đạo cấp cao.",
                        evidence=f"Ngày tác động: {t1.strftime('%Y-%m-%d')}",
                        regulatory_ref="Phụ lục III, Mục 2, STT 5",
                    )
                )
            else:
                recs.append(
                    f"Lưu ý: Ngày {day} là chu kỳ chặn cắt cước. Không gây gián đoạn các luồng thanh toán / cước."
                )
        else:
            passed.append("RULE-BLACKOUT-BILLING (Không trùng đêm chặn cắt cước)")

    # --------------------------------------------------------------------------
    # 5. KIỂM TRA QUY TẮC TỶ LỆ ĐỒNG THỜI (< 10%)
    # --------------------------------------------------------------------------
    @classmethod
    def _check_concurrency_and_blast_radius(
        cls, req: CREvaluationRequest, violations: List[RuleViolation], passed: List[str]
    ):
        if req.total_nodes_in_region > 0:
            ratio = (req.concurrent_nodes_in_region / req.total_nodes_in_region) * 100.0

            # Đối với AGG, CT: < 10%
            if req.domain == DomainType.IP_BROADBAND and any(
                term in n.upper() for n in req.target_nodes for term in ("AGG", "CT")
            ):
                if ratio >= 10.0:
                    violations.append(
                        RuleViolation(
                            rule_id="RULE-CONCURRENCY-AGG-CT",
                            severity=RuleSeverity.BLOCKING,
                            message=f"Tác động đồng thời node AGG, CT vượt quá 10% tổng số node trong khu vực ({ratio:.1f}% >= 10.0%)!",
                            evidence=f"Tác động {req.concurrent_nodes_in_region}/{req.total_nodes_in_region} nodes tại khu vực {req.target_region}",
                            regulatory_ref="Phụ lục III, Mục 4, STT 11",
                        )
                    )
                else:
                    passed.append(f"RULE-CONCURRENCY-AGG-CT (Tỷ lệ đồng thời {ratio:.1f}% < 10%)")

            # Đối với Vô tuyến BSC/RNC: < 10%
            if req.domain == DomainType.WIRELESS and any(
                term in n.upper() for n in req.target_nodes for term in ("BSC", "RNC")
            ):
                if ratio >= 10.0:
                    violations.append(
                        RuleViolation(
                            rule_id="RULE-CONCURRENCY-WIRELESS-BSC",
                            severity=RuleSeverity.BLOCKING,
                            message=f"Tác động tham số BSC/RNC tại một thời điểm vượt quá 10% số node trong khu vực phục vụ ({ratio:.1f}% >= 10.0%)!",
                            evidence=f"Tác động {req.concurrent_nodes_in_region}/{req.total_nodes_in_region} nodes tại khu vực {req.target_region}",
                            regulatory_ref="Phụ lục III, Mục 6, STT 5",
                        )
                    )
                else:
                    passed.append(f"RULE-CONCURRENCY-WIRELESS-BSC (Tỷ lệ đồng thời {ratio:.1f}% < 10%)")

    # --------------------------------------------------------------------------
    # 6. KIỂM TRA QUY TẮC CẶP DỰ PHÒNG ACTIVE / STANDBY
    # --------------------------------------------------------------------------
    @classmethod
    def _check_active_standby_rules(
        cls, req: CREvaluationRequest, violations: List[RuleViolation], passed: List[str]
    ):
        if req.is_active_standby_pair:
            # Cấm làm đồng thời 2 node
            if req.simultaneous_active_standby:
                violations.append(
                    RuleViolation(
                        rule_id="RULE-GEN-01-PAIR",
                        severity=RuleSeverity.BLOCKING,
                        message="Quy tắc 1 Node: Nghiêm cấm tác động đồng thời cả 2 node trong cặp Active/Standby! Bắt buộc làm 1 node, theo dõi rồi mới làm node còn lại (khác ngày).",
                        evidence=f"Tác động đồng thời cả 2 node: {req.target_nodes}",
                        regulatory_ref="Phụ lục III, Mục 1, Gạch đầu dòng 2",
                    )
                )
            else:
                passed.append("RULE-GEN-01-PAIR (Tác động tuần tự từng node trong cặp dự phòng)")

            # Bắt buộc switchover test
            if not req.switchover_tested:
                violations.append(
                    RuleViolation(
                        rule_id="RULE-GEN-01-SWITCHOVER",
                        severity=RuleSeverity.WARNING,
                        message="Tác động ảnh hưởng cặp Active/Standby bắt buộc phải thực hiện switchover để kiểm tra chức năng dự phòng hoạt động tốt.",
                        evidence="Chưa đánh dấu hoàn thành switchover test",
                        regulatory_ref="Phụ lục III, Mục 1, Gạch đầu dòng 1",
                    )
                )
            else:
                passed.append("RULE-GEN-01-SWITCHOVER (Đã hoàn thành switchover test)")

    # --------------------------------------------------------------------------
    # 7. KIỂM TRA QUY TẮC THỬ NGHIỆM LẦN ĐẦU & QUY MÔ LỚN
    # --------------------------------------------------------------------------
    @classmethod
    def _check_first_node_and_scale(
        cls, req: CREvaluationRequest, violations: List[RuleViolation], passed: List[str]
    ):
        # Tác động lần đầu / pilot bắt buộc có biên bản LAB
        if req.is_first_node_or_pilot:
            if not req.has_lab_verification:
                violations.append(
                    RuleViolation(
                        rule_id="RULE-GEN-02",
                        severity=RuleSeverity.BLOCKING,
                        message="Tác động thử nghiệm / lần đầu bắt buộc phải có xác nhận đã thử nghiệm thành công trên LAB!",
                        evidence=f"CR ID: {req.cr_id} đánh dấu lần đầu nhưng has_lab_verification = False",
                        regulatory_ref="Phụ lục III, Mục 1, Gạch đầu dòng 14",
                    )
                )
            else:
                passed.append("RULE-GEN-02 (Đã có xác nhận thử nghiệm trên LAB)")

        # Mạng Core thử nghiệm lần đầu không quá 1 triệu thuê bao, mức rủi ro >= 3
        if req.domain == DomainType.MOBILE_CORE and req.is_first_node_or_pilot:
            if req.affected_subscribers > 1_000_000:
                violations.append(
                    RuleViolation(
                        rule_id="RULE-CORE-FIRST-SCALE",
                        severity=RuleSeverity.BLOCKING,
                        message=f"Tác động vào mạng Core thử nghiệm lần đầu không được ảnh hưởng quá 1 triệu thuê bao ({req.affected_subscribers:,} > 1,000,000)!",
                        evidence=f"Thuê bao ảnh hưởng: {req.affected_subscribers:,}",
                        regulatory_ref="Phụ lục III, Mục 1, Gạch đầu dòng 8",
                    )
                )

        # Tác động mạng Core hoặc ảnh hưởng > 1 triệu thuê bao bắt buộc mức rủi ro >= 3 (R3, R2, R1)
        if req.domain == DomainType.MOBILE_CORE or req.affected_subscribers > 1_000_000:
            if req.risk_level == RiskLevel.R4_LOW:
                violations.append(
                    RuleViolation(
                        rule_id="RULE-SCALE-RISK-LEVEL",
                        severity=RuleSeverity.BLOCKING,
                        message="Tác động vào mạng Core hoặc ảnh hưởng trên 1 triệu thuê bao bắt buộc phải xếp từ Mức rủi ro 3 trở lên (không được để Mức 4)!",
                        evidence=f"Mức rủi ro hiện tại: {req.risk_level.value}",
                        regulatory_ref="Phụ lục III, Mục 1, Gạch đầu dòng 9",
                    )
                )
            else:
                passed.append("RULE-SCALE-RISK-LEVEL (Mức rủi ro phù hợp quy mô thuê bao)")

    # --------------------------------------------------------------------------
    # 8. KIỂM TRA SLA THỜI GIAN ROLLBACK
    # --------------------------------------------------------------------------
    @classmethod
    def _check_rollback_sla(
        cls, req: CREvaluationRequest, violations: List[RuleViolation], passed: List[str]
    ):
        # OCS Rating & Chính sách cước: Rollback <= 10 phút
        if req.domain == DomainType.IT_SYSTEMS and any(
            t in req.title.upper() for t in ("RATING", "CHÍNH SÁCH CƯỚC", "GOI CUOC")
        ):
            if req.rollback_duration_minutes > 10:
                violations.append(
                    RuleViolation(
                        rule_id="RULE-ROLLBACK-OCS-RATING",
                        severity=RuleSeverity.BLOCKING,
                        message=f"Kịch bản rollback cấu hình Rating/Chính sách cước OCS bắt buộc phải hoàn thành trong tối đa 10 phút ({req.rollback_duration_minutes}p > 10p)!",
                        evidence=f"Thời gian rollback ước tính: {req.rollback_duration_minutes} phút",
                        regulatory_ref="Phụ lục II, Mục 6.1 (TH1) & Mục 6.4",
                    )
                )
            else:
                passed.append("RULE-ROLLBACK-OCS-RATING (Rollback OCS rating <= 10 phút)")

        # Bankplus, VTPay: Rollback <= 30 phút
        if req.domain == DomainType.IT_SYSTEMS and any(
            t in req.title.upper() for t in ("BANKPLUS", "VTPAY")
        ):
            if req.rollback_duration_minutes > 30:
                violations.append(
                    RuleViolation(
                        rule_id="RULE-ROLLBACK-BANKPLUS",
                        severity=RuleSeverity.BLOCKING,
                        message=f"Thời gian rollback Bankplus / VTPay bắt buộc phải đảm bảo khôi phục dịch vụ tối đa 30 phút ({req.rollback_duration_minutes}p > 30p)!",
                        evidence=f"Thời gian rollback: {req.rollback_duration_minutes} phút",
                        regulatory_ref="Phụ lục III, Mục 2, STT 4",
                    )
                )
            else:
                passed.append("RULE-ROLLBACK-BANKPLUS (Rollback Bankplus/VTPay <= 30 phút)")

    # --------------------------------------------------------------------------
    # 9. KIỂM TRA CỐT LÕI MỤC 9-13 (ỨCTT, SIZING, OPENSTACK, ECAB)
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

        # Mục 9: Tài nguyên ỨCTT bắt buộc có WO cho Tổng trạm
        if cs.uses_uctt_resources and not cs.has_wo_for_central_station:
            violations.append(
                RuleViolation(
                    rule_id="RULE-CORE-UCTT-WO",
                    severity=RuleSeverity.BLOCKING,
                    message="Tác động có sử dụng đến tài nguyên phục vụ ỨCTT nhưng chưa có Work Order (WO) cho Tổng trạm!",
                    evidence="uses_uctt_resources = True, has_wo_for_central_station = False",
                    regulatory_ref="Phụ lục II, Mục 9",
                )
            )
        elif cs.uses_uctt_resources:
            passed.append("RULE-CORE-UCTT-WO (Đã có WO cho Tổng trạm)")

        # Mục 10: Sizing hệ thống bắt buộc có bản ký TTKTTC - VTNet
        if cs.changes_sizing and not cs.has_signed_planning_doc:
            violations.append(
                RuleViolation(
                    rule_id="RULE-CORE-SIZING-DOC",
                    severity=RuleSeverity.BLOCKING,
                    message="Tác động làm thay đổi Sizing hệ thống (tăng/giảm cấu hình, node mạng, cluster) nhưng chưa có bản ký giữa đơn vị phát triển và đơn vị quy hoạch thiết kế (TTKTTC - VTNet)!",
                    evidence="changes_sizing = True, has_signed_planning_doc = False",
                    regulatory_ref="Phụ lục II, Mục 10",
                )
            )
        elif cs.changes_sizing:
            passed.append("RULE-CORE-SIZING-DOC (Đã có văn bản ký duyệt Sizing từ TTKTTC)")

        # Mục 11: Hạ tầng Cloud OpenStack
        if cs.openstack_impacts:
            recs.append(
                f"Lưu ý CAB: CR tác động vào hạ tầng Cloud OpenStack ({', '.join(cs.openstack_impacts)}). Cần đánh giá kỹ ảnh hưởng dịch vụ theo Mục 11."
            )

        # Mục 12: CR bắt buộc phải thành công -> Phải gán đầu mối BO ECAB
        if cs.is_mandatory_success_cr and not cs.ecab_contact_assigned:
            violations.append(
                RuleViolation(
                    rule_id="RULE-CORE-ECAB-CONTACT",
                    severity=RuleSeverity.BLOCKING,
                    message="CR bắt buộc phải thành công (xử lý sự cố, chỉ đạo...) nhưng chưa ghi chú đầu mối BO ECAB để liên hệ khi phát sinh lỗi!",
                    evidence="is_mandatory_success_cr = True, ecab_contact_assigned = None",
                    regulatory_ref="Phụ lục II, Mục 12",
                )
            )
        elif cs.is_mandatory_success_cr:
            passed.append(
                f"RULE-CORE-ECAB-CONTACT (Đã chỉ định đầu mối BO ECAB: {cs.ecab_contact_assigned})"
            )

    # --------------------------------------------------------------------------
    # 10. THẨM ĐỊNH CHUYÊN SÂU CHECKLIST MỤC 6.1 (OCS TRIỂN KHAI MỚI)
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

        # Map từng kết quả audit sang RuleViolation
        for f in ocs_res.audit_findings:
            rule_key = f.item.strip().upper().replace(" ", "-").replace("(", "").replace(")", "").replace("/", "-")
            if f.status == AuditStatus.FAIL:
                violations.append(
                    RuleViolation(
                        rule_id=f"RULE-OCS-6.1-{rule_key}",
                        severity=RuleSeverity.BLOCKING,
                        message=f.message,
                        evidence=f.evidence or f"Checklist 6.1: {f.item}",
                        regulatory_ref="Phụ lục II, Mục 6.1",
                    )
                )
            elif f.status == AuditStatus.WARNING:
                violations.append(
                    RuleViolation(
                        rule_id=f"RULE-OCS-6.1-{rule_key}",
                        severity=RuleSeverity.WARNING,
                        message=f.message,
                        evidence=f.evidence or f"Checklist 6.1: {f.item}",
                        regulatory_ref="Phụ lục II, Mục 6.1",
                    )
                )
            elif f.status == AuditStatus.PASS:
                passed.append(f"RULE-OCS-6.1 ({f.item}: {f.message})")

        if ocs_res.scenario == OCSScenarioType.TH2_TRAFFIC_MIGRATION:
            recs.append(
                "Lưu ý: CR thuộc TH2 Đổ tải, cắt chuyển OCS bắt buộc phải có phê duyệt của Lãnh đạo Phòng BO theo Mục 6.1 STT 5."
            )

        return ocs_res, ocs_res.cab_minutes_text

    # --------------------------------------------------------------------------
    # 11. XÁC ĐỊNH KẾT LUẬN & PHÂN CẤP PHÊ DUYỆT (Điều 5.2 & Phụ lục IV)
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
                "BỊ CHẶN (Vi phạm quy định an toàn CAB - Yêu cầu sửa đổi CR trước khi đánh giá lại)",
            )

        # Phân cấp phê duyệt theo mức độ rủi ro và loại phần tử mạng:
        # Cấp 1: Ban Tổng Giám đốc TCT
        # - Cáp/thiết bị truyền dẫn trục quốc gia, quốc tế
        # - Cơ điện tổng trạm khu vực
        # - IP core lớp P, IGW, POP, RR
        # - CS, PS, CNTT đặc biệt quan trọng (Mức 1)
        if (
            req.risk_level == RiskLevel.R1_VERY_HIGH
            or any(
                term in n.upper() for n in req.target_nodes for term in ("IGW", "POP", "CORE P", "RR")
            )
            or (req.domain == DomainType.TRANSMISSION and "TRỤC QUỐC GIA" in req.title.upper())
        ):
            return (
                CABDecision.REQUIRES_DEPUTY_GD,
                "Ban Tổng Giám đốc Tổng Công ty (Phó Tổng Giám đốc Lê Quang Hiếu) chủ trì & phê duyệt",
            )

        # Cấp 2: Ban Giám đốc Trung tâm (TT VHKTTC / TT KTTC)
        # - Truyền dẫn DWDM huyện, tỉnh, cáp trục liên tỉnh
        # - Cơ điện tổng trạm tỉnh, quốc tế, vệ tinh
        # - IP từ AGG, CT, PE, BRAS, DNS CĐBR, FW, CGNAT, BSC, RNC
        # - Hệ thống CNTT rất quan trọng (Mức 2)
        if (
            req.risk_level == RiskLevel.R2_HIGH
            or any(
                term in n.upper()
                for n in req.target_nodes
                for term in ("AGG", "CT", "PE", "BRAS", "CGNAT", "BSC", "RNC", "DWDM")
            )
        ):
            return (
                CABDecision.REQUIRES_CENTER_DIR,
                "Ban Giám đốc Trung tâm Vận hành Khai thác Toàn cầu chủ trì & phê duyệt",
            )

        # Nếu là CR OCS TH2 Đổ tải, cắt chuyển -> Bắt buộc có phê duyệt của Lãnh đạo Phòng trở lên
        if ocs_res and ocs_res.scenario == OCSScenarioType.TH2_TRAFFIC_MIGRATION:
            return (
                CABDecision.REQUIRES_ROOM_LEAD,
                "Lãnh đạo Phòng BO chuyên mảng (Trưởng/Phó phòng BO/BO3) chủ trì & phê duyệt (Bắt buộc theo Mục 6.1 TH2 Đổ tải)",
            )

        # Cấp 3: Lãnh đạo Phòng (Trưởng/Phó phòng BO/BO3)
        # - Mức 3: Trung bình
        if req.risk_level == RiskLevel.R3_MEDIUM:
            return (
                CABDecision.REQUIRES_ROOM_LEAD,
                "Lãnh đạo Phòng BO chuyên mảng (Trưởng/Phó phòng BO/BO3) chủ trì & phê duyệt",
            )

        # Mức 4: Thấp
        return (
            CABDecision.APPROVED,
            "Phê duyệt danh sách thường trình (Đã đạt đầy đủ điều kiện an toàn CAB)",
        )

    # --------------------------------------------------------------------------
    # 12. TẠO BIÊN BẢN HỌP CAB TỔNG HỢP (Theo chuẩn QĐ 1703)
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
        status_str = "TỪ CHỐI / CẦN KHẮC PHỤC" if is_blocked else "THẨM ĐỊNH ĐẠT YÊU CẦU"
        tw = req.time_window
        lines = [
            "================================================================================",
            "           TỔNG CÔNG TY MẠNG LƯỚI VIETTEL - TRÍCH YẾU BIÊN BẢN HỌP CAB          ",
            "                  (Thẩm định theo Quyết định số 1703/QĐ-VTNet)                  ",
            "================================================================================",
            f"1. THÔNG TIN CR: [{req.cr_id}] - {req.title}",
            f"   - Phân mảng nghiệp vụ : {req.domain.value}",
            f"   - Thiết bị tác động   : {', '.join(req.target_nodes)}",
            f"   - Khu vực / Vùng      : {req.target_region or 'Toàn mạng'}",
            f"   - Mức độ rủi ro       : {req.risk_level.value}",
            f"2. TIẾN TRÌNH THỜI GIAN:",
            f"   - T0 (Sắp lịch)       : {tw.t0_schedulable.strftime('%Y-%m-%d %H:%M')}",
            f"   - T1 (Bắt đầu)        : {tw.t1_execution_start.strftime('%Y-%m-%d %H:%M')}",
            f"   - T2 (Xong post-check): {tw.t2_post_check_done.strftime('%Y-%m-%d %H:%M')}",
            f"   - T3 (Hoàn thành/RB)  : {tw.t3_work_end.strftime('%Y-%m-%d %H:%M')}",
            f"3. KẾT LUẬN CAB          : {decision.value} ({status_str})",
            f"   - Cấp thẩm quyền duyệt: {approval_level}",
        ]
        if violations:
            lines.append("4. CÁC VI PHẠM & CẢNH BÁO AN TOÀN:")
            for v in violations:
                lines.append(f"   [-] [{v.severity.value}] {v.rule_id}: {v.message}")
                lines.append(f"       + Bằng chứng: {v.evidence} (Căn cứ: {v.regulatory_ref})")
        else:
            lines.append("4. TỔNG HỢP KIỂM SOÁT AN TOÀN: 100% điều kiện đạt chuẩn.")

        lines.append("================================================================================")
        return "\n".join(lines)
