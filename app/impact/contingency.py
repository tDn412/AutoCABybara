from __future__ import annotations

from typing import Any
from app.impact.models import (
    ChangeAction,
    ChangeRequest,
    ContingencyAnalysisResult,
    ContingencyFailure,
    ContingencyScenario,
    ImpactState,
    TargetType,
)
from app.impact.propagation import ImpactPropagationEngine
from app.graph.repository import GraphRepository
from app.text import msg


class NMinusOneContingencyAnalyzer:
    """
    Simulates Hyperscale-grade N-1 Contingency Analysis:
    Evaluates whether an infrastructure change remains safe if an unexpected,
    spontaneous failure occurs on remaining redundant hardware during maintenance.
    """

    def __init__(self, repository: GraphRepository, engine: ImpactPropagationEngine) -> None:
        self.repository = repository
        self.engine = engine

    def analyze_contingency(self, cr: ChangeRequest) -> ContingencyAnalysisResult:
        nominal_result = self.engine.analyze(cr)
        nominal_impact = nominal_result.impact_state

        scenarios: list[ContingencyScenario] = []
        safe_count = 0

        # Discover candidate redundant components subject to N-1 spontaneous failure
        contingency_candidates = self._discover_redundant_candidates(cr)

        for candidate in contingency_candidates:
            # Construct spontaneous failure change request
            params = {}
            if candidate.get("fabric"):
                params["fabric"] = candidate["fabric"]

            rollback = "portenable 1/12" if candidate["target_type"] == TargetType.STORAGE_PORT else "systemctl restart"

            spontaneous_cr = ChangeRequest(
                id=f"SPONTANEOUS-{candidate['id'].replace(':', '-')}",
                action=candidate["action"],
                target_type=candidate["target_type"],
                target_id=candidate["id"],
                start_time=cr.start_time,
                end_time=cr.end_time,
                requested_by="contingency.engine@autocab.internal",
                owner_team="SRE-Contingency",
                reason=f"Simulated N-1 spontaneous failure: {candidate['description']}",
                rollback_plan=rollback,
                parameters=params,
            )

            # Analyze combined effect of planned CR + spontaneous failure
            combined_result = self.engine.analyze_combined([cr, spontaneous_cr])
            combined_state = combined_result.impact_state

            new_outage_entities = [
                e for e in combined_result.affected_entities
                if e.impact == ImpactState.UNAVAILABLE and e.type in ("Host", "Service", "Database", "VM")
            ]
            nominal_outage_entities = [
                e for e in nominal_result.affected_entities
                if e.impact == ImpactState.UNAVAILABLE and e.type in ("Host", "Service", "Database", "VM")
            ]

            outage_caused = (
                (combined_state == ImpactState.UNAVAILABLE and nominal_impact != ImpactState.UNAVAILABLE)
                or (len(new_outage_entities) > len(nominal_outage_entities))
            )

            impacted_services = [
                item.name for item in combined_result.affected_entities if item.type in ("Service", "Host") and item.impact == ImpactState.UNAVAILABLE
            ]

            if outage_caused:
                scenarios.append(
                    ContingencyScenario(
                        scenario_id=f"CONTINGENCY-{len(scenarios) + 1:02d}",
                        description=msg("impact.contingency.scenario_description", cr_id=cr.id, description=candidate["description"]),
                        spontaneous_failure=ContingencyFailure(
                            failed_entity_id=candidate["id"],
                            entity_type=candidate["type"],
                            failure_type=candidate.get("failure_type", "SPONTANEOUS_FAILURE"),
                            description=candidate["description"],
                        ),
                        combined_impact_state=combined_state,
                        outage_caused=True,
                        impacted_services=impacted_services,
                        fragility_details=msg("impact.contingency.fragility_details", target_id=cr.target_id, candidate_id=candidate["id"],
                                              impacted_services=", ".join(impacted_services) or msg("impact.contingency.fragility_no_services")),
                    )
                )
            else:
                safe_count += 1

        total_scenarios = len(contingency_candidates)
        is_n_minus_one_safe = len(scenarios) == 0

        verdict = "N-1 ROBUST" if is_n_minus_one_safe else "N-1 FRAGILE"

        mitigations: list[str] = []
        if not is_n_minus_one_safe:
            mitigations.append(msg("impact.contingency.mitigation_preflight_gate"))
            mitigations.append(msg("impact.contingency.mitigation_drain_evacuate"))
            mitigations.append(msg("impact.contingency.mitigation_standby_engineer"))
        else:
            mitigations.append(msg("impact.contingency.mitigation_robust"))

        return ContingencyAnalysisResult(
            cr_id=cr.id,
            target_id=cr.target_id,
            nominal_impact_state=nominal_impact,
            is_n_minus_one_safe=is_n_minus_one_safe,
            fragility_verdict=verdict,
            vulnerable_scenarios=scenarios,
            safe_scenarios_count=safe_count,
            total_scenarios_evaluated=total_scenarios,
            mitigation_advice=mitigations,
        )

    def _discover_redundant_candidates(self, cr: ChangeRequest) -> list[dict[str, Any]]:
        candidates: list[dict[str, Any]] = []
        all_nodes, _ = self.repository.get_master_graph()

        # 1. Storage Port Redundancy (Fabric A vs Fabric B)
        if cr.target_type == TargetType.STORAGE_PORT:
            target_entity = self.repository.get_entity(cr.target_id)
            if target_entity:
                target_fabric = target_entity.properties.get("fabric")
                # Find opposite fabric port
                for node in all_nodes:
                    if node.type == "StoragePort" and node.id != cr.target_id:
                        other_fabric = node.properties.get("fabric")
                        if other_fabric and other_fabric != target_fabric:
                            candidates.append({
                                "id": node.id,
                                "type": "StoragePort",
                                "target_type": TargetType.STORAGE_PORT,
                                "action": ChangeAction.DISABLE,
                                "fabric": other_fabric,
                                "failure_type": "CABLE_CUT_OR_SFP_BURN",
                                "description": msg("impact.contingency.storage_port_description", fabric=other_fabric, name=node.name),
                            })

        # 2. Compute Host Quorum Redundancy
        if cr.target_type == TargetType.HOST:
            for node in all_nodes:
                if node.type == "Host" and node.id != cr.target_id:
                    candidates.append({
                        "id": node.id,
                        "type": "Host",
                        "target_type": TargetType.HOST,
                        "action": ChangeAction.REBOOT,
                        "failure_type": "KERNEL_PANIC_OR_PSU_FAILURE",
                        "description": msg("impact.contingency.host_description", name=node.name),
                    })
        return candidates
