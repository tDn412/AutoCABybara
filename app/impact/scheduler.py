from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from app.graph.repository import GraphRepository
from app.impact.models import ChangeRequest, ConflictEdge, ImpactResult, ImpactState, ScheduleResult, ScheduledChange
from app.impact.propagation import ImpactPropagationEngine


PRIORITY = {"EMERGENCY": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}
RISK = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}


@dataclass(frozen=True)
class _Planned:
    cr: ChangeRequest
    result: ImpactResult
    start: datetime
    end: datetime


class ChangeScheduler:
    """Deterministic conflict graph and earliest-feasible-slot scheduler."""

    def __init__(self, repository: GraphRepository, engine: ImpactPropagationEngine | None = None) -> None:
        self.repository = repository
        self.engine = engine or ImpactPropagationEngine(repository)

    def _resource_keys(self, cr: ChangeRequest) -> set[str]:
        keys = {f"target:{cr.target_id}"}
        entity = self.repository.get_entity(cr.target_id)
        if entity:
            for name in ("failure_domain", "rack_id", "power_domain", "availability_zone", "cluster_id"):
                value = entity.properties.get(name)
                if value:
                    keys.add(f"{name}:{value}")
            host_id = entity.properties.get("host_id")
            if host_id:
                host = self.repository.get_entity(host_id)
                if host:
                    for name in ("failure_domain", "rack_id", "power_domain", "availability_zone"):
                        value = host.properties.get(name)
                        if value:
                            keys.add(f"{name}:{value}")
        return keys

    @staticmethod
    def _service_ids(result: ImpactResult) -> set[str]:
        return {item.id for item in result.affected_entities if item.type == "Service"}

    def _conflict(self, left: ChangeRequest, left_result: ImpactResult, right: ChangeRequest, right_result: ImpactResult) -> ConflictEdge | None:
        keys = sorted(self._resource_keys(left) & self._resource_keys(right))
        service_overlap = sorted(self._service_ids(left_result) & self._service_ids(right_result))
        if service_overlap:
            keys.append("service:" + ",".join(service_overlap))
        if not keys:
            return None
        hard = any(key.startswith("target:") or key.startswith("failure_domain:") for key in keys)
        reason = "Shared target/failure domain" if hard else "Shared placement or affected service domain"
        return ConflictEdge(cr_id=left.id, other_cr_id=right.id, hard=hard, reason=reason, keys=keys)

    def schedule(self, crs: list[ChangeRequest], window_start: datetime, window_end: datetime, recovery_buffer_seconds: int = 900) -> ScheduleResult:
        if window_end <= window_start:
            raise ValueError("window_end must be later than window_start")
        if not crs:
            return ScheduleResult(window_start=window_start, window_end=window_end, recovery_buffer_seconds=recovery_buffer_seconds, entries=[], conflicts=[])
        results = {cr.id: self.engine.analyze(cr) for cr in crs}
        conflicts: list[ConflictEdge] = []
        by_pair: dict[tuple[str, str], ConflictEdge] = {}
        ordered = sorted(crs, key=lambda cr: (PRIORITY.get(cr.priority.value, 99), RISK.get(cr.risk_level.value, 99), cr.start_time or window_start, cr.id))
        for index, left in enumerate(ordered):
            for right in ordered[index + 1:]:
                edge = self._conflict(left, results[left.id], right, results[right.id])
                if edge:
                    conflicts.append(edge)
                    by_pair[(left.id, right.id)] = edge
                    by_pair[(right.id, left.id)] = ConflictEdge(cr_id=right.id, other_cr_id=left.id, hard=edge.hard, reason=edge.reason, keys=edge.keys)

        planned: list[_Planned] = []
        entries: list[ScheduledChange] = []
        buffer = timedelta(seconds=recovery_buffer_seconds)
        for cr in ordered:
            result = results[cr.id]
            duration = (cr.end_time - cr.start_time) if cr.start_time and cr.end_time else timedelta(minutes=30)
            if duration.total_seconds() <= 0:
                duration = timedelta(minutes=30)
            if result.impact_state == ImpactState.UNAVAILABLE:
                entries.append(ScheduledChange(cr_id=cr.id, schedule_state="UNSCHEDULED", triage_state=result.impact_state, conflict_cr_ids=[], reason="Impact is UNAVAILABLE and requires an explicit human decision"))
                continue
            requested = cr.start_time or window_start
            latest_start = window_end - duration
            # Requested times are preferences; the maintenance window is the
            # hard boundary. This makes the shift explicit in the schedule.
            candidate = requested if window_start <= requested <= latest_start else window_start
            blockers = [item for item in planned if (cr.id, item.cr.id) in by_pair]
            changed = True
            while changed:
                changed = False
                for blocker in blockers:
                    if candidate < blocker.end + buffer and candidate + duration > blocker.start - buffer:
                        candidate = blocker.end + buffer
                        changed = True
            end = candidate + duration
            conflict_ids = sorted(item.cr.id for item in blockers)
            if end > window_end:
                entries.append(ScheduledChange(cr_id=cr.id, schedule_state="UNSCHEDULED", triage_state=result.impact_state, conflict_cr_ids=conflict_ids, reason="No feasible slot remains inside the maintenance window"))
                continue
            item = _Planned(cr=cr, result=result, start=candidate, end=end)
            planned.append(item)
            entries.append(ScheduledChange(cr_id=cr.id, scheduled_start=candidate, scheduled_end=end, slot_id=f"slot:{candidate.isoformat()}", schedule_state="SCHEDULED", triage_state=result.impact_state, conflict_cr_ids=conflict_ids, reason="Earliest deterministic slot satisfying conflict and recovery constraints"))
        return ScheduleResult(window_start=window_start, window_end=window_end, recovery_buffer_seconds=recovery_buffer_seconds, entries=entries, conflicts=sorted(conflicts, key=lambda edge: (edge.cr_id, edge.other_cr_id)), algorithm_version="scheduler-0.1")
