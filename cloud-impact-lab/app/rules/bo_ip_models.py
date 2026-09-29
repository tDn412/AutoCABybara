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


class StepActionType(str, Enum):
    CHECK = "CHECK"             # Lệnh show/display kiểm tra chung
    PRE_CHECK = "PRE_CHECK"     # Lệnh show/display kiểm tra trước thay đổi
    POST_CHECK = "POST_CHECK"   # Lệnh kiểm tra xác nhận sau thay đổi
    CONFIG = "CONFIG"           # Lệnh cấu hình/thay đổi tham số
    ISOLATION = "ISOLATION"     # Lệnh shutdown port/uplink để cô lập
    RESTORE = "RESTORE"         # Lệnh no shutdown khôi phục kết nối
    REBOOT = "REBOOT"           # Lệnh reload/reboot node hoặc card
    OTHER = "OTHER"


class CommandStep(BaseModel):
    step_index: int = Field(..., description="STT bước thực hiện")
    node_ip_or_name: str = Field("N/A", description="IP hoặc tên thiết bị tác động")
    action_desc: str = Field(default="", description="Mô tả hành động của bước")
    action_type: StepActionType = Field(StepActionType.CONFIG, description="Phân loại hành động")
    command: str = Field(default="", description="Lệnh CLI thực hiện trên thiết bị")
    rollback_command: Optional[str] = Field(None, description="Lệnh rollback tương ứng 1:1")
    is_isolation: bool = Field(False, description="True nếu là bước cô lập uplink/chuyển tải")
    has_unfilled_placeholder: bool = Field(False, description="True nếu lệnh còn chứa biến chưa fill như <...>, x.x.x.x")
    unfilled_placeholders: List[str] = Field(default_factory=list, description="Danh sách các biến chưa điền")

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
    node_name: str = Field(..., description="Tên node mạng (Hostname)")
    ip_address: Optional[str] = Field(None, description="Địa chỉ IP quản trị của node")
    region: str = Field("KV1", description="Khu vực mạng phục vụ: KV1, KV2, KV3, VNM")
    related_node: Optional[str] = None


class ChangeExecutorInfo(BaseModel):
    stt: Optional[int] = None
    full_name: str = Field(..., description="Họ và tên nhân sự")
    specialty: Optional[str] = Field(None, description="Chuyên môn")
    unit: Optional[str] = Field(None, description="Đơn vị công tác")
    role: str = Field("Thực hiện", description="Vai trò: Thực hiện, Giám sát, Hỗ trợ, Test")
    contact: Optional[str] = None


class MaterialInfo(BaseModel):
    device_name: str = Field(..., description="Tên thiết bị / module / card")
    vendor: Optional[str] = None
    quantity: Optional[str] = None
    purpose: Optional[str] = None


class BOIPNormalizedCR(BaseModel):
    """
    Schema trung gian chuẩn hóa cho một Change Request (CR) Mảng BO IP.
    Được gia cố toàn diện chống lại 12 Edge Cases:
      - Hỗ trợ unmerge cells, loại bỏ công thức lỗi Excel.
      - Chống ảo giác Lãnh đạo duyệt (approver_lead là Optional, cấm hallucinate).
      - Phát hiện thiếu Pre-check / Post-check và Placeholder chưa điền.
      - Trích xuất thời gian thực tế để đánh giá Giờ vàng (Gold Window).
    """
    mop_name: str = Field(..., description="Tên MOP chuẩn: VNM.BO.<DOMAIN>.<DEVICE>.<VENDOR>.<ACTION>")
    domain: Optional[str] = Field(None, description="Phân mảng: DCN, INTRANET, IPBN, METRO, IP")
    device_role: Optional[str] = Field(None, description="Loại thiết bị: SW, FW, LB, PE, GW, CORE")
    vendor: Optional[str] = Field(None, description="Vendor: CISCO, JUNIPER, HUAWEI, F5, FORTINET")
    action_type: Optional[str] = Field(None, description="Phân loại tác động: REBOOT, ROUTING, ACL, SWAP...")

    # Ngữ nghĩa nghiệp vụ được chuẩn hóa bởi LLM
    has_service_impact: bool = Field(False, description="Có ảnh hưởng/gián đoạn dịch vụ không")
    service_impact_detail: str = Field("", description="Mô tả chi tiết ảnh hưởng dịch vụ")
    approver_lead: Optional[str] = Field(None, description="Username Lãnh đạo phòng duyệt (None nếu tài liệu không có)")
    cross_check_person: Optional[str] = Field(None, description="Nhân sự cross-check tại đơn vị")
    test_case_summary: Optional[str] = Field(None, description="Mô tả test case nghiệm thu dịch vụ")
    kpi_summary: Optional[str] = Field(None, description="Chỉ số KPI cần kiểm tra")

    # Đánh giá an toàn cho các tác động nhạy cảm
    has_reboot: bool = Field(False, description="CR có thao tác reboot node mạng hoặc card không")
    has_isolation_before_reboot: bool = Field(False, description="Đã có bước shutdown uplink/cô lập trước reboot chưa")

    # Đánh giá quy trình tiền kiểm / hậu kiểm và tính hoàn thiện của template
    has_pre_check: bool = Field(False, description="Có câu lệnh tiền kiểm (show/display healthcheck) trước khi đổi cấu hình")
    has_post_check: bool = Field(False, description="Có câu lệnh hậu kiểm xác nhận sau tác động")
    has_unfilled_placeholders: bool = Field(False, description="True nếu còn placeholder chưa fill biến như <IP_GATEWAY>, x.x.x.x")
    unfilled_placeholders_list: List[str] = Field(default_factory=list, description="Danh sách các placeholder chưa điền")

    # Khung giờ tác động thực tế
    planned_start_time: Optional[str] = Field(None, description="Giờ bắt đầu dự kiến (VD: '00:00:00')")
    planned_end_time: Optional[str] = Field(None, description="Giờ kết thúc dự kiến (VD: '04:30:00')")
    actual_duration_minutes: Optional[int] = Field(None, description="Thời lượng thực thi dự kiến tính bằng phút")

    # Danh sách các bước lệnh CLI (từ LLM)
    execute_steps: List[CommandStep] = Field(default_factory=list, description="Danh sách các bước thực hiện và rollback")

    # Dữ liệu trích xuất từ các sheet quản trị & hậu cần của MOP (do Python trích xuất)
    affected_nodes: List[AffectedNodeInfo] = Field(default_factory=list, description="Danh sách node mạng chịu tác động")
    executors: List[ChangeExecutorInfo] = Field(default_factory=list, description="Danh sách nhân sự thực hiện")
    tools: List[str] = Field(default_factory=list, description="Công cụ tác động: GatePro, IPMS...")
    materials: List[MaterialInfo] = Field(default_factory=list, description="Vật tư dự phòng phục vụ tác động")
    kpi_thresholds: List[str] = Field(default_factory=list, description="Chỉ tiêu đánh giá KPI mạng lưới")

    # Nguồn file gốc
    raw_mop_path: Optional[str] = Field(None, description="Đường dẫn file MOP Excel")
    raw_guide_path: Optional[str] = Field(None, description="Đường dẫn file GUIDE Word")

    def to_cr_evaluation_request(
        self,
        cr_id: Optional[str] = None,
        target_region: Optional[str] = None,
        t1_start_hour: Optional[int] = None,
        t1_start_minute: Optional[int] = None,
        duration_minutes: Optional[int] = None,
    ) -> CREvaluationRequest:
        """
        Chuyển đổi đối tượng chuẩn hóa BO IP thành CREvaluationRequest
        để đưa vào CABDeterministicEngine thẩm định theo Quy định 1703.
        Sử dụng thời gian thực tế đã bóc tách từ tài liệu thay vì giá trị mặc định.
        """
        now = datetime.now()

        # 1. Xác định giờ bắt đầu thực tế (T1)
        start_h = t1_start_hour if t1_start_hour is not None else 0
        start_m = t1_start_minute if t1_start_minute is not None else 0
        if self.planned_start_time:
            time_match = re.search(r"(\d{1,2})[:h](\d{2})", self.planned_start_time)
            if time_match:
                start_h = int(time_match.group(1))
                start_m = int(time_match.group(2))

        t1_execution_start = now.replace(hour=start_h, minute=start_m, second=0, microsecond=0)
        t0_schedulable = t1_execution_start - timedelta(hours=6)

        # 2. Xác định giờ kết thúc thực tế (T3)
        if self.planned_end_time:
            end_match = re.search(r"(\d{1,2})[:h](\d{2})", self.planned_end_time)
            if end_match:
                end_h = int(end_match.group(1))
                end_m = int(end_match.group(2))
                t3_work_end = now.replace(hour=end_h, minute=end_m, second=0, microsecond=0)
                # Xử lý trường hợp tác động xuyên đêm qua ngày hôm sau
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

        # 3. Đánh giá mức rủi ro mặc định
        if self.has_unfilled_placeholders or not self.has_pre_check:
            # Nguy cơ kỹ thuật cao do template chưa hoàn thiện hoặc thiếu tiền kiểm
            risk_level = RiskLevel.R1_VERY_HIGH
        elif self.has_service_impact or (self.has_reboot and not self.has_isolation_before_reboot):
            risk_level = RiskLevel.R2_HIGH
        else:
            risk_level = RiskLevel.R3_MEDIUM

        # 4. Lấy danh sách target nodes và region từ affected_nodes
        region = target_region or "KV1"
        nodes: List[str] = []
        if self.affected_nodes:
            nodes = [n.node_name for n in self.affected_nodes]
            if not target_region and self.affected_nodes[0].region:
                region = self.affected_nodes[0].region
        else:
            found_nodes = set()
            for s in self.execute_steps:
                if s.node_ip_or_name and s.node_ip_or_name not in ["Thực hiện chung", "N/A"]:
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
