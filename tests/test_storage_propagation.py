from datetime import datetime, timezone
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


def make_storage_cr(cr_id: str, port_id: str, fabric: str, action: ChangeAction = ChangeAction.REPLACE) -> ChangeRequest:
    return ChangeRequest(
        id=cr_id,
        action=action,
        target_type=TargetType.STORAGE_PORT,
        target_id=port_id,
        start_time=datetime(2026, 9, 3, 1, 0, tzinfo=timezone.utc),
        end_time=datetime(2026, 9, 3, 2, 0, tzinfo=timezone.utc),
        requested_by="storage-team",
        owner_team="Storage-Ops",
        priority=ChangePriority.MEDIUM,
        risk_level=RiskLevel.MEDIUM,
        status=ChangeStatus.PENDING,
        reason="Replace degrading SFP transceiver on storage port",
        rollback_plan="Reinsert original SFP and enable port",
        parameters={"fabric": fabric, "recovery_seconds": 900},
    )


def test_single_sfp_replacement_multipath_degraded(graph_repository):
    engine = ImpactPropagationEngine(graph_repository)
    cr_fabric_a = make_storage_cr("CR-SFP-01", "storage-port:oceanstor-ctl-a-fc0", fabric="A")

    result = engine.analyze(cr_fabric_a)

    affected_by_id = {item.id: item for item in result.affected_entities}
    assert "storage-port:oceanstor-ctl-a-fc0" in affected_by_id
    assert affected_by_id["storage-port:oceanstor-ctl-a-fc0"].impact == ImpactState.UNAVAILABLE

    # compute-17 has 2 paths, only 1 is down -> DEGRADED
    assert "host:compute-17" in affected_by_id
    assert affected_by_id["host:compute-17"].impact == ImpactState.DEGRADED
    assert "multipath" in affected_by_id["host:compute-17"].reason.lower()

    # Service remains functional but degraded
    assert "service:payment" in affected_by_id
    assert affected_by_id["service:payment"].impact == ImpactState.DEGRADED

    # Overall impact is DEGRADED, not UNAVAILABLE (safe single change)
    assert result.impact_state == ImpactState.DEGRADED


def test_dual_fabric_concurrent_maintenance_causes_total_storage_failure(graph_repository):
    engine = ImpactPropagationEngine(graph_repository)
    cr_fabric_a = make_storage_cr("CR-SFP-01", "storage-port:oceanstor-ctl-a-fc0", fabric="A")
    cr_fabric_b = make_storage_cr("CR-SFP-02", "storage-port:oceanstor-ctl-b-fc0", fabric="B")

    # When both Fabric A and Fabric B ports undergo change concurrently:
    result = engine.analyze_combined([cr_fabric_a, cr_fabric_b])

    affected_by_id = {item.id: item for item in result.affected_entities}
    assert affected_by_id["storage-port:oceanstor-ctl-a-fc0"].impact == ImpactState.UNAVAILABLE
    assert affected_by_id["storage-port:oceanstor-ctl-b-fc0"].impact == ImpactState.UNAVAILABLE

    # All paths down -> compute-17 storage I/O fails -> Host UNAVAILABLE
    assert "host:compute-17" in affected_by_id
    assert affected_by_id["host:compute-17"].impact == ImpactState.UNAVAILABLE
    assert "All 2 storage multipath path(s) unavailable" in affected_by_id["host:compute-17"].reason

    # Cascades to VM and instance on that host
    assert affected_by_id["vm:payment-vm-01"].impact == ImpactState.UNAVAILABLE
    assert affected_by_id["service-instance:payment-01"].impact == ImpactState.UNAVAILABLE
