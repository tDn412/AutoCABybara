from __future__ import annotations

from typing import Any
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from app.adapters.netbox_webhook import NetBoxWebhookSyncEngine
from app.graph.repository import GraphRepository
from app.impact.contingency import NMinusOneContingencyAnalyzer
from app.impact.models import (
    ChangeRequest,
    ContingencyAnalysisResult,
    ExplainRiskResponse,
    NetBoxSyncResult,
    NetBoxWebhookPayload,
    OpticalTelemetryData,
    PreflightCheckResult,
)
from app.impact.graph_rag import GraphRAGEngine, GraphRAGQueryRequest, GraphRAGQueryResponse
from app.impact.propagation import ImpactPropagationEngine
from app.impact.telemetry_gate import PreflightTelemetryGate
from app.mop.copilot import LLMSemanticCopilot

router = APIRouter(prefix="/api", tags=["hyperscale-advancements"])

_GRAPH_503 = "Graph topology service is unavailable. Set AUTOCAB_GRAPH_ENABLED=true and ensure Neo4j is running."


def get_repository(request: Request) -> GraphRepository:
    if not getattr(request.app.state, "graph_available", False):
        raise HTTPException(status_code=503, detail=_GRAPH_503)
    return request.app.state.graph_repository


class ContingencyRequest(BaseModel):
    cr: ChangeRequest


class PreflightRequest(BaseModel):
    cr_id: str
    target_id: str
    redundant_port_id: str | None = None
    telemetry: list[OpticalTelemetryData]


class ExplainRiskRequest(BaseModel):
    cr: ChangeRequest


@router.post("/impact/contingency-analysis", response_model=ContingencyAnalysisResult)
def analyze_contingency(
    payload: ContingencyRequest,
    repository: GraphRepository = Depends(get_repository),
) -> ContingencyAnalysisResult:
    """
    Hyperscale N-1 Contingency Analysis:
    Evaluates system robustness if an unexpected spontaneous failure occurs
    on redundant hardware during the change window.
    """
    engine = ImpactPropagationEngine(repository)
    analyzer = NMinusOneContingencyAnalyzer(repository, engine)
    return analyzer.analyze_contingency(payload.cr)


@router.post("/impact/preflight-check", response_model=PreflightCheckResult)
def evaluate_preflight_telemetry(
    payload: PreflightRequest,
) -> PreflightCheckResult:
    """
    Hyperscale Pre-flight Telemetry Gate:
    Evaluates optical power (Rx/Tx dBm) and CRC errors on the redundant fallback
    path before permitting physical maintenance.
    """
    gate = PreflightTelemetryGate()
    return gate.evaluate_preflight(
        cr_id=payload.cr_id,
        target_id=payload.target_id,
        telemetry_samples=payload.telemetry,
        redundant_port_id=payload.redundant_port_id,
    )


@router.post("/webhooks/netbox", response_model=NetBoxSyncResult)
def process_netbox_webhook(
    payload: NetBoxWebhookPayload,
    repository: GraphRepository = Depends(get_repository),
) -> NetBoxSyncResult:
    """
    Hyperscale Event-Driven DCIM Synchronization:
    Ingests NetBox 3.1.7 webhooks in real-time, detecting VM migration drift
    and updating the topology graph with zero lag.
    """
    sync_engine = NetBoxWebhookSyncEngine(repository)
    return sync_engine.process_webhook(payload)


@router.post("/mop/explain", response_model=ExplainRiskResponse)
def explain_cr_risk(
    payload: ExplainRiskRequest,
    repository: GraphRepository = Depends(get_repository),
) -> ExplainRiskResponse:
    """
    AI Semantic Copilot:
    Synthesizes graph blast radius calculations into natural language
    Vietnamese explanations for executive approvers.
    """
    engine = ImpactPropagationEngine(repository)
    result = engine.analyze(payload.cr)
    copilot = LLMSemanticCopilot()
    return copilot.explain_risk(payload.cr, result)


@router.post("/graphrag/query", response_model=GraphRAGQueryResponse)
def query_graph_rag(
    payload: GraphRAGQueryRequest,
    repository: GraphRepository = Depends(get_repository),
) -> GraphRAGQueryResponse:
    """
    Graph-based Retrieval-Augmented Generation (GraphRAG):
    Retrieves topological sub-graphs and blast radius lineage from the Knowledge Graph
    and synthesizes natural language answers with factual grounding (Zero Hallucination).
    """
    propagation_engine = ImpactPropagationEngine(repository)
    rag_engine = GraphRAGEngine(repository, propagation_engine)
    return rag_engine.query(payload)


# ==============================================================================
# VIETTEL IT APPS - OCS CAB CHECKLIST 6.1 EVALUATION
# ==============================================================================
from app.mop.ocs_models import OCSCabChecklistRequest, OCSCabChecklistResponse
from app.mop.ocs_evaluator import OCSCabEvaluator


@router.post("/cab/ocs/evaluate", response_model=OCSCabChecklistResponse)
def evaluate_ocs_cab_checklist(
    payload: OCSCabChecklistRequest,
) -> OCSCabChecklistResponse:
    """
    Automated Viettel CAB Checklist Evaluator for IT Applications (6.1 OCS new deployment):
    Audits temporal window T0-T3, rollback feasibility, rating AST isolation (TH1),
    cross-system runbooks & pilot testbed (TH2), Diameter error baseline, and sizing proof.
    """
    return OCSCabEvaluator.evaluate(payload)


@router.get("/cab/ocs/presets")
def get_ocs_cab_presets() -> dict[str, Any]:
    """
    Returns pre-configured Viettel OCS operational scenarios for instant demonstration:
    - th1_pass: New 5G Rating package (100% compliant)
    - th1_violation: Peak-hour rate changes violating rollback window & object dependency
    - th2_migration: Shard partition traffic rebalance awaiting room lead sign-off
    """
    presets = OCSCabEvaluator.get_presets()
    return {
        key: preset.model_dump(mode="json")
        for key, preset in presets.items()
    }


# ==============================================================================
# UNIFIED DETERMINISTIC CAB EVALUATION (QD 1703/QD-VTNet)
# ==============================================================================
from app.rules import (
    DeterministicCABEngine,
    CREvaluationRequest,
    CREvaluationResult,
)


@router.post("/cab/evaluate", response_model=CREvaluationResult)
def evaluate_cr_compliance(
    payload: CREvaluationRequest,
) -> CREvaluationResult:
    """
    Unified Viettel CAB Compliance & Risk Evaluator (QD 1703/QD-VTNet):
    Executes deterministic multi-domain policies (curfew, blackouts, concurrency, HA pairs),
    as well as deep Section 6.1 OCS checklist (TH1 Rating & TH2 Traffic Migration),
    returning official CAB minutes and required approval routing.
    """
    return DeterministicCABEngine.evaluate(payload)



