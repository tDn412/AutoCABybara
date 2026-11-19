from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from collections import defaultdict, deque
from typing import Any
from app.graph.repository import GraphRepository
from app.impact.models import (
    ChangeRequest,
    AnalysisStatus,
    ConflictGroup,
    ImpactResult,
    ImpactState,
    ReviewQueueItem,
    ReviewQueueResponse,
)
from app.impact.propagation import ImpactPropagationEngine
from app.impact.rules import is_stronger
from app.mop.linter import MOPLinter
from app.mop.parser import MOPParser
from app.text import msg


class ConflictDetector:
    """
    Automated conflict grouping and review queue builder for Business Owners (BOs).
    Clusters overlapping CRs by shared service quorum, shared SAN fabric,
    shared host/rack, and computes combined blast radius vs single blast radius.
    """

    def __init__(self, repository: GraphRepository, engine: ImpactPropagationEngine | None = None) -> None:
        self.repository = repository
        self.engine = engine or ImpactPropagationEngine(repository)
        self.mop_linter = MOPLinter()
        self.mop_parser = MOPParser()

    def build_review_queue(self, crs: list[ChangeRequest], queue_date: date | None = None) -> ReviewQueueResponse:
        now = datetime.now(timezone.utc)
        effective_date = queue_date or now.date()

        if not crs:
            return ReviewQueueResponse(
                queue_date=effective_date,
                total_count=0,
                green_count=0,
                yellow_count=0,
                red_count=0,
                conflict_groups=[],
                items=[],
            )

        # 1. Analyze single impact for each CR
        single_results: dict[str, ImpactResult] = {}
        for cr in crs:
            try:
                single_results[cr.id] = self.engine.analyze(cr)
            except ValueError as error:
                if not str(error).startswith("Target entity not found:"):
                    raise
                # A submitted CR may precede inventory synchronization. Keep it
                # visible for BO review, but never infer a healthy impact.
                single_results[cr.id] = ImpactResult(
                    analysis_id=f"inventory-missing:{cr.id}", cr_ids=[cr.id],
                    affected_entities=[], analysis_status=AnalysisStatus.PARTIAL,
                    impact_state=ImpactState.UNKNOWN,
                    missing_inputs=[f"inventory_entity:{cr.target_id}"],
                    unsupported_assumptions=["Target is not present in the current topology snapshot"],
                )

        # 2. Compute pairwise conflicts
        conflicts: list[tuple[str, str, str, list[str]]] = []
        for i, left in enumerate(crs):
            for right in crs[i + 1:]:
                conflict_reason, shared = self._check_conflict(left, single_results[left.id], right, single_results[right.id])
                if conflict_reason:
                    conflicts.append((left.id, right.id, conflict_reason, shared))

        # 3. Cluster into connected components (Conflict Groups)
        adj: dict[str, set[str]] = defaultdict(set)
        reason_map: dict[tuple[str, str], str] = {}
        shared_map: dict[tuple[str, str], list[str]] = {}

        for left_id, right_id, reason, shared in conflicts:
            adj[left_id].add(right_id)
            adj[right_id].add(left_id)
            reason_map[(left_id, right_id)] = reason
            reason_map[(right_id, left_id)] = reason
            shared_map[(left_id, right_id)] = shared
            shared_map[(right_id, left_id)] = shared

        visited = set()
        conflict_groups: list[ConflictGroup] = []
        cr_to_group_id: dict[str, str] = {}
        group_counter = 1

        cr_by_id = {cr.id: cr for cr in crs}

        for cr in crs:
            if cr.id not in visited and cr.id in adj:
                # Component BFS
                component = []
                queue = deque([cr.id])
                visited.add(cr.id)
                while queue:
                    curr = queue.popleft()
                    component.append(curr)
                    for neighbor in sorted(adj[curr]):
                        if neighbor not in visited:
                            visited.add(neighbor)
                            queue.append(neighbor)

                if len(component) > 1:
                    group_id = f"CG-{group_counter:03d}"
                    group_counter += 1
                    for cid in component:
                        cr_to_group_id[cid] = group_id

                    # Run combined analysis
                    group_crs = [cr_by_id[cid] for cid in component]
                    combined_result = self.engine.analyze_combined(group_crs)

                    # Gather reasons and shared entities
                    group_reasons = set()
                    group_shared = set()
                    for idx_a, id_a in enumerate(component):
                        for id_b in component[idx_a + 1:]:
                            if (id_a, id_b) in reason_map:
                                group_reasons.add(reason_map[(id_a, id_b)])
                                group_shared.update(shared_map.get((id_a, id_b), []))

                    # Calculate single states
                    single_states = {cid: single_results[cid].impact_state for cid in component}

                    # Determine risk level
                    if combined_result.impact_state == ImpactState.UNAVAILABLE:
                        risk_level = "CRITICAL"
                        action = "STAGGER"
                    elif combined_result.impact_state == ImpactState.DEGRADED:
                        risk_level = "HIGH"
                        action = "STAGGER"
                    else:
                        risk_level = "MEDIUM"
                        action = "REVIEW"

                    # Calculate staggered schedule suggestion (+15 min buffer)
                    staggered_sched = self._compute_stagger(group_crs)

                    # Title
                    shared_services = sorted(s for s in group_shared if "service:" in s)
                    if shared_services:
                        title = msg("impact.conflict_detector.title_service_quorum",
                                    services=", ".join(s.replace("service:", "") for s in shared_services))
                    elif any("storage-port" in s for s in group_shared):
                        title = msg("impact.conflict_detector.title_storage_redundancy")
                    else:
                        title = msg("impact.conflict_detector.title_resource_conflict", count=len(component))

                    conflict_groups.append(
                        ConflictGroup(
                            group_id=group_id,
                            title=title,
                            risk_level=risk_level,
                            cr_ids=component,
                            single_states=single_states,
                            combined_state=combined_result.impact_state,
                            conflict_reasons=sorted(group_reasons),
                            shared_entities=sorted(group_shared),
                            recommended_action=action,
                            recommended_buffer_minutes=15,
                            staggered_schedule=staggered_sched,
                        )
                    )

        # 4. Build Review Queue Items
        items: list[ReviewQueueItem] = []
        green_count = 0
        yellow_count = 0
        red_count = 0

        for cr in crs:
            single = single_results[cr.id]
            group_id = cr_to_group_id.get(cr.id)

            # Check MOP if provided in reason/description
            mop_status = "PASS"
            mop_findings_count = 0
            raw_text = f"{cr.reason}\n{cr.rollback_plan}"
            bundle = self.mop_parser.parse_text(raw_text, mop_id=f"MOP-{cr.id}", title=cr.reason[:50])
            mop_lint = self.mop_linter.lint_bundle(bundle)
            mop_findings_count = len(mop_lint.findings)
            if mop_lint.error_count > 0:
                mop_status = "REJECT"
            elif mop_lint.warning_count > 0:
                mop_status = "WARNING"

            # Triage Classification
            # RED: Single impact UNAVAILABLE, or part of a group with combined UNAVAILABLE, or MOP REJECT
            group = next((g for g in conflict_groups if g.group_id == group_id), None)
            from app.impact.models import RiskLevel
            if (
                single.impact_state == ImpactState.UNAVAILABLE
                or (group and group.combined_state == ImpactState.UNAVAILABLE)
                or mop_status == "REJECT"
            ):
                triage_status = "RED"
                recommendation = "BLOCKED_REQUIRES_RESCHEDULE" if group else "REQUIRES_HUMAN_APPROVAL"
                red_count += 1
            # YELLOW: Single impact DEGRADED/AT_RISK for non-low risk, or part of a group, or MOP WARNING, or HIGH/CRITICAL risk
            elif (
                (single.impact_state in {ImpactState.DEGRADED, ImpactState.AT_RISK} and getattr(cr, "risk_level", None) != RiskLevel.LOW)
                or single.impact_state == ImpactState.UNKNOWN
                or group is not None
                or mop_status == "WARNING"
                or getattr(cr, "risk_level", None) in {RiskLevel.HIGH, RiskLevel.CRITICAL}
            ):
                triage_status = "YELLOW"
                recommendation = "REQUIRES_BO_REVIEW"
                yellow_count += 1
            # GREEN: Safe single impact, or low-risk change with redundant capacity, no group conflicts, clean MOP
            else:
                triage_status = "GREEN"
                recommendation = "AUTO_APPROVAL_RECOMMENDED"
                green_count += 1

            first_line_reason = cr.reason.splitlines()[0].strip() if cr.reason else ""
            item_title = first_line_reason if first_line_reason else f"{cr.action.value} {cr.target_id}"

            items.append(
                ReviewQueueItem(
                    cr_id=cr.id,
                    title=item_title,
                    action=cr.action.value,
                    target_type=cr.target_type.value,
                    target_id=cr.target_id,
                    start_time=cr.start_time,
                    end_time=cr.end_time,
                    priority=cr.priority.value,
                    risk_level=cr.risk_level.value,
                    single_impact=single.impact_state,
                    triage_status=triage_status,
                    conflict_group_id=group_id,
                    mop_status=mop_status,
                    mop_findings_count=mop_findings_count,
                    recommendation=recommendation,
                )
            )

        # Sort items: RED first, then YELLOW, then GREEN
        triage_order = {"RED": 0, "YELLOW": 1, "GREEN": 2}
        items.sort(key=lambda x: (triage_order.get(x.triage_status, 9), x.cr_id))

        return ReviewQueueResponse(
            queue_date=effective_date,
            total_count=len(crs),
            green_count=green_count,
            yellow_count=yellow_count,
            red_count=red_count,
            conflict_groups=conflict_groups,
            items=items,
        )

    def _check_conflict(
        self, left: ChangeRequest, left_res: ImpactResult, right: ChangeRequest, right_res: ImpactResult
    ) -> tuple[str | None, list[str]]:
        """Determines if two CRs conflict and returns (reason, shared_entities)."""
        shared_entities: list[str] = []

        # 0. Time window intersection check: CRs only conflict if their execution windows overlap
        if left.start_time and left.end_time and right.start_time and right.end_time:
            if not (left.start_time < right.end_time and right.start_time < left.end_time):
                return None, []

        # 1. Target collision
        if left.target_id == right.target_id:
            return msg("impact.conflict_detector.reason_target_collision"), [left.target_id]

        # 2. Service quorum collision
        left_services = {item.id for item in left_res.affected_entities if item.type == "Service"}
        right_services = {item.id for item in right_res.affected_entities if item.type == "Service"}
        common_services = left_services & right_services
        if common_services:
            shared_entities.extend(sorted(common_services))
            return (
                msg("impact.conflict_detector.reason_service_quorum", services=", ".join(s.replace("service:", "") for s in common_services)),
                shared_entities,
            )

        # 3. Storage multipath fabric collision
        left_entity = self.repository.get_entity(left.target_id)
        right_entity = self.repository.get_entity(right.target_id)
        if (
            left_entity
            and right_entity
            and left_entity.type == "StoragePort"
            and right_entity.type == "StoragePort"
        ):
            # Check if same host connects to both ports
            left_dependents = {d.entity.id for d in self.repository.get_dependents(left.target_id)}
            right_dependents = {d.entity.id for d in self.repository.get_dependents(right.target_id)}
            common_hosts = left_dependents & right_dependents
            if common_hosts:
                shared_entities.extend(sorted(common_hosts))
                return msg("impact.conflict_detector.reason_storage_fabric"), shared_entities

        # 4. Shared Host / Placement
        left_host = left.target_id if left.target_type.value == "HOST" else (left_entity.properties.get("host_id") if left_entity else None)
        right_host = right.target_id if right.target_type.value == "HOST" else (right_entity.properties.get("host_id") if right_entity else None)
        if left_host and right_host and left_host == right_host:
            return msg("impact.conflict_detector.reason_shared_host", host=left_host), [left_host]

        # 5. Shared Failure Domain / Rack
        if left_entity and right_entity:
            left_rack = left_entity.properties.get("rack_id")
            right_rack = right_entity.properties.get("rack_id")
            if left_rack and right_rack and left_rack == right_rack:
                return msg("impact.conflict_detector.reason_shared_rack", rack=left_rack), [f"rack:{left_rack}"]

        return None, []

    def _compute_stagger(self, crs: list[ChangeRequest]) -> dict[str, Any]:
        """Calculates a safe staggered schedule with a 15-minute recovery buffer."""
        staggered: dict[str, Any] = {}
        starts = [cr.start_time for cr in crs if cr.start_time is not None]
        current_time = min(starts) if starts else datetime.now(timezone.utc)
        buffer = timedelta(minutes=15)

        for cr in crs:
            duration = (cr.end_time - cr.start_time) if cr.start_time and cr.end_time else timedelta(minutes=30)
            if duration.total_seconds() <= 0:
                duration = timedelta(minutes=30)

            slot_start = max(current_time, cr.start_time) if cr.start_time else current_time
            slot_end = slot_start + duration
            staggered[cr.id] = {
                "start_time": slot_start.isoformat(),
                "end_time": slot_end.isoformat(),
                "buffer_minutes": 15,
            }
            current_time = slot_end + buffer

        return staggered
