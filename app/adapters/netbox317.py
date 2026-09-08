from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


def _slug(value: Any, fallback: str) -> str:
    text = str(value or fallback).strip().lower()
    return "".join(char if char.isalnum() else "-" for char in text).strip("-") or fallback


def _name(value: dict[str, Any], fallback: str) -> str:
    return str(value.get("name") or value.get("display") or value.get("slug") or fallback)


def _ref_id(value: Any) -> str | None:
    if isinstance(value, dict):
        raw = value.get("id") or value.get("name") or value.get("slug") or value.get("display")
        return str(raw) if raw is not None else None
    if value is None:
        return None
    return str(value)


@dataclass(frozen=True)
class CanonicalRelationship:
    source_id: str
    target_id: str
    relationship_type: str
    properties: dict[str, Any]


@dataclass
class NetBox317Topology:
    sites: list[dict[str, Any]] = field(default_factory=list)
    racks: list[dict[str, Any]] = field(default_factory=list)
    hosts: list[dict[str, Any]] = field(default_factory=list)
    vms: list[dict[str, Any]] = field(default_factory=list)
    service_instances: list[dict[str, Any]] = field(default_factory=list)
    relationships: list[CanonicalRelationship] = field(default_factory=list)
    missing_inputs: list[str] = field(default_factory=list)


class NetBox317Adapter:
    """Map NetBox 3.1.7-shaped REST exports into AutoCAB canonical topology.

    The adapter intentionally maps only stable NetBox concepts. Viettel DCIM
    custom fields should be added in a separate adapter or via explicit
    extension hooks after a real anonymized export is available.
    """

    def __init__(
        self,
        *,
        observed_at: datetime | None = None,
        ingestion_run_id: str = "netbox317-dry-run",
        source: str = "netbox-3.1.7",
        environment: str = "production",
    ) -> None:
        self.observed_at = observed_at or datetime.now(timezone.utc)
        self.ingestion_run_id = ingestion_run_id
        self.source = source
        self.environment = environment

    def transform(self, export: dict[str, list[dict[str, Any]]]) -> NetBox317Topology:
        topology = NetBox317Topology()
        site_ids: dict[str, str] = {}
        rack_ids: dict[str, str] = {}
        device_ids: dict[str, str] = {}
        vm_ids: dict[str, str] = {}

        for site in export.get("sites", []):
            source_id = str(site.get("id") or site.get("slug") or site.get("name"))
            canonical_id = f"site:{_slug(site.get('slug') or site.get('name'), source_id)}"
            site_ids[source_id] = canonical_id
            topology.sites.append(
                {
                    **self._base(canonical_id, _name(site, canonical_id), source_id),
                    "country_code": str(site.get("physical_address_country") or site.get("country") or "VN")[:2].upper(),
                    "city": self._city_from_site(site),
                }
            )

        for rack in export.get("racks", []):
            source_id = str(rack.get("id") or rack.get("name"))
            canonical_id = f"rack:{_slug(rack.get('name'), source_id)}"
            rack_ids[source_id] = canonical_id
            site_ref = _ref_id(rack.get("site"))
            site_id = site_ids.get(site_ref or "")
            if not site_id:
                topology.missing_inputs.append(f"rack:{source_id}:site")
                site_id = "site:unknown"
            topology.racks.append(
                {
                    **self._base(canonical_id, _name(rack, canonical_id), source_id),
                    "facility_code": str(rack.get("facility_id") or rack.get("name") or canonical_id),
                    "power_domain": str(rack.get("custom_fields", {}).get("power_domain") or "unknown"),
                    "site_id": site_id,
                }
            )
            if site_id != "site:unknown":
                topology.relationships.append(self._relationship(canonical_id, site_id, "LOCATED_IN"))

        for device in export.get("devices", []):
            source_id = str(device.get("id") or device.get("name"))
            canonical_id = f"host:{_slug(device.get('name'), source_id)}"
            device_ids[source_id] = canonical_id
            rack_ref = _ref_id(device.get("rack"))
            rack_id = rack_ids.get(rack_ref or "")
            if not rack_id:
                topology.missing_inputs.append(f"device:{source_id}:rack")
                rack_id = "rack:unknown"
            topology.hosts.append(
                {
                    **self._base(canonical_id, _name(device, canonical_id), source_id),
                    "provider": "on-prem",
                    "region": self._region_from_device(device),
                    "availability_zone": self._zone_from_device(device),
                    "failure_domain": self._failure_domain_from_device(device, rack_id),
                    "maintenance_state": "NONE",
                    "cpu_cores": int(device.get("custom_fields", {}).get("cpu_cores") or 1),
                    "memory_mb": int(device.get("custom_fields", {}).get("memory_mb") or 1),
                    "rack_id": rack_id,
                }
            )
            if rack_id != "rack:unknown":
                topology.relationships.append(self._relationship(canonical_id, rack_id, "LOCATED_IN"))

        for vm in export.get("virtual_machines", []):
            source_id = str(vm.get("id") or vm.get("name"))
            canonical_id = f"vm:{_slug(vm.get('name'), source_id)}"
            vm_ids[source_id] = canonical_id
            host_id = self._host_for_vm(vm, device_ids)
            if not host_id:
                topology.missing_inputs.append(f"virtual_machine:{source_id}:host")
                host_id = "host:unknown"
            topology.vms.append(
                {
                    **self._base(canonical_id, _name(vm, canonical_id), source_id),
                    "host_id": host_id,
                    "tenant_id": f"tenant:{_slug(_ref_id(vm.get('tenant')), 'unknown')}",
                    "project_id": f"project:{_slug(_ref_id(vm.get('cluster')), 'unknown')}",
                    "region": self._region_from_cluster(vm.get("cluster")),
                    "availability_zone": self._zone_from_cluster(vm.get("cluster")),
                    "flavor": str(vm.get("custom_fields", {}).get("flavor") or "unknown"),
                    "vcpus": int(float(vm.get("vcpus") or 1)),
                    "memory_mb": int(vm.get("memory") or 1),
                    "image_id": str(vm.get("custom_fields", {}).get("image_id") or "unknown"),
                    "auto_recovery": bool(vm.get("custom_fields", {}).get("auto_recovery", False)),
                }
            )
            if host_id != "host:unknown":
                topology.relationships.append(self._relationship(canonical_id, host_id, "RUNS_ON"))

        for service in export.get("services", []):
            source_id = str(service.get("id") or service.get("name"))
            vm_ref = _ref_id(service.get("virtual_machine"))
            device_ref = _ref_id(service.get("device"))
            parent_id = vm_ids.get(vm_ref or "") or device_ids.get(device_ref or "")
            if not parent_id:
                topology.missing_inputs.append(f"service:{source_id}:parent")
                continue
            canonical_id = f"service-instance:{_slug(service.get('name'), source_id)}"
            topology.service_instances.append(
                {
                    **self._base(canonical_id, _name(service, canonical_id), source_id),
                    "service_id": f"service:{_slug(service.get('name'), source_id)}",
                    "vm_id": parent_id if parent_id.startswith("vm:") else "vm:unknown",
                    "cluster_id": "cluster:unknown",
                    "namespace": str(service.get("custom_fields", {}).get("namespace") or "unknown"),
                    "version": str(service.get("custom_fields", {}).get("version") or "unknown"),
                    "health_status": "UNKNOWN",
                    "desired_state": "RUNNING",
                }
            )
            topology.relationships.append(self._relationship(canonical_id, parent_id, "RUNS_ON"))

        return topology

    def _base(self, canonical_id: str, name: str, source_id: str) -> dict[str, Any]:
        return {
            "id": canonical_id,
            "name": name,
            "source": self.source,
            "source_id": source_id,
            "observed_at": self.observed_at.isoformat(),
            "schema_version": "1.0",
            "environment": self.environment,
            "lifecycle_status": "ACTIVE",
            "operational_status": "ACTIVE",
            "ingestion_run_id": self.ingestion_run_id,
        }

    def _relationship(self, source_id: str, target_id: str, relationship_type: str) -> CanonicalRelationship:
        return CanonicalRelationship(
            source_id=source_id,
            target_id=target_id,
            relationship_type=relationship_type,
            properties={
                "source": self.source,
                "observed_at": self.observed_at.isoformat(),
                "confidence": 0.8,
                "schema_version": "1.0",
                "discovery_method": "netbox317-export-adapter",
                "ingestion_run_id": self.ingestion_run_id,
            },
        )

    @staticmethod
    def _city_from_site(site: dict[str, Any]) -> str:
        if site.get("city"):
            return str(site["city"])
        region = site.get("region")
        if isinstance(region, dict) and region.get("name"):
            return str(region["name"])
        return "unknown"

    @staticmethod
    def _region_from_device(device: dict[str, Any]) -> str:
        site = device.get("site")
        if isinstance(site, dict):
            return _slug(site.get("slug") or site.get("name"), "unknown")
        return "unknown"

    @staticmethod
    def _zone_from_device(device: dict[str, Any]) -> str:
        location = device.get("location")
        if isinstance(location, dict):
            return _slug(location.get("slug") or location.get("name"), "unknown")
        site = device.get("site")
        if isinstance(site, dict):
            return _slug(site.get("slug") or site.get("name"), "unknown")
        return "unknown"

    @staticmethod
    def _failure_domain_from_device(device: dict[str, Any], rack_id: str) -> str:
        fields = device.get("custom_fields", {})
        return str(fields.get("failure_domain") or fields.get("power_domain") or rack_id)

    @staticmethod
    def _region_from_cluster(cluster: Any) -> str:
        if isinstance(cluster, dict):
            return _slug(cluster.get("site", {}).get("slug") if isinstance(cluster.get("site"), dict) else cluster.get("name"), "unknown")
        return "unknown"

    @staticmethod
    def _zone_from_cluster(cluster: Any) -> str:
        if isinstance(cluster, dict):
            return _slug(cluster.get("name"), "unknown")
        return "unknown"

    @staticmethod
    def _host_for_vm(vm: dict[str, Any], device_ids: dict[str, str]) -> str | None:
        fields = vm.get("custom_fields", {})
        for key in ("host_device_id", "host", "device_id"):
            host_ref = fields.get(key)
            if host_ref is not None and str(host_ref) in device_ids:
                return device_ids[str(host_ref)]
        return None
