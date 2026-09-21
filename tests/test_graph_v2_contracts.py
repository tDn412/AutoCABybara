from datetime import datetime, timezone

from app.graph.contracts import validate_node_contract
from app.graph.schema import NODE_LABELS, constraint_queries


def test_network_device_contract_and_constraint_are_registered() -> None:
    assert "NetworkDevice" in NODE_LABELS
    validate_node_contract("NetworkDevice", {
        "id": "network-device:router-01",
        "name": "router-01",
        "source": "netbox",
        "source_id": "42",
        "observed_at": datetime.now(timezone.utc),
        "schema_version": "2.0",
        "environment": "production",
        "lifecycle_status": "ACTIVE",
        "operational_status": "ACTIVE",
        "ingestion_run_id": "run-1",
        "management_ip": "10.0.0.1",
    })
    assert any("network_device_id" in query for query in constraint_queries())


def test_all_required_network_labels_are_registered() -> None:
    expected = {"NetworkDevice", "DeviceComponent", "Interface", "IPAddress", "Prefix", "VLAN", "VRF", "Circuit", "BGPNeighbor", "HAGroup", "Vendor", "DeviceRole"}
    assert expected.issubset(set(NODE_LABELS))
