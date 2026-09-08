from __future__ import annotations

import json
from typing import Any

from app.graph.neo4j_repository import Neo4jGraphRepository
from app.impact.audit import AnalysisStore, StoredAnalysis
from app.impact.models import (
    AffectedEntity,
    AnalysisSummary,
    ChangeRequest,
    Evidence,
    ImpactResult,
)


class Neo4jAnalysisStore(AnalysisStore):
    def __init__(self, repository: Neo4jGraphRepository) -> None:
        self.repository = repository

    def save(
        self,
        result: ImpactResult,
        crs: list[ChangeRequest],
        request_hash: str,
        idempotency_key: str | None,
        request_id: str | None,
    ) -> None:
        findings = [
            {
                "id": f"finding:{result.analysis_id}:{entity.id}",
                "entity_id": entity.id,
                "entity_name": entity.name,
                "entity_type": entity.type,
                "impact": entity.impact.value,
                "reason": entity.reason,
                "path": entity.path,
                "evidence_json": json.dumps(
                    [item.model_dump(mode="json") for item in entity.evidence],
                    sort_keys=True,
                    separators=(",", ":"),
                ),
                "source": entity.source,
                "criticality": entity.criticality,
            }
            for entity in result.affected_entities
        ]
        analysis_properties = {
            "id": result.analysis_id,
            "created_at": result.created_at.isoformat(),
            "cr_ids": result.cr_ids,
            "affected_count": len(result.affected_entities),
            "engine_version": result.engine_version,
            "rule_set_version": result.rule_set_version,
            "request_hash": request_hash,
            "idempotency_key": idempotency_key,
            "request_id": request_id,
            "status": "COMPLETED",
            "analysis_status": result.analysis_status.value,
            "impact_state": result.impact_state.value,
            "missing_inputs_json": json.dumps(result.missing_inputs, sort_keys=True),
            "unsupported_assumptions_json": json.dumps(result.unsupported_assumptions, sort_keys=True),
            "effects_json": json.dumps([item.model_dump(mode="json") for item in result.effects], sort_keys=True, separators=(",", ":")),
            "steps_json": json.dumps([item.model_dump(mode="json") for item in result.steps], sort_keys=True, separators=(",", ":")),
            "topology_version": result.topology_version,
            "adapter_version": result.adapter_version,
            "input_json": json.dumps(
                [cr.model_dump(mode="json", exclude_none=False) for cr in crs],
                sort_keys=True,
                separators=(",", ":"),
            ),
        }
        query = """
        MERGE (analysis:ImpactAnalysis {id: $analysis.id})
        SET analysis += $analysis
        WITH analysis
        UNWIND $findings AS finding_data
        MERGE (finding:ImpactFinding {id: finding_data.id})
        SET finding += finding_data
        MERGE (analysis)-[contains:HAS_FINDING]->(finding)
        SET contains.created_at = $analysis.created_at,
            contains.source = 'deterministic-impact-engine',
            contains.rule_set_version = $analysis.rule_set_version
        WITH finding, finding_data
        MATCH (entity {id: finding_data.entity_id})
        MERGE (finding)-[about:ABOUT]->(entity)
        SET about.created_at = $analysis.created_at,
            about.source = 'deterministic-impact-engine'
        """
        self.repository.execute_write(
            query,
            analysis=analysis_properties,
            findings=findings,
        )

    @staticmethod
    def _result(analysis: dict[str, Any], findings: list[dict[str, Any]]) -> ImpactResult:
        affected = [
            AffectedEntity(
                id=finding["entity_id"],
                name=finding["entity_name"],
                type=finding["entity_type"],
                impact=finding["impact"],
                reason=finding["reason"],
                path=list(finding.get("path", [])),
                evidence=[
                    Evidence.model_validate(item)
                    for item in json.loads(finding.get("evidence_json", "[]"))
                ],
                source=finding.get("source"),
                criticality=finding.get("criticality"),
            )
            for finding in sorted(findings, key=lambda item: item["id"])
        ]
        return ImpactResult(
            analysis_id=analysis["id"],
            cr_ids=list(analysis.get("cr_ids", [])),
            affected_entities=affected,
            created_at=analysis["created_at"],
            engine_version=analysis["engine_version"],
            rule_set_version=analysis["rule_set_version"],
            analysis_status=analysis.get("analysis_status", "COMPLETE"),
            impact_state=analysis.get("impact_state", "HEALTHY"),
            missing_inputs=json.loads(analysis.get("missing_inputs_json", "[]")),
            unsupported_assumptions=json.loads(analysis.get("unsupported_assumptions_json", "[]")),
            effects=json.loads(analysis.get("effects_json", "[]")),
            steps=json.loads(analysis.get("steps_json", "[]")),
            topology_version=analysis.get("topology_version", "unknown"),
            adapter_version=analysis.get("adapter_version", "core-1.0"),
        )

    def _get(self, where_clause: str, value: str) -> StoredAnalysis | None:
        query = f"""
        MATCH (analysis:ImpactAnalysis {{{where_clause}: $value}})
        OPTIONAL MATCH (analysis)-[:HAS_FINDING]->(finding:ImpactFinding)
        RETURN properties(analysis) AS analysis,
               collect(properties(finding)) AS findings
        LIMIT 1
        """
        with self.repository.driver.session(database=self.repository.database) as session:
            record = session.run(query, value=value).single()
        if record is None:
            return None
        analysis = dict(record["analysis"])
        findings = [dict(item) for item in record["findings"] if item]
        return StoredAnalysis(
            result=self._result(analysis, findings),
            request_hash=analysis["request_hash"],
            idempotency_key=analysis.get("idempotency_key"),
        )

    def get(self, analysis_id: str) -> StoredAnalysis | None:
        return self._get("id", analysis_id)

    def get_by_idempotency_key(self, idempotency_key: str) -> StoredAnalysis | None:
        return self._get("idempotency_key", idempotency_key)

    def list(self, limit: int = 20) -> list[AnalysisSummary]:
        query = """
        MATCH (analysis:ImpactAnalysis)
        RETURN properties(analysis) AS analysis
        ORDER BY analysis.created_at DESC
        LIMIT $limit
        """
        with self.repository.driver.session(database=self.repository.database) as session:
            records = list(session.run(query, limit=limit))
        return [
            AnalysisSummary(
                analysis_id=record["analysis"]["id"],
                created_at=record["analysis"]["created_at"],
                cr_ids=list(record["analysis"].get("cr_ids", [])),
                affected_count=int(record["analysis"]["affected_count"]),
                engine_version=record["analysis"]["engine_version"],
                rule_set_version=record["analysis"]["rule_set_version"],
                request_id=record["analysis"].get("request_id"),
            )
            for record in records
        ]
