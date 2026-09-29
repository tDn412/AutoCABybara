from __future__ import annotations

from typing import Any
import json

from neo4j import Driver, GraphDatabase

from app.config import Settings
from app.graph.repository import (
    DependencyLink,
    GraphEntity,
    GraphRelationship,
    GraphRepository,
)


class Neo4jGraphRepository(GraphRepository):
    def __init__(self, driver: Driver, database: str = "neo4j") -> None:
        self.driver = driver
        self.database = database

    @classmethod
    def from_settings(cls, settings: Settings) -> "Neo4jGraphRepository":
        driver = GraphDatabase.driver(
            settings.neo4j_uri,
            auth=(settings.neo4j_user, settings.neo4j_password),
            max_connection_pool_size=settings.neo4j_max_connection_pool_size,
            connection_timeout=settings.neo4j_connection_timeout_seconds,
            connection_acquisition_timeout=settings.neo4j_connection_acquisition_timeout_seconds,
            max_transaction_retry_time=settings.neo4j_max_transaction_retry_seconds,
        )
        return cls(driver=driver, database=settings.neo4j_database)

    def close(self) -> None:
        self.driver.close()

    def ping(self) -> None:
        self.driver.verify_connectivity()
        with self.driver.session(database=self.database) as session:
            session.run("RETURN 1 AS ok").consume()

    @staticmethod
    def _entity(node: Any) -> GraphEntity:
        labels = sorted(node.labels)
        entity_type = labels[0] if labels else "Entity"
        return GraphEntity.from_properties(entity_type, dict(node))

    def _entities(self, query: str, **parameters: Any) -> list[GraphEntity]:
        with self.driver.session(database=self.database) as session:
            return [self._entity(record["entity"]) for record in session.run(query, **parameters)]

    def get_entity(self, entity_id: str) -> GraphEntity | None:
        entities = self._entities(
            "MATCH (entity {id: $entity_id}) RETURN entity LIMIT 1",
            entity_id=entity_id,
        )
        return entities[0] if entities else None

    def get_vms_on_host(self, host_id: str) -> list[GraphEntity]:
        return self._entities(
            "MATCH (entity:VM)-[:RUNS_ON]->(:Host {id: $entity_id}) "
            "RETURN entity ORDER BY entity.id",
            entity_id=host_id,
        )

    def get_instances_on_vm(self, vm_id: str) -> list[GraphEntity]:
        return self._entities(
            "MATCH (entity:ServiceInstance)-[:RUNS_ON]->(:VM {id: $entity_id}) "
            "RETURN entity ORDER BY entity.id",
            entity_id=vm_id,
        )

    def get_services_for_instance(self, instance_id: str) -> list[GraphEntity]:
        return self._entities(
            "MATCH (entity:Service)-[:HAS_INSTANCE]->"
            "(:ServiceInstance {id: $entity_id}) RETURN entity ORDER BY entity.id",
            entity_id=instance_id,
        )

    def get_service_instances(self, service_id: str) -> list[GraphEntity]:
        return self._entities(
            "MATCH (:Service {id: $entity_id})-[:HAS_INSTANCE]->"
            "(entity:ServiceInstance) RETURN entity ORDER BY entity.id",
            entity_id=service_id,
        )

    def get_dependents(self, entity_id: str) -> list[DependencyLink]:
        query = """
        MATCH (entity)-[relationship:DEPENDS_ON|USES]->({id: $entity_id})
        WHERE entity:Service OR entity:Host OR entity:VM
        RETURN entity, type(relationship) AS relationship_type,
               relationship.dependency_type AS dependency_type,
               properties(relationship) AS relationship_properties
        ORDER BY entity.id
        """
        with self.driver.session(database=self.database) as session:
            return [
                DependencyLink(
                    entity=self._entity(record["entity"]),
                    relationship_type=record["relationship_type"],
                    dependency_type=record["dependency_type"] or "hard",
                    properties=dict(record["relationship_properties"]),
                )
                for record in session.run(query, entity_id=entity_id)
            ]

    def upsert_change_request(self, values: dict[str, Any]) -> None:
        """Transactionally persist an operational CR and its target edge."""
        properties = {
            key: value for key, value in values.items()
            if value is not None and key != "parameters"
        }
        properties["parameters_json"] = json.dumps(
            values.get("parameters", {}), sort_keys=True, separators=(",", ":")
        )
        query = """
        MATCH (target {id: $properties.target_id})
        MERGE (cr:CR {id: $properties.id})
        SET cr += $properties,
            cr.name = $properties.id,
            cr.source = 'cr-api',
            cr.source_id = $properties.id,
            cr.operational_status = $properties.status,
            cr.lifecycle_status = CASE
                WHEN $properties.status IN ['COMPLETED', 'CANCELLED'] THEN 'RETIRED'
                ELSE 'ACTIVE'
            END,
            cr.schema_version = '2.0',
            cr.observed_at = $properties.created_at,
            cr.ingestion_run_id = coalesce($properties.correlation_id, $properties.id)
        WITH cr, target
        OPTIONAL MATCH (cr)-[old:TARGETS]->()
        DELETE old
        MERGE (cr)-[targets:TARGETS]->(target)
        SET targets.source = 'cr-api',
            targets.observed_at = $properties.created_at,
            targets.confidence = 1.0,
            targets.schema_version = '2.0',
            targets.discovery_method = 'authoritative-api',
            targets.ingestion_run_id = coalesce($properties.correlation_id, $properties.id)
        """
        self.execute_write(query, properties=properties)

    def list_change_requests(self) -> list[dict[str, Any]]:
        query = """
        MATCH (cr:CR)
        RETURN properties(cr) AS cr
        ORDER BY cr.created_at, cr.id
        """
        with self.driver.session(database=self.database) as session:
            records = list(session.run(query))
        results = []
        for record in records:
            values = dict(record["cr"])
            values["parameters"] = json.loads(values.pop("parameters_json", "{}"))
            results.append(values)
        return results

    def get_cr_blast_radius(
        self,
        cr_id: str,
        *,
        include_context: bool = True,
    ) -> dict[str, list[dict[str, Any]]] | None:
        """Return the CR traversal and its one-hop context as Cytoscape elements."""
        query = """
        MATCH (cr:CR {id: $cr_id})
        OPTIONAL MATCH path=(cr)-[:AFFECTS|TARGETS|ROUTES_TO|HAS_INSTANCE|RUNS_ON|
                                  CONNECTED_TO|CONNECTS_TO|LOCATED_IN*1..8]->(impacted)
        WHERE all(node IN nodes(path)
                  WHERE single(other IN nodes(path) WHERE other = node))
        WITH cr, [item IN collect(path) WHERE item IS NOT NULL] AS paths
        WITH cr,
             reduce(path_nodes = [cr], item IN paths | path_nodes + nodes(item)) AS path_nodes,
             reduce(path_rels = [], item IN paths | path_rels + relationships(item)) AS path_rels
        OPTIONAL MATCH (context_source)-[context_rel]-(context_target)
        WHERE $include_context
          AND context_source IN path_nodes
          AND NOT context_target:ImpactAnalysis
          AND NOT context_target:ImpactFinding
        RETURN path_nodes, path_rels,
               collect(DISTINCT context_source) + collect(DISTINCT context_target) AS context_nodes,
               collect(DISTINCT context_rel) AS context_rels
        """
        with self.driver.session(database=self.database) as session:
            record = session.run(
                query,
                cr_id=cr_id,
                include_context=include_context,
            ).single()
        if record is None:
            return None

        path_nodes = [node for node in record["path_nodes"] if node is not None]
        path_rels = [rel for rel in record["path_rels"] if rel is not None]
        context_nodes = [node for node in record["context_nodes"] if node is not None]
        context_rels = [rel for rel in record["context_rels"] if rel is not None]
        path_node_ids = {node["id"] for node in path_nodes}
        path_rel_ids = {rel.element_id for rel in path_rels}

        nodes_by_id = {node["id"]: node for node in [*path_nodes, *context_nodes]}
        rels_by_id = {rel.element_id: rel for rel in [*path_rels, *context_rels]}

        nodes = []
        for node_id in sorted(nodes_by_id):
            node = nodes_by_id[node_id]
            properties = {
                key: self._json_safe(value) for key, value in dict(node).items()
            }
            labels = sorted(node.labels)
            node_type = labels[0] if labels else "Entity"
            highlighted = node_id in path_node_ids
            nodes.append(
                {
                    "data": {
                        **properties,
                        "id": node_id,
                        "label": properties.get("name") or node_id,
                        "type": node_type,
                        "highlighted": highlighted,
                    },
                    "classes": "impact-path" if highlighted else "dimmed",
                }
            )

        edges = []
        for rel_id in sorted(rels_by_id):
            rel = rels_by_id[rel_id]
            source = rel.start_node["id"]
            target = rel.end_node["id"]
            if source not in nodes_by_id or target not in nodes_by_id:
                continue
            highlighted = rel_id in path_rel_ids
            relationship_type = rel.type
            edges.append(
                {
                    "data": {
                        **{
                            key: self._json_safe(value)
                            for key, value in dict(rel).items()
                        },
                        "id": f"{source}|{relationship_type}|{target}",
                        "source": source,
                        "target": target,
                        "label": relationship_type,
                        "type": relationship_type,
                        "highlighted": highlighted,
                    },
                    "classes": "impact-path" if highlighted else "dimmed",
                }
            )
        return {"nodes": nodes, "edges": edges}

    @classmethod
    def _json_safe(cls, value: Any) -> Any:
        if value is None or isinstance(value, (str, int, float, bool)):
            return value
        if isinstance(value, (list, tuple)):
            return [cls._json_safe(item) for item in value]
        if isinstance(value, dict):
            return {str(key): cls._json_safe(item) for key, item in value.items()}
        if hasattr(value, "iso_format"):
            return value.iso_format()
        if hasattr(value, "isoformat"):
            return value.isoformat()
        return str(value)

    def save_batch_run(self, summary) -> None:
        properties = {
            "id": summary.batch_id,
            "batch_date": summary.batch_date.isoformat(),
            "status": summary.status,
            "cr_ids": summary.cr_ids,
            "green_count": summary.green_count,
            "yellow_count": summary.yellow_count,
            "red_count": summary.red_count,
            "schedule_json": json.dumps(summary.schedule.model_dump(mode="json") if summary.schedule else None, sort_keys=True, separators=(",", ":")),
            "created_at": summary.created_at.isoformat(),
        }
        self.execute_write("MERGE (batch:BatchRun {id: $properties.id}) SET batch += $properties", properties=properties)

    def get_batch_run(self, batch_id: str):
        from app.impact.models import BatchRunSummary, ScheduleResult

        query = "MATCH (batch:BatchRun {id: $batch_id}) RETURN properties(batch) AS properties LIMIT 1"
        with self.driver.session(database=self.database) as session:
            record = session.run(query, batch_id=batch_id).single()
        if record is None:
            return None
        values = dict(record["properties"])
        schedule_data = json.loads(values.get("schedule_json") or "null")
        return BatchRunSummary(
            batch_id=values["id"], batch_date=values["batch_date"], status=values["status"], cr_ids=list(values.get("cr_ids", [])),
            green_count=int(values.get("green_count", 0)), yellow_count=int(values.get("yellow_count", 0)), red_count=int(values.get("red_count", 0)),
            schedule=ScheduleResult.model_validate(schedule_data) if schedule_data else None,
            created_at=values["created_at"], replayed=False,
        )

    def get_dependencies(self, entity_id: str) -> list[DependencyLink]:
        query = """
        MATCH ({id: $entity_id})-[relationship:DEPENDS_ON|USES]->(entity)
        RETURN entity, type(relationship) AS relationship_type,
               relationship.dependency_type AS dependency_type,
               properties(relationship) AS relationship_properties
        ORDER BY entity.id
        """
        with self.driver.session(database=self.database) as session:
            return [
                DependencyLink(
                    entity=self._entity(record["entity"]),
                    relationship_type=record["relationship_type"],
                    dependency_type=record["dependency_type"] or "soft",
                    properties=dict(record["relationship_properties"]),
                )
                for record in session.run(query, entity_id=entity_id)
            ]

    def get_master_graph(self) -> tuple[list[GraphEntity], list[GraphRelationship]]:
        node_query = """
        MATCH (entity)
        WHERE NOT entity:ImpactAnalysis AND NOT entity:ImpactFinding
        RETURN entity ORDER BY entity.id
        """
        relationship_query = """
        MATCH (source)-[relationship]->(target)
        WHERE NOT source:ImpactAnalysis AND NOT source:ImpactFinding
          AND NOT target:ImpactAnalysis AND NOT target:ImpactFinding
        RETURN source.id AS source_id, target.id AS target_id,
               type(relationship) AS relationship_type,
               properties(relationship) AS relationship_properties
        ORDER BY source_id, relationship_type, target_id
        """
        with self.driver.session(database=self.database) as session:
            nodes = [self._entity(record["entity"]) for record in session.run(node_query)]
            relationships = [
                GraphRelationship(
                    source=record["source_id"],
                    target=record["target_id"],
                    type=record["relationship_type"],
                    properties=dict(record["relationship_properties"]),
                )
                for record in session.run(relationship_query)
            ]
        return nodes, relationships

    def reset(self) -> None:
        with self.driver.session(database=self.database) as session:
            session.run("MATCH (n) DETACH DELETE n").consume()

    def execute_write(self, query: str, **parameters: Any) -> None:
        with self.driver.session(database=self.database) as session:
            session.execute_write(lambda tx: tx.run(query, **parameters).consume())
