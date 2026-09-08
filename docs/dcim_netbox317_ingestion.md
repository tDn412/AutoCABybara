# DCIM / NetBox 3.1.7 Ingestion Process

This note turns the cloned `/home/tu/Downloads/netbox-3.1.7` repository into concrete AutoCAB work. NetBox 3.1.7 is used as a reference baseline only. The production source of truth remains the customized company DCIM.

## Why this is useful

NetBox 3.1.7 already models the infrastructure layers AutoCAB needs for CR impact analysis:

| NetBox module | Useful objects | AutoCAB meaning |
|---|---|---|
| `dcim` | `Site`, `Rack`, `Device`, `Interface`, `Cable`, `PowerFeed` | Physical placement, rack/power/failure domain, hardware target |
| `virtualization` | `Cluster`, `VirtualMachine` | VM/instance inventory and capacity |
| `ipam` | `IPAddress`, `Prefix`, `VLAN`, `Service` | Target IP resolution and exposed ports |
| `circuits` | `Circuit` | External connectivity dependency |
| `extras` | `CustomField` | Company-specific owner, service mapping, dependency and workflow fields |

## Adapter boundary

AutoCAB must not let deterministic impact rules depend directly on NetBox or Viettel DCIM table names.

```text
NetBox 3.1.7 or Viettel DCIM export
        -> adapter
        -> AutoCAB canonical topology
        -> Neo4j
        -> deterministic impact rules
```

This keeps the rule engine stable even if the company DCIM changed schema, workflow or custom fields.

## First adapter scaffold

`app/adapters/netbox317.py` currently maps NetBox-shaped exports into:

| NetBox-shaped input | AutoCAB output |
|---|---|
| `sites[]` | `Site` nodes |
| `racks[]` | `Rack` nodes and `Rack -LOCATED_IN-> Site` |
| `devices[]` | `Host` nodes and `Host -LOCATED_IN-> Rack` |
| `virtual_machines[]` | `VM` nodes and `VM -RUNS_ON-> Host` when host custom field exists |
| `services[]` | `ServiceInstance` nodes and `ServiceInstance -RUNS_ON-> VM/Host` |

The scaffold records `missing_inputs[]` instead of pretending missing topology is safe.

## Required company DCIM sample

Ask for anonymized API/export samples for:

| Data needed | Why AutoCAB needs it |
|---|---|
| Device, rack, site | Physical blast radius and failure domain |
| Interface, cable, power feed | SFP/network/storage/power dependency paths |
| VM/instance | CR target IP/host resolution |
| Service mapping | Which business service runs on which instance/VM/host |
| IP address | MOP/CR target resolution |
| Owner/BO/team | CAB routing and accountability |
| Dependency/custom field tables | Service-to-service, service-to-DB, storage, queue and cache impact |
| Workflow/status fields | Whether topology is active, stale, planned or retired |

## Questions for DCIM owner

Use this short request:

```text
Em đã clone NetBox 3.1.7 để đọc baseline model. Anh cho em xin export/API response mẫu đã ẩn dữ liệu nhạy cảm cho device, VM/instance, IP, service, rack/site và dependency được không ạ? Em cũng cần biết bên mình customize thêm bảng/field nào để map service -> instance/VM -> host/device -> rack/site/failure domain cho bài toán đánh giá impact CR.
```

## Production rule

Any required field missing from DCIM should produce `PARTIAL`, `UNKNOWN` or `REQUIRES_REVIEW`. It must not become Green by default.

