from __future__ import annotations

from datetime import datetime
import pytest

from app.rules import (
    CABDecision,
    CoreSafeguards,
    CREvaluationRequest,
    DeterministicCABEngine,
    DomainType,
    RiskLevel,
    RuleSeverity,
    TimeWindow,
)


def make_time_window(
    start_hour: int = 1,
    start_minute: int = 0,
    post_check_hour: int = 2,
    post_check_minute: int = 0,
    end_hour: int = 2,
    end_minute: int = 30,
    day: int = 12,
    month: int = 7,
    year: int = 2026,
) -> TimeWindow:
    t0 = datetime(year, month, day, 0, 30)
    t1 = datetime(year, month, day, start_hour, start_minute)
    t2 = datetime(year, month, day, post_check_hour, post_check_minute)
    t3 = datetime(year, month, day, end_hour, end_minute)
    return TimeWindow(
        t0_schedulable=t0,
        t1_execution_start=t1,
        t2_post_check_done=t2,
        t3_work_end=t3,
    )


def make_base_request(
    cr_id: str = "CR-TEST-001",
    title: str = "Nâng cấp bảo trì định kỳ switch truy nhập",
    domain: DomainType = DomainType.IP_BROADBAND,
    nodes: list[str] | None = None,
    risk_level: RiskLevel = RiskLevel.R4_LOW,
    time_window: TimeWindow | None = None,
) -> CREvaluationRequest:
    tw = time_window or make_time_window()
    return CREvaluationRequest(
        cr_id=cr_id,
        title=title,
        domain=domain,
        target_nodes=nodes or ["SW-ACCESS-01"],
        risk_level=risk_level,
        time_window=tw,
        core_safeguards=CoreSafeguards(),
    )


class TestDeterministicCABEngine:
    def test_valid_routine_cr_approved(self):
        """CR thường trình ban đêm, không vi phạm bất kỳ quy tắc nào -> APPROVED."""
        req = make_base_request()
        res = DeterministicCABEngine.evaluate(req)
        assert res.is_blocked is False
        assert res.decision == CABDecision.APPROVED
        assert len(res.violations) == 0
        assert any("RULE-TIME-SEQ-01" in p for p in res.passed_rules)

    def test_invalid_time_sequence_rejected(self):
        """T2 > T3 (hoàn thành sau thời gian kết thúc công việc) -> Bị chặn."""
        # t2 is 03:30, t3 is 02:00 -> invalid!
        tw = TimeWindow(
            t0_schedulable=datetime(2026, 7, 12, 0, 30),
            t1_execution_start=datetime(2026, 7, 12, 1, 0),
            t2_post_check_done=datetime(2026, 7, 12, 3, 30),
            t3_work_end=datetime(2026, 7, 12, 2, 0),
        )
        req = make_base_request(time_window=tw)
        res = DeterministicCABEngine.evaluate(req)
        assert res.is_blocked is True
        assert res.decision == CABDecision.REJECTED
        rule_ids = [v.rule_id for v in res.violations]
        assert "RULE-TIME-SEQ-01" in rule_ids

    def test_electro_mechanical_daytime_blocked(self):
        """Cơ điện tổng trạm tác động ban ngày (10:00 - 12:00) -> Bị chặn tuyệt đối."""
        tw = make_time_window(start_hour=10, post_check_hour=11, end_hour=12)
        req = make_base_request(
            domain=DomainType.ELECTRO_MECHANICAL,
            title="Bảo dưỡng UPS và ATS tổng trạm Hà Nội",
            nodes=["UPS-CENTRAL-HN-01"],
            time_window=tw,
        )
        res = DeterministicCABEngine.evaluate(req)
        assert res.is_blocked is True
        rule_ids = [v.rule_id for v in res.violations]
        assert "RULE-ELECTRO-POWER-NIGHT" in rule_ids

    def test_general_daytime_non_isolated_blocked(self):
        """Tác động ban ngày trên thiết bị chưa cô lập hoàn toàn -> Bị chặn."""
        tw = make_time_window(start_hour=9, post_check_hour=10, end_hour=11)
        req = make_base_request(
            domain=DomainType.IP_BROADBAND,
            title="Nâng cấp phần mềm router",
            time_window=tw,
        )
        req.is_isolated_no_load = False
        res = DeterministicCABEngine.evaluate(req)
        assert res.is_blocked is True
        rule_ids = [v.rule_id for v in res.violations]
        assert "RULE-GEN-03" in rule_ids

    def test_general_daytime_isolated_passed(self):
        """Tác động ban ngày trên node ĐÃ cô lập hoàn toàn, không mang tải -> Chấp nhận."""
        tw = make_time_window(start_hour=9, post_check_hour=10, end_hour=11)
        req = make_base_request(
            domain=DomainType.IP_BROADBAND,
            title="Cấu hình thiết bị LAB / cô lập",
            time_window=tw,
        )
        req.is_isolated_no_load = True
        res = DeterministicCABEngine.evaluate(req)
        assert res.is_blocked is False
        assert any("RULE-GEN-03" in p for p in res.passed_rules)

    def test_mobile_core_rehearsal_start_time(self):
        """Diễn tập mạng Core bắt đầu trước 01:00 (ví dụ: 00:30) -> Bị chặn."""
        tw = TimeWindow(
            t0_schedulable=datetime(2026, 7, 12, 0, 0),
            t1_execution_start=datetime(2026, 7, 12, 0, 30),
            t2_post_check_done=datetime(2026, 7, 12, 2, 0),
            t3_work_end=datetime(2026, 7, 12, 3, 0),
        )
        req = make_base_request(
            domain=DomainType.MOBILE_CORE,
            title="Diễn tập chuyển mạng lõi Core IMS",
            nodes=["IMS-CSCF-01"],
            time_window=tw,
        )
        req.is_core_rehearsal = True
        res = DeterministicCABEngine.evaluate(req)
        assert res.is_blocked is True
        assert "RULE-TIME-CORE-REHEARSAL" in [v.rule_id for v in res.violations]

    def test_mobile_core_high_risk_curfew(self):
        """Tác động Core mức cao (restart node/DB) hoàn thành sau 01:30 (ví dụ: 02:00) -> Bị chặn."""
        tw = make_time_window(start_hour=1, post_check_hour=2, end_hour=2, end_minute=30)
        req = make_base_request(
            domain=DomainType.MOBILE_CORE,
            title="Khởi động lại node HLR và switchover database",
            nodes=["HLR-NODE-01"],
            risk_level=RiskLevel.R2_HIGH,
            time_window=tw,
        )
        res = DeterministicCABEngine.evaluate(req)
        assert res.is_blocked is True
        assert "RULE-TIME-CORE-HIGH" in [v.rule_id for v in res.violations]

    def test_vendor_nokia_bsc_deadline(self):
        """Vendor Nokia tác động BSC/RNC kết thúc sau 01:00 (ví dụ: 01:30) -> Bị chặn."""
        tw = make_time_window(start_hour=0, start_minute=30, post_check_hour=1, post_check_minute=30, end_hour=2)
        req = make_base_request(
            domain=DomainType.WIRELESS,
            title="Nâng cấp phần mềm BSC Nokia khu vực 1",
            nodes=["BSC-NOKIA-HN01"],
            time_window=tw,
        )
        res = DeterministicCABEngine.evaluate(req)
        assert res.is_blocked is True
        assert "RULE-VENDOR-NOKIA-BSC" in [v.rule_id for v in res.violations]

    def test_ocs_maintenance_deadline(self):
        """Bảo dưỡng OCS kết thúc sau 01:30 (ví dụ: 02:00) -> Bị chặn."""
        tw = make_time_window(start_hour=0, start_minute=30, post_check_hour=2, end_hour=2, end_minute=30)
        req = make_base_request(
            domain=DomainType.IT_SYSTEMS,
            title="Bảo dưỡng định kỳ cơ sở dữ liệu OCS Rating",
            nodes=["OCS-RATING-DB01"],
            time_window=tw,
        )
        res = DeterministicCABEngine.evaluate(req)
        assert res.is_blocked is True
        assert "RULE-TIME-OCS-MAINTENANCE" in [v.rule_id for v in res.violations]

    def test_it_critical_deadline(self):
        """Hệ thống CNTT đặc biệt quan trọng kết thúc sau 03:30 (ví dụ: 04:00) -> Bị chặn."""
        tw = make_time_window(start_hour=1, post_check_hour=3, post_check_minute=45, end_hour=4)
        req = make_base_request(
            domain=DomainType.IT_SYSTEMS,
            title="Nâng cấp core Billing VTPay",
            nodes=["VTPAY-APP-01"],
            risk_level=RiskLevel.R1_VERY_HIGH,
            time_window=tw,
        )
        res = DeterministicCABEngine.evaluate(req)
        assert res.is_blocked is True
        assert "RULE-TIME-IT-CRITICAL" in [v.rule_id for v in res.violations]

    def test_tv_reboot_curfew(self):
        """Khởi động lại hệ thống Headend truyền hình lúc 03:00 (ngoài khung 01:00 - 02:30) -> Bị chặn."""
        tw = make_time_window(start_hour=2, start_minute=45, post_check_hour=3, post_check_minute=15, end_hour=3, end_minute=30)
        req = make_base_request(
            domain=DomainType.TELEVISION,
            title="Khởi động lại cụm HeadEnd TV360 OTT",
            nodes=["TV-HEADEND-01"],
            time_window=tw,
        )
        res = DeterministicCABEngine.evaluate(req)
        assert res.is_blocked is True
        assert "RULE-TIME-TV-REBOOT" in [v.rule_id for v in res.violations]

    def test_billing_blackout_blocking(self):
        """Tác động vào AAA / BRAS vào đêm 20 (ngày chặn cước) -> Bị chặn tuyệt đối."""
        # Day 20
        tw = make_time_window(day=20, start_hour=1, post_check_hour=2, end_hour=2, end_minute=30)
        req = make_base_request(
            domain=DomainType.IP_BROADBAND,
            title="Nâng cấp phiên bản router BRAS",
            nodes=["BRAS-HNI-01"],
            time_window=tw,
        )
        req.is_billing_cutover_service = True
        res = DeterministicCABEngine.evaluate(req)
        assert res.is_blocked is True
        assert "RULE-BLACKOUT-BILLING" in [v.rule_id for v in res.violations]

    def test_billing_blackout_warning(self):
        """Tác động vào Bankplus/Payment vào đêm 25 (ngày chặn cước) -> Cảnh báo WARNING."""
        tw = make_time_window(day=25, start_hour=1, post_check_hour=2, end_hour=2, end_minute=30)
        req = make_base_request(
            domain=DomainType.IT_SYSTEMS,
            title="Cập nhật cấu hình dịch vụ Bankplus",
            nodes=["BANKPLUS-GW-01"],
            time_window=tw,
        )
        res = DeterministicCABEngine.evaluate(req)
        # Warning does not block if no BLOCKING violation exists
        rule_ids = [v.rule_id for v in res.violations]
        assert "RULE-BLACKOUT-BILLING-WARNING" in rule_ids
        assert any(v.severity == RuleSeverity.WARNING for v in res.violations)

    def test_concurrency_agg_ct_limit(self):
        """Tác động AGG/CT >= 10% cùng khu vực (ví dụ 2/10 = 20%) -> Bị chặn."""
        req = make_base_request(
            domain=DomainType.IP_BROADBAND,
            title="Bảo dưỡng switch AGG",
            nodes=["AGG-DAN-01"],
        )
        req.concurrent_nodes_in_region = 2
        req.total_nodes_in_region = 10
        res = DeterministicCABEngine.evaluate(req)
        assert res.is_blocked is True
        assert "RULE-CONCURRENCY-AGG-CT" in [v.rule_id for v in res.violations]

    def test_concurrency_wireless_bsc_limit(self):
        """Tác động BSC/RNC >= 10% khu vực phục vụ (ví dụ 1/5 = 20%) -> Bị chặn."""
        req = make_base_request(
            domain=DomainType.WIRELESS,
            title="Điều chỉnh tham số RNC",
            nodes=["RNC-HCM-01"],
        )
        req.concurrent_nodes_in_region = 1
        req.total_nodes_in_region = 5
        res = DeterministicCABEngine.evaluate(req)
        assert res.is_blocked is True
        assert "RULE-CONCURRENCY-WIRELESS-BSC" in [v.rule_id for v in res.violations]

    def test_active_standby_simultaneous_blocked(self):
        """Tác động đồng thời cả 2 node trong cặp Active/Standby -> Bị chặn."""
        req = make_base_request(
            domain=DomainType.IP_BROADBAND,
            title="Nâng cấp firmware cặp Firewall Active/Standby",
            nodes=["FW-PRD-01", "FW-PRD-02"],
        )
        req.is_active_standby_pair = True
        req.simultaneous_active_standby = True
        res = DeterministicCABEngine.evaluate(req)
        assert res.is_blocked is True
        assert "RULE-GEN-01-PAIR" in [v.rule_id for v in res.violations]

    def test_active_standby_missing_switchover_warning(self):
        """Tác động 1 node Active/Standby nhưng chưa test switchover -> Cảnh báo WARNING."""
        req = make_base_request(
            domain=DomainType.IP_BROADBAND,
            title="Nâng cấp firmware Firewall Standby node",
            nodes=["FW-PRD-02"],
        )
        req.is_active_standby_pair = True
        req.simultaneous_active_standby = False
        req.switchover_tested = False
        res = DeterministicCABEngine.evaluate(req)
        assert "RULE-GEN-01-SWITCHOVER" in [v.rule_id for v in res.violations]

    def test_first_node_requires_lab(self):
        """Tác động tính năng mới lần đầu / pilot nhưng chưa kiểm tra LAB -> Bị chặn."""
        req = make_base_request(
            domain=DomainType.MOBILE_CORE,
            title="Triển khai tính năng 5G VoNR đầu tiên",
            nodes=["AMF-01"],
        )
        req.is_first_node_or_pilot = True
        req.has_lab_verification = False
        res = DeterministicCABEngine.evaluate(req)
        assert res.is_blocked is True
        assert "RULE-GEN-02" in [v.rule_id for v in res.violations]

    def test_scale_requires_risk_level_r1(self):
        """Tác động ảnh hưởng > 1,000,000 thuê bao nhưng chỉ khai báo R4 -> Bị chặn (phải xếp R3 trở lên)."""
        req = make_base_request(
            domain=DomainType.IT_SYSTEMS,
            title="Nâng cấp hệ thống Billing toàn quốc",
            nodes=["BILLING-MAIN"],
            risk_level=RiskLevel.R4_LOW,
        )
        req.affected_subscribers = 1_500_000
        res = DeterministicCABEngine.evaluate(req)
        assert res.is_blocked is True
        assert "RULE-SCALE-RISK-LEVEL" in [v.rule_id for v in res.violations]

    def test_rollback_sla_ocs_rating_exceeded(self):
        """Thời gian rollback OCS rating quá 10 phút (ví dụ 15 phút) -> Bị chặn."""
        req = make_base_request(
            domain=DomainType.IT_SYSTEMS,
            title="Thay đổi ma trận cước OCS Rating chính sách mới",
            nodes=["OCS-RATING-ENGINE-01"],
        )
        req.rollback_duration_minutes = 15
        res = DeterministicCABEngine.evaluate(req)
        assert res.is_blocked is True
        assert "RULE-ROLLBACK-OCS-RATING" in [v.rule_id for v in res.violations]

    def test_rollback_sla_bankplus_exceeded(self):
        """Thời gian rollback Bankplus / VTPay quá 30 phút (ví dụ 45 phút) -> Bị chặn."""
        req = make_base_request(
            domain=DomainType.IT_SYSTEMS,
            title="Cập nhật core thanh toán Bankplus",
            nodes=["VTPAY-CORE-01"],
        )
        req.rollback_duration_minutes = 45
        res = DeterministicCABEngine.evaluate(req)
        assert res.is_blocked is True
        assert "RULE-ROLLBACK-BANKPLUS" in [v.rule_id for v in res.violations]

    def test_core_safeguards_uctt_missing_wo(self):
        """Dùng tài nguyên ỨCTT nhưng chưa có WO Tổng trạm -> Bị chặn."""
        req = make_base_request(
            domain=DomainType.MOBILE_CORE,
            title="Chuyển hướng lưu lượng ỨCTT trạm Hải Phòng",
            nodes=["MSC-HP-01"],
        )
        req.core_safeguards.uses_uctt_resources = True
        req.core_safeguards.has_wo_for_central_station = False
        res = DeterministicCABEngine.evaluate(req)
        assert res.is_blocked is True
        assert "RULE-CORE-UCTT-WO" in [v.rule_id for v in res.violations]

    def test_core_safeguards_sizing_missing_doc(self):
        """Thay đổi cấu hình sizing nhưng thiếu văn bản ký duyệt giữa ĐVPT và TTKTTC -> Bị chặn."""
        req = make_base_request(
            domain=DomainType.IT_SYSTEMS,
            title="Mở rộng sizing cụm Kafka sang cụm mới",
            nodes=["KAFKA-CLUSTER-01"],
        )
        req.core_safeguards.changes_sizing = True
        req.core_safeguards.has_signed_planning_doc = False
        res = DeterministicCABEngine.evaluate(req)
        assert res.is_blocked is True
        assert "RULE-CORE-SIZING-DOC" in [v.rule_id for v in res.violations]

    def test_core_safeguards_mandatory_cr_missing_ecab(self):
        """CR bắt buộc thành công nhưng chưa chỉ định đầu mối BO ECAB -> Bị chặn."""
        req = make_base_request(
            domain=DomainType.MOBILE_CORE,
            title="Xử lý khẩn cấp theo chỉ đạo PTGĐ",
            nodes=["SGSN-01"],
        )
        req.core_safeguards.is_mandatory_success_cr = True
        req.core_safeguards.ecab_contact_assigned = None
        res = DeterministicCABEngine.evaluate(req)
        assert res.is_blocked is True
        assert "RULE-CORE-ECAB-CONTACT" in [v.rule_id for v in res.violations]

    def test_approval_routing_deputy_gd(self):
        """CR Mức 1 hoặc tác động thiết bị IGW / Cáp trục quốc gia -> Cần Ban TGĐ phê duyệt."""
        req = make_base_request(
            domain=DomainType.IP_BROADBAND,
            title="Bảo dưỡng router cổng quốc tế IGW",
            nodes=["ROUTER-IGW-01"],
            risk_level=RiskLevel.R1_VERY_HIGH,
        )
        res = DeterministicCABEngine.evaluate(req)
        assert res.is_blocked is False
        assert res.decision == CABDecision.REQUIRES_DEPUTY_GD

    def test_approval_routing_center_dir(self):
        """CR Mức 2 hoặc tác động thiết bị BRAS / AGG -> Cần Ban Giám đốc Trung tâm phê duyệt."""
        req = make_base_request(
            domain=DomainType.IP_BROADBAND,
            title="Nâng cấp phần mềm AGG",
            nodes=["AGG-HNI-01"],
            risk_level=RiskLevel.R2_HIGH,
        )
        req.concurrent_nodes_in_region = 1
        req.total_nodes_in_region = 20  # 5% < 10%
        res = DeterministicCABEngine.evaluate(req)
        assert res.is_blocked is False
        assert res.decision == CABDecision.REQUIRES_CENTER_DIR

    def test_approval_routing_room_lead(self):
        """CR Mức 3 -> Cần Lãnh đạo Phòng BO phê duyệt."""
        req = make_base_request(
            domain=DomainType.IP_BROADBAND,
            title="Cập nhật ACL phân đoạn mạng",
            nodes=["SW-DIST-01"],
            risk_level=RiskLevel.R3_MEDIUM,
        )
        res = DeterministicCABEngine.evaluate(req)
        assert res.is_blocked is False
        assert res.decision == CABDecision.REQUIRES_ROOM_LEAD

    def test_integrated_ocs_6_1_th1_rating_pass(self):
        """Tích hợp OCS Checklist 6.1 TH1 Khai báo cấu hình rating hợp lệ -> APPROVED và sinh biên bản CAB."""
        from app.mop.ocs_evaluator import OCSCabEvaluator
        preset = OCSCabEvaluator.get_presets()["th1_pass"]
        req = make_base_request(
            cr_id="CR-2026-OCS-001",
            title="Khai báo gói cước 5G Viettel trả trước mới",
            domain=DomainType.IT_SYSTEMS,
            nodes=["OCS-RATING-APP01"],
        )
        req.ocs_checklist = preset
        res = DeterministicCABEngine.evaluate(req)

        assert res.is_blocked is False
        assert res.decision == CABDecision.APPROVED
        assert res.ocs_checklist_response is not None
        assert res.ocs_checklist_response.can_execute is True
        assert res.cab_minutes_text is not None
        assert "TRÍCH YẾU BIÊN BẢN HỌP" in res.cab_minutes_text

    def test_integrated_ocs_6_1_th1_rating_violation(self):
        """Tích hợp OCS Checklist 6.1 TH1 có vi phạm (rollback > 10p hoặc ảnh hưởng chéo) -> REJECTED."""
        from app.mop.ocs_evaluator import OCSCabEvaluator
        preset = OCSCabEvaluator.get_presets()["th1_violation"]
        req = make_base_request(
            cr_id="CR-2026-OCS-002",
            title="Sửa đổi tham số rating giờ cao điểm",
            domain=DomainType.IT_SYSTEMS,
            nodes=["OCS-RATING-APP02"],
        )
        req.ocs_checklist = preset
        res = DeterministicCABEngine.evaluate(req)

        assert res.is_blocked is True
        assert res.decision == CABDecision.REJECTED
        assert res.ocs_checklist_response is not None
        assert res.ocs_checklist_response.can_execute is False
        assert any("RULE-OCS-6.1" in v.rule_id for v in res.violations)

    def test_integrated_ocs_6_1_th2_traffic_migration_requires_lead(self):
        """Tích hợp OCS Checklist 6.1 TH2 Đổ tải, cắt chuyển -> Yêu cầu Lãnh đạo phòng phê duyệt."""
        from app.mop.ocs_evaluator import OCSCabEvaluator
        preset = OCSCabEvaluator.get_presets()["th2_migration"]
        req = make_base_request(
            cr_id="CR-2026-OCS-003",
            title="Cắt chuyển tải phân vùng thuê bao OCS Shard 3",
            domain=DomainType.IT_SYSTEMS,
            nodes=["OCS-CLUSTER-SHARD03"],
            risk_level=RiskLevel.R4_LOW, # Kê khai thấp nhưng TH2 bắt buộc Lãnh đạo phòng
        )
        req.ocs_checklist = preset
        res = DeterministicCABEngine.evaluate(req)

        assert res.is_blocked is False
        assert res.decision == CABDecision.REQUIRES_ROOM_LEAD
        assert "Lãnh đạo Phòng BO" in res.approval_level_required
        assert any("TH2 Đổ tải, cắt chuyển" in r for r in res.recommendations)

    def test_api_cab_evaluate_endpoint(self):
        """Kiểm thử API Endpoint POST /api/cab/evaluate."""
        from fastapi.testclient import TestClient
        from app.main import app

        client = TestClient(app)
        tw = make_time_window(start_hour=1, post_check_hour=2, end_hour=2, end_minute=30)
        payload = {
            "cr_id": "CR-API-TEST-001",
            "title": "Bảo dưỡng định kỳ switch access qua API",
            "domain": "IP_BROADBAND",
            "target_nodes": ["SW-ACC-01"],
            "risk_level": "R4_LOW",
            "time_window": {
                "t0_schedulable": tw.t0_schedulable.isoformat(),
                "t1_execution_start": tw.t1_execution_start.isoformat(),
                "t2_post_check_done": tw.t2_post_check_done.isoformat(),
                "t3_work_end": tw.t3_work_end.isoformat(),
            },
            "core_safeguards": {},
            "concurrent_nodes_in_region": 1,
            "total_nodes_in_region": 20,
        }

        response = client.post("/api/cab/evaluate", json=payload)
        assert response.status_code == 200
        data = response.json()
        assert data["cr_id"] == "CR-API-TEST-001"
        assert data["decision"] == "APPROVED"
        assert data["is_blocked"] is False
        assert "cab_minutes_text" in data
        assert "TRÍCH YẾU BIÊN BẢN HỌP CAB" in data["cab_minutes_text"]

