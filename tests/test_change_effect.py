import pytest

from app.impact.change_effect import ChangeEffectModel
from app.impact.models import ChangeRequest, ImpactState


def change_request(target_id: str = "host:compute-17") -> ChangeRequest:
    return ChangeRequest(
        id="CR-001",
        action="REBOOT",
        target_type="HOST",
        target_id=target_id,
    )


def test_reboot_host_creates_unavailable_initial_effect(graph_repository) -> None:
    effect = ChangeEffectModel().create_effect(change_request(), graph_repository)

    assert effect.entity_id == "host:compute-17"
    assert effect.state == ImpactState.UNAVAILABLE
    assert effect.reason == "Target host is rebooted"


def test_change_effect_rejects_missing_target(graph_repository) -> None:
    with pytest.raises(ValueError, match="Target entity not found"):
        ChangeEffectModel().create_effect(change_request("host:missing"), graph_repository)

