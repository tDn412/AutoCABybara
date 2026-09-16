from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field

from app.mop.ocs_models import OCSCabChecklistRequest, OCSCabChecklistResponse


class RiskLevel(str, Enum):
    R1_VERY_HIGH = "R1_VERY_HIGH"  # Mức 1: Rất cao (Ban TGĐ chủ trì/phê duyệt)
    R2_HIGH = "R2_HIGH"            # Mức 2: Cao (Ban Giám đốc Trung tâm chủ trì)
    R3_MEDIUM = "R3_MEDIUM"        # Mức 3: Trung bình (Trưởng phòng/Phó phòng BO chủ trì)
    R4_LOW = "R4_LOW"              # Mức 4: Thấp (Duyệt theo danh sách thường trình)


class DomainType(str, Enum):
    IT_SYSTEMS = "IT_SYSTEMS"                # Ứng dụng & Hạ tầng CNTT (OCS, Billing, Payment...)
    MOBILE_CORE = "MOBILE_CORE"              # Mạng Lõi Di động (MSC, SGSN, HLR, IMS...)
    IP_BROADBAND = "IP_BROADBAND"            # Mạng IP, Cố định Băng rộng (AGG, CT, PE, BRAS, SRT...)
    TRANSMISSION = "TRANSMISSION"            # Mạng Truyền dẫn (SDH/DWDM, ROADM, Cáp trục, Viba...)
    WIRELESS = "WIRELESS"                    # Mạng Vô tuyến (BTS, Node B, BSC, RNC...)
    ELECTRO_MECHANICAL = "ELECTRO_MECHANICAL"# Cơ điện (Nguồn tổng trạm, máy phát, điều hòa...)
    TELEVISION = "TELEVISION"                # Truyền hình (HE, MSN, OTT, IPTV...)


class CABDecision(str, Enum):
    APPROVED = "APPROVED"                                      # Đạt - Phê duyệt cho phép xếp lịch thực hiện
    REJECTED = "REJECTED"                                      # Không đạt - Từ chối tác động
    REQUIRES_ROOM_LEAD = "REQUIRES_ROOM_LEAD"                  # Cần Lãnh đạo Phòng duyệt (Trưởng/Phó phòng BO)
    REQUIRES_CENTER_DIR = "REQUIRES_CENTER_DIR"                # Cần Ban Giám đốc Trung tâm phê duyệt
    REQUIRES_DEPUTY_GD = "REQUIRES_DEPUTY_GD"                  # Cần Ban Tổng Giám đốc TCT phê duyệt


class RuleSeverity(str, Enum):
    BLOCKING = "BLOCKING"  # Vi phạm chặn đứng (Hard Stop - Không thể phê duyệt)
    WARNING = "WARNING"    # Cảnh báo rủi ro cao (Cần giải trình hoặc phê duyệt cấp cao)
    INFO = "INFO"          # Thông tin lưu ý vận hành


class TimeWindow(BaseModel):
    """
    Tiến trình thời gian 4 mốc chuẩn của Quy định CAB:
    T0: Thời điểm có thể sắp lịch tác động CR
    T1: Thời điểm bắt đầu thực hiện tác động CR
    T2: Thời điểm hoàn thành post-check trên MOP
    T3: Thời điểm kết thúc công việc (gồm cả rollback nếu có)
    """
    t0_schedulable: datetime = Field(..., description="T0: Thời gian có thể sắp lịch tác động CR")
    t1_execution_start: datetime = Field(..., description="T1: Thời gian bắt đầu tác động CR")
    t2_post_check_done: datetime = Field(..., description="T2: Hoàn thành kiểm tra sau tác động")
    t3_work_end: datetime = Field(..., description="T3: Thời gian kết thúc công việc (hoàn thành test & rollback)")


class CoreSafeguards(BaseModel):
    """
    Nội dung đánh giá cốt lõi chung cho tất cả các CR (Phụ lục II, Mục 9 - 13)
    """
    # Mục 9: Phương án ỨCTT & Thiết kế LLD
    uses_uctt_resources: bool = Field(False, description="Tác động có sử dụng đến tài nguyên phục vụ ỨCTT không?")
    has_wo_for_central_station: bool = Field(False, description="Đã có WO cho Tổng trạm (nếu dùng tài nguyên ỨCTT)?")
    changes_dba_uctt_plan: bool = Field(False, description="Có làm thay đổi phương án ỨCTT của DBA không?")
    
    changes_device_location: bool = Field(False, description="Có thay đổi vị trí lắp đặt thiết bị?")
    changes_ip_addressing: bool = Field(False, description="Có thêm/bớt địa chỉ IP đấu nối?")
    changes_rack_info: bool = Field(False, description="Có nâng/hạ cấp làm thay đổi thông tin trên Rack?")

    # Mục 10: Sizing hệ thống
    changes_sizing: bool = Field(False, description="Có làm thay đổi sizing (cấu hình, node, cluster)?")
    has_signed_planning_doc: bool = Field(False, description="Đã đính kèm bản ký duyệt giữa Đơn vị phát triển và TTKTTC - VTNet?")

    # Mục 11: Hạ tầng Cloud OpenStack
    openstack_impacts: List[str] = Field(
        default_factory=list,
        description="Danh sách tác động OpenStack: Controller, Database, Network, mở rộng cluster, cài đặt mới"
    )

    # Mục 12: CR bắt buộc phải thành công
    is_mandatory_success_cr: bool = Field(False, description="CR thuộc diện bắt buộc phải thành công (xử lý sự cố, chỉ đạo...)")
    ecab_contact_assigned: Optional[str] = Field(None, description="Đầu mối BO ECAB trực hỗ trợ khi phát sinh lỗi")


class RuleViolation(BaseModel):
    rule_id: str = Field(..., description="Mã quy tắc vi phạm (ví dụ: RULE-TIME-CORE-HIGH)")
    severity: RuleSeverity = Field(..., description="Mức độ nghiêm trọng của vi phạm")
    message: str = Field(..., description="Thông điệp giải thích vi phạm")
    evidence: str = Field(..., description="Bằng chứng / Thông số cụ thể dẫn đến vi phạm")
    regulatory_ref: str = Field(..., description="Điều khoản tham chiếu trong QĐ 1703/QĐ-VTNet")


class CREvaluationRequest(BaseModel):
    """
    Yêu cầu thẩm định CR toàn diện theo Quy định 1703/QĐ-VTNet
    """
    cr_id: str = Field(..., description="Mã yêu cầu thay đổi (CR ID)")
    title: str = Field(..., description="Tiêu đề tác động")
    domain: DomainType = Field(..., description="Phân mảng nghiệp vụ")
    target_nodes: List[str] = Field(..., description="Danh sách các node mạng / thiết bị chịu tác động")
    target_region: Optional[str] = Field(None, description="Khu vực địa lý / Tỉnh / Vùng phục vụ")
    risk_level: RiskLevel = Field(..., description="Mức độ rủi ro tự kê khai của CR (Mức 1 - 4)")
    time_window: TimeWindow = Field(..., description="Tiến trình thời gian T0 - T3")
    core_safeguards: CoreSafeguards = Field(default_factory=CoreSafeguards, description="Các kiểm tra cốt lõi Mục 9-13")
    
    # Metadata bổ sung cho kiểm tra quy tắc chuyên sâu
    is_first_node_or_pilot: bool = Field(False, description="Tác động lần đầu / thử nghiệm / pilot")
    has_lab_verification: bool = Field(False, description="Đã xác nhận thử nghiệm thành công trên LAB")
    is_isolated_no_load: bool = Field(False, description="Node đã được cô lập hoàn toàn, không mang tải")
    is_active_standby_pair: bool = Field(False, description="Tác động liên quan đến cặp dự phòng Active/Standby")
    simultaneous_active_standby: bool = Field(False, description="Có tác động đồng thời cả 2 node Active và Standby không?")
    switchover_tested: bool = Field(False, description="Đã thực hiện switchover kiểm tra dự phòng hoạt động tốt?")
    
    affected_subscribers: int = Field(0, description="Số lượng thuê bao ước tính bị ảnh hưởng")
    is_core_rehearsal: bool = Field(False, description="Tác động diễn tập mạng Core")
    is_billing_cutover_service: bool = Field(False, description="CR thuộc hệ thống liên quan chặn cắt: AAA, BRAS, Payment, Bankplus")
    
    concurrent_nodes_in_region: int = Field(1, description="Số node cùng loại trong cùng khu vực tác động trong đêm")
    total_nodes_in_region: int = Field(10, description="Tổng số node cùng loại trong cùng khu vực")
    
    rollback_duration_minutes: int = Field(0, description="Thời gian rollback ước tính (phút)")
    domain_specific_data: Dict[str, Any] = Field(default_factory=dict, description="Dữ liệu checklist chi tiết theo mảng")
    ocs_checklist: Optional[OCSCabChecklistRequest] = Field(
        None, description="Checklist chuyên sâu Mục 6.1: OCS triển khai mới (TH1 Rating / TH2 Đổ tải)"
    )


class CREvaluationResult(BaseModel):
    """
    Kết quả thẩm định CR của Deterministic CAB Engine
    """
    cr_id: str
    decision: CABDecision
    is_blocked: bool
    approval_level_required: str
    violations: List[RuleViolation] = Field(default_factory=list)
    passed_rules: List[str] = Field(default_factory=list)
    recommendations: List[str] = Field(default_factory=list)
    ocs_checklist_response: Optional[OCSCabChecklistResponse] = Field(
        None, description="Kết quả thẩm định chi tiết Checklist Mục 6.1 OCS"
    )
    cab_minutes_text: Optional[str] = Field(
        None, description="Trích yếu biên bản họp CAB sinh tự động chuẩn hóa"
    )
    timestamp: datetime = Field(default_factory=datetime.now)
