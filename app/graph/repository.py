from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class GraphEntity:
    id: str
    type: str
    name: str
    properties: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_properties(cls, entity_type: str, properties: dict[str, Any]) -> "GraphEntity":
        values = dict(properties)
        return cls(
            id=values.pop("id"),
            type=entity_type,
            name=values.pop("name", values.get("source_id", "")),
            properties=values,
        )


@dataclass(frozen=True)
class GraphRelationship:
    source: str
    target: str
    type: str
    properties: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class DependencyLink:
    entity: GraphEntity
    relationship_type: str
    dependency_type: str
    properties: dict[str, Any] = field(default_factory=dict)


class GraphRepository(ABC):
    """Topology read interface consumed by the deterministic impact engine.

    Implementations may use Neo4j, another graph database, or an in-memory data
    source. Impact rules intentionally have no knowledge of the query language.
    """

    @abstractmethod
    def get_entity(self, entity_id: str) -> GraphEntity | None:
        raise NotImplementedError

    @abstractmethod
    def get_vms_on_host(self, host_id: str) -> list[GraphEntity]:
        raise NotImplementedError

    @abstractmethod
    def get_instances_on_vm(self, vm_id: str) -> list[GraphEntity]:
        raise NotImplementedError

    @abstractmethod
    def get_services_for_instance(self, instance_id: str) -> list[GraphEntity]:
        raise NotImplementedError

    @abstractmethod
    def get_service_instances(self, service_id: str) -> list[GraphEntity]:
        raise NotImplementedError

    @abstractmethod
    def get_dependents(self, entity_id: str) -> list[DependencyLink]:
        """Return entities with dependency edges pointing to ``entity_id``."""
        raise NotImplementedError

    @abstractmethod
    def get_dependencies(self, entity_id: str) -> list[DependencyLink]:
        """Return entities that ``entity_id`` depends on or uses."""
        raise NotImplementedError

    @abstractmethod
    def get_master_graph(self) -> tuple[list[GraphEntity], list[GraphRelationship]]:
        raise NotImplementedError

