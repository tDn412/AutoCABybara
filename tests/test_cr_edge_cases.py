from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from app.impact.change_effect import ChangeEffectModel
from app.impact.models import (
    ChangeRequest,
    CombinedChangeRequest,
    ImpactState,
    ProductionChangeRequest,
)
from app.impact.propagation import ImpactPropagationEngine


def cr(cr_id: str, host: str) -> ChangeRequest:
    return ChangeRequest(id=cr_id, action="REBOOT", target_type="HOST", target_id=host)


def impacts_by_id(result) -> dict[str, ImpactState]:
    return {entity.id: entity.impact for entity in result.affected_entities}


def test_shared_host_reboot_applies_each_services_own_ha_policy(graph_repository) -> None:
    """compute-35 hosts both a Payment replica and Billing's only replica."""
    result = ImpactPropagationEngine(graph_repository).analyze(cr("CR-003", "host:compute-35"))
    impacts = impacts_by_id(result)

    assert impacts["vm:payment-vm-03"] == ImpactState.UNAVAILABLE
    assert impacts["vm:billing-vm-01"] == ImpactState.UNAVAILABLE
    assert impacts["service-instance:payment-03"] == ImpactState.UNAVAILABLE
    assert impacts["service-instance:billing-01"] == ImpactState.UNAVAILABLE
    assert impacts["service:payment"] == ImpactState.DEGRADED
    assert impacts["service:billing"] == ImpactState.UNAVAILABLE


def test_two_crs_for_same_host_do_not_double_count_replica_loss(graph_repository) -> None:
    result = ImpactPropagationEngine(graph_repository).analyze_combined(
        [
            cr("CR-001", "host:compute-17"),
            cr("CR-RETRY-001", "host:compute-17"),
        ]
    )
    impacts = impacts_by_id(result)

    assert result.cr_ids == ["CR-001", "CR-RETRY-001"]
    assert impacts["service:payment"] == ImpactState.DEGRADED
    assert len(result.affected_entities) == 4
    payment = next(entity for entity in result.affected_entities if entity.id == "service:payment")
    assert payment.reason == "1 of 3 replicas unavailable; 2 remain"


def test_missing_target_is_rejected_before_propagation(graph_repository) -> None:
    with pytest.raises(ValueError, match="Target entity not found"):
        ImpactPropagationEngine(graph_repository).analyze(cr("CR-MISSING", "host:not-found"))


def test_host_target_type_rejects_non_host_entity(graph_repository) -> None:
    request = cr("CR-WRONG-TYPE", "vm:payment-vm-01")

    with pytest.raises(ValueError, match="is VM, not Host"):
        ChangeEffectModel().create_effect(request, graph_repository)


def test_empty_combined_request_is_rejected() -> None:
    with pytest.raises(ValidationError, match="at least 1 item"):
        CombinedChangeRequest(crs=[])


def test_duplicate_cr_ids_are_rejected() -> None:
    duplicate = cr("CR-001", "host:compute-17")

    with pytest.raises(ValidationError, match="unique CR ids"):
        CombinedChangeRequest(crs=[duplicate, duplicate])


def test_invalid_change_window_is_rejected() -> None:
    with pytest.raises(ValidationError, match="end_time must be later"):
        ChangeRequest(
            id="CR-BAD-WINDOW",
            action="REBOOT",
            target_type="HOST",
            target_id="host:compute-17",
            start_time=datetime(2026, 8, 26, 2, tzinfo=timezone.utc),
            end_time=datetime(2026, 8, 26, 1, tzinfo=timezone.utc),
        )


def test_production_api_contract_rejects_incomplete_cr_metadata() -> None:
    with pytest.raises(ValidationError, match="requested_by"):
        ProductionChangeRequest(
            id="CR-INCOMPLETE",
            action="REBOOT",
            target_type="HOST",
            target_id="host:compute-17",
            start_time=datetime(2026, 8, 26, 1, tzinfo=timezone.utc),
            end_time=datetime(2026, 8, 26, 2, tzinfo=timezone.utc),
        )


def test_cr_contract_rejects_unknown_fields() -> None:
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        ChangeRequest(
            id="CR-TYPO",
            action="REBOOT",
            target_type="HOST",
            target_id="host:compute-17",
            target_name="compute-17",
        )
