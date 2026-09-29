from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


Environment = Literal["development", "staging", "production"]
LifecycleStatus = Literal["ACTIVE", "PLANNED", "RETIRED", "DELETED"]


class ResourceContract(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    id: str = Field(min_length=3)
    name: str = Field(min_length=1)
    source: str = Field(min_length=1)
    source_id: str = Field(min_length=1)
    observed_at: datetime
    schema_version: str = Field(pattern=r"^\d+\.\d+$")
    environment: Environment
    lifecycle_status: LifecycleStatus
    operational_status: str = Field(min_length=1)
    ingestion_run_id: str = Field(min_length=1)


class HostContract(ResourceContract):
    rack_id: str
    provider: str
    region: str
    availability_zone: str
    failure_domain: str
    maintenance_state: Literal["NONE", "SCHEDULED", "IN_PROGRESS"]
    cpu_cores: int = Field(gt=0)
    memory_mb: int = Field(gt=0)


class VMContract(ResourceContract):
    host_id: str
    tenant_id: str
    project_id: str
    region: str
    availability_zone: str
    flavor: str
    vcpus: int = Field(gt=0)
    memory_mb: int = Field(gt=0)
    image_id: str
    auto_recovery: bool


class ServiceInstanceContract(ResourceContract):
    service_id: str
    vm_id: str
    cluster_id: str
    namespace: str
    version: str
    health_status: Literal["HEALTHY", "DEGRADED", "UNHEALTHY", "UNKNOWN"]
    desired_state: Literal["RUNNING", "STOPPED"]


class ServiceContract(ResourceContract):
    team_id: str
    criticality: Literal["P1", "P2", "P3", "P4"]
    service_tier: Literal["TIER_0", "TIER_1", "TIER_2", "TIER_3"]
    desired_replicas: int = Field(gt=0)
    minimum_available_replicas: int = Field(gt=0)
    slo_availability_percent: float = Field(ge=0, le=100)
    rto_minutes: int = Field(ge=0)
    rpo_minutes: int = Field(ge=0)
    data_classification: Literal["PUBLIC", "INTERNAL", "CONFIDENTIAL", "RESTRICTED"]

    @model_validator(mode="after")
    def validate_replica_policy(self) -> "ServiceContract":
        if self.minimum_available_replicas > self.desired_replicas:
            raise ValueError("minimum_available_replicas cannot exceed desired_replicas")
        return self


class DatabaseContract(ResourceContract):
    engine: str
    engine_version: str
    cluster_mode: str
    replication_factor: int = Field(gt=0)
    rto_minutes: int = Field(ge=0)
    rpo_minutes: int = Field(ge=0)


class CacheContract(ResourceContract):
    engine: str
    engine_version: str
    cluster_mode: str


class MessageQueueContract(ResourceContract):
    engine: str
    engine_version: str
    cluster_mode: str


class TeamContract(ResourceContract):
    email: str
    on_call_alias: str


class RackContract(ResourceContract):
    site_id: str
    facility_code: str
    power_domain: str


class SiteContract(ResourceContract):
    country_code: str = Field(min_length=2, max_length=2)
    city: str


class CRContract(ResourceContract):
    action: str = Field(min_length=1)
    target_type: str = Field(min_length=1)
    target_id: str
    start_time: datetime
    end_time: datetime
    requested_by: str
    owner_team: str
    priority: Literal["LOW", "MEDIUM", "HIGH", "EMERGENCY"]
    risk_level: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
    status: Literal["DRAFT", "SCHEDULED", "APPROVED", "IN_PROGRESS", "COMPLETED", "CANCELLED"]
    approval_status: Literal["PENDING", "APPROVED", "REJECTED"]
    reason: str = Field(min_length=10)
    rollback_plan: str = Field(min_length=10)
    created_at: datetime
    correlation_id: str
    parameters: dict[str, Any] = Field(default_factory=dict)
    parameters_json: str | None = None

    @model_validator(mode="after")
    def validate_window(self) -> "CRContract":
        if self.end_time <= self.start_time:
            raise ValueError("end_time must be later than start_time")
        return self


class OperationalResourceContract(BaseModel):
    """Common contract for adapter-provided resources outside the seed core."""

    model_config = ConfigDict(extra="allow", str_strip_whitespace=True)

    id: str = Field(min_length=3)
    name: str = Field(min_length=1)
    source: str = Field(min_length=1)
    source_id: str = Field(min_length=1)
    observed_at: datetime
    schema_version: str = Field(pattern=r"^\d+\.\d+$")
    environment: Environment
    lifecycle_status: LifecycleStatus
    operational_status: str = Field(min_length=1)
    ingestion_run_id: str = Field(min_length=1)


class NetworkDeviceContract(OperationalResourceContract):
    vendor_id: str | None = None
    role_id: str | None = None
    site_id: str | None = None
    platform: str | None = None
    model: str | None = None
    serial_number: str | None = None
    management_ip: str | None = None


class DeviceComponentContract(OperationalResourceContract):
    device_id: str
    component_type: str
    slot: str | None = None
    part_number: str | None = None


class InterfaceContract(OperationalResourceContract):
    device_id: str
    interface_type: str | None = None
    admin_status: str | None = None
    speed_mbps: int | None = Field(default=None, ge=0)


class IPAddressContract(OperationalResourceContract):
    address: str
    vrf_id: str | None = None


class PrefixContract(OperationalResourceContract):
    prefix: str
    vrf_id: str | None = None


class VLANContract(OperationalResourceContract):
    vlan_id: int = Field(ge=0, le=4095)


class VRFContract(OperationalResourceContract):
    route_distinguisher: str | None = None


class CircuitContract(OperationalResourceContract):
    circuit_id: str
    provider_id: str | None = None


class BGPNeighborContract(OperationalResourceContract):
    local_asn: int = Field(gt=0)
    remote_asn: int = Field(gt=0)
    peer_address: str
    vrf_id: str | None = None


class HAGroupContract(OperationalResourceContract):
    mode: str | None = None


class VendorContract(OperationalResourceContract):
    slug: str


class DeviceRoleContract(OperationalResourceContract):
    slug: str


NODE_CONTRACTS: dict[str, type[ResourceContract]] = {
    "Host": HostContract,
    "VM": VMContract,
    "ServiceInstance": ServiceInstanceContract,
    "Service": ServiceContract,
    "Database": DatabaseContract,
    "Cache": CacheContract,
    "MessageQueue": MessageQueueContract,
    "Team": TeamContract,
    "Rack": RackContract,
    "Site": SiteContract,
    "CR": CRContract,
    "DatabaseSchema": OperationalResourceContract,
    "LoadBalancerTarget": OperationalResourceContract,
    "LoadBalancerListener": OperationalResourceContract,
    "RouteTable": OperationalResourceContract,
    "FirewallPolicy": OperationalResourceContract,
    "DNSRecord": OperationalResourceContract,
    "IAMPolicy": OperationalResourceContract,
    "Secret": OperationalResourceContract,
    "Config": OperationalResourceContract,
    "FeatureFlag": OperationalResourceContract,
    "NetworkDevice": NetworkDeviceContract,
    "DeviceComponent": DeviceComponentContract,
    "Interface": InterfaceContract,
    "IPAddress": IPAddressContract,
    "Prefix": PrefixContract,
    "VLAN": VLANContract,
    "VRF": VRFContract,
    "Circuit": CircuitContract,
    "BGPNeighbor": BGPNeighborContract,
    "HAGroup": HAGroupContract,
    "Vendor": VendorContract,
    "DeviceRole": DeviceRoleContract,
}


class RelationshipContract(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    source: str = Field(min_length=1)
    observed_at: datetime
    confidence: float = Field(ge=0, le=1)
    schema_version: str = Field(pattern=r"^\d+\.\d+$")
    discovery_method: str = Field(min_length=1)
    ingestion_run_id: str = Field(min_length=1)
    dependency_type: Literal["hard", "soft"] | None = None


def validate_node_contract(label: str, properties: dict[str, Any]) -> None:
    contract = NODE_CONTRACTS.get(label)
    if contract:
        contract.model_validate(properties)


def validate_relationship_contract(properties: dict[str, Any]) -> None:
    RelationshipContract.model_validate(properties)
