import os
import pytest

# The old BO_IP extractor needs LangChain, which is not in requirements.txt.
pytest.importorskip("langchain_openai", reason="langchain-openai not installed (experimental parser)")
from app.experimental.bo_ip_models import (
    BOIPNormalizedCR,
    CommandStep,
    StepActionType,
    AffectedNodeInfo,
)
from app.rules.cab_models import DomainType, RiskLevel, CABDecision
from app.rules.cab_deterministic_engine import DeterministicCABEngine
from app.experimental.bo_ip_extractor import (
    extract_bo_ip_cr,
    extract_raw_mop_context,
    extract_mop_metadata_sheets,
)


def test_bo_ip_models_schema_and_conversion():
    """Kiểm tra tính toàn vẹn của Schema Pydantic và khả năng chuyển đổi sang CREvaluationRequest"""
    mock_cr = BOIPNormalizedCR(
        mop_name="VNM.BO.INTRANET.SW.CIS.Reboot to fix high memory bug",
        domain="INTRANET",
        device_role="SW",
        vendor="CISCO",
        action_type="REBOOT",
        has_service_impact=False,
        service_impact_detail="Không ảnh hưởng dịch vụ",
        approver_lead="taind5",
        has_reboot=True,
        has_isolation_before_reboot=True,
        has_pre_check=True,
        has_post_check=True,
        affected_nodes=[
            AffectedNodeInfo(
                node_name="HLC9102.ISP.N3172.GOM.02",
                ip_address="10.60.59.35",
                region="KV1",
            )
        ],
        tools=["Phần mềm GatePro", "Phần mềm IPMS"],
        execute_steps=[
            CommandStep(
                step_index=1,
                node_ip_or_name="HLC9102.ISP.N3172.GOM.02",
                action_desc="Shutdown uplink để cô lập",
                action_type=StepActionType.ISOLATION,
                command="interface port-channel1; shutdown",
                rollback_command="interface port-channel1; no shutdown",
                is_isolation=True,
            ),
            CommandStep(
                step_index=2,
                node_ip_or_name="HLC9102.ISP.N3172.GOM.02",
                action_desc="Reboot switch",
                action_type=StepActionType.REBOOT,
                command="reload",
                rollback_command=None,
                is_isolation=False,
            ),
        ],
    )

    assert mock_cr.has_reboot is True
    assert mock_cr.has_isolation_before_reboot is True
    assert mock_cr.approver_lead == "taind5"
    assert len(mock_cr.affected_nodes) == 1
    assert mock_cr.affected_nodes[0].ip_address == "10.60.59.35"
    assert "GatePro" in mock_cr.tools[0]

    # Chuyển đổi sang CREvaluationRequest
    eval_req = mock_cr.to_cr_evaluation_request(
        t1_start_hour=0,
        t1_start_minute=30,
        duration_minutes=45,
    )
    assert eval_req.domain == DomainType.IP_BROADBAND
    assert eval_req.is_isolated_no_load is True
    assert "HLC9102.ISP.N3172.GOM.02" in eval_req.target_nodes

    # Thẩm định bằng Deterministic Engine theo QĐ 1703
    engine = DeterministicCABEngine()
    result = engine.evaluate(eval_req)
    assert result.decision in [CABDecision.APPROVED, CABDecision.REQUIRES_ROOM_LEAD]


def test_extract_mop_metadata_sheets():
    """Kiểm tra trích xuất cấu trúc các sheet quản trị bằng Python openpyxl"""
    mop_xlsx = "BO_IP/CR Manual/VNM.BO.INTRANET.SW.CIS.Reboot to fix high memory bug/VNM.BO.INTRANET.SW.CIS.Reboot to fix high memory bug.xlsx"
    meta = extract_mop_metadata_sheets(mop_xlsx)

    assert len(meta["affected_nodes"]) > 0
    first_node = meta["affected_nodes"][0]
    assert "HLC9102" in first_node.node_name
    assert first_node.ip_address == "10.60.59.35"
    assert first_node.region == "KV1"

    assert len(meta["tools"]) > 0
    assert any("GatePro" in t for t in meta["tools"])


def test_extract_raw_mop_context():
    """Kiểm tra trích xuất thông minh từ Excel và Word không văng lỗi"""
    mop_xlsx = "BO_IP/CR Manual/VNM.BO.INTRANET.SW.CIS.Reboot to fix high memory bug/VNM.BO.INTRANET.SW.CIS.Reboot to fix high memory bug.xlsx"
    guide_docx = "BO_IP/CR Manual/VNM.BO.INTRANET.SW.CIS.Reboot to fix high memory bug/VNM.BO.INTRANET.SW.CIS.Reboot to fix high memory bug.GUIDE.docx"

    raw_text = extract_raw_mop_context(mop_xlsx, guide_docx)
    assert len(raw_text) > 1000
    assert "DỮ LIỆU BƯỚC THAO TÁC MOP EXCEL" in raw_text
    assert "NỘI DUNG HƯỚNG DẪN GUIDE DOCX" in raw_text


@pytest.mark.skipif(
    os.getenv("RUN_LIVE_LLM_TESTS") != "1",
    reason="Đặt RUN_LIVE_LLM_TESTS=1 để gọi Modal Endpoint có tính phí/độ trễ thực tế",
)
def test_live_extraction_reboot_mop():
    """Test tích hợp trực tiếp: Trích xuất kịch bản Reboot qua Modal DeepSeek V4.1 Flash"""
    mop_xlsx = "BO_IP/CR Manual/VNM.BO.INTRANET.SW.CIS.Reboot to fix high memory bug/VNM.BO.INTRANET.SW.CIS.Reboot to fix high memory bug.xlsx"
    guide_docx = "BO_IP/CR Manual/VNM.BO.INTRANET.SW.CIS.Reboot to fix high memory bug/VNM.BO.INTRANET.SW.CIS.Reboot to fix high memory bug.GUIDE.docx"

    normalized_cr = extract_bo_ip_cr(mop_xlsx, guide_docx)

    assert isinstance(normalized_cr, BOIPNormalizedCR)
    assert "Reboot" in normalized_cr.mop_name
    assert normalized_cr.has_reboot is True
    assert normalized_cr.has_isolation_before_reboot is True
    assert "taind5" in normalized_cr.approver_lead.lower()
    assert len(normalized_cr.execute_steps) > 0

    # Kiểm tra metadata từ các sheet quản trị
    assert len(normalized_cr.affected_nodes) > 0
    assert normalized_cr.affected_nodes[0].ip_address == "10.60.59.35"
    assert any("GatePro" in t for t in normalized_cr.tools)

    print("\n[LIVE EXTRACTED RESULT - FULL SPECTRUM]:")
    print(f"  MOP: {normalized_cr.mop_name}")
    print(f"  Approver: {normalized_cr.approver_lead}")
    print(f"  Has Service Impact: {normalized_cr.has_service_impact}")
    print(f"  Has Reboot: {normalized_cr.has_reboot}")
    print(f"  Has Isolation: {normalized_cr.has_isolation_before_reboot}")
    print(f"  Total Steps: {len(normalized_cr.execute_steps)}")
    print(f"  Affected Nodes ({len(normalized_cr.affected_nodes)}): {[n.node_name for n in normalized_cr.affected_nodes]}")
    print(f"  Tools ({len(normalized_cr.tools)}): {normalized_cr.tools}")
    print(f"  Executors ({len(normalized_cr.executors)}): {[e.full_name for e in normalized_cr.executors]}")


def test_normalize_cell_str_formula_errors_and_unicode():
    """Kiểm tra Edge Case 1: Lọc mã lỗi công thức Excel và chuẩn hóa Unicode ẩn (NBSP, Smart Quotes, En-dash)"""
    from app.experimental.bo_ip_extractor import normalize_cell_str

    # 1. Mã lỗi công thức
    assert normalize_cell_str("#REF!") == ""
    assert normalize_cell_str("#N/A") == ""
    assert normalize_cell_str("#VALUE!") == ""
    assert normalize_cell_str("#DIV/0!") == ""
    assert normalize_cell_str("#NAME?") == ""
    assert normalize_cell_str(None) == ""
    assert normalize_cell_str("   ") == ""

    # 2. Ký tự Unicode dị tật: En-dash, Em-dash, Smart Quotes, NBSP, Newlines
    raw_dirty = "Node–Core—HN\u00a0“Cisco” ‘Nexus’\r\n\tConfig"
    cleaned = normalize_cell_str(raw_dirty)
    # NFKC biến en-dash/em-dash hoặc chuẩn hóa, biến NBSP thành space, gộp newline thành space
    assert "\r" not in cleaned
    assert "\n" not in cleaned
    assert "\t" not in cleaned
    assert "\u00a0" not in cleaned
    assert "Cisco" in cleaned
    assert "Nexus" in cleaned


def test_get_cell_value_merged_safe():
    """Kiểm tra Edge Case 1: Ô bị Merge trong openpyxl trả về giá trị gốc của top-left cell"""
    import openpyxl
    from app.experimental.bo_ip_extractor import get_cell_value_merged_safe

    wb = openpyxl.Workbook()
    ws = wb.active
    # Merge B2:D2
    ws.merge_cells("B2:D2")
    ws["B2"] = "10.60.59.35"
    ws["A1"] = "NORMAL_VALUE"

    # Ô gốc top-left
    assert get_cell_value_merged_safe(ws, 2, 2) == "10.60.59.35"
    # Ô C2 và D2 vốn có value=None trong openpyxl, hàm safe phải tra ngược về B2
    assert get_cell_value_merged_safe(ws, 2, 3) == "10.60.59.35"
    assert get_cell_value_merged_safe(ws, 2, 4) == "10.60.59.35"

    # Ô không merge
    assert get_cell_value_merged_safe(ws, 1, 1) == "NORMAL_VALUE"
    assert get_cell_value_merged_safe(ws, 3, 3) is None


def test_placeholder_pattern_detection_and_governance_escalation():
    """Kiểm tra Edge Case 3 & 4: Phát hiện template placeholder chưa điền biến và leo thang phê duyệt R1_VERY_HIGH"""
    from app.experimental.bo_ip_extractor import PLACEHOLDER_PATTERN

    # 1. Kiểm tra Regex phát hiện các biến placeholder nguy hiểm
    test_str = "set interface ge-0/0/0 ip <IP_GATEWAY> vlan [vlan-id] neighbor x.x.x.x TODO"
    matches = PLACEHOLDER_PATTERN.findall(test_str)
    assert "<IP_GATEWAY>" in matches
    assert "[vlan-id]" in matches
    assert "x.x.x.x" in matches
    assert "TODO" in matches

    # 2. Khởi tạo đối tượng MOP có placeholder chưa điền
    mock_cr = BOIPNormalizedCR(
        mop_name="VNM.BO.INTRANET.SW.CIS.Config VLAN Access",
        domain="INTRANET",
        device_role="SW",
        vendor="CISCO",
        action_type="CONFIG",
        has_service_impact=False,
        has_unfilled_placeholders=True,
        unfilled_placeholders_list=["<IP_GATEWAY>", "[vlan-id]"],
        has_pre_check=True,
        has_post_check=True,
        execute_steps=[
            CommandStep(
                step_index=1,
                node_ip_or_name="SW-TEST-01",
                action_desc="Config gateway",
                command="ip default-gateway <IP_GATEWAY>",
                has_unfilled_placeholder=True,
                unfilled_placeholders=["<IP_GATEWAY>"],
            )
        ],
    )

    # Khi chuyển sang CREvaluationRequest, rủi ro tự động bị nâng lên R1_VERY_HIGH
    eval_req = mock_cr.to_cr_evaluation_request(t1_start_hour=1, t1_start_minute=0, duration_minutes=60)
    assert eval_req.risk_level == RiskLevel.R1_VERY_HIGH

    # Deterministic Engine QĐ 1703 phải lập tức nâng cấp thẩm quyền lên Ban TGĐ Tổng Công ty (Phó TGĐ phê duyệt)
    engine = DeterministicCABEngine()
    result = engine.evaluate(eval_req)
    assert result.decision == CABDecision.REQUIRES_DEPUTY_GD


def test_missing_pre_check_escalation():
    """Kiểm tra Edge Case 4: MOP thiếu bước Tiền kiểm (Pre-check) tự động bị gán rủi ro R1_VERY_HIGH"""
    mock_cr = BOIPNormalizedCR(
        mop_name="VNM.BO.INTRANET.SW.CIS.Direct Config No Check",
        domain="INTRANET",
        device_role="SW",
        vendor="CISCO",
        action_type="CONFIG",
        has_service_impact=False,
        has_unfilled_placeholders=False,
        has_pre_check=False,  # Thiếu pre-check!
        has_post_check=True,
        execute_steps=[
            CommandStep(
                step_index=1,
                node_ip_or_name="SW-TEST-01",
                action_desc="Config directly",
                command="vlan 100",
            )
        ],
    )

    eval_req = mock_cr.to_cr_evaluation_request(t1_start_hour=1, t1_start_minute=0, duration_minutes=60)
    assert eval_req.risk_level == RiskLevel.R1_VERY_HIGH

    engine = DeterministicCABEngine()
    result = engine.evaluate(eval_req)
    assert result.decision == CABDecision.REQUIRES_DEPUTY_GD


def test_daytime_execution_without_isolation_rejected():
    """Kiểm tra Edge Case 4: Tác động ban ngày mà không cô lập tải (RULE-GEN-03) bị Chặn (REJECTED)"""
    mock_cr = BOIPNormalizedCR(
        mop_name="VNM.BO.INTRANET.SW.CIS.Daytime Reboot Live Traffic",
        domain="INTRANET",
        device_role="SW",
        vendor="CISCO",
        action_type="REBOOT",
        has_service_impact=True,
        has_reboot=True,
        has_isolation_before_reboot=False,  # Chưa cô lập tải!
        has_pre_check=True,
        has_post_check=True,
        planned_start_time="10:00:00",
        planned_end_time="11:00:00",
    )

    eval_req = mock_cr.to_cr_evaluation_request()
    # T1 là 10:00 (ban ngày), is_isolated_no_load là False
    assert eval_req.is_isolated_no_load is False

    engine = DeterministicCABEngine()
    result = engine.evaluate(eval_req)
    assert result.is_blocked is True
    assert result.decision == CABDecision.REJECTED
    violation_ids = [v.rule_id for v in result.violations]
    assert "RULE-GEN-03" in violation_ids
