#!/usr/bin/env python3
"""
Continuous Mock Data Generator for Cloud Change Impact Lab.

This script continuously generates mock Production Change Requests (CRs),
records them through the Neo4j-backed API, and submits them to the API endpoint
to simulate real-time change request streams and impact analysis.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import json

import random
import sys
import time
import urllib.error
import urllib.request

HOST_TARGETS = [
    "host:compute-17",
    "host:compute-22",
    "host:compute-35",
]
VM_TARGETS = ["vm:payment-vm-01", "vm:payment-vm-02", "vm:payment-vm-03", "vm:billing-vm-01"]
SERVICE_TARGETS = ["service:payment", "service:billing"]
DATABASE_TARGETS = ["database:payment-db"]
ROUTE_TARGETS = ["route-table:payment"]
LB_TARGETS = ["lb-target:payment-01", "lb-target:payment-02"]

PRIORITIES = ["LOW", "MEDIUM", "HIGH", "EMERGENCY"]
RISK_LEVELS = ["LOW", "MEDIUM", "HIGH", "CRITICAL"]
TEAMS = ["Cloud-Platform-Team", "Infrastructure-Ops", "SRE-Core", "Database-Reliability"]
ENGINEERS = [
    "ops.engineer@example.internal",
    "sre.lead@example.internal",
    "infra.admin@example.internal",
    "platform.dev@example.internal",
]
REASONS = [
    "Apply host kernel security patch and reboot compute node",
    "Routine hypervisor firmware upgrade and health check",
    "Remediate memory ECC errors detected on host motherboard",
    "Migrate network interface driver to fix packet drop issue",
    "Apply emergency microcode update for CPU vulnerability",
]
ROLLBACK_PLANS = [
    "Cancel reboot before execution; evacuate VMs to healthy host if recovery fails",
    "Failover active service instances to secondary rack before host restart",
    "Abort scheduled window and restore prior host hypervisor configuration",
    "Revert kernel parameters and revert into safe fallback kernel version",
]


def generate_mock_cr(cr_index: int, actions: list[str] | None = None) -> dict:
    now = datetime.now(timezone.utc)
    start = now + timedelta(minutes=random.randint(10, 120))
    end = start + timedelta(minutes=30)
    
    cr_id = f"CR-MOCK-{cr_index:04d}"
    action = random.choice(actions or ["REBOOT"])
    target_type, target_id, parameters = "HOST", random.choice(HOST_TARGETS), {}
    if action == "DRAIN":
        parameters = {"respect_pdb": True, "pdb_blocked": random.random() < 0.15, "replacement_capacity_available": random.random() > 0.1}
    elif action == "RESTART":
        target_type, target_id = "VM", random.choice(VM_TARGETS)
    elif action == "MIGRATE":
        target_type, target_id = "VM", random.choice(VM_TARGETS)
        parameters = {"destination_host_id": random.choice(HOST_TARGETS), "destination_capacity_available": random.random() > 0.1, "live_migration": True}
    elif action == "ROLLING_DEPLOY":
        target_type, target_id = "SERVICE", random.choice(SERVICE_TARGETS)
        parameters = {"from_version": "1.4.2", "to_version": f"1.5.{cr_index}", "max_unavailable": 1, "max_surge": 1, "new_instances_healthy": random.random() > 0.1}
    elif action == "FAILOVER":
        target_type, target_id = "DATABASE", random.choice(DATABASE_TARGETS)
        parameters = {"has_standby": random.random() > 0.1, "connection_recovery_seconds": 120}
    elif action == "DELETE_ROUTE":
        target_type, target_id = "ROUTE_TABLE", random.choice(ROUTE_TARGETS)
        parameters = {"affected_service_ids": ["service:payment"], "remaining_paths": random.choice([0, 1])}
    elif action == "DEREGISTER":
        target_type, target_id = "LOAD_BALANCER_TARGET", random.choice(LB_TARGETS)
        parameters = {"service_id": "service:payment", "healthy_targets_before": 2, "minimum_healthy_targets": 1, "drain_seconds": 300}
    payload = {
        "id": cr_id,
        "action": action,
        "target_type": target_type,
        "target_id": target_id,
        "start_time": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "end_time": end.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "environment": "production",
        "requested_by": random.choice(ENGINEERS),
        "owner_team": random.choice(TEAMS),
        "priority": random.choice(PRIORITIES),
        "risk_level": random.choice(RISK_LEVELS),
        "status": "APPROVED",
        "approval_status": "APPROVED",
        "reason": random.choice(REASONS),
        "rollback_plan": random.choice(ROLLBACK_PLANS),
        "created_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "correlation_id": f"mock-batch-{now.strftime('%Y%m%d')}",
        "parameters": parameters,
    }
    if action == "ROLLING_DEPLOY":
        payload["rollback_plan"] = "Rollback to the prior service version and restore traffic"
    return payload


def record_cr(api_url: str, cr_payload: dict) -> bool:
    """Send CR to Neo4j-backed POST /api/cr; never write the seed file."""
    endpoint = f"{api_url.rstrip('/')}/api/cr"
    data = json.dumps(cr_payload).encode("utf-8")
    req = urllib.request.Request(
        endpoint,
        data=data,
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status in {200, 201}
    except Exception:
        return False


def send_cr_analysis(api_url: str, cr_payload: dict | list[dict], combined: bool = False) -> tuple[int, dict]:
    endpoint = f"{api_url.rstrip('/')}/api/impact/analyze-combined" if combined else f"{api_url.rstrip('/')}/api/impact/analyze"
    
    if combined:
        data = json.dumps({"crs": cr_payload}).encode("utf-8")
    else:
        data = json.dumps(cr_payload).encode("utf-8")
        
    req = urllib.request.Request(
        endpoint,
        data=data,
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            body = json.loads(resp.read().decode("utf-8"))
            return resp.status, body
    except urllib.error.HTTPError as err:
        error_body = err.read().decode("utf-8")
        try:
            return err.code, json.loads(error_body)
        except Exception:
            return err.code, {"detail": error_body}
    except Exception as err:
        return 500, {"detail": str(err)}


def main() -> None:
    parser = argparse.ArgumentParser(description="Continuously generate mock CR impact analyses.")
    parser.add_argument("--api-url", default="http://localhost:8000", help="Base URL of the API (default: http://localhost:8000)")
    parser.add_argument("--interval", type=float, default=3.0, help="Seconds between generations (default: 3.0)")
    parser.add_argument("--count", type=int, default=0, help="Number of CRs to generate (0 for infinite, default: 0)")
    parser.add_argument("--combined-prob", type=float, default=0.3, help="Probability of multi-CR combined analysis (0.0 to 1.0, default: 0.3)")
    parser.add_argument("--actions", default="REBOOT,DRAIN,RESTART,MIGRATE,ROLLING_DEPLOY,FAILOVER,DELETE_ROUTE,DEREGISTER", help="Comma-separated action mix")
    
    args = parser.parse_args()
    actions = [item.strip().upper() for item in args.actions.split(",") if item.strip()]
    
    print(f"🚀 Continuous Mock Data Generator Started")
    print(f"   API URL: {args.api_url}")
    print(f"   Interval: {args.interval}s")
    print(f"   Mode: {'Infinite' if args.count == 0 else f'{args.count} requests'}")
    print(f"   Recording CRs through Neo4j API: YES")
    print(f"   Press Ctrl+C to stop.\n" + "-" * 60)
    
    sequence = 1
    submitted = 0
    
    try:
        while True:
            is_combined = random.random() < args.combined_prob
            
            if is_combined:
                num_crs = random.randint(2, 3)
                crs = [generate_mock_cr(sequence + i, actions) for i in range(num_crs)]
                sequence += num_crs
                cr_ids = [cr["id"] for cr in crs]
                targets = [cr["target_id"] for cr in crs]
                
                # Record CRs to data/cr.json
                for cr in crs:
                    record_cr(args.api_url, cr)
                
                status, response = send_cr_analysis(args.api_url, crs, combined=True)
                
                if status == 200:
                    analysis_id = response.get("analysis_id", "N/A")
                    affected_count = len(response.get("affected_entities", []))
                    print(f"[{datetime.now().strftime('%H:%M:%S')}] ✅ COMBINED {cr_ids} (Saved & Analyzed) -> Targets: {targets} | Analysis ID: {analysis_id} | Affected: {affected_count}")
                else:
                    print(f"[{datetime.now().strftime('%H:%M:%S')}] ❌ COMBINED {cr_ids} -> Failed ({status}): {response}")
            else:
                cr = generate_mock_cr(sequence, actions)
                sequence += 1
                
                # Record CR to data/cr.json
                record_cr(args.api_url, cr)
                
                status, response = send_cr_analysis(args.api_url, cr, combined=False)
                
                if status == 200:
                    analysis_id = response.get("analysis_id", "N/A")
                    affected_count = len(response.get("affected_entities", []))
                    print(f"[{datetime.now().strftime('%H:%M:%S')}] ✅ SINGLE {cr['id']} (Saved & Analyzed) -> Target: {cr['target_id']} | Analysis ID: {analysis_id} | Affected: {affected_count}")
                else:
                    print(f"[{datetime.now().strftime('%H:%M:%S')}] ❌ SINGLE {cr['id']} -> Failed ({status}): {response}")
                    
            submitted += 1
            if args.count > 0 and submitted >= args.count:
                break
                
            time.sleep(args.interval)
            
    except KeyboardInterrupt:
        print("\n🛑 Stopped continuous mock data generation.")
        sys.exit(0)


if __name__ == "__main__":
    main()
