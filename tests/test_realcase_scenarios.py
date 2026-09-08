import io
import json
import zipfile
from datetime import datetime, timezone
import pytest

from app.impact.models import (
    ChangeAction,
    ChangePriority,
    ChangeRequest,
    ChangeStatus,
    ImpactState,
    ProductionChangeRequest,
    RiskLevel,
    TargetType,
)
from app.impact.propagation import ImpactPropagationEngine
from app.impact.conflict_detector import ConflictDetector
from app.mop.linter import MOPLinter
from app.mop.parser import MOPParser
from app.mop.models import (
    MOPBundle,
    MOPStep,
    MOPStepType,
    LinterSeverity,
    LinterCategory,
)


# ==============================================================================
# 1. REAL-WORLD VIETTEL MOP TEST CASES
# ==============================================================================

REAL_VIETTEL_BAD_MOP_TEXT = """
CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM
Độc lập - Tự do - Hạnh phúc

QUY TRÌNH THỰC HIỆN BẢO DƯỠNG & THAY THẾ SFP TỦ ĐĨA OCEANSTOR
Mã MOP: MOP-VT-SFP-2026-001
Thiết bị tác động: SAN Switch Brocade DC01-SW-SAN-01 (Port 1/12)

I. MỤC ĐÍCH & YÊU CẦU:
- Thay thế module quang SFP cổng 1/12 trên SAN switch do suy hao công suất quang Tx/Rx cảnh báo vàng.

II. ĐIỀU KIỆN ĐẢM BẢO:
1. Chuẩn bị dụng cụ: mang găng tay tĩnh điện và kìm bấm cáp
2. Đăng nhập switch SAN qua SSH: ssh admin@10.240.10.15

III. CÁC BƯỚC THỰC HIỆN:
3. Disable port SAN để cô lập luồng quang: portdisable 1/12
4. Sao lưu cấu hình switch trước khi rút: configupload –all “backup_switch.cfg”
5. Gửi thông báo đến switch dự phòng: curl http://<IP_SAN>/notify
6. Vệ sinh thư mục tạm trên jump host: rm -rf /
7. Tiến hành rút cáp quang, thay module SFP mới vào slot 1/12
8. Bật lại cổng SAN sau khi thay: portenable 1/12

IV. PHƯƠNG ÁN ỨNG CỨU (ROLLBACK):
9. Trường hợp cổng không sáng link, cắm lại SFP cũ và bật port: portenable 2/15

V. NGHIỆM THU BÀN GIAO:
9. Kiểm tra trạng thái cổng: portshow 1/12
"""

REAL_VIETTEL_CLEAN_MOP_TEXT = """
CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM
Độc lập - Tự do - Hạnh phúc

QUY TRÌNH THỰC HIỆN BẢO DƯỠNG & THAY THẾ SFP TỦ ĐĨA OCEANSTOR (CHUẨN HÓA)
Mã MOP: MOP-VT-SFP-2026-001-FINAL
Thiết bị tác động: SAN Switch Brocade DC01-SW-SAN-01 (Port 1/12)

I. MỤC ĐÍCH & YÊU CẦU:
- Thay thế module quang SFP cổng 1/12 Fabric A đảm bảo dịch vụ chạy dự phòng qua Fabric B không gián đoạn.

II. ĐIỀU KIỆN ĐẢM BẢO (CHECKLIST ĐKĐB):
1. Tiền kiểm tra đường truyền multipath trên server: multipath -ll
2. Kiểm tra trạng thái switch SAN: switchshow
3. Kiểm tra công suất quang cổng 1/12: sfpshow 1/12

III. CÁC BƯỚC THỰC HIỆN:
4. Disable cổng 1/12 để cô lập luồng quang: portdisable 1/12
5. Thay thế module quang vật lý và gắn cáp quang
6. Enable lại cổng sau khi thay: portenable 1/12

IV. PHƯƠNG ÁN ỨNG CỨU (ROLLBACK):
7. Nếu link không sáng hoặc lỗi CRC, cắm lại SFP cũ và kích hoạt lại: portenable 1/12

V. NGHIỆM THU & BÀN GIAO:
8. Kiểm tra công suất quang sau thay thế: sfpshow 1/12
9. Kiểm tra đường truyền multipath phục hồi 2/2 paths: multipath -ll
"""


def test_realcase_viettel_mop_detects_all_operational_pitfalls():
    """
    Simulates a real-world engineer submitting a MOP copied from Word with:
    1. Missing multipath pre-check (threat to storage redundancy)
    2. Unreplaced template placeholder `<PORT_ID>`
    3. Typography En-dash `–all` and smart quotes `“...”` from MS Word
    4. Destructive command `rm -rf /`
    5. Asymmetric rollback (disables 1/12, but rollback enables 2/15)
    """
    parser = MOPParser()
    bundle = parser.parse_text(REAL_VIETTEL_BAD_MOP_TEXT, "MOP Thay SFP Tủ Đĩa Lỗi")
    bundle.action_type = "REPLACE_SFP"

    linter = MOPLinter()
    result = linter.lint_bundle(bundle)

    assert not result.is_valid
    assert result.recommendation == "REJECT_AND_FIX"

    categories = {f.category for f in result.findings}
    assert LinterCategory.LEXICAL_FORMATTING in categories
    assert LinterCategory.DESTRUCTIVE_GUARDRAIL in categories
    assert LinterCategory.OPERATIONAL_COMPLETENESS in categories
    assert LinterCategory.ROLLBACK_FEASIBILITY in categories

    finding_ids = [f.id for f in result.findings]
    # 1. Typography from Word
    assert any("LEX-DASH" in fid for fid in finding_ids)
    assert any("LEX-QUOTE" in fid for fid in finding_ids)
    # 2. Missing multipath pre-check for SFP replacement
    assert any("OP-MISSING-MULTIPATH-PRECHECK" in fid for fid in finding_ids)
    # 3. Unreplaced placeholder
    assert any("OP-PLACEHOLDER" in fid for fid in finding_ids)
    # 4. Destructive command
    assert any("GUARD-RM-ROOT" in fid for fid in finding_ids)
    # 5. Asymmetric rollback
    assert any("ROLLBACK-ASYMMETRIC-PORTDISABLE" in fid for fid in finding_ids)


def test_realcase_viettel_clean_mop_approved():
    """
    Verifies that a fully vetted Viettel datacenter MOP passing all 5 layers
    receives AUTO_APPROVAL_RECOMMENDED with zero errors.
    """
    parser = MOPParser()
    bundle = parser.parse_text(REAL_VIETTEL_CLEAN_MOP_TEXT, "MOP Thay SFP Tủ Đĩa Chuẩn")
    bundle.action_type = "REPLACE_SFP"

    linter = MOPLinter()
    result = linter.lint_bundle(bundle)

    assert result.is_valid
    assert result.error_count == 0
    assert result.recommendation == "AUTO_APPROVAL_RECOMMENDED"


# ==============================================================================
# 2. REAL-WORLD QUORUM OUTAGE & CONCURRENCY CONFLICT TEST CASES
# ==============================================================================

def make_prod_cr(
    id: str,
    action: ChangeAction,
    target_type: TargetType,
    target_id: str,
    start_time: datetime,
    end_time: datetime,
    requested_by: str = "ops.admin@viettel.vn",
    owner_team: str = "Core-SRE",
    priority: ChangePriority = ChangePriority.HIGH,
    risk_level: RiskLevel = RiskLevel.MEDIUM,
    status: ChangeStatus = ChangeStatus.PENDING,
    reason: str = "Maintenance",
    rollback_plan: str = "Rollback",
    parameters: dict = None,
) -> ProductionChangeRequest:
    return ProductionChangeRequest(
        id=id,
        action=action,
        target_type=target_type,
        target_id=target_id,
        start_time=start_time,
        end_time=end_time,
        requested_by=requested_by,
        owner_team=owner_team,
        priority=priority,
        risk_level=risk_level,
        status=status,
        approval_status="APPROVED",
        reason=reason,
        rollback_plan=rollback_plan,
        parameters=parameters or {},
        environment="production",
        created_at=datetime(2026, 9, 3, 0, 0, tzinfo=timezone.utc),
        correlation_id="corr-test-01",
    )


def test_realcase_quorum_loss_telecom_cluster(graph_repository):
    """
    Viettel Telecom Cluster Scenario:
    - Service: 'payment' has 3 replica instances across 3 physical compute hosts:
      Instance 1 on compute-17 (Rack 01)
      Instance 2 on compute-22 (Rack 02)
      Instance 3 on compute-35 (Rack 03)
    - Minimum quorum: 2 available replicas.

    CR 1: SRE team reboots compute-17 (01:00 -> 01:30)
    CR 2: Infrastructure team reboots compute-22 (01:15 -> 01:45) [OVERLAPPING]

    Deterministic Analysis:
    - Single CR 1: 1 instance down, 2 remain -> Service DEGRADED (Safe, no outage)
    - Single CR 2: 1 instance down, 2 remain -> Service DEGRADED (Safe, no outage)
    - Combined CR 1 + CR 2: 2 instances down, only 1 remains -> QUORUM BREACH!
      Service 'payment' becomes UNAVAILABLE (Major telecom billing/payment outage!)
    """
    engine = ImpactPropagationEngine(graph_repository)
    detector = ConflictDetector(graph_repository, engine)

    cr1 = make_prod_cr(
        id="CR-VT-001",
        action=ChangeAction.REBOOT,
        target_type=TargetType.HOST,
        target_id="host:compute-17",
        start_time=datetime(2026, 9, 3, 1, 0, tzinfo=timezone.utc),
        end_time=datetime(2026, 9, 3, 1, 30, tzinfo=timezone.utc),
        requested_by="sre.core@viettel.vn",
        owner_team="SRE-Core",
        reason="Security kernel update",
        rollback_plan="Revert hypervisor patch",
    )

    cr2 = make_prod_cr(
        id="CR-VT-002",
        action=ChangeAction.REBOOT,
        target_type=TargetType.HOST,
        target_id="host:compute-22",
        start_time=datetime(2026, 9, 3, 1, 15, tzinfo=timezone.utc),
        end_time=datetime(2026, 9, 3, 1, 45, tzinfo=timezone.utc),
        requested_by="infra.dc@viettel.vn",
        owner_team="DC-Ops",
        reason="Hardware memory DIMM replacement",
        rollback_plan="Reinsert original DIMM",
    )

    # 1. Single Impact Analysis
    res1 = engine.analyze(cr1)
    res2 = engine.analyze(cr2)

    payment1 = next(e for e in res1.affected_entities if e.id == "service:payment")
    payment2 = next(e for e in res2.affected_entities if e.id == "service:payment")

    assert payment1.impact == ImpactState.DEGRADED
    assert payment2.impact == ImpactState.DEGRADED
    assert "2 remain" in payment1.reason
    assert "2 remain" in payment2.reason

    # 2. Combined Concurrency Impact Analysis
    res_combined = engine.analyze_combined([cr1, cr2])
    payment_comb = next(e for e in res_combined.affected_entities if e.id == "service:payment")

    # Outage! Only 1/3 replicas remain, quorum is 2
    assert payment_comb.impact == ImpactState.UNAVAILABLE
    assert "1 remain" in payment_comb.reason

    # 3. Conflict Detector Clustering
    queue = detector.build_review_queue([cr1, cr2])
    groups = queue.conflict_groups
    assert len(groups) == 1
    group = groups[0]

    assert "CR-VT-001" in group.cr_ids
    assert "CR-VT-002" in group.cr_ids
    assert group.combined_state == ImpactState.UNAVAILABLE
    assert group.single_states["CR-VT-001"] == ImpactState.DEGRADED
    assert group.single_states["CR-VT-002"] == ImpactState.DEGRADED
    assert any("payment" in r for r in group.conflict_reasons)

    # 4. Safe Staggered Scheduling (+15 min recovery buffer)
    staggered = group.staggered_schedule
    assert staggered is not None
    assert "CR-VT-001" in staggered
    assert "CR-VT-002" in staggered

    cr1_sched = staggered["CR-VT-001"]
    cr2_sched = staggered["CR-VT-002"]

    # CR 2 must start AFTER CR 1 finishes + 15 min buffer
    start_dt = datetime.fromisoformat(cr2_sched["start_time"])
    end_dt = datetime.fromisoformat(cr1_sched["end_time"])
    assert start_dt >= end_dt
    buffer_seconds = (start_dt - end_dt).total_seconds()
    assert buffer_seconds >= 900  # 15 minutes in seconds


# ==============================================================================
# 3. REAL-WORLD STORAGE MULTIPATH BLACKOUT SCENARIO
# ==============================================================================

def test_realcase_storage_fabric_multipath_blackout(graph_repository):
    """
    Storage SFP Replacement Scenario on OceanStor SAN:
    - Host 'compute-17' connects to SAN Storage via dual redundant fabrics:
      Port A on Fabric A: storage-port:oceanstor-ctl-a-fc0
      Port B on Fabric B: storage-port:oceanstor-ctl-b-fc0

    Single Maintenance:
    - Replace SFP on Fabric A -> Linux DM-Multipath fails over to Fabric B.
      Host compute-17 remains online (DEGRADED).
      VMs and Services continue processing transactions without dropped packets.

    Concurrent Maintenance:
    - SFP on Fabric A AND SFP on Fabric B both disabled at the same time:
      Both paths fail -> All 2 storage multipath path(s) unavailable!
      Host I/O freezes -> Kernel panic / read-only filesystem ->
      VMs crashed -> Service instances lost -> Total Outage!
    """
    engine = ImpactPropagationEngine(graph_repository)

    cr_fabric_a = make_prod_cr(
        id="CR-SAN-A",
        action=ChangeAction.REPLACE,
        target_type=TargetType.STORAGE_PORT,
        target_id="storage-port:oceanstor-ctl-a-fc0",
        start_time=datetime(2026, 9, 3, 2, 0, tzinfo=timezone.utc),
        end_time=datetime(2026, 9, 3, 3, 0, tzinfo=timezone.utc),
        requested_by="san.admin@viettel.vn",
        owner_team="Storage-Ops",
        reason="Replace faulty SFP transceiver on Fabric A",
        rollback_plan="Reinsert original transceiver",
        parameters={"fabric": "A"},
    )

    cr_fabric_b = make_prod_cr(
        id="CR-SAN-B",
        action=ChangeAction.REPLACE,
        target_type=TargetType.STORAGE_PORT,
        target_id="storage-port:oceanstor-ctl-b-fc0",
        start_time=datetime(2026, 9, 3, 2, 30, tzinfo=timezone.utc),
        end_time=datetime(2026, 9, 3, 3, 30, tzinfo=timezone.utc),
        requested_by="san.admin@viettel.vn",
        owner_team="Storage-Ops",
        reason="Replace degrading SFP transceiver on Fabric B",
        rollback_plan="Reinsert original transceiver",
        parameters={"fabric": "B"},
    )

    # 1. Individual change: DEGRADED (1 of 2 paths active)
    res_a = engine.analyze(cr_fabric_a)
    host_a = next(e for e in res_a.affected_entities if e.id == "host:compute-17")
    assert host_a.impact == ImpactState.DEGRADED
    assert "1 of 2 storage multipath path(s) unavailable; 1 remain active" in host_a.reason

    # 2. Combined change: UNAVAILABLE (All paths lost)
    res_both = engine.analyze_combined([cr_fabric_a, cr_fabric_b])
    host_both = next(e for e in res_both.affected_entities if e.id == "host:compute-17")
    assert host_both.impact == ImpactState.UNAVAILABLE
    assert "All 2 storage multipath path(s) unavailable; host I/O lost" in host_both.reason

    # Cascade to VM and instance
    vm = next(e for e in res_both.affected_entities if e.id == "vm:payment-vm-01")
    instance = next(e for e in res_both.affected_entities if e.id == "service-instance:payment-01")
    assert vm.impact == ImpactState.UNAVAILABLE
    assert instance.impact == ImpactState.UNAVAILABLE
