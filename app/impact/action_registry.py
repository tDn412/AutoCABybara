from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.impact.models import (
    CapabilityStatus,
    ChangeAction,
    ChangeRequest,
    ChangeTypeCapability,
    ChangeValidationResult,
    EffectType,
    TargetType,
    ValidationIssue,
)


class UnsupportedChangeError(ValueError):
    """Raised when an action/target pair is not in the public capability catalog."""


@dataclass(frozen=True)
class ActionDefinition:
    action: ChangeAction
    target_type: TargetType
    description: str
    effect_types: tuple[EffectType, ...]
    required: dict[str, str] = field(default_factory=dict)
    optional: dict[str, Any] = field(default_factory=dict)
    status: CapabilityStatus = CapabilityStatus.SUPPORTED
    rollback_required: bool = False

    def capability(self) -> ChangeTypeCapability:
        return ChangeTypeCapability(
            action=self.action,
            target_types=[self.target_type],
            status=self.status,
            effect_types=list(self.effect_types),
            required_parameters=self.required,
            optional_parameters=self.optional,
            rollback_required=self.rollback_required,
            description=self.description,
        )


def _definition(
    action: ChangeAction,
    target: TargetType,
    description: str,
    effects: tuple[EffectType, ...],
    *,
    required: dict[str, str] | None = None,
    optional: dict[str, Any] | None = None,
    status: CapabilityStatus = CapabilityStatus.SUPPORTED,
    rollback_required: bool = False,
) -> ActionDefinition:
    return ActionDefinition(
        action=action,
        target_type=target,
        description=description,
        effect_types=effects,
        required=required or {},
        optional=optional or {},
        status=status,
        rollback_required=rollback_required,
    )


A = ChangeAction
T = TargetType
E = EffectType
C = CapabilityStatus


_DEFINITIONS = [
    _definition(A.REBOOT, T.HOST, "Reboot a compute host and its resident workloads.", (E.AVAILABILITY_LOSS, E.RECOVERY_CONSTRAINT), optional={"recovery_seconds": 300}),
    _definition(A.SHUTDOWN, T.HOST, "Stop a compute host.", (E.AVAILABILITY_LOSS,)),
    _definition(A.PATCH, T.HOST, "Patch a host, optionally requiring a reboot.", (E.AVAILABILITY_LOSS, E.RECOVERY_CONSTRAINT), optional={"requires_reboot": True, "recovery_seconds": 600}),
    _definition(A.DRAIN, T.HOST, "Drain workloads while respecting disruption and replacement capacity.", (E.CAPACITY_CHANGE, E.RECOVERY_CONSTRAINT), required={"respect_pdb": "boolean", "pdb_blocked": "boolean", "replacement_capacity_available": "boolean"}, optional={"recovery_seconds": 900}),
    _definition(A.RESTART, T.VM, "Restart a virtual machine.", (E.AVAILABILITY_LOSS, E.RECOVERY_CONSTRAINT), optional={"recovery_seconds": 180}),
    _definition(A.STOP, T.VM, "Stop a virtual machine.", (E.AVAILABILITY_LOSS,)),
    _definition(A.RESIZE, T.VM, "Resize a VM and evaluate restart and destination capacity.", (E.CAPACITY_CHANGE, E.AVAILABILITY_LOSS), required={"vcpus": "integer", "memory_mb": "integer"}, optional={"requires_restart": True}),
    _definition(A.MIGRATE, T.VM, "Migrate a VM to another host or failure domain.", (E.CAPACITY_CHANGE, E.AVAILABILITY_LOSS), required={"destination_host_id": "string", "destination_capacity_available": "boolean", "live_migration": "boolean"}),
    _definition(A.RESTART, T.SERVICE_INSTANCE, "Restart one service instance.", (E.AVAILABILITY_LOSS, E.RECOVERY_CONSTRAINT), optional={"recovery_seconds": 60}),
    _definition(A.REMOVE, T.SERVICE_INSTANCE, "Remove one serving instance.", (E.CAPACITY_CHANGE,)),
    _definition(A.REPLACE, T.SERVICE_INSTANCE, "Replace an instance and wait for health.", (E.CAPACITY_CHANGE, E.VERSION_TRANSITION), required={"replacement_healthy": "boolean"}, optional={"warmup_seconds": 60}),
    _definition(A.ROLLING_DEPLOY, T.SERVICE, "Roll service replicas from one version to another.", (E.VERSION_TRANSITION, E.CAPACITY_CHANGE), required={"from_version": "string", "to_version": "string", "max_unavailable": "integer", "max_surge": "integer", "new_instances_healthy": "boolean"}, rollback_required=True),
    _definition(A.SCALE_UP, T.SERVICE, "Increase desired service replicas.", (E.CAPACITY_CHANGE,), required={"replica_delta": "integer", "capacity_available": "boolean"}),
    _definition(A.SCALE_DOWN, T.SERVICE, "Decrease desired service replicas.", (E.CAPACITY_CHANGE,), required={"replica_delta": "integer"}),
    _definition(A.BLUE_GREEN_SWITCH, T.SERVICE, "Switch traffic between complete service versions.", (E.VERSION_TRANSITION, E.CONNECTIVITY_CHANGE), required={"from_version": "string", "to_version": "string", "green_healthy": "boolean"}, optional={"traffic_percent": 100}, rollback_required=True),
    _definition(A.RESTART, T.DATABASE, "Restart a database endpoint.", (E.AVAILABILITY_LOSS, E.RECOVERY_CONSTRAINT), optional={"recovery_seconds": 120}),
    _definition(A.FAILOVER, T.DATABASE, "Move the database writer to a standby.", (E.LEADER_TRANSITION, E.RECOVERY_CONSTRAINT), required={"has_standby": "boolean", "connection_recovery_seconds": "integer"}),
    _definition(A.PATCH, T.DATABASE, "Patch a database engine with explicit availability mode.", (E.AVAILABILITY_LOSS, E.VERSION_TRANSITION), required={"rolling": "boolean"}, optional={"recovery_seconds": 300}),
    _definition(A.PARAMETER_CHANGE, T.DATABASE, "Apply database parameters and optional restart.", (E.STATE_CHANGE, E.AVAILABILITY_LOSS), required={"requires_restart": "boolean", "parameter_names": "array"}),
    _definition(A.SCHEMA_MIGRATION, T.DATABASE_SCHEMA, "Apply an explicitly classified database schema operation.", (E.STATE_CHANGE, E.AVAILABILITY_LOSS), required={"operation_class": "string", "lock_mode": "string", "backward_compatible": "boolean", "affected_objects": "array", "estimated_duration": "integer", "rollback_supported": "boolean"}, status=C.PARTIAL),
    _definition(A.RESTART_NODE, T.CACHE, "Restart a cache node and evaluate replicas.", (E.AVAILABILITY_LOSS, E.STATE_CHANGE), required={"remaining_replicas": "integer"}),
    _definition(A.FAILOVER, T.CACHE, "Promote a cache replica.", (E.LEADER_TRANSITION, E.RECOVERY_CONSTRAINT), required={"has_replica": "boolean", "warmup_seconds": "integer"}),
    _definition(A.SCALE, T.CACHE, "Change cache node capacity.", (E.CAPACITY_CHANGE,), required={"node_delta": "integer"}),
    _definition(A.FLUSH, T.CACHE, "Remove cached state and evaluate fallback behavior.", (E.STATE_CHANGE,), required={"database_fallback_available": "boolean", "warmup_seconds": "integer"}),
    _definition(A.RESTART_BROKER, T.MESSAGE_QUEUE, "Restart one broker and evaluate ISR/quorum.", (E.AVAILABILITY_LOSS, E.LEADER_TRANSITION), required={"replication_factor": "integer", "min_in_sync_replicas": "integer", "remaining_in_sync_replicas": "integer"}),
    _definition(A.PATCH_BROKER, T.MESSAGE_QUEUE, "Patch brokers using a declared rolling strategy.", (E.AVAILABILITY_LOSS, E.VERSION_TRANSITION), required={"rolling": "boolean", "remaining_in_sync_replicas": "integer", "min_in_sync_replicas": "integer"}),
    _definition(A.SCALE_BROKER, T.MESSAGE_QUEUE, "Change broker capacity.", (E.CAPACITY_CHANGE,), required={"broker_delta": "integer"}),
    _definition(A.TOPIC_CONFIG_CHANGE, T.MESSAGE_QUEUE, "Change topic durability or retention settings.", (E.STATE_CHANGE,), required={"changed_settings": "object", "replication_factor": "integer", "min_in_sync_replicas": "integer"}),
    _definition(A.REGISTER, T.LOAD_BALANCER_TARGET, "Register a serving target.", (E.CAPACITY_CHANGE,), required={"service_id": "string", "target_healthy": "boolean"}),
    _definition(A.DEREGISTER, T.LOAD_BALANCER_TARGET, "Drain and remove a serving target.", (E.CAPACITY_CHANGE, E.RECOVERY_CONSTRAINT), required={"service_id": "string", "healthy_targets_before": "integer", "minimum_healthy_targets": "integer", "drain_seconds": "integer"}),
    _definition(A.CHANGE_WEIGHT, T.LOAD_BALANCER_TARGET, "Change a target's traffic share.", (E.CONNECTIVITY_CHANGE, E.CAPACITY_CHANGE), required={"service_id": "string", "from_weight": "number", "to_weight": "number"}),
    _definition(A.UPDATE_LISTENER, T.LOAD_BALANCER_LISTENER, "Change listener routing or protocol.", (E.CONNECTIVITY_CHANGE,), required={"affected_service_ids": "array", "remaining_healthy_paths": "integer"}),
    _definition(A.UPDATE_HEALTH_CHECK, T.LOAD_BALANCER_LISTENER, "Change target health evaluation.", (E.CONNECTIVITY_CHANGE, E.CAPACITY_CHANGE), required={"affected_service_ids": "array", "healthy_targets_after": "integer", "minimum_healthy_targets": "integer"}),
    _definition(A.ADD_ROUTE, T.ROUTE_TABLE, "Add a network path.", (E.CONNECTIVITY_CHANGE,), required={"affected_service_ids": "array", "remaining_paths": "integer"}),
    _definition(A.REPLACE_ROUTE, T.ROUTE_TABLE, "Replace a network route and recompute reachability.", (E.CONNECTIVITY_CHANGE,), required={"affected_service_ids": "array", "remaining_paths": "integer"}),
    _definition(A.DELETE_ROUTE, T.ROUTE_TABLE, "Delete a route and recompute alternative paths.", (E.CONNECTIVITY_CHANGE,), required={"affected_service_ids": "array", "remaining_paths": "integer"}),
    _definition(A.ADD_RULE, T.FIREWALL_POLICY, "Add an allow or deny flow rule.", (E.CONNECTIVITY_CHANGE,), required={"affected_service_ids": "array", "remaining_paths": "integer", "rule_effect": "string"}),
    _definition(A.REMOVE_RULE, T.FIREWALL_POLICY, "Remove a flow rule.", (E.CONNECTIVITY_CHANGE,), required={"affected_service_ids": "array", "remaining_paths": "integer", "rule_effect": "string"}),
    _definition(A.REPLACE_POLICY, T.FIREWALL_POLICY, "Replace a flow policy using a before/after result.", (E.CONNECTIVITY_CHANGE,), required={"affected_service_ids": "array", "remaining_paths": "integer", "explicit_deny": "boolean"}),
    _definition(A.UPDATE_RECORD, T.DNS_RECORD, "Change DNS endpoints and account for cached clients.", (E.CONNECTIVITY_CHANGE,), required={"affected_service_ids": "array", "healthy_endpoints_after": "integer", "ttl_seconds": "integer"}, status=C.PARTIAL),
    _definition(A.CHANGE_WEIGHT, T.DNS_RECORD, "Shift weighted DNS traffic.", (E.CONNECTIVITY_CHANGE,), required={"affected_service_ids": "array", "healthy_endpoints_after": "integer", "ttl_seconds": "integer"}, status=C.PARTIAL),
    _definition(A.FAILOVER, T.DNS_RECORD, "Switch DNS to a failover endpoint.", (E.CONNECTIVITY_CHANGE, E.RECOVERY_CONSTRAINT), required={"affected_service_ids": "array", "failover_endpoint_healthy": "boolean", "ttl_seconds": "integer"}, status=C.PARTIAL),
    _definition(A.ATTACH, T.IAM_POLICY, "Attach a policy and evaluate effective access.", (E.AUTHORIZATION_CHANGE,), required={"affected_service_ids": "array", "explicit_deny": "boolean", "required_actions_allowed": "boolean"}, status=C.PARTIAL),
    _definition(A.DETACH, T.IAM_POLICY, "Detach a policy and evaluate effective access.", (E.AUTHORIZATION_CHANGE,), required={"affected_service_ids": "array", "explicit_deny": "boolean", "required_actions_allowed": "boolean"}, status=C.PARTIAL),
    _definition(A.UPDATE_POLICY, T.IAM_POLICY, "Evaluate an IAM policy before/after diff.", (E.AUTHORIZATION_CHANGE,), required={"affected_service_ids": "array", "explicit_deny": "boolean", "required_actions_allowed": "boolean"}, status=C.PARTIAL),
    _definition(A.ROTATE, T.SECRET, "Rotate credentials with overlap and consumer reload semantics.", (E.AUTHORIZATION_CHANGE, E.STATE_CHANGE), required={"affected_service_ids": "array", "consumer_coverage_complete": "boolean", "hot_reload": "boolean", "overlap_seconds": "integer", "new_credential_accepted": "boolean"}, status=C.PARTIAL),
    _definition(A.REVOKE, T.SECRET, "Revoke credentials and evaluate consumers.", (E.AUTHORIZATION_CHANGE,), required={"affected_service_ids": "array", "consumer_coverage_complete": "boolean", "replacement_active": "boolean"}, status=C.PARTIAL),
    _definition(A.EXPIRE, T.SECRET, "Model credential or certificate expiry.", (E.AUTHORIZATION_CHANGE,), required={"affected_service_ids": "array", "replacement_active": "boolean"}, status=C.PARTIAL),
    _definition(A.UPDATE_CONFIG, T.CONFIG, "Update shared configuration and declared compatibility.", (E.STATE_CHANGE, E.VERSION_TRANSITION), required={"affected_service_ids": "array", "backward_compatible": "boolean", "requires_restart": "boolean"}, status=C.PARTIAL),
    _definition(A.ENABLE, T.FEATURE_FLAG, "Enable a feature for a target population.", (E.STATE_CHANGE,), required={"affected_service_ids": "array", "target_percentage": "number", "dependencies_ready": "boolean"}, status=C.PARTIAL),
    _definition(A.DISABLE, T.FEATURE_FLAG, "Disable a feature path.", (E.STATE_CHANGE,), required={"affected_service_ids": "array", "fallback_available": "boolean"}, status=C.PARTIAL),
    _definition(A.CHANGE_PERCENTAGE, T.FEATURE_FLAG, "Change feature exposure percentage.", (E.STATE_CHANGE, E.CAPACITY_CHANGE), required={"affected_service_ids": "array", "from_percentage": "number", "to_percentage": "number", "dependencies_ready": "boolean"}, status=C.PARTIAL),
    _definition(A.REPLACE, T.STORAGE_PORT, "Replace an SFP module on a SAN storage port or switch.", (E.AVAILABILITY_LOSS, E.RECOVERY_CONSTRAINT), required={"fabric": "string"}, optional={"recovery_seconds": 900}, rollback_required=True),
    _definition(A.DISABLE, T.STORAGE_PORT, "Disable a storage port or SFP link.", (E.AVAILABILITY_LOSS,), required={"fabric": "string"}, rollback_required=True),
    _definition(A.REBOOT, T.FC_SWITCH, "Reboot a SAN Fibre Channel switch.", (E.AVAILABILITY_LOSS, E.RECOVERY_CONSTRAINT), required={"fabric": "string"}, optional={"recovery_seconds": 600}),
]


REGISTRY = {(item.action, item.target_type): item for item in _DEFINITIONS}


def list_capabilities() -> list[ChangeTypeCapability]:
    return [
        item.capability()
        for item in sorted(_DEFINITIONS, key=lambda value: (value.target_type.value, value.action.value))
    ]


def get_definition(action: ChangeAction, target_type: TargetType) -> ActionDefinition:
    definition = REGISTRY.get((action, target_type))
    if definition is None:
        raise UnsupportedChangeError(f"Unsupported change: {action.value} {target_type.value}")
    return definition


def _matches_type(value: Any, expected: str) -> bool:
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "string":
        return isinstance(value, str) and bool(value.strip())
    if expected == "array":
        return isinstance(value, list)
    if expected == "object":
        return isinstance(value, dict)
    return False


def validate_change(cr: ChangeRequest) -> ChangeValidationResult:
    definition = get_definition(cr.action, cr.target_type)
    normalized = {**definition.optional, **cr.parameters}
    issues: list[ValidationIssue] = []
    for name, expected_type in definition.required.items():
        if name not in normalized:
            issues.append(
                ValidationIssue(
                    field=f"parameters.{name}",
                    code="missing_parameter",
                    message=f"{name} is required for {cr.action.value} {cr.target_type.value}",
                )
            )
        elif not _matches_type(normalized[name], expected_type):
            issues.append(
                ValidationIssue(
                    field=f"parameters.{name}",
                    code="invalid_parameter_type",
                    message=f"{name} must be {expected_type}",
                )
            )
    if definition.rollback_required and not cr.rollback_plan:
        issues.append(
            ValidationIssue(
                field="rollback_plan",
                code="rollback_required",
                message=f"rollback_plan is required for {cr.action.value}",
            )
        )
    return ChangeValidationResult(
        valid=not issues,
        action=cr.action,
        target_type=cr.target_type,
        capability_status=definition.status,
        issues=issues,
        normalized_parameters=normalized,
    )
