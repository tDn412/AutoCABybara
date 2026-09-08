from datetime import datetime, timedelta, timezone

from app.graph.repository import GraphEntity
from app.impact.action_registry import list_capabilities, validate_change
from app.impact.batch import BatchRunner
from app.impact.models import BatchRunRequest, ChangeRequest, ImpactState, ProductionChangeRequest
from app.impact.propagation import ImpactPropagationEngine
from app.impact.scheduler import ChangeScheduler


def make_cr(action, target_type, target_id, parameters=None, **extra):
    return ChangeRequest(
        id=f"CR-{action}-{target_id}",
        action=action,
        target_type=target_type,
        target_id=target_id,
        parameters=parameters or {},
        **extra,
    )


def test_catalog_exposes_non_reboot_changes() -> None:
    capabilities = list_capabilities()
    pairs = {(item.action.value, target.value) for item in capabilities for target in item.target_types}
    assert ("DRAIN", "HOST") in pairs
    assert ("ROLLING_DEPLOY", "SERVICE") in pairs
    assert ("FAILOVER", "DATABASE") in pairs
    assert ("DELETE_ROUTE", "ROUTE_TABLE") in pairs


def test_validator_reports_action_specific_parameters() -> None:
    request = make_cr("ROLLING_DEPLOY", "SERVICE", "service:payment")
    result = validate_change(request)
    assert not result.valid
    assert {issue.field for issue in result.issues} >= {
        "parameters.from_version", "parameters.to_version", "parameters.max_unavailable",
    }


def test_rolling_deploy_preserves_minimum_replicas(graph_repository) -> None:
    request = make_cr(
        "ROLLING_DEPLOY", "SERVICE", "service:payment",
        {"from_version": "1.0", "to_version": "2.0", "max_unavailable": 1, "max_surge": 1, "new_instances_healthy": True},
        rollback_plan="Rollback to the previous version",
    )
    result = ImpactPropagationEngine(graph_repository).analyze(request)
    payment = next(item for item in result.affected_entities if item.id == "service:payment")
    assert payment.impact == ImpactState.DEGRADED
    assert result.steps
    assert result.effects[0].effect_type.value == "VERSION_TRANSITION"


def test_route_change_can_degrade_declared_consumers(graph_repository) -> None:
    graph_repository.entities["route-table:payment"] = GraphEntity(
        id="route-table:payment", type="RouteTable", name="payment routes", properties={"source": "test"}
    )
    request = make_cr(
        "DELETE_ROUTE", "ROUTE_TABLE", "route-table:payment",
        {"affected_service_ids": ["service:payment"], "remaining_paths": 1},
    )
    result = ImpactPropagationEngine(graph_repository).analyze(request)
    impacts = {item.id: item.impact for item in result.affected_entities}
    assert impacts["service:payment"] == ImpactState.DEGRADED
    assert result.analysis_status.value == "COMPLETE"


def test_unknown_migration_destination_is_partial(graph_repository) -> None:
    request = make_cr(
        "MIGRATE", "VM", "vm:payment-vm-01",
        {"destination_host_id": "host:missing", "destination_capacity_available": True, "live_migration": True},
    )
    result = ImpactPropagationEngine(graph_repository).analyze(request)
    assert result.analysis_status.value == "PARTIAL"
    assert "topology.destination_host:host:missing" in result.missing_inputs
    assert result.impact_state == ImpactState.UNKNOWN


def test_drain_stops_at_safe_boundary(graph_repository) -> None:
    request = make_cr(
        "DRAIN", "HOST", "host:compute-17",
        {"respect_pdb": True, "pdb_blocked": False, "replacement_capacity_available": True},
    )
    result = ImpactPropagationEngine(graph_repository).analyze(request)
    assert result.impact_state == ImpactState.AT_RISK
    assert not any(item.id == "vm:payment-vm-01" for item in result.affected_entities)
    assert any(step.rule_id == "SAFE_BOUNDARY" for step in result.steps)


def test_scheduler_staggers_shared_service_changes_with_buffer(graph_repository) -> None:
    start = datetime(2026, 8, 29, 0, tzinfo=timezone.utc)
    cr1 = make_cr("REBOOT", "HOST", "host:compute-17", start_time=start, end_time=start + timedelta(minutes=30))
    cr2 = make_cr("REBOOT", "HOST", "host:compute-22", start_time=start, end_time=start + timedelta(minutes=30))
    schedule = ChangeScheduler(graph_repository).schedule(
        [cr1, cr2], start, start + timedelta(hours=2), recovery_buffer_seconds=900
    )
    entries = {entry.cr_id: entry for entry in schedule.entries}
    assert entries[cr1.id].schedule_state == "SCHEDULED"
    assert entries[cr2.id].schedule_state == "SCHEDULED"
    assert entries[cr2.id].scheduled_start - entries[cr1.id].scheduled_end == timedelta(minutes=15)
    assert schedule.conflicts


def test_scheduler_rejects_unavailable_change_without_slot(graph_repository) -> None:
    start = datetime(2026, 8, 29, 0, tzinfo=timezone.utc)
    cr = make_cr("REBOOT", "HOST", "host:compute-35", start_time=start, end_time=start + timedelta(minutes=30))
    entry = ChangeScheduler(graph_repository).schedule([cr], start, start + timedelta(hours=2)).entries[0]
    assert entry.schedule_state == "UNSCHEDULED"
    assert entry.triage_state == ImpactState.UNAVAILABLE


def test_batch_runner_filters_status_and_returns_deterministic_summary(graph_repository) -> None:
    start = datetime(2026, 8, 29, 2, tzinfo=timezone.utc)
    production = ProductionChangeRequest(
        id="CR-BATCH-001", action="REBOOT", target_type="HOST", target_id="host:compute-17",
        start_time=start, end_time=start + timedelta(minutes=30), environment="production",
        requested_by="ops@example.internal", owner_team="platform", priority="MEDIUM", risk_level="LOW",
        status="SUBMITTED", approval_status="PENDING", reason="Routine host maintenance window",
        rollback_plan="Evacuate workloads to a healthy host", created_at=start - timedelta(days=1), correlation_id="batch-test",
    )

    class BatchRepository:
        def __init__(self):
            self.saved = None

        def __getattr__(self, name):
            return getattr(graph_repository, name)

        def list_change_requests(self):
            return [production.model_dump(mode="json")]

        def get_batch_run(self, batch_id):
            return self.saved

        def save_batch_run(self, summary):
            self.saved = summary

    repository = BatchRepository()
    summary = BatchRunner(repository).run(BatchRunRequest(batch_date=start.astimezone().date(), include_statuses=["SUBMITTED"]))
    assert summary.cr_ids == [production.id]
    assert summary.status == "COMPLETED"
    assert repository.saved is summary
