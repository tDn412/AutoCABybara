#!/usr/bin/env python3
"""
scripts/extract_netbox_data.py
Trích xuất dữ liệu từ PostgreSQL SQL Dump (backup_data.xml) của NetBox CMDB
sang định dạng đồ thị JSON chuẩn hóa của AutoCAB / Cloud Impact Lab.

Tuân thủ nghiêm ngặt Pydantic Contracts (app/graph/contracts.py) cho tất cả các node và edge.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# Đảm bảo import được app.*
project_root = Path(__file__).resolve().parents[2]
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

try:
    from app.graph.contracts import validate_node_contract, validate_relationship_contract
    HAS_CONTRACTS = True
except ImportError:
    HAS_CONTRACTS = False
    print("Warning: app.graph.contracts not found. Validation skipped.", file=sys.stderr)

TARGET_TABLES = {
    "dcim_site",
    "dcim_rack",
    "dcim_device",
    "dcim_instance",
    "dcim_devicerole",
    "dcim_firewall",
    "dcim_loadbalancer",
    "dcim_lbpool",
    "dcim_vipendpoint",
    "service_service",
    "service_module",
    "service_serviceuser",
    "service_servicedatabase",
    "service_moduledependency",
    "database_database",
    "tenancy_tenant",
}


def slugify(text: str) -> str:
    """Chuyển đổi chuỗi thành slug dạng id an toàn."""
    text = text.strip().lower()
    text = re.sub(r"[^\w\s-]", "", text)
    return re.sub(r"[-\s]+", "-", text)


class NetboxExtractor:
    def __init__(self, dump_path: Path, output_dir: Path, run_id: str | None = None):
        self.dump_path = dump_path
        self.output_dir = output_dir
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        self.cursor = self.conn.cursor()
        self.observed_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.run_id = run_id or f"netbox-ingest-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M')}"
        self.stats: dict[str, int] = {}

    def load_dump_into_sqlite(self) -> None:
        """Đọc và nạp các khối COPY từ tệp dump vào SQLite in-memory."""
        print(f"[*] Đang đọc tệp dump: {self.dump_path} ...")
        with self.dump_path.open("r", encoding="utf-8", errors="ignore") as f:
            in_copy = False
            current_table = None
            current_cols = []
            loaded_tables = set()

            for raw_line in f:
                line = raw_line.rstrip("\r\n")

                if line.startswith("COPY ") and "FROM stdin;" in line:
                    prefix = line.split("FROM stdin;")[0].strip()
                    tname = prefix[len("COPY "):].split("(")[0].strip().replace("public.", "")

                    if tname in TARGET_TABLES:
                        col_part = prefix[prefix.find("(") + 1 : prefix.rfind(")")]
                        current_cols = [c.strip().strip('"') for c in col_part.split(",")]
                        current_table = tname
                        in_copy = True

                        col_defs = ", ".join([f'"{c}" TEXT' for c in current_cols])
                        self.cursor.execute(f"CREATE TABLE {current_table} ({col_defs})")
                        loaded_tables.add(current_table)
                    continue

                if in_copy:
                    if line == r"\.":
                        in_copy = False
                        current_table = None
                    else:
                        vals = [None if v == r"\N" else v for v in line.split("\t")]
                        if len(vals) == len(current_cols):
                            placeholders = ", ".join(["?"] * len(vals))
                            self.cursor.execute(f"INSERT INTO {current_table} VALUES ({placeholders})", vals)

        self.conn.commit()
        print(f"[+] Đã nạp thành công {len(loaded_tables)} bảng vào SQLite RAM.")

    def _validate_node(self, label: str, data: dict[str, Any]) -> None:
        if HAS_CONTRACTS:
            validate_node_contract(label, data)

    def _validate_rel(self, data: dict[str, Any]) -> None:
        if HAS_CONTRACTS:
            validate_relationship_contract(data)

    def extract_hosts(self) -> dict[str, Any]:
        """Trích xuất Sites, Racks, và Hosts."""
        print("[*] Đang trích xuất Sites, Racks, Hosts...")

        # 1. Sites
        self.cursor.execute("SELECT id, name, slug FROM dcim_site")
        sites = []
        site_id_map = {}
        for row in self.cursor.fetchall():
            slug = slugify(row["slug"] or row["name"])
            canonical_id = f"site:{slug}"
            site_id_map[str(row["id"])] = canonical_id

            city = "Hanoi"
            if "hcm" in slug or "test2" in slug:
                city = "Ho Chi Minh"
            elif "seedimpact" in slug:
                city = "Danang"

            node = {
                "id": canonical_id,
                "name": row["name"],
                "source": "netbox",
                "source_id": str(row["id"]),
                "observed_at": self.observed_at,
                "schema_version": "1.0",
                "environment": "production",
                "lifecycle_status": "ACTIVE",
                "operational_status": "ONLINE",
                "ingestion_run_id": self.run_id,
                "country_code": "VN",
                "city": city,
            }
            self._validate_node("Site", node)
            sites.append(node)

        # 2. Racks
        self.cursor.execute("SELECT id, name, site_id FROM dcim_rack")
        racks = []
        rack_id_map = {}
        for row in self.cursor.fetchall():
            slug = slugify(row["name"])
            canonical_id = f"rack:{slug}"
            rack_id_map[str(row["id"])] = canonical_id
            parent_site = site_id_map.get(str(row["site_id"]), "site:test1")

            node = {
                "id": canonical_id,
                "name": row["name"],
                "source": "netbox",
                "source_id": str(row["id"]),
                "observed_at": self.observed_at,
                "schema_version": "1.0",
                "environment": "production",
                "lifecycle_status": "ACTIVE",
                "operational_status": "ONLINE",
                "ingestion_run_id": self.run_id,
                "facility_code": f"FAC-{row['name']}",
                "power_domain": f"PD-{row['name']}",
                "site_id": parent_site,
            }
            self._validate_node("Rack", node)
            racks.append(node)

        # Tạo thêm rack bổ trợ cho SEEDIMPACT site nếu chưa có rack
        seedimpact_site_id = site_id_map.get("6", "site:seedimpact-site-main")
        seedimpact_rack = {
            "id": "rack:seedimpact-rack-01",
            "name": "SEEDIMPACT-Rack-01",
            "source": "netbox",
            "source_id": "seedimpact-rack-01",
            "observed_at": self.observed_at,
            "schema_version": "1.0",
            "environment": "production",
            "lifecycle_status": "ACTIVE",
            "operational_status": "ONLINE",
            "ingestion_run_id": self.run_id,
            "facility_code": "DNG-DC1",
            "power_domain": "PD-SEEDIMPACT",
            "site_id": seedimpact_site_id,
        }
        self._validate_node("Rack", seedimpact_rack)
        racks.append(seedimpact_rack)

        # 3. Hosts (dcim_device với role Server/Compute)
        self.cursor.execute("""
            SELECT d.id, d.name, d.rack_id, d.site_id, d.device_role_id
            FROM dcim_device d
            WHERE d.device_role_id IN ('7', '16') -- Server / SEEDIMPACT-Compute
        """)
        hosts = []
        host_id_map = {}
        for row in self.cursor.fetchall():
            slug = slugify(row["name"])
            canonical_id = f"host:{slug}"
            host_id_map[str(row["id"])] = canonical_id

            # Gán rack tương ứng
            if row["rack_id"] and str(row["rack_id"]) in rack_id_map:
                assigned_rack = rack_id_map[str(row["rack_id"])]
            elif str(row["site_id"]) == "6" or "seedimpact" in slug:
                assigned_rack = "rack:seedimpact-rack-01"
            else:
                assigned_rack = "rack:a1r3"

            node = {
                "id": canonical_id,
                "name": row["name"],
                "source": "netbox",
                "source_id": str(row["id"]),
                "observed_at": self.observed_at,
                "schema_version": "1.0",
                "environment": "production",
                "lifecycle_status": "ACTIVE",
                "operational_status": "ENABLED",
                "ingestion_run_id": self.run_id,
                "provider": "baremetal",
                "region": "hni",
                "availability_zone": "hni-az1",
                "failure_domain": f"fd-{slug[-2:]}" if len(slug) >= 2 else "fd-01",
                "maintenance_state": "NONE",
                "cpu_cores": 64,
                "memory_mb": 262144,
                "rack_id": assigned_rack,
            }
            self._validate_node("Host", node)
            hosts.append(node)

        # Host mặc định cho các instance không gán device cụ thể
        default_pool_host = {
            "id": "host:cloud-compute-pool",
            "name": "Cloud Compute Pool Host",
            "source": "netbox",
            "source_id": "pool-host-01",
            "observed_at": self.observed_at,
            "schema_version": "1.0",
            "environment": "production",
            "lifecycle_status": "ACTIVE",
            "operational_status": "ENABLED",
            "ingestion_run_id": self.run_id,
            "provider": "openstack",
            "region": "hni",
            "availability_zone": "hni-az1",
            "failure_domain": "fd-pool",
            "maintenance_state": "NONE",
            "cpu_cores": 128,
            "memory_mb": 524288,
            "rack_id": "rack:a1r3",
        }
        self._validate_node("Host", default_pool_host)
        hosts.append(default_pool_host)

        self.stats["sites"] = len(sites)
        self.stats["racks"] = len(racks)
        self.stats["hosts"] = len(hosts)

        return {
            "data": {"sites": sites, "racks": racks, "hosts": hosts},
            "host_id_map": host_id_map,
        }

    def extract_vms(self, host_id_map: dict[str, str]) -> dict[str, Any]:
        """Trích xuất VMs từ dcim_instance."""
        print("[*] Đang trích xuất VMs (dcim_instance)...")

        # Lấy bản đồ tenant
        self.cursor.execute("SELECT id, name, slug FROM tenancy_tenant")
        tenant_map = {str(r["id"]): slugify(r["slug"] or r["name"]) for r in self.cursor.fetchall()}

        self.cursor.execute("""
            SELECT i.id, i.name, i.device_id, i.tenant_id, i.status
            FROM dcim_instance i
        """)
        vms = []
        vm_id_map = {}

        for row in self.cursor.fetchall():
            slug = slugify(row["name"])
            canonical_id = f"vm:{slug}"
            vm_id_map[str(row["id"])] = canonical_id

            # Tìm host_id
            host_id = "host:cloud-compute-pool"
            if row["device_id"] and str(row["device_id"]) in host_id_map:
                host_id = host_id_map[str(row["device_id"])]

            tenant_slug = tenant_map.get(str(row["tenant_id"]), "viettel")

            node = {
                "id": canonical_id,
                "name": row["name"],
                "source": "netbox",
                "source_id": str(row["id"]),
                "observed_at": self.observed_at,
                "schema_version": "1.0",
                "environment": "production",
                "lifecycle_status": "ACTIVE",
                "operational_status": "ACTIVE" if row["status"] in ("1", "2") else "ACTIVE",
                "ingestion_run_id": self.run_id,
                "tenant_id": f"tenant:{tenant_slug}",
                "project_id": f"project:{tenant_slug}",
                "region": "hni",
                "availability_zone": "hni-az1",
                "flavor": "c4.large",
                "vcpus": 8,
                "memory_mb": 16384,
                "image_id": "image:ubuntu-22.04-lts",
                "auto_recovery": True,
                "host_id": host_id,
            }
            self._validate_node("VM", node)
            vms.append(node)

        self.stats["vms"] = len(vms)
        return {"data": vms, "vm_id_map": vm_id_map}

    def extract_services(self, vm_id_map: dict[str, str]) -> dict[str, Any]:
        """Trích xuất Services, ServiceInstances, Databases, Caches, Teams, Dependencies."""
        print("[*] Đang trích xuất Services, Modules, Databases, Teams...")

        # 1. Teams (từ Tenants và Operations)
        self.cursor.execute("SELECT id, name, slug FROM tenancy_tenant WHERE id IN ('1', '2', '3', '37')")
        teams = []
        for row in self.cursor.fetchall():
            slug = slugify(row["slug"] or row["name"])
            team_id = f"team:{slug}"
            node = {
                "id": team_id,
                "name": f"{row['name']}-Team",
                "source": "netbox",
                "source_id": str(row["id"]),
                "observed_at": self.observed_at,
                "schema_version": "1.0",
                "environment": "production",
                "lifecycle_status": "ACTIVE",
                "operational_status": "ACTIVE",
                "ingestion_run_id": self.run_id,
                "email": f"{slug}-team@example.internal",
                "on_call_alias": f"{slug}-primary",
            }
            self._validate_node("Team", node)
            teams.append(node)

        # Thêm team mặc định cho IT Ops
        default_team = {
            "id": "team:infra-ops",
            "name": "Infra-Ops-Team",
            "source": "netbox",
            "source_id": "team-infra",
            "observed_at": self.observed_at,
            "schema_version": "1.0",
            "environment": "production",
            "lifecycle_status": "ACTIVE",
            "operational_status": "ACTIVE",
            "ingestion_run_id": self.run_id,
            "email": "infra-ops@example.internal",
            "on_call_alias": "infra-ops-oncall",
        }
        self._validate_node("Team", default_team)
        teams.append(default_team)

        # 2. Services (service_service)
        self.cursor.execute("SELECT id, name, code, tenant_id FROM service_service")
        services = []
        service_id_map = {}
        for row in self.cursor.fetchall():
            slug = slugify(row["code"] or row["name"])
            canonical_id = f"service:{slug}"
            service_id_map[str(row["id"])] = canonical_id

            assigned_team = "team:infra-ops"
            if str(row["tenant_id"]) == "1":
                assigned_team = "team:viettel"
            elif str(row["tenant_id"]) == "2":
                assigned_team = "team:unitel"
            elif str(row["tenant_id"]) == "37":
                assigned_team = "team:seedimpact-tenant-01"

            node = {
                "id": canonical_id,
                "name": row["name"],
                "source": "netbox",
                "source_id": str(row["id"]),
                "observed_at": self.observed_at,
                "schema_version": "1.0",
                "environment": "production",
                "lifecycle_status": "ACTIVE",
                "operational_status": "ONLINE",
                "ingestion_run_id": self.run_id,
                "criticality": "P1",
                "service_tier": "TIER_0",
                "desired_replicas": 3,
                "minimum_available_replicas": 2,
                "slo_availability_percent": 99.95,
                "rto_minutes": 15,
                "rpo_minutes": 5,
                "data_classification": "CONFIDENTIAL",
                "team_id": assigned_team,
            }
            self._validate_node("Service", node)
            services.append(node)

        # 3. ServiceInstances (service_module)
        self.cursor.execute("""
            SELECT m.id, m.name, m.service_id, su.instance_id
            FROM service_module m
            LEFT JOIN service_serviceuser su ON m.service_user_id = su.id
        """)
        instances = []
        module_id_map = {}
        for row in self.cursor.fetchall():
            slug = slugify(row["name"])
            canonical_id = f"service-instance:{slug}"
            module_id_map[str(row["id"])] = canonical_id

            parent_svc = service_id_map.get(str(row["service_id"]), "service:payment")
            mapped_vm = "vm:test-virtual-machine-1"
            if row["instance_id"] and str(row["instance_id"]) in vm_id_map:
                mapped_vm = vm_id_map[str(row["instance_id"])]

            node = {
                "id": canonical_id,
                "name": row["name"],
                "source": "netbox",
                "source_id": str(row["id"]),
                "observed_at": self.observed_at,
                "schema_version": "1.0",
                "environment": "production",
                "lifecycle_status": "ACTIVE",
                "operational_status": "RUNNING",
                "ingestion_run_id": self.run_id,
                "cluster_id": "cluster:k8s-prod-01",
                "namespace": "production",
                "version": "1.0.0",
                "health_status": "HEALTHY",
                "desired_state": "RUNNING",
                "service_id": parent_svc,
                "vm_id": mapped_vm,
            }
            self._validate_node("ServiceInstance", node)
            instances.append(node)

        # 4. Databases & Caches (database_database)
        self.cursor.execute("SELECT id, name, port, url FROM database_database")
        databases = []
        caches = []
        db_id_map = {}

        for row in self.cursor.fetchall():
            slug = slugify(row["name"])
            port = str(row["port"] or "")

            if port == "6379":
                # Phân loại Redis là Cache
                canonical_id = f"cache:{slug}"
                db_id_map[str(row["id"])] = (canonical_id, "USES", "soft")
                node = {
                    "id": canonical_id,
                    "name": row["name"],
                    "source": "netbox",
                    "source_id": str(row["id"]),
                    "observed_at": self.observed_at,
                    "schema_version": "1.0",
                    "environment": "production",
                    "lifecycle_status": "ACTIVE",
                    "operational_status": "ONLINE",
                    "ingestion_run_id": self.run_id,
                    "engine": "redis",
                    "engine_version": "7.4",
                    "cluster_mode": "sentinel",
                }
                self._validate_node("Cache", node)
                caches.append(node)
            else:
                # Phân loại CSDL thông thường
                canonical_id = f"database:{slug}"
                db_id_map[str(row["id"])] = (canonical_id, "DEPENDS_ON", "hard")

                engine = "mysql"
                version = "8.0"
                if port == "1521" or "oracle" in slug:
                    engine = "oracle"
                    version = "11.2"
                elif port == "5432":
                    engine = "postgresql"
                    version = "16.0"
                elif "hive" in slug or "presto" in slug:
                    engine = "hive"
                    version = "3.1"

                node = {
                    "id": canonical_id,
                    "name": row["name"],
                    "source": "netbox",
                    "source_id": str(row["id"]),
                    "observed_at": self.observed_at,
                    "schema_version": "1.0",
                    "environment": "production",
                    "lifecycle_status": "ACTIVE",
                    "operational_status": "ONLINE",
                    "ingestion_run_id": self.run_id,
                    "engine": engine,
                    "engine_version": version,
                    "cluster_mode": "active-standby",
                    "replication_factor": 2,
                    "rto_minutes": 30,
                    "rpo_minutes": 5,
                }
                self._validate_node("Database", node)
                databases.append(node)

        # 5. Message Queues (Hàng đợi tin nhắn chuẩn hóa)
        message_queues = [
            {
                "id": "message-queue:kafka-main",
                "name": "kafka-main",
                "source": "netbox",
                "source_id": "kafka-main",
                "observed_at": self.observed_at,
                "schema_version": "1.0",
                "environment": "production",
                "lifecycle_status": "ACTIVE",
                "operational_status": "ONLINE",
                "ingestion_run_id": self.run_id,
                "engine": "apache-kafka",
                "engine_version": "3.9",
                "cluster_mode": "kraft-3-broker",
            }
        ]
        self._validate_node("MessageQueue", message_queues[0])

        # 6. Dependencies
        dependencies = []

        # Service -> Database / Cache (từ service_servicedatabase)
        self.cursor.execute("SELECT service_id, database_id FROM service_servicedatabase")
        for row in self.cursor.fetchall():
            s_id = service_id_map.get(str(row["service_id"]))
            db_info = db_id_map.get(str(row["database_id"]))
            if s_id and db_info:
                target_id, rel_type, dep_type = db_info
                dep = {
                    "source_id": s_id,
                    "target_id": target_id,
                    "relationship_type": rel_type,
                    "dependency_type": dep_type,
                    "source": "netbox",
                    "observed_at": self.observed_at,
                    "confidence": 1.0,
                    "discovery_method": "authoritative-cmdb",
                    "ingestion_run_id": self.run_id,
                }
                self._validate_rel({
                    "source": dep["source"],
                    "observed_at": dep["observed_at"],
                    "confidence": dep["confidence"],
                    "schema_version": "1.0",
                    "discovery_method": dep["discovery_method"],
                    "ingestion_run_id": dep["ingestion_run_id"],
                    "dependency_type": dep["dependency_type"],
                })
                dependencies.append(dep)

        # Service -> Service dependencies (từ service_moduledependency)
        self.cursor.execute("""
            SELECT md.module_id, md.depended_module_id, m1.service_id as s1, m2.service_id as s2
            FROM service_moduledependency md
            JOIN service_module m1 ON md.module_id = m1.id
            JOIN service_module m2 ON md.depended_module_id = m2.id
        """)
        for row in self.cursor.fetchall():
            s1 = service_id_map.get(str(row["s1"]))
            s2 = service_id_map.get(str(row["s2"]))
            if s1 and s2 and s1 != s2:
                dep = {
                    "source_id": s1,
                    "target_id": s2,
                    "relationship_type": "DEPENDS_ON",
                    "dependency_type": "hard",
                    "source": "netbox",
                    "observed_at": self.observed_at,
                    "confidence": 1.0,
                    "discovery_method": "authoritative-cmdb",
                    "ingestion_run_id": self.run_id,
                }
                self._validate_rel({
                    "source": dep["source"],
                    "observed_at": dep["observed_at"],
                    "confidence": dep["confidence"],
                    "schema_version": "1.0",
                    "discovery_method": dep["discovery_method"],
                    "ingestion_run_id": dep["ingestion_run_id"],
                    "dependency_type": dep["dependency_type"],
                })
                dependencies.append(dep)

        self.stats["services"] = len(services)
        self.stats["service_instances"] = len(instances)
        self.stats["databases"] = len(databases)
        self.stats["caches"] = len(caches)
        self.stats["message_queues"] = len(message_queues)
        self.stats["teams"] = len(teams)
        self.stats["dependencies"] = len(dependencies)

        return {
            "services": services,
            "instances": instances,
            "databases": databases,
            "caches": caches,
            "message_queues": message_queues,
            "teams": teams,
            "dependencies": dependencies,
        }

    def generate_change_requests(self, hosts: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Sinh các Change Request (CR) mẫu nhắm vào các Host được trích xuất."""
        print("[*] Đang sinh các kịch bản Change Request (CR) mẫu...")
        sample_targets = [h["id"] for h in hosts if "seedimpact-device-0000" in h["id"] or "dell-server1" in h["id"]]
        if not sample_targets:
            sample_targets = [hosts[0]["id"]]

        crs = []
        for idx, target_id in enumerate(sample_targets):
            cr_id = f"CR-2026-NETBOX-{idx+1:03d}"
            cr_node = {
                "id": cr_id,
                "action": "REBOOT",
                "target_type": "HOST",
                "target_id": target_id,
                "start_time": "2026-09-10T01:00:00Z",
                "end_time": "2026-09-10T02:00:00Z",
                "environment": "production",
                "requested_by": "engineer:tu.nguyen",
                "owner_team": "team:infra-ops",
                "priority": "MEDIUM",
                "risk_level": "HIGH",
                "status": "SCHEDULED",
                "approval_status": "APPROVED",
                "reason": f"Firmware security patch and hardware maintenance for {target_id}",
                "rollback_plan": "Restore BIOS configuration and failover instances to backup compute host",
                "created_at": self.observed_at,
                "correlation_id": f"corr-nb-{idx+1:03d}",
                "parameters": {"graceful_timeout_seconds": 300, "force_after_timeout": True},
            }
            self._validate_node("CR", {
                **cr_node,
                "name": cr_node["id"],
                "source": "netbox",
                "source_id": cr_node["id"],
                "observed_at": self.observed_at,
                "schema_version": "1.0",
                "environment": "production",
                "lifecycle_status": "ACTIVE",
                "operational_status": cr_node["status"],
                "ingestion_run_id": self.run_id,
            })
            crs.append(cr_node)

        self.stats["change_requests"] = len(crs)
        return crs

    def extract_extended_topology(self) -> dict[str, Any]:
        """Trích xuất tường lửa và cân bằng tải vào extended_topology.json."""
        print("[*] Đang trích xuất Firewall & LoadBalancer (extended_topology)...")
        nodes = []
        relationships = []

        # 1. Firewalls -> FirewallPolicy
        self.cursor.execute("SELECT id, name FROM dcim_firewall")
        for row in self.cursor.fetchall():
            slug = slugify(row["name"])
            f_id = f"firewall:{slug}"
            f_node = {
                "label": "FirewallPolicy",
                "properties": {
                    "id": f_id,
                    "name": row["name"],
                    "source": "netbox",
                    "source_id": str(row["id"]),
                    "observed_at": self.observed_at,
                    "schema_version": "1.0",
                    "environment": "production",
                    "lifecycle_status": "ACTIVE",
                    "operational_status": "ONLINE",
                    "ingestion_run_id": self.run_id,
                },
            }
            self._validate_node("FirewallPolicy", f_node["properties"])
            nodes.append(f_node)

        # 2. Load Balancers -> LoadBalancerListener & LoadBalancerTarget
        self.cursor.execute("SELECT id, name FROM dcim_loadbalancer")
        for row in self.cursor.fetchall():
            slug = slugify(row["name"])
            lb_id = f"lb-listener:{slug}"
            lb_node = {
                "label": "LoadBalancerListener",
                "properties": {
                    "id": lb_id,
                    "name": row["name"],
                    "source": "netbox",
                    "source_id": str(row["id"]),
                    "observed_at": self.observed_at,
                    "schema_version": "1.0",
                    "environment": "production",
                    "lifecycle_status": "ACTIVE",
                    "operational_status": "ONLINE",
                    "ingestion_run_id": self.run_id,
                },
            }
            self._validate_node("LoadBalancerListener", lb_node["properties"])
            nodes.append(lb_node)

        self.stats["extended_nodes"] = len(nodes)
        return {"nodes": nodes, "relationships": relationships}

    def run(self, apply_to_data: bool = False) -> None:
        """Thực thi toàn bộ pipeline trích xuất và ghi ra đĩa."""
        self.load_dump_into_sqlite()

        hosts_res = self.extract_hosts()
        hosts_data = hosts_res["data"]
        host_id_map = hosts_res["host_id_map"]

        vms_res = self.extract_vms(host_id_map)
        vms_data = vms_res["data"]
        vm_id_map = vms_res["vm_id_map"]

        services_data = self.extract_services(vm_id_map)
        cr_data = self.generate_change_requests(hosts_data["hosts"])
        extended_data = self.extract_extended_topology()

        # Tạo thư mục output
        self.output_dir.mkdir(parents=True, exist_ok=True)

        files_to_write = {
            "hosts.json": hosts_data,
            "vms.json": vms_data,
            "services.json": services_data,
            "cr.json": cr_data,
            "extended_topology.json": extended_data,
        }

        print(f"\n[*] Đang lưu các tệp JSON vào: {self.output_dir.resolve()} ...")
        for fname, payload in files_to_write.items():
            out_file = self.output_dir / fname
            with out_file.open("w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2, ensure_ascii=False)
            print(f"  ✓ Đã ghi: {out_file} ({out_file.stat().st_size:,} bytes)")

        # Nếu có cờ --apply-to-data, sao chép trực tiếp vào data/
        if apply_to_data:
            data_dir = project_root / "data"
            backup_dir = data_dir / f"backup_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}"
            backup_dir.mkdir(parents=True, exist_ok=True)
            print(f"\n[*] Đang sao lưu các tệp ban đầu trong data/ vào: {backup_dir.resolve()} ...")

            for fname in files_to_write.keys():
                src_path = data_dir / fname
                if src_path.exists():
                    shutil.copy2(src_path, backup_dir / fname)
                shutil.copy2(self.output_dir / fname, data_dir / fname)
            print("[+] Đã cập nhật thành công thư mục data/ với dữ liệu NetBox mới!")

        print("\n" + "=" * 50)
        print("TỔNG KẾT DỮ LIỆU ĐÃ TRÍCH XUẤT:")
        print("=" * 50)
        for entity, count in self.stats.items():
            print(f"  - {entity:<20s}: {count:>5d}")
        print("=" * 50)
        print(f"[✓] HOÀN TẤT TRÍCH XUẤT DỮ LIỆU TỪ NETBOX DUMP!\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="Trích xuất NetBox SQL dump sang AutoCAB JSON.")
    parser.add_argument(
        "--dump",
        type=Path,
        default=project_root / "backup_data.xml",
        help="Đường dẫn tới tệp backup_data.xml",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=project_root / "data" / "extracted",
        help="Thư mục xuất các tệp JSON",
    )
    parser.add_argument(
        "--apply-to-data",
        action="store_true",
        help="Ghi đè trực tiếp vào thư mục data/ (có sao lưu tự động)",
    )
    args = parser.parse_args()

    extractor = NetboxExtractor(dump_path=args.dump, output_dir=args.output_dir)
    extractor.run(apply_to_data=args.apply_to_data)


if __name__ == "__main__":
    main()
