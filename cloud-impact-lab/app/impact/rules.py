from app.impact.models import ImpactState


IMPACT_PRIORITY = {
    ImpactState.HEALTHY: 0,
    ImpactState.UNAFFECTED: 0,
    ImpactState.POTENTIAL: 1,
    ImpactState.AT_RISK: 2,
    ImpactState.UNKNOWN: 3,
    ImpactState.DEGRADED: 4,
    ImpactState.UNAVAILABLE: 5,
}


def is_stronger(candidate: ImpactState, current: ImpactState | None) -> bool:
    return current is None or IMPACT_PRIORITY[candidate] > IMPACT_PRIORITY[current]


def evaluate_service_availability(
    total_instances: int,
    unavailable_instances: int,
    minimum_available_replicas: int,
) -> tuple[ImpactState, str]:
    remaining = total_instances - unavailable_instances
    if unavailable_instances == 0:
        return ImpactState.UNAFFECTED, f"All {total_instances} replicas remain available"
    remaining_verb = "remains" if remaining == 1 else "remain"
    reason = (
        f"{unavailable_instances} of {total_instances} replicas unavailable; "
        f"{remaining} {remaining_verb}"
    )
    if remaining < minimum_available_replicas:
        return ImpactState.UNAVAILABLE, reason
    return ImpactState.DEGRADED, reason


def hard_dependency_propagates(
    dependency_type: str,
    dependency_state: ImpactState,
) -> bool:
    return dependency_type == "hard" and dependency_state == ImpactState.UNAVAILABLE
