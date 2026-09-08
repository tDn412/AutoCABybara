from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field


class OCSScenarioType(str, Enum):
    TH1_RATING_CONFIG = "TH1_RATING_CONFIG"          # TH1: Khai báo cấu hình rating
    TH2_TRAFFIC_MIGRATION = "TH2_TRAFFIC_MIGRATION"  # TH2: Đổ tải, cắt chuyển


class ServiceCoverageStatus(str, Enum):
    ASSURED = "DAM_BAO"              # Đảm bảo
    NOT_ASSURED = "KHONG_DAM_BAO"    # Không đảm bảo


class CABConclusion(str, Enum):
    APPROVED = "APPROVED"                                      # Đạt - Sẵn sàng tác động
    REQUIRES_ROOM_LEAD_APPROVAL = "REQUIRES_ROOM_LEAD_APPROVAL"# Đạt kỹ thuật - Chờ Lãnh đạo phòng duyệt
    REJECTED = "REJECTED"                                      # Không đạt - Từ chối tác động


class AuditStatus(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    WARNING = "WARNING"


class TimeWindowModel(BaseModel):
    t0_schedulable: datetime = Field(..., description="T0: Thời gian có thể sắp lịch tác động CR")
    t1_execution_start: datetime = Field(..., description="T1: Thời gian bắt đầu tác động CR")
    t2_post_check_done: datetime = Field(..., description="T2: Hoàn thành kiểm tra sau tác động (xong sheet post-check trên MOP)")
    t3_work_end: datetime = Field(..., description="T3: Thời gian kết thúc công việc (hoàn thành cả test, rollback nếu có)")


class RatingConfigChecklist(BaseModel):
    affects_other_packages: bool = Field(..., description="Các object thay đổi có a/h gói khác không?")
    shared_objects: list[str] = Field(default_factory=list, description="Danh sách object dùng chung nếu có")
    logic_meets_requirement: bool = Field(..., description="Logic khai báo đã đáp ứng được yêu cầu chưa?")
    business_test_notified: bool = Field(..., description="Gói bị thay đổi đã thông báo test nghiệp vụ chưa?")
    followed_guideline: bool = Field(..., description="Trường hợp có HD đã làm đúng hướng dẫn chưa?")
    rollback_ready_under_10min: bool = Field(..., description="Kịch bản rollback đầy đủ và xong trong 10p ko?")
    rollback_duration_minutes: int = Field(default=8, description="Thời gian rollback ước tính (phút)")


class TrafficMigrationChecklist(BaseModel):
    has_rollback_plan: bool = Field(..., description="Có p/a rollback không?")
    is_piloted: bool = Field(..., description="Đã thử nghiệm chưa?")
    tested_on_testbed: bool = Field(..., description="Đã test trên testbed chưa?")
    testbed_report_url: Optional[str] = Field(None, description="Báo cáo kiểm thử trên testbed")
    has_cross_system_runbook: bool = Field(..., description="Có kịch bản runbook phối hợp các hệ thống, CR với nhau chưa")
    cross_system_cr_ids: list[str] = Field(default_factory=list, description="Danh sách CR phối hợp (DRA, BSS, CRM)")
    service_impact_prevented: bool = Field(..., description="P/a thực hiện đã đảm bảo không ảnh hưởng dịch vụ chưa?")
    room_lead_cab_approved: bool = Field(..., description="CAB với lãnh đạo phòng")


class QualityEvidenceChecklist(BaseModel):
    has_error_code_baseline: bool = Field(..., description="Có checklist thăng giáng mã lỗi không?")
    diameter_baseline_error_rate: Optional[float] = Field(None, description="Tỷ lệ mã lỗi Diameter trước tác động (%)")
    service_impact_identified: bool = Field(..., description="Xác định tác động có gây ảnh hưởng dịch vụ hay không")
    service_impact_detail: Optional[str] = Field(None, description="Chi tiết ảnh hưởng dịch vụ (nếu có)")
    sizing_capacity_affected: bool = Field(..., description="Tác động có ảnh hưởng đến thiết kế, sizing không?")
    sizing_proven_by_test: bool = Field(..., description="Phải được chứng minh bằng kết quả đo/test cụ thể")
    sizing_evidence_summary: Optional[str] = Field(None, description="Tóm tắt minh chứng sizing (TPS, Response Time, CPU)")
    ops_kpi_monitoring_assured: bool = Field(..., description="Ảnh hưởng đến dịch vụ, giám sát, KPI, HDXL lỗi không? Phải có PA đảm bảo")
    test_scenario_coverage: ServiceCoverageStatus = Field(..., description="Kịch bản test đủ dịch vụ theo phụ lục testcase")


class OCSCabChecklistRequest(BaseModel):
    cr_id: str
    title: str
    subsystem: str = "6.1. OCS triển khai mới"
    scenario: OCSScenarioType
    time_window: TimeWindowModel
    rating_checklist: Optional[RatingConfigChecklist] = None
    migration_checklist: Optional[TrafficMigrationChecklist] = None
    quality_checklist: QualityEvidenceChecklist


class AuditFinding(BaseModel):
    item: str
    status: AuditStatus
    message: str
    evidence: Optional[str] = None


class OCSCabChecklistResponse(BaseModel):
    cr_id: str
    title: str
    subsystem: str
    scenario: OCSScenarioType
    conclusion: CABConclusion
    conclusion_label: str
    can_execute: bool
    summary_reason: str
    delta_window_minutes: int
    delta_exec_minutes: int
    delta_rollback_minutes: int
    audit_findings: list[AuditFinding] = Field(default_factory=list)
    cab_minutes_text: str
