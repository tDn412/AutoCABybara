from __future__ import annotations

import pytest
from app.impact.graph_rag import GraphRAGEngine, GraphRAGQueryRequest
from app.impact.propagation import ImpactPropagationEngine
from tests.conftest import InMemoryGraphRepository


def test_graph_rag_concurrent_quorum_outage_query():
    repo = InMemoryGraphRepository()
    engine = ImpactPropagationEngine(repo)
    rag = GraphRAGEngine(repo, engine)

    # Ask about concurrent maintenance of CR-001 and CR-002
    req = GraphRAGQueryRequest(question="Nếu duyệt CR-001 và CR-002 cùng lúc lúc 01:15 thì chuyện gì sẽ xảy ra?")
    resp = rag.query(req)

    assert resp.confidence_score == 1.0
    assert "GraphRAG" in resp.answer_vi
    assert "VỠ QUORUM" in resp.answer_vi or "Quorum" in resp.answer_vi
    assert "compute-17" in resp.answer_vi
    assert "compute-22" in resp.answer_vi
    assert len(resp.retrieved_entities) >= 2


def test_graph_rag_san_storage_multipath_query():
    repo = InMemoryGraphRepository()
    engine = ImpactPropagationEngine(repo)
    rag = GraphRAGEngine(repo, engine)

    # Ask about replacing SFP on OceanStor Fabric A
    req = GraphRAGQueryRequest(question="Thay SFP cổng Fabric A của tủ đĩa OceanStor có an toàn không?")
    resp = rag.query(req)

    assert "Fabric A" in resp.answer_vi
    assert "Fabric B" in resp.answer_vi
    assert "DM-Multipath" in resp.answer_vi or "DEGRADED" in resp.answer_vi
    assert "N-1 Fragility" in resp.answer_vi or "Pre-flight Telemetry Gate" in resp.answer_vi


def test_graph_rag_service_topology_dependencies_query():
    repo = InMemoryGraphRepository()
    engine = ImpactPropagationEngine(repo)
    rag = GraphRAGEngine(repo, engine)

    # Ask about Payment service dependencies
    req = GraphRAGQueryRequest(question="Dịch vụ Payment phụ thuộc vào những thành phần nào trên mạng lưới?")
    resp = rag.query(req)

    assert "service:payment" in resp.answer_vi.lower()
    assert "database" in resp.answer_vi.lower()
    assert len(resp.evidence_triples) > 0
