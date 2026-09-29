from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.api.blast_radius import get_cr_blast_radius
from app.graph.neo4j_repository import Neo4jGraphRepository


class StubRepository:
    def __init__(self, result):
        self.result = result
        self.calls = []

    def get_cr_blast_radius(self, cr_id: str, *, include_context: bool):
        self.calls.append((cr_id, include_context))
        return self.result


def request_with(repository):
    return SimpleNamespace(
        app=SimpleNamespace(state=SimpleNamespace(graph_repository=repository, graph_available=True))
    )


def test_blast_radius_returns_cytoscape_elements():
    payload = {
        "nodes": [
            {
                "data": {
                    "id": "CR-9005",
                    "label": "CR-9005",
                    "type": "CR",
                    "highlighted": True,
                },
                "classes": "impact-path",
            }
        ],
        "edges": [],
    }
    repository = StubRepository(payload)

    result = get_cr_blast_radius(
        "CR-9005", request_with(repository), include_context=False
    )

    assert result.model_dump() == payload
    assert repository.calls == [("CR-9005", False)]


def test_blast_radius_returns_404_for_unknown_cr():
    repository = StubRepository(None)

    with pytest.raises(HTTPException) as error:
        get_cr_blast_radius(
            "CR-MISSING", request_with(repository), include_context=True
        )

    assert error.value.status_code == 404
    assert "CR-MISSING" in error.value.detail


class FakeNode(dict):
    def __init__(self, node_id, labels, **properties):
        super().__init__(id=node_id, **properties)
        self.labels = set(labels)


class FakeRelationship(dict):
    def __init__(self, rel_id, rel_type, source, target):
        super().__init__()
        self.element_id = rel_id
        self.type = rel_type
        self.start_node = source
        self.end_node = target


class FakeResult:
    def __init__(self, record):
        self.record = record

    def single(self):
        return self.record


class FakeSession:
    def __init__(self, record, captured):
        self.record = record
        self.captured = captured

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return None

    def run(self, query, **parameters):
        self.captured.update(query=query, parameters=parameters)
        return FakeResult(self.record)


class FakeDriver:
    def __init__(self, record):
        self.record = record
        self.captured = {}

    def session(self, *, database):
        self.captured["database"] = database
        return FakeSession(self.record, self.captured)


def test_repository_marks_path_and_context_for_cytoscape():
    cr = FakeNode("CR-9005", ["CR"], name="CR-9005", risk_level="HIGH")
    service = FakeNode("service:ocs", ["Service"], name="OCS")
    noise = FakeNode("team:ocs", ["Team"], name="OCS Ops")
    affects = FakeRelationship("rel-1", "AFFECTS", cr, service)
    owned_by = FakeRelationship("rel-2", "OWNED_BY", service, noise)
    driver = FakeDriver(
        {
            "path_nodes": [cr, service],
            "path_rels": [affects],
            "context_nodes": [cr, service, noise],
            "context_rels": [affects, owned_by],
        }
    )

    result = Neo4jGraphRepository(driver).get_cr_blast_radius("CR-9005")

    assert result is not None
    assert {node["data"]["id"]: node["classes"] for node in result["nodes"]} == {
        "CR-9005": "impact-path",
        "service:ocs": "impact-path",
        "team:ocs": "dimmed",
    }
    assert {edge["data"]["type"]: edge["classes"] for edge in result["edges"]} == {
        "AFFECTS": "impact-path",
        "OWNED_BY": "dimmed",
    }
    assert driver.captured["parameters"] == {
        "cr_id": "CR-9005",
        "include_context": True,
    }
    assert "RUNS_ON" in driver.captured["query"]
    assert "ROUTES_TO" in driver.captured["query"]
    assert "LOCATED_IN" in driver.captured["query"]
