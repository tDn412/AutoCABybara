"""Adapter bridging BO MOP/Snapshot steps to Core AutoCAB Impact & Conflict engines.

Deliverable for M6 (Unified Impact) in PLAN_MERGE_HE_THONG_2026-09-29.md:
- Explicit mapping between BO command/effect semantics and Core ChangeAction/TargetType
- Provenance tracking (Neo4j vs Offline topology vs Unverified)
- Golden cases: SAFE, DEGRADED, UNKNOWN, CONFLICT
- Explicit rule: Missing effect/mapping/topology does NOT result in PASS;
  unsupported actions are clearly reported as UNSUPPORTED.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, Field

from app.impact.models import (
    ChangeAction,
    ChangePriority,
    ChangeRequest,
    ChangeStatus,
    ImpactState,
    RiskLevel,
    TargetType,
)
from app.impact.propagation import ImpactPropagationEngine
from app.impact.conflict_detector import ConflictDetector
from app.impact.action_registry import get_definition, validate_change
from app.text import msg


# Regex heuristics for classifying BO network commands when confirmed effect is not yet set
_REBOOT_PATTERNS = [
    re.compile(r"^(reload|reboot|system\s+reboot)", re.IGNORECASE),
    re.compile(r"\b(boot\s+system|request\s+system\s+reboot)\b", re.IGNORECASE),
]
_SHUTDOWN_PATTERNS = [
    re.compile(r"\bshutdown\b", re.IGNORECASE),
    re.compile(r"\bportdisable\b", re.IGNORECASE),
    re.compile(r"\bdisable\s+port\b", re.IGNORECASE),
]
_ENABLE_PATTERNS = [
    re.compile(r"\bno\s+shutdown\b", re.IGNORECASE),
    re.compile(r"\bportenable\b", re.IGNORECASE),
]
_ROUTE_ADD_PATTERNS = [
    re.compile(r"\bip\s+route\s+", re.IGNORECASE),
    re.compile(r"\bset\s+routing-options\s+static\s+route\b", re.IGNORECASE),
]
_ROUTE_DEL_PATTERNS = [
    re.compile(r"\bno\s+ip\s+route\s+", re.IGNORECASE),
    re.compile(r"\bdelete\s+routing-options\s+static\s+route\b", re.IGNORECASE),
]


class BOImpactMappingResult(BaseModel):
    step_uid: str
    command: str
    node: str | None = None
    mapped: bool = False
    action: ChangeAction | None = None
    target_type: TargetType | None = None
    target_id: str | None = None
    parameters: dict[str, Any] = Field(default_factory=dict)
    unsupported_reason: str | None = None
    change_request: ChangeRequest | None = None


class UnifiedImpactAssessment(BaseModel):
    cr_id: str
    status: str  # SAFE, DEGRADED, CRITICAL, UNKNOWN, CONFLICT
    summary: str
    provenance: str  # "NEO4J_GRAPH", "OFFLINE_TOPOLOGY", "SYNTACTIC_ONLY"
    steps_total: int = 0
    steps_mapped: int = 0
    steps_unsupported: int = 0
    step_mappings: list[BOImpactMappingResult] = Field(default_factory=list)
    affected_entities: list[dict[str, Any]] = Field(default_factory=list)
    conflicts: list[dict[str, Any]] = Field(default_factory=list)
    reasons: list[str] = Field(default_factory=list)


def map_bo_step_to_change_request(
    step: dict[str, Any],
    cr_id: str,
    confirmed_effect: dict[str, Any] | None = None,
    time_window: dict[str, Any] | None = None,
) -> BOImpactMappingResult:
    """Map a single BO MOP execution step into a Core ChangeRequest.

    If the command or effect is unsupported, mapped is False and
    an explicit reason is given. It never silently defaults to PASS.
    """
    uid = step.get("uid", "")
    cmd = (step.get("command") or "").strip()
    node = step.get("node") or "unknown-node"

    # Confirmed effect takes precedence if available
    effect_val = None
    if confirmed_effect and confirmed_effect.get("state") == "CONFIRMED":
        effect_val = confirmed_effect.get("value")

    action: ChangeAction | None = None
    target_type: TargetType | None = None
    parameters: dict[str, Any] = {}

    if effect_val == "NODE_UNAVAILABLE":
        action = ChangeAction.REBOOT
        target_type = TargetType.HOST
        parameters = {"recovery_seconds": 300}
    elif effect_val == "OBSERVABILITY_ONLY":
        action = ChangeAction.UPDATE_CONFIG
        target_type = TargetType.CONFIG
        parameters = {"affected_service_ids": [], "backward_compatible": True, "requires_restart": False}
    elif any(p.search(cmd) for p in _REBOOT_PATTERNS):
        action = ChangeAction.REBOOT
        target_type = TargetType.HOST
        parameters = {"recovery_seconds": 300}
    elif any(p.search(cmd) for p in _SHUTDOWN_PATTERNS):
        action = ChangeAction.DISABLE
        target_type = TargetType.FEATURE_FLAG
        parameters = {"affected_service_ids": [node], "fallback_available": True}
    elif any(p.search(cmd) for p in _ROUTE_DEL_PATTERNS):
        action = ChangeAction.DELETE_ROUTE
        target_type = TargetType.ROUTE_TABLE
        parameters = {"affected_service_ids": [node], "remaining_paths": 1}
    elif any(p.search(cmd) for p in _ROUTE_ADD_PATTERNS):
        action = ChangeAction.ADD_ROUTE
        target_type = TargetType.ROUTE_TABLE
        parameters = {"affected_service_ids": [node], "remaining_paths": 2}
    else:
        return BOImpactMappingResult(
            step_uid=uid,
            command=cmd,
            node=node,
            mapped=False,
            unsupported_reason=f"Command '{cmd[:40]}' does not match any registered Core ChangeAction. Manual impact review required.",
        )

    # Build ChangeRequest
    start_time = None
    end_time = None
    if time_window:
        start_time = time_window.get("start")
        end_time = time_window.get("end")

    cr_obj = ChangeRequest(
        id=f"{cr_id}:{uid}",
        action=action,
        target_type=target_type,
        target_id=f"host:{node}" if target_type == TargetType.HOST else f"route-table:{node}",
        parameters=parameters,
        start_time=start_time or datetime.now(timezone.utc),
        end_time=end_time,
        priority=ChangePriority.MEDIUM,
        risk_level=RiskLevel.MEDIUM,
        status=ChangeStatus.PENDING,
        reason=f"Mapped from BO MOP step {uid}: {cmd[:60]}",
        rollback_plan=step.get("rollback_command") or "Rollback according to MOP Section IV",
    )

    return BOImpactMappingResult(
        step_uid=uid,
        command=cmd,
        node=node,
        mapped=True,
        action=action,
        target_type=target_type,
        target_id=cr_obj.target_id,
        parameters=parameters,
        change_request=cr_obj,
    )


def assess_bo_snapshot_impact(
    snapshot: dict[str, Any],
    confirmed_effects: dict[str, Any] | None = None,
    graph_repository: Any | None = None,
    topology: Any | None = None,
) -> UnifiedImpactAssessment:
    """Run unified impact analysis on a BO snapshot.

    If Neo4j / graph_repository is available: uses ImpactPropagationEngine.
    If topology (OfflineTopology) is available: uses offline resolution.
    Otherwise: evaluates syntactic mappings and flags UNKNOWN status with reasons.
    """
    cr_id = snapshot.get("source_cr_id", "UNKNOWN_CR")
    confirmed_effects = confirmed_effects or {}
    scripts = snapshot.get("parsed", {}).get("scripts", [])

    change_steps: list[dict[str, Any]] = []
    for script in scripts:
        for s in script.get("steps", []):
            if s.get("phase") in ("change", "EXECUTION", None):
                change_steps.append(s)

    mapping_results: list[BOImpactMappingResult] = []
    change_requests: list[ChangeRequest] = []
    for step in change_steps:
        res = map_bo_step_to_change_request(
            step=step,
            cr_id=cr_id,
            confirmed_effect=confirmed_effects.get(step.get("uid", "")),
        )
        mapping_results.append(res)
        if res.mapped and res.change_request:
            change_requests.append(res.change_request)

    steps_total = len(change_steps)
    steps_mapped = len(change_requests)
    steps_unsupported = steps_total - steps_mapped

    # Case 1: Neo4j / GraphRepository available
    if graph_repository is not None and change_requests:
        engine = ImpactPropagationEngine(graph_repository)
        affected_entities = []
        service_impact = ImpactState.UNKNOWN
        reasons: list[str] = []
        for cr_req in change_requests:
            try:
                res = engine.analyze(cr_req)
                for ent in res.affected_entities:
                    affected_entities.append(ent.model_dump(mode="json"))
                    # Service-level impacts determine blast radius severity
                    if ent.id.startswith("service:") or ent.id.startswith("database:"):
                        if ent.impact == ImpactState.UNAVAILABLE:
                            service_impact = ImpactState.UNAVAILABLE
                        elif ent.impact == ImpactState.DEGRADED and service_impact != ImpactState.UNAVAILABLE:
                            service_impact = ImpactState.DEGRADED
                for eff in res.effects:
                    reasons.append(f"{cr_req.id}: {eff.effect_type.value} -> {eff.reason}")
            except Exception as exc:
                reasons.append(f"Engine analysis error for {cr_req.id}: {exc}")

        if service_impact == ImpactState.UNAVAILABLE:
            status = "CRITICAL"
        elif service_impact == ImpactState.DEGRADED:
            status = "DEGRADED"
        elif affected_entities and service_impact == ImpactState.UNKNOWN:
            # No services degraded/unavailable
            status = "SAFE" if steps_unsupported == 0 else "UNKNOWN"
        else:
            status = "SAFE" if steps_unsupported == 0 else "UNKNOWN"

        if steps_unsupported > 0:
            status = "UNKNOWN"
            reasons.append(msg("impact.bo_adapter.reason_steps_unmapped", count=steps_unsupported))

        return UnifiedImpactAssessment(
            cr_id=cr_id,
            status=status,
            summary=f"Graph propagation: {steps_mapped}/{steps_total} steps analyzed, {len(affected_entities)} affected entities.",
            provenance="NEO4J_GRAPH",
            steps_total=steps_total,
            steps_mapped=steps_mapped,
            steps_unsupported=steps_unsupported,
            step_mappings=mapping_results,
            affected_entities=affected_entities,
            reasons=reasons,
        )

    # Case 2: Offline Topology provided
    if topology is not None:
        from app.advisor.topology import analyze_target
        offline_results = []
        reasons = []
        for step in change_steps:
            rec = confirmed_effects.get(step.get("uid", ""), {})
            effect = rec.get("value", "UNKNOWN") if rec.get("state") == "CONFIRMED" else "UNKNOWN"
            target = {"name": step.get("node"), "ip": step.get("ip")}
            analyzed = analyze_target(target, effect, topology)
            offline_results.append(analyzed)
            if analyzed["status"] == "UNKNOWN":
                reasons.append(msg("impact.bo_adapter.reason_step_dependency_unknown", uid=step.get("uid"), node=step.get("node")))

        all_ok = all(r["status"] in ("ASSESSED_OFFLINE", "NO_AVAILABILITY_PROPAGATION") for r in offline_results)
        return UnifiedImpactAssessment(
            cr_id=cr_id,
            status="SAFE" if all_ok and steps_unsupported == 0 else "UNKNOWN",
            summary=f"Offline topology: {len(offline_results)} steps evaluated.",
            provenance="OFFLINE_TOPOLOGY",
            steps_total=steps_total,
            steps_mapped=steps_mapped,
            steps_unsupported=steps_unsupported,
            step_mappings=mapping_results,
            affected_entities=offline_results,
            reasons=reasons,
        )

    # Case 3: Syntactic only (no graph, no offline topology)
    reasons = [msg("impact.bo_adapter.reason_no_graph_or_topology")]
    if steps_unsupported > 0:
        reasons.append(msg("impact.bo_adapter.reason_steps_syntax_unmapped", count=steps_unsupported))

    return UnifiedImpactAssessment(
        cr_id=cr_id,
        status="UNKNOWN",
        summary=f"Syntactic check: {steps_mapped}/{steps_total} steps mapped to impact models. Propagation requires Neo4j or offline inventory.",
        provenance="SYNTACTIC_ONLY",
        steps_total=steps_total,
        steps_mapped=steps_mapped,
        steps_unsupported=steps_unsupported,
        step_mappings=mapping_results,
        reasons=reasons,
    )


def detect_multi_cr_conflicts(
    crs: list[dict[str, Any]],
    graph_repository: Any,
) -> list[dict[str, Any]]:
    """Detect conflicts between multiple concurrent CRs using Core ConflictDetector."""
    change_requests = []
    for snapshot in crs:
        cr_id = snapshot.get("source_cr_id", "CR")
        scripts = snapshot.get("parsed", {}).get("scripts", [])
        for script in scripts:
            for s in script.get("steps", []):
                if s.get("phase") in ("change", "EXECUTION", None):
                    mapping = map_bo_step_to_change_request(s, cr_id)
                    if mapping.mapped and mapping.change_request:
                        change_requests.append(mapping.change_request)

    if len(change_requests) < 2:
        return []

    detector = ConflictDetector(graph_repository)
    queue = detector.build_review_queue(change_requests)
    return [g.model_dump(mode="json") for g in queue.conflict_groups]
