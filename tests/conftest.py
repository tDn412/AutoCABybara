from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def isolate_runtime_storage(tmp_path, monkeypatch):
    """Lifespan tests must never open the developer's active databases."""
    for name, relative in {
        'AUTOCAB_CR_DB': 'autocab.db',
        'AUTOCAB_ADVISOR_DB': 'advisor.db',
        'AUTOCAB_TEST_EVALUATIONS_DB': 'test_evaluations.db',
        'AUTOCAB_ARTIFACT_DIR': 'artifacts',
        'AUTOCAB_CAB_DATA_DIR': 'cab',
    }.items():
        monkeypatch.setenv(name, str(tmp_path / relative))

from app.graph.repository import DependencyLink, GraphEntity, GraphRelationship, GraphRepository


def entity(entity_id: str, entity_type: str, name: str, **properties) -> GraphEntity:
    base = {"source": "test", **properties}
    return GraphEntity(id=entity_id, type=entity_type, name=name, properties=base)


class InMemoryGraphRepository(GraphRepository):
    def __init__(self) -> None:
        entities = [
            entity("host:compute-17", "Host", "compute-17"),
            entity("host:compute-22", "Host", "compute-22"),
            entity("host:compute-35", "Host", "compute-35"),
            entity("vm:payment-vm-01", "VM", "payment-vm-01"),
            entity("vm:payment-vm-02", "VM", "payment-vm-02"),
            entity("vm:payment-vm-03", "VM", "payment-vm-03"),
            entity("vm:billing-vm-01", "VM", "billing-vm-01"),
            entity("service-instance:payment-01", "ServiceInstance", "payment-instance-01"),
            entity("service-instance:payment-02", "ServiceInstance", "payment-instance-02"),
            entity("service-instance:payment-03", "ServiceInstance", "payment-instance-03"),
            entity("service-instance:billing-01", "ServiceInstance", "billing-instance-01"),
            entity(
                "service:payment", "Service", "Payment",
                criticality="P1", desired_replicas=3, minimum_available_replicas=2,
            ),
            entity(
                "service:billing", "Service", "Billing",
                criticality="P1", desired_replicas=1, minimum_available_replicas=1,
            ),
            entity("database:payment-db", "Database", "payment-db"),
            entity("cache:redis-payment", "Cache", "redis-payment"),
            entity("message-queue:kafka-main", "MessageQueue", "kafka-main"),
            entity("team:payment", "Team", "Payment-Team"),
            entity("rack:hni-01", "Rack", "Rack-HNI-01"),
            entity("storage-port:oceanstor-ctl-a-fc0", "StoragePort", "oceanstor-ctl-a-fc0", fabric="A"),
            entity("storage-port:oceanstor-ctl-b-fc0", "StoragePort", "oceanstor-ctl-b-fc0", fabric="B"),
        ]
        self.entities = {item.id: item for item in entities}
        self.host_vms = {
            "host:compute-17": ["vm:payment-vm-01"],
            "host:compute-22": ["vm:payment-vm-02"],
            "host:compute-35": ["vm:payment-vm-03", "vm:billing-vm-01"],
        }
        self.vm_instances = {
            "vm:payment-vm-01": ["service-instance:payment-01"],
            "vm:payment-vm-02": ["service-instance:payment-02"],
            "vm:payment-vm-03": ["service-instance:payment-03"],
            "vm:billing-vm-01": ["service-instance:billing-01"],
        }
        self.instance_services = {
            "service-instance:payment-01": ["service:payment"],
            "service-instance:payment-02": ["service:payment"],
            "service-instance:payment-03": ["service:payment"],
            "service-instance:billing-01": ["service:billing"],
        }
        self.service_instances = {
            "service:payment": [
                "service-instance:payment-01",
                "service-instance:payment-02",
                "service-instance:payment-03",
            ],
            "service:billing": ["service-instance:billing-01"],
        }

    def _lookup(self, ids: list[str]) -> list[GraphEntity]:
        return [self.entities[item] for item in ids]

    def get_entity(self, entity_id: str) -> GraphEntity | None:
        return self.entities.get(entity_id)

    def get_vms_on_host(self, host_id: str) -> list[GraphEntity]:
        return self._lookup(self.host_vms.get(host_id, []))

    def get_instances_on_vm(self, vm_id: str) -> list[GraphEntity]:
        return self._lookup(self.vm_instances.get(vm_id, []))

    def get_services_for_instance(self, instance_id: str) -> list[GraphEntity]:
        return self._lookup(self.instance_services.get(instance_id, []))

    def get_service_instances(self, service_id: str) -> list[GraphEntity]:
        return self._lookup(self.service_instances.get(service_id, []))

    def get_dependents(self, entity_id: str) -> list[DependencyLink]:
        if entity_id == "service:payment":
            return [DependencyLink(self.entities["service:billing"], "DEPENDS_ON", "hard")]
        if entity_id in {"storage-port:oceanstor-ctl-a-fc0", "storage-port:oceanstor-ctl-b-fc0"}:
            return [DependencyLink(self.entities["host:compute-17"], "CONNECTS_TO", "multipath")]
        return []

    def get_dependencies(self, entity_id: str) -> list[DependencyLink]:
        if entity_id == "service:payment":
            return [
                DependencyLink(self.entities["database:payment-db"], "DEPENDS_ON", "hard"),
                DependencyLink(self.entities["cache:redis-payment"], "USES", "soft"),
                DependencyLink(self.entities["message-queue:kafka-main"], "USES", "soft"),
            ]
        if entity_id == "host:compute-17":
            return [
                DependencyLink(self.entities["storage-port:oceanstor-ctl-a-fc0"], "CONNECTS_TO", "multipath"),
                DependencyLink(self.entities["storage-port:oceanstor-ctl-b-fc0"], "CONNECTS_TO", "multipath"),
            ]
        return []

    def get_master_graph(self) -> tuple[list[GraphEntity], list[GraphRelationship]]:
        return list(self.entities.values()), []


@pytest.fixture
def graph_repository() -> InMemoryGraphRepository:
    return InMemoryGraphRepository()
