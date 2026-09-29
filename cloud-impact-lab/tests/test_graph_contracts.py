from copy import deepcopy
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.graph.contracts import validate_node_contract, validate_relationship_contract
from app.impact.action_registry import validate_change
from app.impact.models import ProductionChangeRequest


DATA_DIR = Path(__file__).resolve().parents[1] / "data"


def load_json(filename: str):
    with (DATA_DIR / filename).open(encoding="utf-8") as handle:
        return json.load(handle)


def test_all_mock_topology_nodes_satisfy_production_contracts() -> None:
    hosts = load_json("hosts.json")
    services = load_json("services.json")
    vms = load_json("vms.json")
    groups = [
        ("Site", hosts["sites"]),
        ("Rack", hosts["racks"]),
        ("Host", hosts["hosts"]),
        ("VM", vms),
        ("ServiceInstance", services["instances"]),
        ("Service", services["services"]),
        ("Database", services["databases"]),
        ("Cache", services["caches"]),
        ("MessageQueue", services["message_queues"]),
        ("Team", services["teams"]),
    ]

    for label, entities in groups:
        for entity in entities:
            validate_node_contract(label, entity)

    for cr in load_json("cr.json"):
        validate_node_contract(
            "CR",
            {
                **cr,
                "name": cr["id"],
                "source": "mock-cr-system",
                "source_id": cr["id"],
                "observed_at": "2026-08-26T00:00:00Z",
                "schema_version": "1.0",
                "lifecycle_status": "ACTIVE",
                "operational_status": cr["status"],
                "ingestion_run_id": "seed-20260826-001",
            },
        )


def test_missing_required_host_capacity_is_rejected() -> None:
    host = deepcopy(load_json("hosts.json")["hosts"][0])
    del host["memory_mb"]

    with pytest.raises(ValidationError, match="memory_mb"):
        validate_node_contract("Host", host)


def test_invalid_relationship_confidence_is_rejected() -> None:
    with pytest.raises(ValidationError, match="less than or equal to 1"):
        validate_relationship_contract(
            {
                "source": "bad-adapter",
                "observed_at": "2026-08-26T00:00:00Z",
                "confidence": 1.2,
                "schema_version": "1.0",
                "discovery_method": "test",
                "ingestion_run_id": "test-run",
            }
        )


def test_unknown_adapter_property_is_rejected() -> None:
    host = deepcopy(load_json("hosts.json")["hosts"][0])
    host["availabilty_zone"] = host["availability_zone"]

    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        validate_node_contract("Host", host)


def test_demo_crs_are_processable_and_target_existing_topology() -> None:
    crs = load_json("cr.json")
    demo_crs = [item for item in crs if item["id"].startswith("CR-900")]
    topology_ids = {
        item["id"]
        for item in [
            *load_json("hosts.json")["hosts"],
            *load_json("vms.json"),
            *load_json("services.json")["services"],
            *load_json("extended_topology.json")["nodes"],
        ]
        if "id" in item
    }
    topology_ids.update(
        item["properties"]["id"]
        for item in load_json("extended_topology.json")["nodes"]
    )

    assert {item["id"] for item in demo_crs} == {"CR-9005", "CR-9006", "CR-9007"}
    for item in demo_crs:
        cr = ProductionChangeRequest.model_validate(item)
        assert validate_change(cr).valid
        assert cr.target_id in topology_ids
