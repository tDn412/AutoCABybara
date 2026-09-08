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


class OCSCabEvaluator:
    """
    Automated Evaluation Engine for Viettel IT Application - OCS New Deployment CAB Checklist
    (Mục 6.1: OCS Triển khai mới - Phân loại TH1 Rating & TH2 Đổ tải / Cắt chuyển).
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

        # Kiểm tra thứ tự thời gian
        if not (t0 <= t1 < t2 < t3):
            findings.append(
                AuditFinding(
                    item="Tiến trình thời gian (T0-T3)",
                    status=AuditStatus.FAIL,
                    message="Sai lệch thứ tự thời gian! Bắt buộc: T0 <= T1 < T2 < T3.",
                    evidence=f"T0: {t0.strftime('%H:%M')}, T1: {t1.strftime('%H:%M')}, T2: {t2.strftime('%H:%M')}, T3: {t3.strftime('%H:%M')}",
                )
            )
            is_blocked = True
        else:
            findings.append(
                AuditFinding(
                    item="Tiến trình thời gian (T0-T3)",
                    status=AuditStatus.PASS,
                    message="Thứ tự thời gian T0 <= T1 < T2 < T3 chuẩn xác.",
                    evidence=f"Cửa sổ tác động: {delta_window} phút (Thực thi: {delta_exec}p, Dự phòng: {delta_rollback}p)",
                )
            )

        # Kiểm tra khung giờ bảo dưỡng thấp điểm (Khuyến nghị 00:00 - 05:00)
        if t1.hour >= 5 and t1.hour < 23:
            findings.append(
                AuditFinding(
                    item="Khung giờ thấp điểm viễn thông",
                    status=AuditStatus.WARNING,
                    message=f"Thời gian bắt đầu T1 ({t1.strftime('%H:%M')}) nằm ngoài khung giờ vàng (00:00 - 05:00 sáng).",
                    evidence="Cần giải trình bổ sung với Ban Giám đốc Trung tâm Vận hành.",
                )
            )
        else:
            findings.append(
                AuditFinding(
                    item="Khung giờ thấp điểm viễn thông",
                    status=AuditStatus.PASS,
                    message=f"T1 ({t1.strftime('%H:%M')}) nằm trong khung giờ thấp điểm an toàn mạng lưới.",
                )
            )

        # Kiểm tra thời gian rollback đệm
        if delta_rollback < 10:
            findings.append(
                AuditFinding(
                    item="Thời gian dự phòng Rollback (T3 - T2)",
                    status=AuditStatus.FAIL,
                    message=f"Khoảng thời gian dự phòng ứng cứu T3 - T2 ({delta_rollback} phút) nhỏ hơn ngưỡng bắt buộc 10 phút!",
                    evidence=f"T2={t2.strftime('%H:%M')}, T3={t3.strftime('%H:%M')} => Đệm rollback chỉ có {delta_rollback} phút.",
                )
            )
            is_blocked = True
        else:
            findings.append(
                AuditFinding(
                    item="Thời gian dự phòng Rollback (T3 - T2)",
                    status=AuditStatus.PASS,
                    message=f"Thời gian dự phòng hoàn trả đạt chuẩn ({delta_rollback} phút >= 10 phút).",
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
        # 3. QUALITY & SERVICE IMPACT EVALUATION (Trang 8)
        # ----------------------------------------------------------------------
        cls._evaluate_quality_evidence(req, findings)

        # Tổng hợp trạng thái
        for f in findings:
            if f.status == AuditStatus.FAIL:
                is_blocked = True
            elif f.message.startswith("Cần Lãnh đạo phòng phê duyệt"):
                requires_lead_approval = True

        if is_blocked:
            conclusion = CABConclusion.REJECTED
            conclusion_label = "KHÔNG ĐẠT (TỪ CHỐI TÁC ĐỘNG)"
            can_execute = False
            summary_reason = "Tồn tại điều kiện không đạt hoặc vi phạm nghiêm trọng an toàn OCS."
        elif requires_lead_approval:
            conclusion = CABConclusion.REQUIRES_ROOM_LEAD_APPROVAL
            conclusion_label = "CHỜ LÃNH ĐẠO PHÒNG PHÊ DUYỆT (TH2 ĐỔ TẢI)"
            can_execute = False
            summary_reason = "Tác động đạt toàn bộ chỉ tiêu kỹ thuật nhưng bắt buộc có phê duyệt số của Lãnh đạo phòng."
        else:
            conclusion = CABConclusion.APPROVED
            conclusion_label = "ĐẠT (KHUYẾN NGHỊ TỰ ĐỘNG PHÊ DUYỆT)"
            can_execute = True
            summary_reason = "Đạt 100% các tiêu chí an toàn, thời gian, rollback và kiểm soát mã lỗi theo checklist 6.1."

        # Sinh nội dung biên bản họp CAB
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
                    item="Checklist TH1 Rating",
                    status=AuditStatus.FAIL,
                    message="Thiếu dữ liệu chi tiết cho kịch bản TH1 Khai báo cấu hình rating.",
                )
            )
            return

        # 1. Các object thay đổi có a/h gói khác không?
        if rc.affects_other_packages:
            findings.append(
                AuditFinding(
                    item="Ảnh hưởng chéo Object Rating",
                    status=AuditStatus.FAIL,
                    message="Object thay đổi gây ảnh hưởng đến gói cước khác! Bắt buộc phải tách Object độc lập.",
                    evidence=f"Object trùng lặp: {', '.join(rc.shared_objects) if rc.shared_objects else 'Chưa định danh'}",
                )
            )
        else:
            findings.append(
                AuditFinding(
                    item="Ảnh hưởng chéo Object Rating",
                    status=AuditStatus.PASS,
                    message="Các Object thay đổi hoàn toàn độc lập, không ảnh hưởng đến các gói cước đang chạy.",
                )
            )

        # 2. Logic khai báo đã đáp ứng yêu cầu chưa?
        if not rc.logic_meets_requirement:
            findings.append(
                AuditFinding(
                    item="Logic khai báo nghiệp vụ",
                    status=AuditStatus.FAIL,
                    message="Logic khai báo chưa đáp ứng yêu cầu bài toán nghiệp vụ.",
                )
            )
        else:
            findings.append(
                AuditFinding(
                    item="Logic khai báo nghiệp vụ",
                    status=AuditStatus.PASS,
                    message="Logic tính cước đã được thẩm định đúng theo tài liệu yêu cầu (BRD).",
                )
            )

        # 3. Gói bị thay đổi đã thông báo test nghiệp vụ chưa?
        if not rc.business_test_notified:
            findings.append(
                AuditFinding(
                    item="Thông báo test nghiệp vụ",
                    status=AuditStatus.FAIL,
                    message="Chưa thông báo cho đội kiểm thử nghiệp vụ / QA-UAT tham gia xác nhận.",
                )
            )
        else:
            findings.append(
                AuditFinding(
                    item="Thông báo test nghiệp vụ",
                    status=AuditStatus.PASS,
                    message="Đã có biên bản bàn giao và thông báo cho đội test nghiệp vụ.",
                )
            )

        # 4. Hướng dẫn thực hiện
        if not rc.followed_guideline:
            findings.append(
                AuditFinding(
                    item="Tuân thủ Hướng dẫn vận hành",
                    status=AuditStatus.WARNING,
                    message="Chưa tuân thủ đầy đủ Hướng dẫn vận hành tiêu chuẩn (SOP).",
                )
            )
        else:
            findings.append(
                AuditFinding(
                    item="Tuân thủ Hướng dẫn vận hành",
                    status=AuditStatus.PASS,
                    message="Thực hiện đúng theo quy trình Hướng dẫn cấu hình chuẩn.",
                )
            )

        # 5. Kịch bản rollback đầy đủ và xong trong 10p không?
        if not rc.rollback_ready_under_10min or rc.rollback_duration_minutes > 10:
            findings.append(
                AuditFinding(
                    item="Kịch bản Rollback TH1 (<= 10 phút)",
                    status=AuditStatus.FAIL,
                    message=f"Kịch bản rollback không đảm bảo hoàn tất trong 10 phút (Ước tính: {rc.rollback_duration_minutes} phút).",
                    evidence="Yêu cầu tối ưu script khôi phục hoặc chuẩn bị bản backup snapshot DB.",
                )
            )
        else:
            findings.append(
                AuditFinding(
                    item="Kịch bản Rollback TH1 (<= 10 phút)",
                    status=AuditStatus.PASS,
                    message=f"Kịch bản rollback đầy đủ, thời gian khôi phục ước tính: {rc.rollback_duration_minutes} phút (<= 10p).",
                )
            )

    @classmethod
    def _evaluate_th2_migration(cls, req: OCSCabChecklistRequest, findings: list[AuditFinding]):
        mc = req.migration_checklist
        if not mc:
            findings.append(
                AuditFinding(
                    item="Checklist TH2 Đổ tải / Cắt chuyển",
                    status=AuditStatus.FAIL,
                    message="Thiếu dữ liệu chi tiết cho kịch bản TH2 Đổ tải, cắt chuyển.",
                )
            )
            return

        # 1. Có p/a rollback không?
        if not mc.has_rollback_plan:
            findings.append(
                AuditFinding(
                    item="Phương án Rollback Cắt chuyển",
                    status=AuditStatus.FAIL,
                    message="Chưa có phương án rollback cho quá trình cắt chuyển / chuyển dịch tải!",
                )
            )
        else:
            findings.append(
                AuditFinding(
                    item="Phương án Rollback Cắt chuyển",
                    status=AuditStatus.PASS,
                    message="Đã có phương án hoàn trả luồng lưu lượng (Revert routing/DRA).",
                )
            )

        # 2. Đã thử nghiệm chưa?
        if not mc.is_piloted:
            findings.append(
                AuditFinding(
                    item="Thử nghiệm trước (Pilot)",
                    status=AuditStatus.WARNING,
                    message="Chưa thử nghiệm trên tập thuê bao hoa tiêu (Pilot subset). Cần giám sát chặt.",
                )
            )
        else:
            findings.append(
                AuditFinding(
                    item="Thử nghiệm trước (Pilot)",
                    status=AuditStatus.PASS,
                    message="Đã thử nghiệm thành công trên cụm pilot.",
                )
            )

        # 3. Đã test trên testbed chưa?
        if not mc.tested_on_testbed:
            findings.append(
                AuditFinding(
                    item="Đo kiểm trên Testbed",
                    status=AuditStatus.FAIL,
                    message="Bắt buộc phải đo kiểm tải và chức năng trên môi trường Testbed/Staging trước khi tác động!",
                )
            )
        else:
            findings.append(
                AuditFinding(
                    item="Đo kiểm trên Testbed",
                    status=AuditStatus.PASS,
                    message="Đã nghiệm thu đo kiểm trên Testbed.",
                    evidence=mc.testbed_report_url or "Log testbed đính kèm MOP",
                )
            )

        # 4. Kịch bản runbook phối hợp liên hệ thống
        if not mc.has_cross_system_runbook:
            findings.append(
                AuditFinding(
                    item="Runbook phối hợp liên hệ thống",
                    status=AuditStatus.FAIL,
                    message="Thiếu kịch bản Runbook phối hợp giữa các hệ thống (OCS, DRA, BSS, CRM) và liên kết CR!",
                )
            )
        else:
            findings.append(
                AuditFinding(
                    item="Runbook phối hợp liên hệ thống",
                    status=AuditStatus.PASS,
                    message="Đã có Runbook đồng bộ đa hệ thống.",
                    evidence=f"CR liên quan: {', '.join(mc.cross_system_cr_ids) if mc.cross_system_cr_ids else 'Đã khớp'}",
                )
            )

        # 5. P/a thực hiện đã đảm bảo không ảnh hưởng dịch vụ chưa?
        if not mc.service_impact_prevented:
            findings.append(
                AuditFinding(
                    item="Phương án đảm bảo dịch vụ",
                    status=AuditStatus.FAIL,
                    message="Phương án thực hiện chưa chứng minh được khả năng bảo toàn dịch vụ (Zero Outage).",
                )
            )
        else:
            findings.append(
                AuditFinding(
                    item="Phương án đảm bảo dịch vụ",
                    status=AuditStatus.PASS,
                    message="Phương án chuyển mạch bảo toàn phiên cước đang hoạt động.",
                )
            )

        # 6. CAB với lãnh đạo phòng
        if not mc.room_lead_cab_approved:
            findings.append(
                AuditFinding(
                    item="Phê duyệt của Lãnh đạo phòng",
                    status=AuditStatus.WARNING,
                    message="Cần Lãnh đạo phòng phê duyệt (Chưa có chữ ký duyệt của Trưởng/Phó phòng cho kịch bản TH2).",
                    evidence="Chuyển tiếp trạng thái: REQUIRES_ROOM_LEAD_APPROVAL",
                )
            )
        else:
            findings.append(
                AuditFinding(
                    item="Phê duyệt của Lãnh đạo phòng",
                    status=AuditStatus.PASS,
                    message="Đã có xác nhận phê duyệt trực tiếp của Lãnh đạo phòng.",
                )
            )

    @classmethod
    def _evaluate_quality_evidence(cls, req: OCSCabChecklistRequest, findings: list[AuditFinding]):
        qe = req.quality_checklist

        # 1. Có checklist thăng giáng mã lỗi không?
        if not qe.has_error_code_baseline:
            findings.append(
                AuditFinding(
                    item="Checklist Thăng giáng mã lỗi (Trang 8)",
                    status=AuditStatus.FAIL,
                    message="Bắt buộc phải có Checklist giám sát thăng giáng mã lỗi Diameter (Gy/Ro) trước và sau tác động!",
                )
            )
        else:
            findings.append(
                AuditFinding(
                    item="Checklist Thăng giáng mã lỗi (Trang 8)",
                    status=AuditStatus.PASS,
                    message="Đã thiết lập baseline theo dõi thăng giáng mã lỗi Diameter.",
                    evidence=f"Baseline lỗi hiện tại: {qe.diameter_baseline_error_rate}%" if qe.diameter_baseline_error_rate is not None else "Đã kết nối Prometheus API",
                )
            )

        # 2. Xác định ảnh hưởng dịch vụ
        if qe.service_impact_identified and qe.service_impact_detail:
            findings.append(
                AuditFinding(
                    item="Chi tiết ảnh hưởng dịch vụ",
                    status=AuditStatus.WARNING,
                    message=f"Có ảnh hưởng dịch vụ cục bộ: {qe.service_impact_detail}",
                )
            )
        else:
            findings.append(
                AuditFinding(
                    item="Chi tiết ảnh hưởng dịch vụ",
                    status=AuditStatus.PASS,
                    message="Không gây gián đoạn hoặc suy giảm dịch vụ của khách hàng.",
                )
            )

        # 3. Tác động có ảnh hưởng đến thiết kế, sizing không? (Phải chứng minh bằng kết quả đo/test)
        if qe.sizing_capacity_affected:
            if not qe.sizing_proven_by_test:
                findings.append(
                    AuditFinding(
                        item="Chứng minh Sizing & Capacity (Trang 8)",
                        status=AuditStatus.FAIL,
                        message="Tác động có ảnh hưởng đến sizing nhưng KHÔNG có kết quả đo test TPS/CPU chứng minh!",
                        evidence="Quy tắc CAB: Mọi thay đổi sizing phải được chứng minh bằng kết quả đo cụ thể.",
                    )
                )
            else:
                findings.append(
                    AuditFinding(
                        item="Chứng minh Sizing & Capacity (Trang 8)",
                        status=AuditStatus.PASS,
                        message="Đã chứng minh sizing bằng kết quả benchmark đo tải cụ thể.",
                        evidence=qe.sizing_evidence_summary or "Đã có báo cáo TPS Seagull/Locust",
                    )
                )
        else:
            findings.append(
                AuditFinding(
                    item="Chứng minh Sizing & Capacity (Trang 8)",
                    status=AuditStatus.PASS,
                    message="Tác động không làm thay đổi sizing kiến trúc hay tiêu tốn thêm tài nguyên máy chủ.",
                )
            )

        # 4. Ảnh hưởng đến dịch vụ, giám sát, KPI, hướng dẫn xử lý lỗi
        if not qe.ops_kpi_monitoring_assured:
            findings.append(
                AuditFinding(
                    item="Giám sát KPI & Hướng dẫn xử lý sự cố",
                    status=AuditStatus.FAIL,
                    message="Chưa có phương án cập nhật cảnh báo giám sát, ngưỡng KPI và tài liệu xử lý sự cố (Runbook) cho trực ca.",
                )
            )
        else:
            findings.append(
                AuditFinding(
                    item="Giám sát KPI & Hướng dẫn xử lý sự cố",
                    status=AuditStatus.PASS,
                    message="Đã chuẩn bị sẵn phương án giám sát KPI, cảnh báo và hướng dẫn xử lý lỗi cho NOC/BO.",
                )
            )

        # 5. Kịch bản test đủ dịch vụ theo phụ lục testcase
        if qe.test_scenario_coverage != ServiceCoverageStatus.ASSURED:
            findings.append(
                AuditFinding(
                    item="Độ bao phủ Kịch bản Test dịch vụ",
                    status=AuditStatus.FAIL,
                    message="Kịch bản kiểm thử KHÔNG đảm bảo bao phủ đầy đủ các dịch vụ (Voice, SMS, Data 4G/5G, VAS, Roaming)!",
                )
            )
        else:
            findings.append(
                AuditFinding(
                    item="Độ bao phủ Kịch bản Test dịch vụ",
                    status=AuditStatus.PASS,
                    message="Kịch bản test đảm bảo 100% các dịch vụ trọng yếu theo phụ lục testcase.",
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
            "TH1: Khai báo cấu hình Rating"
            if req.scenario == OCSScenarioType.TH1_RATING_CONFIG
            else "TH2: Đổ tải, cắt chuyển lưu lượng"
        )
        passed_count = sum(1 for f in findings if f.status == AuditStatus.PASS)
        fail_count = sum(1 for f in findings if f.status == AuditStatus.FAIL)
        warn_count = sum(1 for f in findings if f.status == AuditStatus.WARNING)

        text = [
            f"=== TRÍCH YẾU BIÊN BẢN HỌP HỘI ĐỒNG CAB OCS ===",
            f"Mã CR: {req.cr_id} | Tên: {req.title}",
            f"Phân hệ: {req.subsystem} ({scenario_name})",
            f"Cửa sổ tác động: T1 ({req.time_window.t1_execution_start.strftime('%H:%M')}) -> T3 ({req.time_window.t3_work_end.strftime('%H:%M')}) | Tổng: {delta_window}p (Thực thi: {delta_exec}p, Rollback: {delta_rollback}p)",
            f"Chỉ số an toàn: Đạt {passed_count}/{len(findings)} tiêu chí (Cảnh báo: {warn_count}, Vi phạm: {fail_count})",
            f"KẾT LUẬN CỦA CAB: {conclusion_label}",
        ]
        if fail_count > 0:
            text.append("\n[CÁC ĐIỂM CHƯA ĐẠT CẦN KHẮC PHỤC TRƯỚC KHI TRÌNH LẠI]:")
            for f in findings:
                if f.status == AuditStatus.FAIL:
                    text.append(f"- {f.item}: {f.message} ({f.evidence or 'Thiếu minh chứng'})")
        elif conclusion == CABConclusion.REQUIRES_ROOM_LEAD_APPROVAL:
            text.append("\n[GHI CHÚ HỘI ĐỒNG]: Kỹ thuật đạt chuẩn. Yêu cầu gửi phiếu xin chữ ký số của Trưởng phòng.")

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

        # Preset 1: TH1 Rating - ĐẠT CHUẨN
        p1 = OCSCabChecklistRequest(
            cr_id="CR-OCS-2026-081",
            title="Khai báo gói cước 5G FastData Ultra (Rating Engine)",
            subsystem="6.1. OCS triển khai mới",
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
                sizing_evidence_summary="Tải rating bổ sung tăng < 1.2% CPU blade",
                ops_kpi_monitoring_assured=True,
                test_scenario_coverage=ServiceCoverageStatus.ASSURED,
            ),
        )

        # Preset 2: TH1 Rating - VI PHẠM (Rollback > 10p, trùng object với gói V90, chưa báo test nghiệp vụ)
        t2_bad = datetime(2026, 9, 10, 1, 55, tzinfo=timezone.utc)
        t3_bad = datetime(2026, 9, 10, 2, 0, tzinfo=timezone.utc)  # rollback only 5 min!
        p2 = OCSCabChecklistRequest(
            cr_id="CR-OCS-2026-082",
            title="Sửa ma trận cước giờ cao điểm (Chưa cô lập Object)",
            subsystem="6.1. OCS triển khai mới",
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
                business_test_notified=False,  # chưa thông báo
                followed_guideline=True,
                rollback_ready_under_10min=False,  # rollback lâu
                rollback_duration_minutes=18,
            ),
            quality_checklist=QualityEvidenceChecklist(
                has_error_code_baseline=False,  # thiếu baseline mã lỗi
                diameter_baseline_error_rate=None,
                service_impact_identified=True,
                service_impact_detail="Nguy cơ trừ cước nhầm gói combo V90",
                sizing_capacity_affected=True,
                sizing_proven_by_test=False,  # không có đo test sizing
                sizing_evidence_summary=None,
                ops_kpi_monitoring_assured=False,
                test_scenario_coverage=ServiceCoverageStatus.NOT_ASSURED,
            ),
        )

        # Preset 3: TH2 Đổ tải cắt chuyển - CHỜ LÃNH ĐẠO PHÒNG DUYỆT
        p3 = OCSCabChecklistRequest(
            cr_id="CR-OCS-2026-095",
            title="Đổ tải chuyển dịch dải thuê bao sang cụm OCS Shard 04",
            subsystem="6.1. OCS triển khai mới",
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
                room_lead_cab_approved=False,  # Chưa có chữ ký Trưởng phòng
            ),
            quality_checklist=QualityEvidenceChecklist(
                has_error_code_baseline=True,
                diameter_baseline_error_rate=0.12,
                service_impact_identified=False,
                service_impact_detail=None,
                sizing_capacity_affected=True,
                sizing_proven_by_test=True,
                sizing_evidence_summary="Testbed đạt 45.000 TPS tại 99th latency < 8ms",
                ops_kpi_monitoring_assured=True,
                test_scenario_coverage=ServiceCoverageStatus.ASSURED,
            ),
        )

        return {
            "th1_pass": p1,
            "th1_violation": p2,
            "th2_migration": p3,
        }
