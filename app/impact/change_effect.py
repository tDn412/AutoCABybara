from __future__ import annotations

from typing import Any

from app.graph.repository import GraphEntity, GraphRepository
from app.impact.action_registry import get_definition, validate_change
from app.impact.models import (
    AnalysisStatus,
    CapabilityStatus,
    ChangeAction,
    ChangeEffectSet,
    ChangeRequest,
    EffectType,
    ImpactState,
    InitialEffect,
    TargetType,
)
from app.impact.rules import evaluate_service_availability


TARGET_ENTITY_TYPES = {
    TargetType.HOST: "Host",
    TargetType.VM: "VM",
    TargetType.SERVICE_INSTANCE: "ServiceInstance",
    TargetType.SERVICE: "Service",
    TargetType.DATABASE: "Database",
    TargetType.DATABASE_SCHEMA: "DatabaseSchema",
    TargetType.CACHE: "Cache",
    TargetType.MESSAGE_QUEUE: "MessageQueue",
    TargetType.LOAD_BALANCER_TARGET: "LoadBalancerTarget",
    TargetType.LOAD_BALANCER_LISTENER: "LoadBalancerListener",
    TargetType.ROUTE_TABLE: "RouteTable",
    TargetType.FIREWALL_POLICY: "FirewallPolicy",
    TargetType.DNS_RECORD: "DNSRecord",
    TargetType.IAM_POLICY: "IAMPolicy",
    TargetType.SECRET: "Secret",
    TargetType.CONFIG: "Config",
    TargetType.FEATURE_FLAG: "FeatureFlag",
    TargetType.STORAGE_PORT: "StoragePort",
    TargetType.FC_SWITCH: "FCSwitch",
    TargetType.STORAGE_ARRAY: "StorageArray",
    TargetType.LUN: "LUN",
}


class ChangeEffectModel:
    """Converts a validated CR into deterministic, explainable peak effects."""

    def create_effect(self, cr: ChangeRequest, repository: GraphRepository) -> InitialEffect:
        """Backward-compatible single-effect API used by existing callers/tests."""
        return self.create_effects(cr, repository).effects[0]

    def create_effects(self, cr: ChangeRequest, repository: GraphRepository) -> ChangeEffectSet:
        validation = validate_change(cr)
        if not validation.valid:
            message = "; ".join(issue.message for issue in validation.issues)
            raise ValueError(f"Invalid change parameters: {message}")

        definition = get_definition(cr.action, cr.target_type)
        parameters = validation.normalized_parameters
        entity = repository.get_entity(cr.target_id)
        if entity is None:
            raise ValueError(f"Target entity not found: {cr.target_id}")
        expected_type = TARGET_ENTITY_TYPES[cr.target_type]
        if entity.type != expected_type:
            raise ValueError(f"Target {cr.target_id} is {entity.type}, not {expected_type}")

        state, reason, details, missing, assumptions = self._evaluate(cr, entity, repository, parameters)
        effects = [
            InitialEffect(
                entity_id=entity.id,
                state=state,
                reason=reason,
                cr_id=cr.id,
                effect_type=definition.effect_types[0],
                details={**parameters, **details},
            )
        ]
        effects.extend(self._service_effects(cr, repository, parameters, state, definition.effect_types[0], missing))

        status = AnalysisStatus.COMPLETE
        if definition.status != CapabilityStatus.SUPPORTED or missing or assumptions:
            status = AnalysisStatus.PARTIAL
        recovery_seconds = int(
            parameters.get("recovery_seconds")
            or parameters.get("connection_recovery_seconds")
            or parameters.get("warmup_seconds")
            or parameters.get("drain_seconds")
            or 0
        )
        return ChangeEffectSet(
            effects=effects,
            analysis_status=status,
            missing_inputs=sorted(set(missing)),
            unsupported_assumptions=sorted(set(assumptions)),
            recovery_seconds=recovery_seconds,
        )

    def _service_effects(
        self,
        cr: ChangeRequest,
        repository: GraphRepository,
        parameters: dict[str, Any],
        target_state: ImpactState,
        effect_type: EffectType,
        missing: list[str],
    ) -> list[InitialEffect]:
        service_ids = list(parameters.get("affected_service_ids", []))
        if parameters.get("service_id"):
            service_ids.append(parameters["service_id"])
        effects: list[InitialEffect] = []
        service_state = self._derived_service_state(cr, parameters, target_state)
        for service_id in sorted(set(service_ids)):
            service = repository.get_entity(service_id)
            if service is None or service.type != "Service":
                missing.append(f"topology.service:{service_id}")
                continue
            effects.append(
                InitialEffect(
                    entity_id=service.id,
                    state=service_state,
                    reason=f"{cr.action.value} changes a required path or capability for {service.name}",
                    cr_id=cr.id,
                    effect_type=effect_type,
                    details={"change_target": cr.target_id, **parameters},
                )
            )
        return effects

    @staticmethod
    def _derived_service_state(
        cr: ChangeRequest,
        parameters: dict[str, Any],
        target_state: ImpactState,
    ) -> ImpactState:
        if "remaining_paths" in parameters:
            return ImpactState.UNAVAILABLE if parameters["remaining_paths"] <= 0 else ImpactState.DEGRADED
        if "healthy_targets_before" in parameters:
            remaining = parameters["healthy_targets_before"] - 1
            return ImpactState.UNAVAILABLE if remaining < parameters["minimum_healthy_targets"] else ImpactState.DEGRADED
        if "healthy_targets_after" in parameters:
            return ImpactState.UNAVAILABLE if parameters["healthy_targets_after"] < parameters["minimum_healthy_targets"] else ImpactState.AT_RISK
        if "healthy_endpoints_after" in parameters:
            return ImpactState.UNAVAILABLE if parameters["healthy_endpoints_after"] <= 0 else ImpactState.AT_RISK
        if parameters.get("explicit_deny") or parameters.get("required_actions_allowed") is False:
            return ImpactState.UNAVAILABLE
        if cr.target_type == TargetType.SECRET:
            safe = parameters.get("new_credential_accepted", parameters.get("replacement_active", False))
            complete = parameters.get("consumer_coverage_complete", False)
            return ImpactState.AT_RISK if safe and complete else ImpactState.UNKNOWN
        if parameters.get("backward_compatible") is False or parameters.get("dependencies_ready") is False:
            return ImpactState.UNAVAILABLE
        if parameters.get("fallback_available") is False:
            return ImpactState.UNAVAILABLE
        return target_state if target_state != ImpactState.UNAVAILABLE else ImpactState.DEGRADED

    def _evaluate(
        self,
        cr: ChangeRequest,
        entity: GraphEntity,
        repository: GraphRepository,
        p: dict[str, Any],
    ) -> tuple[ImpactState, str, dict[str, Any], list[str], list[str]]:
        missing: list[str] = []
        assumptions: list[str] = []
        action = cr.action
        target = cr.target_type

        if target == TargetType.HOST:
            if action == ChangeAction.DRAIN:
                if p["pdb_blocked"]:
                    return ImpactState.AT_RISK, "Drain is blocked by the disruption budget", {"stop_propagation": True}, missing, assumptions
                if not p["replacement_capacity_available"]:
                    return ImpactState.UNKNOWN, "Drain cannot prove replacement capacity", {"stop_propagation": True}, ["replacement_capacity"], assumptions
                return ImpactState.AT_RISK, "Workloads are drained to available replacement capacity", {"stop_propagation": True}, missing, assumptions
            if action == ChangeAction.PATCH and not p["requires_reboot"]:
                return ImpactState.AT_RISK, "Online patch does not remove the host from service", {"stop_propagation": True}, missing, assumptions
            verb = {ChangeAction.REBOOT: "rebooted", ChangeAction.SHUTDOWN: "shut down", ChangeAction.PATCH: "patched and rebooted"}[action]
            return ImpactState.UNAVAILABLE, f"Target host is {verb}", {}, missing, assumptions

        if target == TargetType.VM:
            if action == ChangeAction.MIGRATE:
                destination = repository.get_entity(p["destination_host_id"])
                if destination is None or destination.type != "Host":
                    missing.append(f"topology.destination_host:{p['destination_host_id']}")
                    return ImpactState.UNKNOWN, "Migration destination is absent from topology", {"stop_propagation": True}, missing, assumptions
                if not p["destination_capacity_available"]:
                    return ImpactState.UNKNOWN, "Destination host has insufficient declared capacity", {"stop_propagation": True}, ["destination_capacity"], assumptions
                state = ImpactState.DEGRADED if p["live_migration"] else ImpactState.UNAVAILABLE
                return state, f"VM migrates to {destination.name}", {"destination_host_id": destination.id}, missing, assumptions
            if action == ChangeAction.RESIZE and not p["requires_restart"]:
                return ImpactState.AT_RISK, "Online VM resize changes capacity without a restart", {"stop_propagation": True}, missing, assumptions
            return ImpactState.UNAVAILABLE, f"VM is {action.value.lower()}ed", {}, missing, assumptions

        if target == TargetType.SERVICE_INSTANCE:
            if action == ChangeAction.REPLACE and not p["replacement_healthy"]:
                return ImpactState.UNAVAILABLE, "Replacement instance failed its health check", {}, missing, assumptions
            return ImpactState.UNAVAILABLE, f"Service instance undergoes {action.value}", {}, missing, assumptions

        if target == TargetType.SERVICE:
            total = int(entity.properties.get("desired_replicas", len(repository.get_service_instances(entity.id))))
            minimum = int(entity.properties.get("minimum_available_replicas", total))
            if action == ChangeAction.SCALE_UP:
                if not p["capacity_available"]:
                    return ImpactState.UNKNOWN, "Scale-up capacity is not available", {}, ["schedulable_capacity"], assumptions
                return ImpactState.AT_RISK, "Scale-up adds serving capacity", {"desired_after": total + abs(p["replica_delta"])}, missing, assumptions
            if action == ChangeAction.SCALE_DOWN:
                unavailable = min(total, abs(p["replica_delta"]))
                state, reason = evaluate_service_availability(total, unavailable, minimum)
                return state, f"Scale-down: {reason}", {"remaining_replicas": total - unavailable}, missing, assumptions
            if action == ChangeAction.ROLLING_DEPLOY:
                unavailable = min(total, max(0, p["max_unavailable"]))
                state, reason = evaluate_service_availability(total, unavailable, minimum)
                if unavailable == 0:
                    state, reason = ImpactState.AT_RISK, "Rolling deployment keeps all replicas available"
                if not p["new_instances_healthy"]:
                    state = ImpactState.UNAVAILABLE if total - unavailable < minimum else ImpactState.DEGRADED
                    reason = f"New version failed health checks; {reason}"
                return state, reason, {"mixed_versions": [p["from_version"], p["to_version"]]}, missing, assumptions
            if action == ChangeAction.BLUE_GREEN_SWITCH:
                state = ImpactState.AT_RISK if p["green_healthy"] else ImpactState.UNAVAILABLE
                return state, "Green environment is healthy" if p["green_healthy"] else "Green environment failed health checks", {"mixed_versions": [p["from_version"], p["to_version"]]}, missing, assumptions

        if target == TargetType.DATABASE:
            if action == ChangeAction.FAILOVER:
                state = ImpactState.DEGRADED if p["has_standby"] else ImpactState.UNAVAILABLE
                reason = "Writer moves to a healthy standby; client sessions must reconnect" if p["has_standby"] else "No standby is available for database failover"
                return state, reason, {}, missing, assumptions
            if action == ChangeAction.PARAMETER_CHANGE and not p["requires_restart"]:
                return ImpactState.AT_RISK, "Dynamic database parameters change without restart", {"stop_propagation": True}, missing, assumptions
            if action == ChangeAction.PATCH and p["rolling"]:
                return ImpactState.DEGRADED, "Rolling database patch preserves a serving replica", {}, missing, assumptions
            return ImpactState.UNAVAILABLE, f"Database undergoes {action.value}", {}, missing, assumptions

        if target == TargetType.DATABASE_SCHEMA:
            lock = str(p["lock_mode"]).upper().replace(" ", "_")
            if lock == "ACCESS_EXCLUSIVE":
                state = ImpactState.UNAVAILABLE
            elif not p["backward_compatible"]:
                state = ImpactState.DEGRADED
            else:
                state = ImpactState.AT_RISK
            return state, f"Schema operation uses {lock} lock", {"lock_mode": lock}, missing, ["SQL is classified by the CR; the engine does not parse or execute it"]

        if target == TargetType.CACHE:
            if action == ChangeAction.RESTART_NODE:
                state = ImpactState.DEGRADED if p["remaining_replicas"] > 0 else ImpactState.UNAVAILABLE
            elif action == ChangeAction.FAILOVER:
                state = ImpactState.DEGRADED if p["has_replica"] else ImpactState.UNAVAILABLE
            elif action == ChangeAction.FLUSH:
                state = ImpactState.AT_RISK if p["database_fallback_available"] else ImpactState.DEGRADED
            else:
                state = ImpactState.AT_RISK if p["node_delta"] > 0 else ImpactState.DEGRADED
            return state, f"Cache undergoes {action.value}", {}, missing, assumptions

        if target == TargetType.MESSAGE_QUEUE:
            remaining_isr = int(p.get("remaining_in_sync_replicas", p.get("replication_factor", 1)))
            minimum_isr = int(p.get("min_in_sync_replicas", 1))
            state = ImpactState.UNAVAILABLE if remaining_isr < minimum_isr else ImpactState.DEGRADED
            if action in {ChangeAction.SCALE_BROKER, ChangeAction.TOPIC_CONFIG_CHANGE}:
                state = ImpactState.AT_RISK if remaining_isr >= minimum_isr else ImpactState.UNAVAILABLE
            return state, f"Queue has {remaining_isr} in-sync replicas; minimum is {minimum_isr}", {}, missing, assumptions

        if target in {TargetType.ROUTE_TABLE, TargetType.FIREWALL_POLICY}:
            remaining = int(p["remaining_paths"])
            state = ImpactState.UNAVAILABLE if remaining <= 0 else ImpactState.DEGRADED
            return state, f"Connectivity recomputation leaves {remaining} valid path(s)", {}, missing, assumptions

        if target in {TargetType.LOAD_BALANCER_TARGET, TargetType.LOAD_BALANCER_LISTENER}:
            if action == ChangeAction.DEREGISTER:
                remaining = p["healthy_targets_before"] - 1
                state = ImpactState.UNAVAILABLE if remaining < p["minimum_healthy_targets"] else ImpactState.DEGRADED
                return state, f"Target drains before removal; {remaining} healthy target(s) remain", {}, missing, assumptions
            if "healthy_targets_after" in p and p["healthy_targets_after"] < p["minimum_healthy_targets"]:
                return ImpactState.UNAVAILABLE, "Load-balancer healthy target minimum is violated", {}, missing, assumptions
            return ImpactState.AT_RISK, f"Load-balancer undergoes {action.value}", {}, missing, assumptions

        if target == TargetType.DNS_RECORD:
            healthy = p.get("healthy_endpoints_after", int(bool(p.get("failover_endpoint_healthy"))))
            state = ImpactState.UNAVAILABLE if healthy <= 0 else ImpactState.AT_RISK
            return state, f"DNS transition retains {healthy} healthy endpoint(s) with TTL {p['ttl_seconds']}s", {}, missing, ["Client DNS cache behavior is represented by declared TTL"]

        if target == TargetType.IAM_POLICY:
            denied = p["explicit_deny"] or not p["required_actions_allowed"]
            state = ImpactState.UNAVAILABLE if denied else ImpactState.AT_RISK
            return state, "Effective policy denies a required action" if denied else "Required actions remain allowed", {}, missing, ["Policy evaluation uses the normalized before/after result supplied by the adapter"]

        if target == TargetType.SECRET:
            safe = p.get("new_credential_accepted", p.get("replacement_active", False))
            complete = p.get("consumer_coverage_complete", True)
            state = ImpactState.AT_RISK if safe and complete else ImpactState.UNKNOWN
            if not complete:
                missing.append("secret.consumer_coverage")
            return state, "Credential transition is covered" if state == ImpactState.AT_RISK else "Credential transition cannot be proven safe", {}, missing, assumptions

        if target == TargetType.CONFIG:
            state = ImpactState.AT_RISK if p["backward_compatible"] else ImpactState.UNAVAILABLE
            return state, "Configuration is backward compatible" if p["backward_compatible"] else "Configuration breaks declared consumers", {}, missing, assumptions

        if target == TargetType.FEATURE_FLAG:
            safe = p.get("dependencies_ready", p.get("fallback_available", False))
            state = ImpactState.AT_RISK if safe else ImpactState.UNAVAILABLE
            return state, "Feature dependencies/fallback are ready" if safe else "Feature dependencies/fallback are unavailable", {}, missing, assumptions

        if target in {TargetType.STORAGE_PORT, TargetType.FC_SWITCH}:
            fabric = p.get("fabric", "unknown")
            if action in {ChangeAction.REPLACE, ChangeAction.DISABLE}:
                return (
                    ImpactState.UNAVAILABLE,
                    f"Storage port/SFP is offline during change on Fabric {fabric}",
                    {"fabric": fabric, "recovery_seconds": p.get("recovery_seconds", 900)},
                    missing,
                    assumptions,
                )
            if action == ChangeAction.REBOOT:
                return (
                    ImpactState.UNAVAILABLE,
                    f"SAN FC Switch is rebooting on Fabric {fabric}",
                    {"fabric": fabric, "recovery_seconds": p.get("recovery_seconds", 600)},
                    missing,
                    assumptions,
                )

        return ImpactState.UNKNOWN, f"No deterministic evaluator for {action.value} {target.value}", {}, missing, ["No evaluator implemented"]
