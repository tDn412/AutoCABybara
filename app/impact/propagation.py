from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from uuid import uuid4

from app.graph.repository import GraphEntity, GraphRepository
from app.impact.change_effect import ChangeEffectModel
from app.impact.models import (
    AffectedEntity,
    AnalysisStatus,
    ChangeRequest,
    Evidence,
    ImpactResult,
    ImpactState,
    ImpactStep,
    InitialEffect,
)
from app.impact.rules import is_stronger


@dataclass
class _ImpactRecord:
    entity: GraphEntity
    state: ImpactState
    reason: str
    path: list[str]
    evidence: list[Evidence]
    cr_id: str | None = None


class ImpactPropagationEngine:
    """Deterministic multi-source propagation over a vendor-neutral topology."""

    def __init__(self, repository: GraphRepository, change_effect_model: ChangeEffectModel | None = None) -> None:
        self.repository = repository
        self.change_effect_model = change_effect_model or ChangeEffectModel()

    def analyze(self, cr: ChangeRequest, analysis_id: str | None = None) -> ImpactResult:
        return self.analyze_combined([cr], analysis_id=analysis_id)

    def analyze_combined(self, crs: list[ChangeRequest], analysis_id: str | None = None) -> ImpactResult:
        if not crs:
            raise ValueError("At least one CR is required")
        records: dict[str, _ImpactRecord] = {}
        frontier: deque[str] = deque()
        effects: list[InitialEffect] = []
        steps: list[ImpactStep] = []
        missing_inputs: set[str] = set()
        unsupported_assumptions: set[str] = set()
        analysis_status = AnalysisStatus.COMPLETE
        sequence = 0

        def apply_impact(entity: GraphEntity, state: ImpactState, reason: str, path: list[str], evidence: list[Evidence], *, cr_id: str | None = None, phase: str = "PROPAGATION", stop_condition: str | None = None) -> None:
            nonlocal sequence
            current = records.get(entity.id)
            if not is_stronger(state, current.state if current else None):
                return
            records[entity.id] = _ImpactRecord(entity, state, reason, path, evidence, cr_id)
            frontier.append(entity.id)
            last = evidence[-1] if evidence else None
            steps.append(ImpactStep(sequence=sequence, phase=phase, cr_id=cr_id, rule_id=last.rule if last else "UNKNOWN", from_entity=last.from_entity if last else None, to_entity=entity.id, state=state, reason=reason, stop_condition=stop_condition))
            sequence += 1

        for cr in crs:
            effect_set = self.change_effect_model.create_effects(cr, self.repository)
            effects.extend(effect_set.effects)
            missing_inputs.update(effect_set.missing_inputs)
            unsupported_assumptions.update(effect_set.unsupported_assumptions)
            if effect_set.analysis_status != AnalysisStatus.COMPLETE:
                analysis_status = AnalysisStatus.PARTIAL
            for effect in effect_set.effects:
                entity = self.repository.get_entity(effect.entity_id)
                if entity is None:
                    raise ValueError(f"Target entity not found: {effect.entity_id}")
                evidence = Evidence(rule="CHANGE_EFFECT", to_entity=entity.id, details={"cr_id": cr.id, "action": cr.action.value, "effect_type": effect.effect_type.value, **effect.details})
                apply_impact(entity, effect.state, effect.reason, [entity.id], [evidence], cr_id=cr.id, phase="DIRECT_EFFECT", stop_condition="Propagation stops at the declared safe boundary" if effect.details.get("stop_propagation") else None)

        while frontier:
            entity_id = frontier.popleft()
            current = records[entity_id]
            entity = current.entity
            if current.evidence and current.evidence[-1].details.get("stop_propagation"):
                continue
            if entity.type == "Host" and current.state == ImpactState.UNAVAILABLE:
                for vm in self.repository.get_vms_on_host(entity.id):
                    apply_impact(vm, ImpactState.UNAVAILABLE, "VM runs on unavailable host", current.path + [vm.id], current.evidence + [Evidence(rule="HOST_TO_VM", from_entity=entity.id, to_entity=vm.id, relationship="RUNS_ON (incoming)")], cr_id=current.cr_id)
            elif entity.type == "Host" and current.state == ImpactState.DEGRADED:
                for vm in self.repository.get_vms_on_host(entity.id):
                    apply_impact(vm, ImpactState.DEGRADED, "Host is operating on degraded storage multipath redundancy", current.path + [vm.id], current.evidence + [Evidence(rule="HOST_TO_VM", from_entity=entity.id, to_entity=vm.id, relationship="RUNS_ON (incoming)")], cr_id=current.cr_id)
            elif entity.type == "VM" and current.state in {ImpactState.UNAVAILABLE, ImpactState.DEGRADED}:
                for instance in self.repository.get_instances_on_vm(entity.id):
                    apply_impact(instance, current.state, "Service instance runs on changed VM", current.path + [instance.id], current.evidence + [Evidence(rule="VM_TO_SERVICE_INSTANCE", from_entity=entity.id, to_entity=instance.id, relationship="RUNS_ON (incoming)")], cr_id=current.cr_id)
            elif entity.type == "ServiceInstance" and current.state in {ImpactState.UNAVAILABLE, ImpactState.DEGRADED}:
                for service in self.repository.get_services_for_instance(entity.id):
                    instances = self.repository.get_service_instances(service.id)
                    unavailable = [item for item in instances if records.get(item.id) and records[item.id].state == ImpactState.UNAVAILABLE]
                    minimum = int(service.properties.get("minimum_available_replicas", len(instances)))
                    remaining = len(instances) - len(unavailable)
                    if current.state == ImpactState.DEGRADED and not unavailable:
                        service_state, reason = ImpactState.DEGRADED, "A service instance is degraded"
                    elif remaining < minimum:
                        service_state, reason = ImpactState.UNAVAILABLE, f"{len(unavailable)} of {len(instances)} replicas unavailable; {remaining} remain"
                    elif unavailable:
                        service_state, reason = ImpactState.DEGRADED, f"{len(unavailable)} of {len(instances)} replicas unavailable; {remaining} remain"
                    else:
                        service_state, reason = ImpactState.AT_RISK, f"{len(instances)} replicas remain available but one is under change"
                    unavailable_paths = {item.id: records[item.id].path for item in unavailable}
                    apply_impact(service, service_state, reason, current.path + [service.id], current.evidence + [Evidence(rule="SERVICE_REPLICA_AVAILABILITY", from_entity=entity.id, to_entity=service.id, relationship="HAS_INSTANCE (incoming)", details={"total_instances": len(instances), "unavailable_instances": [item.id for item in unavailable], "unavailable_paths": unavailable_paths, "remaining_instances": remaining, "minimum_available_replicas": minimum})], cr_id=current.cr_id)

            if entity.type in {"Service", "Database", "Cache", "MessageQueue", "DatabaseSchema", "Config", "Secret", "IAMPolicy", "StoragePort", "FCSwitch", "StorageArray", "LUN"}:
                for dependent in self.repository.get_dependents(entity.id):
                    if dependent.dependency_type == "multipath":
                        all_storage_deps = [
                            d for d in self.repository.get_dependencies(dependent.entity.id)
                            if d.dependency_type == "multipath" or d.entity.type in {"StoragePort", "FCSwitch", "LUN"}
                        ]
                        total_paths = len(all_storage_deps) or 2
                        unavailable_paths = [
                            d for d in all_storage_deps
                            if records.get(d.entity.id) and records[d.entity.id].state == ImpactState.UNAVAILABLE
                        ]
                        remaining_paths = total_paths - len(unavailable_paths)
                        if remaining_paths <= 0:
                            next_state = ImpactState.UNAVAILABLE
                            rule = "MULTIPATH_TOTAL_FAILURE"
                            reason = f"All {total_paths} storage multipath path(s) unavailable; host I/O lost"
                        else:
                            next_state = ImpactState.DEGRADED
                            rule = "MULTIPATH_PATH_DEGRADED"
                            reason = f"{len(unavailable_paths)} of {total_paths} storage multipath path(s) unavailable; {remaining_paths} remain active"
                        apply_impact(
                            dependent.entity,
                            next_state,
                            reason,
                            current.path + [dependent.entity.id],
                            current.evidence + [
                                Evidence(
                                    rule=rule,
                                    from_entity=entity.id,
                                    to_entity=dependent.entity.id,
                                    relationship="CONNECTS_TO (multipath)",
                                    details={
                                        "total_paths": total_paths,
                                        "unavailable_paths": [d.entity.id for d in unavailable_paths],
                                        "remaining_paths": remaining_paths,
                                    },
                                )
                            ],
                            cr_id=current.cr_id,
                        )
                    elif current.state == ImpactState.UNAVAILABLE and dependent.dependency_type == "hard":
                        next_state, rule, reason = ImpactState.UNAVAILABLE, "HARD_DEPENDENCY_FAILURE", f"Hard dependency {entity.name} is unavailable"
                        apply_impact(dependent.entity, next_state, reason, current.path + [dependent.entity.id], current.evidence + [Evidence(rule=rule, from_entity=entity.id, to_entity=dependent.entity.id, relationship=f"{dependent.relationship_type} (reverse propagation)", details={"dependency_type": dependent.dependency_type})], cr_id=current.cr_id)
                    elif current.state == ImpactState.UNAVAILABLE and dependent.dependency_type != "hard":
                        next_state, rule, reason = ImpactState.AT_RISK, "DEPENDENCY_RISK", f"Soft dependency {entity.name} is unavailable"
                        apply_impact(dependent.entity, next_state, reason, current.path + [dependent.entity.id], current.evidence + [Evidence(rule=rule, from_entity=entity.id, to_entity=dependent.entity.id, relationship=f"{dependent.relationship_type} (reverse propagation)", details={"dependency_type": dependent.dependency_type})], cr_id=current.cr_id)

        for effect in effects:
            if effect.details.get("stop_propagation"):
                steps.append(ImpactStep(sequence=sequence, phase="BOUNDARY", cr_id=effect.cr_id, rule_id="SAFE_BOUNDARY", to_entity=effect.entity_id, state=effect.state, reason="Propagation stopped at an explicitly declared safe boundary", stop_condition="Action handler declared stop_propagation"))
                sequence += 1

        affected = [AffectedEntity(id=item.entity.id, name=item.entity.name, type=item.entity.type, impact=item.state, reason=item.reason, path=item.path, evidence=item.evidence, source=item.entity.properties.get("source"), criticality=item.entity.properties.get("criticality")) for item in sorted(records.values(), key=lambda value: value.entity.id) if item.state not in {ImpactState.UNAFFECTED, ImpactState.HEALTHY}]
        candidates = [item.impact for item in affected if item.type == "Service"] or [item.impact for item in affected]
        overall = ImpactState.HEALTHY
        for state in candidates:
            if is_stronger(state, overall):
                overall = state
        versions = sorted({str(item.entity.properties["schema_version"]) for item in records.values() if item.entity.properties.get("schema_version")})
        return ImpactResult(analysis_id=analysis_id or str(uuid4()), cr_ids=[cr.id for cr in crs], affected_entities=affected, analysis_status=analysis_status, impact_state=overall, missing_inputs=sorted(missing_inputs), unsupported_assumptions=sorted(unsupported_assumptions), effects=effects, steps=steps, topology_version=",".join(versions) if versions else "unknown")
