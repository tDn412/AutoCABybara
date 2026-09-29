from pathlib import Path

from fastapi import APIRouter, HTTPException, Request

from app.graph.neo4j_repository import Neo4jGraphRepository
from app.graph.seed import GraphSeeder


router = APIRouter(prefix="/api/graph", tags=["graph"])

_GRAPH_503 = "Graph topology service is unavailable. Set AUTOCAB_GRAPH_ENABLED=true and ensure Neo4j is running."


def _repository(request: Request) -> Neo4jGraphRepository:
    if not getattr(request.app.state, "graph_available", False):
        raise HTTPException(status_code=503, detail=_GRAPH_503)
    repo = request.app.state.graph_repository
    if repo is None:
        raise HTTPException(status_code=503, detail=_GRAPH_503)
    return repo


@router.post("/reset")
def reset_graph(request: Request) -> dict[str, str]:
    _repository(request).reset()
    return {"status": "ok", "message": "Graph reset completed"}


@router.post("/seed")
def seed_graph(request: Request) -> dict:
    data_dir = Path(request.app.state.settings.project_root) / "data"
    return GraphSeeder(_repository(request), data_dir).seed()


@router.get("/master")
def master_graph(request: Request) -> dict:
    nodes, relationships = _repository(request).get_master_graph()
    return {
        "nodes": [
            {
                "id": node.id,
                "name": node.name,
                "type": node.type,
                "impact": "UNAFFECTED",
                **node.properties,
            }
            for node in nodes
        ],
        "relationships": [
            {
                **rel.properties,
                "id": f"{rel.source}|{rel.type}|{rel.target}",
                "source": rel.source,
                "target": rel.target,
                "type": rel.type,
                "provenance_source": rel.properties.get("source"),
            }
            for rel in relationships
        ],
    }
