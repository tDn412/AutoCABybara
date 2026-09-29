from datetime import datetime, timezone

from app.adapters.netbox317 import NetBox317Adapter
from app.graph.contracts import validate_node_contract, validate_relationship_contract


def test_netbox317_adapter_maps_physical_and_virtual_topology() -> None:
    adapter = NetBox317Adapter(
        observed_at=datetime(2026, 8, 28, tzinfo=timezone.utc),
        ingestion_run_id="test-netbox317",
    )
    topology = adapter.transform(
        {
            "sites": [{"id": 1, "name": "HNI DC1", "slug": "hni-dc1", "city": "Hanoi", "country": "VN"}],
            "racks": [{"id": 10, "name": "Rack A01", "site": {"id": 1}, "custom_fields": {"power_domain": "pd-a"}}],
            "devices": [
                {
                    "id": 100,
                    "name": "compute-17",
                    "rack": {"id": 10},
                    "site": {"id": 1, "slug": "hni-dc1"},
                    "custom_fields": {"cpu_cores": 32, "memory_mb": 131072, "failure_domain": "fd-a01"},
                }
            ],
            "virtual_machines": [
                {
                    "id": 200,
                    "name": "payment-vm-01",
                    "cluster": {"id": 20, "name": "openstack-hni"},
                    "tenant": {"id": 30},
                    "vcpus": 4,
                    "memory": 8192,
                    "custom_fields": {"host_device_id": 100, "flavor": "c4.large", "auto_recovery": True},
                }
            ],
            "services": [
                {
                    "id": 300,
                    "name": "payment-api",
                    "protocol": "tcp",
                    "ports": [443],
                    "virtual_machine": {"id": 200},
                    "custom_fields": {"namespace": "payments", "version": "1.5.0"},
                }
            ],
        }
    )

    assert topology.missing_inputs == []
    assert topology.sites[0]["id"] == "site:hni-dc1"
    assert topology.racks[0]["site_id"] == "site:hni-dc1"
    assert topology.hosts[0]["id"] == "host:compute-17"
    assert topology.hosts[0]["failure_domain"] == "fd-a01"
    assert topology.vms[0]["host_id"] == "host:compute-17"
    assert topology.service_instances[0]["id"] == "service-instance:payment-api"

    validate_node_contract("Site", topology.sites[0])
    validate_node_contract("Rack", topology.racks[0])
    validate_node_contract("Host", topology.hosts[0])
    validate_node_contract("VM", topology.vms[0])
    validate_node_contract("ServiceInstance", topology.service_instances[0])

    relationship_types = {relationship.relationship_type for relationship in topology.relationships}
    assert relationship_types == {"LOCATED_IN", "RUNS_ON"}
    for relationship in topology.relationships:
        validate_relationship_contract(relationship.properties)


def test_netbox317_adapter_reports_missing_host_mapping_for_vm() -> None:
    topology = NetBox317Adapter(
        observed_at=datetime(2026, 8, 28, tzinfo=timezone.utc),
        ingestion_run_id="test-netbox317",
    ).transform(
        {
            "sites": [{"id": 1, "name": "HNI DC1"}],
            "racks": [{"id": 10, "name": "Rack A01", "site": {"id": 1}}],
            "devices": [{"id": 100, "name": "compute-17", "rack": {"id": 10}}],
            "virtual_machines": [{"id": 200, "name": "payment-vm-01", "vcpus": 4, "memory": 8192}],
            "services": [],
        }
    )

    assert "virtual_machine:200:host" in topology.missing_inputs
    assert topology.vms[0]["host_id"] == "host:unknown"
