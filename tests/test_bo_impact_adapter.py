"""Unit tests for BO-to-Core impact adapter (M6 deliverable).

Verifies:
1. Mapping of BO steps (reboot, shutdown, route, unsupported) to ChangeRequest.
2. Safe, degraded, unknown, and conflict golden scenarios.
3. Invariant: Missing effect or unsupported action MUST NOT evaluate to PASS.
4. Multi-CR conflict detection integration.
"""
from __future__ import annotations

from datetime import datetime, timezone
import pytest

from app.advisor.topology import Asset, Dependency, OfflineTopology
from app.graph.repository import GraphEntity
from app.impact.bo_adapter import (
    assess_bo_snapshot_impact,
    detect_multi_cr_conflicts,
    map_bo_step_to_change_request,
)
from app.impact.models import ChangeAction, TargetType


def test_map_bo_step_reboot_command():
    step = {
        "uid": "step-001",
        "phase": "change",
        "node": "router-core-01",
        "command": "reload\nyes",
    }
    result = map_bo_step_to_change_request(step, "CR-TEST-001")
    assert result.mapped is True
    assert result.action == ChangeAction.REBOOT
    assert result.target_type == TargetType.HOST
    assert result.target_id == "host:router-core-01"
    assert result.change_request is not None
    assert result.change_request.parameters["recovery_seconds"] == 300


def test_map_bo_step_shutdown_command():
    step = {
        "uid": "step-002",
        "phase": "change",
        "node": "san-switch-01",
        "command": "portdisable 1/12",
    }
    result = map_bo_step_to_change_request(step, "CR-TEST-001")
    assert result.mapped is True
    assert result.action == ChangeAction.DISABLE
    assert result.change_request is not None


def test_map_bo_step_route_commands():
    step_add = {
        "uid": "step-003",
        "phase": "change",
        "node": "gw-01",
        "command": "ip route 10.0.0.0 255.0.0.0 192.168.1.1",
    }
    result_add = map_bo_step_to_change_request(step_add, "CR-TEST-001")
    assert result_add.mapped is True
    assert result_add.action == ChangeAction.ADD_ROUTE

    step_del = {
        "uid": "step-004",
        "phase": "change",
        "node": "gw-01",
        "command": "no ip route 10.0.0.0 255.0.0.0 192.168.1.1",
    }
    result_del = map_bo_step_to_change_request(step_del, "CR-TEST-001")
    assert result_del.mapped is True
    assert result_del.action == ChangeAction.DELETE_ROUTE


def test_map_bo_step_unsupported_does_not_silently_pass():
    step = {
        "uid": "step-unsupported",
        "phase": "change",
        "node": "device-unknown",
        "command": "curl http://external-api/do-magic",
    }
    result = map_bo_step_to_change_request(step, "CR-TEST-001")
    assert result.mapped is False
    assert result.action is None
    assert "does not match any registered Core ChangeAction" in (result.unsupported_reason or "")


def test_assess_bo_snapshot_syntactic_without_graph_or_topology():
    snapshot = {
        "source_cr_id": "CR-001",
        "parsed": {
            "scripts": [
                {
                    "artifact_uid": "art-01",
                    "steps": [
                        {"uid": "s1", "phase": "change", "node": "host-01", "command": "reload"},
                        {"uid": "s2", "phase": "change", "node": "host-02", "command": "unsupported command xyz"},
                    ],
                }
            ]
        },
    }
    assessment = assess_bo_snapshot_impact(snapshot)
    assert assessment.status == "UNKNOWN"
    assert assessment.provenance == "SYNTACTIC_ONLY"
    assert assessment.steps_total == 2
    assert assessment.steps_mapped == 1
    assert assessment.steps_unsupported == 1
    assert any("Chưa kết nối Neo4j" in r for r in assessment.reasons)


def test_assess_bo_snapshot_with_offline_topology():
    topology = OfflineTopology(
        version="v1",
        source="test",
        assets=[
            Asset(id="dev-01", name="router-01", confirmed=True, evidence_refs=["LLD-01"]),
        ],
        dependencies=[],
    )
    snapshot = {
        "source_cr_id": "CR-001",
        "parsed": {
            "scripts": [
                {
                    "artifact_uid": "art-01",
                    "steps": [
                        {"uid": "s1", "phase": "change", "node": "router-01", "command": "reload"},
                    ],
                }
            ]
        },
    }
    confirmed_effects = {
        "s1": {"state": "CONFIRMED", "value": "OBSERVABILITY_ONLY", "evidence_refs": ["DOC-1"]},
    }
    assessment = assess_bo_snapshot_impact(snapshot, confirmed_effects=confirmed_effects, topology=topology)
    assert assessment.status == "SAFE"
    assert assessment.provenance == "OFFLINE_TOPOLOGY"
    assert assessment.steps_unsupported == 0


def test_assess_bo_snapshot_with_graph_repository(graph_repository):
    # graph_repository fixture provides payment topology with compute-17
    snapshot = {
        "source_cr_id": "CR-PAYMENT-001",
        "parsed": {
            "scripts": [
                {
                    "artifact_uid": "art-01",
                    "steps": [
                        {"uid": "s1", "phase": "change", "node": "compute-17", "command": "reload"},
                    ],
                }
            ]
        },
    }
    assessment = assess_bo_snapshot_impact(snapshot, graph_repository=graph_repository)
    assert assessment.provenance == "NEO4J_GRAPH"
    assert assessment.steps_mapped == 1
    assert assessment.status == "DEGRADED"  # Single node down in redundant pool causes DEGRADED
    assert len(assessment.affected_entities) > 0


def test_detect_multi_cr_conflicts_between_concurrent_bo_crs(graph_repository):
    # Two CRs impacting compute-17 and compute-22 simultaneously threaten payment quorum
    cr1 = {
        "source_cr_id": "CR-001",
        "parsed": {
            "scripts": [
                {"artifact_uid": "a1", "steps": [{"uid": "s1", "phase": "change", "node": "compute-17", "command": "reload"}]}
            ]
        },
    }
    cr2 = {
        "source_cr_id": "CR-002",
        "parsed": {
            "scripts": [
                {"artifact_uid": "a2", "steps": [{"uid": "s2", "phase": "change", "node": "compute-22", "command": "reload"}]}
            ]
        },
    }
    conflicts = detect_multi_cr_conflicts([cr1, cr2], graph_repository)
    assert len(conflicts) == 1
    conflict = conflicts[0]
    assert set(conflict["cr_ids"]) == {"CR-001:s1", "CR-002:s2"}
    assert conflict["combined_state"] == "UNAVAILABLE"
    assert conflict["recommended_action"] == "STAGGER"
