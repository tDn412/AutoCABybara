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
from app.text import msg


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
            summary = msg(
                "mop.copilot.summary_unavailable",
                cr_id=cr.id,
                target_id=cr.target_id,
                affected_count=len(affected_services),
            )
        elif impact_state == ImpactState.DEGRADED:
            summary = msg(
                "mop.copilot.summary_degraded",
                cr_id=cr.id,
                target_id=cr.target_id,
                affected_names=", ".join(s.name for s in affected_services) or msg("mop.copilot.all_services_fallback"),
            )
        else:
            summary = msg("mop.copilot.summary_safe", cr_id=cr.id)

        # 2. Technical Root Cause
        root_causes: list[str] = []
        if affected_ports:
            root_causes.append(
                msg("mop.copilot.root_cause_ports", names=", ".join(p.name for p in affected_ports))
            )
        if affected_hosts:
            root_causes.append(
                msg("mop.copilot.root_cause_hosts", names=", ".join(h.name for h in affected_hosts))
            )
        if not root_causes:
            root_causes.append(msg("mop.copilot.root_cause_default", action=cr.action.value, target_id=cr.target_id))
        technical_cause = " ".join(root_causes)

        # 3. Quorum Evaluation
        quorum_texts: list[str] = []
        for svc in affected_services:
            quorum_texts.append(msg("mop.copilot.quorum_service_line", name=svc.name, reason=svc.reason))
        quorum_eval = (
            " ".join(quorum_texts)
            if quorum_texts
            else msg("mop.copilot.quorum_none")
        )

        # 4. Storage Multipath Evaluation
        if affected_ports:
            if impact_state == ImpactState.UNAVAILABLE:
                storage_eval = msg("mop.copilot.storage_unavailable")
            else:
                storage_eval = msg("mop.copilot.storage_degraded")
        else:
            storage_eval = msg("mop.copilot.storage_none")

        # 5. BO Action Recommendation
        if impact_state == ImpactState.UNAVAILABLE:
            bo_advice = msg("mop.copilot.bo_advice_unavailable")
        elif impact_state == ImpactState.DEGRADED:
            bo_advice = msg("mop.copilot.bo_advice_degraded")
        else:
            bo_advice = msg("mop.copilot.bo_advice_safe")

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
                rollback_steps.append(msg("mop.copilot.rollback_portenable", port=port))
            # Systemctl: stop -> start
            elif "systemctl stop" in line:
                svc = line.replace("systemctl stop", "").strip()
                rollback_steps.append(msg("mop.copilot.rollback_systemctl_start", svc=svc))
            # iptables: -A (add) -> -D (delete)
            elif "iptables -A" in line:
                cmd = line.replace("iptables -A", "iptables -D")
                rollback_steps.append(msg("mop.copilot.rollback_iptables", cmd=cmd))

        if not rollback_steps:
            return msg("mop.copilot.rollback_default_plan")

        return msg("mop.copilot.rollback_generated_header") + "\n" + "\n".join(f"{i+1}. {step}" for i, step in enumerate(rollback_steps))
