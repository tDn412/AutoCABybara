from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.graph.contracts import validate_node_contract, validate_relationship_contract
from app.graph.neo4j_repository import Neo4jGraphRepository
from app.graph.schema import constraint_queries


class GraphSeeder:
    def __init__(self, repository: Neo4jGraphRepository, data_dir: Path) -> None:
        self.repository = repository
        self.data_dir = data_dir

    def _load(self, filename: str) -> Any:
        with (self.data_dir / filename).open(encoding="utf-8") as handle:
            return json.load(handle)

    def _merge_node(self, label: str, values: dict[str, Any], excluded: set[str] | None = None) -> None:
        validate_node_contract(label, values)
        properties = {key: value for key, value in values.items() if key not in (excluded or set())}
        self.repository.execute_write(
            f"MERGE (node:{label} {{id: $id}}) SET node += $properties",
            id=properties["id"],
            properties=properties,
        )

    def _merge_relationship(
        self,
        source_id: str,
        target_id: str,
        relationship_type: str,
        properties: dict[str, Any],
    ) -> None:
        allowed_types = {
            "RUNS_ON", "HAS_INSTANCE", "DEPENDS_ON", "USES", "OWNED_BY", "LOCATED_IN", "TARGETS",
            "SERVES", "ASSOCIATED_WITH", "ROUTES_TO", "PROTECTED_BY", "CONSUMES", "CONFIGURES",
            "USES_SECRET", "GOVERNS", "MEMBER_OF", "EXPOSES", "CONNECTS_TO",
            "HAS_COMPONENT", "HAS_INTERFACE", "CONNECTED_TO", "TERMINATES", "PROVIDED_BY",
            "HAS_IP", "BELONGS_TO", "IN_VRF", "CARRIES_VLAN", "BOUND_TO", "USES_POLICY",
            "APPLIED_TO", "HOSTED_BY", "USES_POOL", "USES_IRULE", "EXPOSED_BY",
            "REACHABLE_VIA", "PROPOSES", "MODIFIES", "HAS_ARTIFACT",
        }
        if relationship_type not in allowed_types:
            raise ValueError(f"Unsupported relationship type: {relationship_type}")
        validate_relationship_contract(properties)
        self.repository.execute_write(
            f"MATCH (source {{id: $source_id}}), (target {{id: $target_id}}) "
            f"MERGE (source)-[relationship:{relationship_type}]->(target) "
            "SET relationship += $properties",
            source_id=source_id,
            target_id=target_id,
            properties=properties,
        )

    @staticmethod
    def _provenance(source: str, observed_at: str, confidence: float = 1.0) -> dict[str, Any]:
        return {
            "source": source,
            "observed_at": observed_at,
            "confidence": confidence,
            "schema_version": "1.0",
            "discovery_method": "authoritative-adapter",
            "ingestion_run_id": "seed-20260826-001",
        }

    def seed(self) -> dict[str, int | list[str]]:
        for query in constraint_queries():
            self.repository.execute_write(query)

        hosts_data = self._load("hosts.json")
        vms = self._load("vms.json")
        services_data = self._load("services.json")
        crs = self._load("cr.json")

        for site in hosts_data["sites"]:
            self._merge_node("Site", site)
        for rack in hosts_data["racks"]:
            self._merge_node("Rack", rack, {"site_id"})
        for host in hosts_data["hosts"]:
            self._merge_node("Host", host, {"rack_id"})
        for vm in vms:
            self._merge_node("VM", vm, {"host_id"})
        for instance in services_data["instances"]:
            self._merge_node("ServiceInstance", instance, {"service_id", "vm_id"})
        for service in services_data["services"]:
            self._merge_node("Service", service, {"team_id"})
        for database in services_data["databases"]:
            self._merge_node("Database", database)
        for cache in services_data["caches"]:
            self._merge_node("Cache", cache)
        for queue in services_data["message_queues"]:
            self._merge_node("MessageQueue", queue)
        for team in services_data["teams"]:
            self._merge_node("Team", team)

        # Clean up stale CR nodes so seeding is idempotent and drops old mock CRs
        self.repository.execute_write("MATCH (cr:CR) DETACH DELETE cr")

        for cr in crs:
            parameters = cr.get("parameters", {}) or {}
            cr_node = {
                **cr,
                "name": cr["id"],
                "source": "mock-cr-system",
                "source_id": cr["id"],
                "observed_at": "2026-08-26T00:00:00Z",
                "schema_version": "1.0",
                "lifecycle_status": "ACTIVE",
                "operational_status": cr["status"],
                "ingestion_run_id": "seed-20260826-001",
            }
            cr_node.pop("parameters", None)
            cr_node["parameters_json"] = json.dumps(parameters, sort_keys=True, separators=(",", ":"))
            self._merge_node("CR", cr_node)

        extended_path = self.data_dir / "extended_topology.json"
        extended = None
        if extended_path.exists():
            extended = self._load("extended_topology.json")
            for item in extended.get("nodes", []):
                self._merge_node(item["label"], item["properties"])

        for rack in hosts_data["racks"]:
            self._merge_relationship(
                rack["id"], rack["site_id"], "LOCATED_IN",
                self._provenance(rack["source"], rack["observed_at"]),
            )
        for host in hosts_data["hosts"]:
            self._merge_relationship(
                host["id"], host["rack_id"], "LOCATED_IN",
                self._provenance(host["source"], host["observed_at"]),
            )
        for vm in vms:
            self._merge_relationship(
                vm["id"], vm["host_id"], "RUNS_ON",
                self._provenance(vm["source"], vm["observed_at"]),
            )
        for instance in services_data["instances"]:
            provenance = self._provenance(instance["source"], instance["observed_at"])
            self._merge_relationship(instance["id"], instance["vm_id"], "RUNS_ON", provenance)
            self._merge_relationship(instance["service_id"], instance["id"], "HAS_INSTANCE", provenance)
        for service in services_data["services"]:
            self._merge_relationship(
                service["id"], service["team_id"], "OWNED_BY",
                self._provenance(service["source"], service["observed_at"]),
            )
        for dependency in services_data["dependencies"]:
            properties = {
                "source": dependency["source"],
                "observed_at": dependency["observed_at"],
                "confidence": dependency["confidence"],
                "dependency_type": dependency["dependency_type"],
                "schema_version": "1.0",
                "discovery_method": dependency["discovery_method"],
                "ingestion_run_id": dependency["ingestion_run_id"],
            }
            self._merge_relationship(
                dependency["source_id"],
                dependency["target_id"],
                dependency["relationship_type"],
                properties,
            )
        for cr in crs:
            self._merge_relationship(
                cr["id"], cr["target_id"], "TARGETS",
                self._provenance("mock-cr-system", "2026-08-26T00:00:00Z"),
            )
        for relationship in (extended or {}).get("relationships", []):
            properties = relationship.get("properties") or self._provenance("extended-topology", "2026-08-28T00:00:00Z")
            self._merge_relationship(
                relationship["source_id"], relationship["target_id"], relationship["relationship_type"], properties,
            )

        messages = [
            "Hosts created",
            "VMs created",
            "ServiceInstances created",
            "Services created",
            "Dependencies created",
            "Graph seed completed",
        ]
        return {
            "hosts": len(hosts_data["hosts"]),
            "vms": len(vms),
            "service_instances": len(services_data["instances"]),
            "services": len(services_data["services"]),
            "dependencies": len(services_data["dependencies"]),
            "messages": messages,
        }
