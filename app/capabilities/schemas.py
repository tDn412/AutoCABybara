"""Response models of the capability endpoints (app/api/cab_capabilities.py)."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class CapabilityInfo(BaseModel):
    name: str
    title: str
    description: str
    parameters: dict[str, Any]
    source: str


class Overview(BaseModel):
    cr_id: str
    title: str
    facts: dict[str, Any]
    counts: dict[str, Any]
    scenarios: list[dict[str, Any]]
    units: list[dict[str, Any]]
    qd1703: dict[str, Any]
    cross_checks: list[dict[str, Any]]
    impact: dict[str, Any] | None = None


class BlastRadius(BaseModel):
    cr_id: str
    source: str
    version: str
    coverage_complete: bool
    nodes: list[dict[str, Any]]
    downstream: list[dict[str, Any]]
    protected: list[dict[str, Any]]
    redundancy: list[dict[str, Any]]
    unverified_links: list[dict[str, Any]]
    coordination: dict[str, Any]
    warnings: list[dict[str, Any]]
    rule_fields: dict[str, Any]
    summary: dict[str, Any]
    graph: dict[str, Any]


class ScenarioReview(BaseModel):
    cr_id: str
    prompt_version: str
    units: list[dict[str, Any]]
    summary: dict[str, Any]
    started: int = Field(default=0, description="Units whose AI review was started by this request")


class ChatAnswer(BaseModel):
    status: Literal["COMPLETE", "FAILED", "UNAVAILABLE"]
    answer: str
    citations: list[dict[str, Any]]
    tools: list[dict[str, Any]]
    tokens: int = 0
    model: str | None = None


class NetChatReply(BaseModel):
    text: str
    cr_id: str | None = None


class ImpactMap(BaseModel):
    available: bool
    source: str = ""
    version: str = ""
    live_version: int = 0
    devices: list[dict[str, Any]] = Field(default_factory=list)
    services: list[dict[str, Any]] = Field(default_factory=list)
    links: list[dict[str, Any]] = Field(default_factory=list)
    ha_groups: list[dict[str, Any]] = Field(default_factory=list)
    crs: list[dict[str, Any]] = Field(default_factory=list)
    nights: list[dict[str, Any]] = Field(default_factory=list)
    events: list[dict[str, Any]] = Field(default_factory=list)


class LiveEvent(BaseModel):
    version: int
    kind: str
    message: str
    at: str
    device: str | None = None
