from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict


router = APIRouter(prefix="/api/v1/cr", tags=["blast-radius"])

_GRAPH_503 = "Graph topology service is unavailable. Set AUTOCAB_GRAPH_ENABLED=true and ensure Neo4j is running."


class CytoscapeElement(BaseModel):
    model_config = ConfigDict(extra="forbid")

    data: dict[str, Any]
    classes: str


class BlastRadiusResponse(BaseModel):
    nodes: list[CytoscapeElement]
    edges: list[CytoscapeElement]


@router.get("/{cr_id}/blast-radius", response_model=BlastRadiusResponse)
def get_cr_blast_radius(
    cr_id: str,
    request: Request,
    include_context: Annotated[bool, Query()] = True,
) -> BlastRadiusResponse:
    if not getattr(request.app.state, "graph_available", False):
        raise HTTPException(status_code=503, detail=_GRAPH_503)
    result = request.app.state.graph_repository.get_cr_blast_radius(
        cr_id,
        include_context=include_context,
    )
    if result is None:
        raise HTTPException(status_code=404, detail=f"Change Request not found: {cr_id}")
    return BlastRadiusResponse.model_validate(result)
