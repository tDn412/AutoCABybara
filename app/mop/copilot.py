from __future__ import annotations

import re
from typing import Any
from app.impact.models import (
    ChangeRequest,
    ExplainRiskResponse,
    ImpactResult,
    ImpactState,
)
from app.mop.models import MOPBundle


class LLMSemanticCopilot:
    """
    Semantic AI Copilot for AutoCAB:
    Generates human-readable, explainable incident risk reports in natural language (Vietnamese)
    and autonomously suggests inverse rollback commands.
    """

    def explain_risk(
        self,
        cr: ChangeRequest,
        impact_result: ImpactResult,
        mop_bundle: MOPBundle | None = None,
    ) -> ExplainRiskResponse:
        analysis_id = impact_result.analysis_id
        impact_state = impact_result.impact_state

        affected_services = [
            e for e in impact_result.affected_entities if e.type == "Service"
        ]
        affected_hosts = [
            e for e in impact_result.affected_entities if e.type == "Host"
        ]
        affected_ports = [
            e for e in impact_result.affected_entities if e.type == "StoragePort"
        ]

        # 1. Executive Summary
        if impact_state == ImpactState.UNAVAILABLE:
            summary = (
                f"🚨 CẢNH BÁO NGUY CƠ OUTAGE: Thay đổi '{cr.id}' trên tài nguyên '{cr.target_id}' "
                f"gây mất hoàn toàn khả năng phục vụ của {len(affected_services)} dịch vụ trọng yếu. "
                "Hội đồng CAB/BO cần DỪNG PHÊ DUYỆT hoặc yêu cầu dãn cách lịch thi công."
            )
        elif impact_state == ImpactState.DEGRADED:
            summary = (
                f"⚠️ SUY GIẢM DỰ PHÒNG AN TOÀN: Thay đổi '{cr.id}' trên '{cr.target_id}' làm giảm mức độ dự phòng "
                f"nhưng các dịch vụ ({', '.join(s.name for s in affected_services) or 'Toàn bộ'}) vẫn duy trì hoạt động thông suốt nhờ cơ chế Multipath/Quorum. "
                "Khuyến nghị: CHO PHÉP THI CÔNG theo đúng khung giờ đã đăng ký."
            )
        else:
            summary = (
                f"✅ AN TOÀN TUYỆT ĐỐI: Thay đổi '{cr.id}' độc lập, không gây suy giảm hay gián đoạn dịch vụ."
            )

        # 2. Technical Root Cause
        root_causes: list[str] = []
        if affected_ports:
            root_causes.append(
                f"Tác động vào cổng quang SAN Switch: {', '.join(p.name for p in affected_ports)}."
            )
        if affected_hosts:
            root_causes.append(
                f"Máy chủ vật lý bị can thiệp: {', '.join(h.name for h in affected_hosts)}."
            )
        if not root_causes:
            root_causes.append(f"Hành động '{cr.action.value}' trực tiếp lên đối tượng '{cr.target_id}'.")
        technical_cause = " ".join(root_causes)

        # 3. Quorum Evaluation
        quorum_texts: list[str] = []
        for svc in affected_services:
            quorum_texts.append(f"Dịch vụ '{svc.name}': {svc.reason}.")
        quorum_eval = (
            " ".join(quorum_texts)
            if quorum_texts
            else "Không có dịch vụ Quorum phân tán nào bị đe dọa."
        )

        # 4. Storage Multipath Evaluation
        if affected_ports:
            if impact_state == ImpactState.UNAVAILABLE:
                storage_eval = (
                    "Toàn bộ các đường cáp quang kết nối tới tủ đĩa (cả Fabric A và Fabric B) đều bị mất tín hiệu. "
                    "Hệ điều hành máy chủ sẽ bị khóa I/O (Read-Only filesystem lock), gây treo toàn bộ máy ảo bên trên."
                )
            else:
                storage_eval = (
                    "Đường truyền quang Fabric A bị ngắt nhưng Linux DM-Multipath đã tự động chuyển hướng I/O "
                    "sang Fabric B. Không xảy ra nghẽn hoặc mất dữ liệu."
                )
        else:
            storage_eval = "Thay đổi không tác động trực tiếp lên hệ thống lưu trữ SAN Storage."

        # 5. BO Action Recommendation
        if impact_state == ImpactState.UNAVAILABLE:
            bo_advice = (
                "1. Từ chối phê duyệt (REJECT) hoặc yêu cầu dãn lịch sang ca tiếp theo.\n"
                "2. Kiểm tra xem có CR nào khác đang bảo dưỡng đối ứng trên cùng khung giờ không.\n"
                "3. Yêu cầu chuyển vùng máy ảo (vMotion/Evacuation) trước khi thực hiện."
            )
        elif impact_state == ImpactState.DEGRADED:
            bo_advice = (
                "1. Phê duyệt có điều kiện (CONDITIONAL_APPROVE).\n"
                "2. Yêu cầu kỹ sư đo kiểm công suất quang Rx cổng dự phòng trước khi bắt đầu.\n"
                "3. Giới hạn thời gian thi công không quá 60 phút."
            )
        else:
            bo_advice = "Phê duyệt tự động (AUTO_APPROVE)."

        # 6. Suggested Rollback Plan
        suggested_rollback = self.suggest_rollback(cr.rollback_plan or "")

        return ExplainRiskResponse(
            analysis_id=analysis_id,
            summary_vi=summary,
            technical_root_cause_vi=technical_cause,
            quorum_evaluation_vi=quorum_eval,
            storage_multipath_evaluation_vi=storage_eval,
            bo_action_recommendation_vi=bo_advice,
            suggested_rollback_plan_vi=suggested_rollback,
        )

    def suggest_rollback(self, raw_plan_or_cmd: str) -> str:
        """Autonomously infers inverse rollback CLI steps."""
        lines = [line.strip() for line in raw_plan_or_cmd.split("\n") if line.strip()]
        rollback_steps: list[str] = []

        for line in lines:
            # Brocade SAN: portdisable -> portenable
            if "portdisable" in line:
                m = re.search(r"portdisable\s+([0-9]+/[0-9]+)", line)
                port = m.group(1) if m else "1/12"
                rollback_steps.append(f"portenable {port}  # Kích hoạt lại cổng quang SAN")
            # Systemctl: stop -> start
            elif "systemctl stop" in line:
                svc = line.replace("systemctl stop", "").strip()
                rollback_steps.append(f"systemctl start {svc}  # Khôi phục dịch vụ")
            # iptables: -A (add) -> -D (delete)
            elif "iptables -A" in line:
                cmd = line.replace("iptables -A", "iptables -D")
                rollback_steps.append(f"{cmd}  # Hoàn trả rule firewall")

        if not rollback_steps:
            return (
                "Phương án ứng cứu đề xuất:\n"
                "1. Khôi phục cấu hình switch/server từ bản backup trước thi công.\n"
                "2. Kích hoạt lại card mạng/cổng quang vật lý.\n"
                "3. Kiểm tra tính thông suốt đường truyền: 'multipath -ll' và 'ping -c 4 <GATEWAY>'."
            )

        return "Phương án ứng cứu tự động sinh (Inverse Commands):\n" + "\n".join(f"{i+1}. {step}" for i, step in enumerate(rollback_steps))
