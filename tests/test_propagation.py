from app.impact.models import ChangeRequest, ImpactState
from app.impact.propagation import ImpactPropagationEngine


def cr(cr_id: str, host: str) -> ChangeRequest:
    return ChangeRequest(id=cr_id, action="REBOOT", target_type="HOST", target_id=host)


def impacts_by_id(result) -> dict[str, ImpactState]:
    return {entity.id: entity.impact for entity in result.affected_entities}


def test_single_host_reboot_degrades_payment_and_stops(graph_repository) -> None:
    result = ImpactPropagationEngine(graph_repository).analyze(cr("CR-001", "host:compute-17"))
    impacts = impacts_by_id(result)

    assert impacts["host:compute-17"] == ImpactState.UNAVAILABLE
    assert impacts["vm:payment-vm-01"] == ImpactState.UNAVAILABLE
    assert impacts["service-instance:payment-01"] == ImpactState.UNAVAILABLE
    assert impacts["service:payment"] == ImpactState.DEGRADED
    assert "service:billing" not in impacts


def test_combined_reboots_make_payment_and_billing_unavailable(graph_repository) -> None:
    result = ImpactPropagationEngine(graph_repository).analyze_combined(
        [
            cr("CR-001", "host:compute-17"),
            cr("CR-002", "host:compute-22"),
        ]
    )
    impacts = impacts_by_id(result)

    assert impacts["service:payment"] == ImpactState.UNAVAILABLE
    assert impacts["service:billing"] == ImpactState.UNAVAILABLE


def test_degraded_service_does_not_propagate_to_its_dependencies(graph_repository) -> None:
    result = ImpactPropagationEngine(graph_repository).analyze(cr("CR-001", "host:compute-17"))
    impacts = impacts_by_id(result)

    assert impacts["service:payment"] == ImpactState.DEGRADED
    assert "database:payment-db" not in impacts
    assert "cache:redis-payment" not in impacts
    assert "message-queue:kafka-main" not in impacts


def test_context_relationships_never_propagate_outage(graph_repository) -> None:
    result = ImpactPropagationEngine(graph_repository).analyze(cr("CR-001", "host:compute-17"))
    impacts = impacts_by_id(result)

    assert "team:payment" not in impacts
    assert "rack:hni-01" not in impacts


def test_each_impact_has_explainable_path_and_evidence(graph_repository) -> None:
    result = ImpactPropagationEngine(graph_repository).analyze(cr("CR-001", "host:compute-17"))

    for entity in result.affected_entities:
        assert entity.path[0] == "host:compute-17"
        assert entity.path[-1] == entity.id
        assert entity.evidence
