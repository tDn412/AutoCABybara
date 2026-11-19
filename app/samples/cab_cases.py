"""Sample CAB cases expressed as parser output (no Office files needed).

Each case is a CR the way the parser would hand it over, plus the review inputs a BO
engineer would have confirmed (fields, effects) and an offline topology / schedule that
match the mock inventory below. `expect` records what the deterministic pipeline must
report, so the cases double as regression tests.

Mock inventory = IP backbone (HNI/HCM) in the naming style of the real CRs, plus the
cloud lab hosts/services already seeded in Neo4j (compute-17/22/35, Payment, Billing).
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from app.text import msg, term

TZ = timezone(timedelta(hours=7))
EVIDENCE = "NIMS-MOCK:export-2026-10-13"


def _asset(aid, name, ip=None, site=None, kind="DEVICE", confirmed=True):
    return {"id": aid, "name": name, "ip": ip, "site": site, "vrf": None, "kind": kind,
            "confirmed": confirmed, "evidence_refs": [f"{EVIDENCE}#{aid}"] if confirmed else []}


def _dep(provider, consumer, confirmed=True):
    return {"provider": provider, "consumer": consumer, "confirmed": confirmed,
            "evidence_refs": [f"{EVIDENCE}#{provider}->{consumer}"] if confirmed else [], "relation": "DEPENDS_ON"}


def build_topology(extra_assets=(), extra_deps=()):
    assets = [
        _asset("p01", "HNI-CORE-P01", "10.10.0.1", "HNI"), _asset("p02", "HNI-CORE-P02", "10.10.0.2", "HNI"),
        _asset("pe01", "HNI-PE01", "10.10.1.1", "HNI"), _asset("pe02", "HNI-PE02", "10.10.1.2", "HNI"),
        _asset("agg01", "HNI-AGG01", "10.10.2.1", "HNI"), _asset("agg02", "HNI-AGG02", "10.10.2.2", "HNI"),
        _asset("agg03", "HNI-AGG03", "10.10.2.3", "HNI"), _asset("agg04", "HNI-AGG04", "10.10.2.4", "HNI"),
        _asset("agg05-hni", "HNI-AGG05", "10.10.2.5", "HNI"), _asset("agg05-dng", "HNI-AGG05", "10.30.2.5", "DNG"),
        _asset("bras01", "HNI-BRAS01", "10.10.3.1", "HNI"), _asset("bras02", "HNI-BRAS02", "10.10.3.2", "HNI"),
        _asset("fw01", "HNI-FW01", "10.10.4.1", "HNI"), _asset("fw02", "HNI-FW02", "10.10.4.2", "HNI"),
        _asset("lef03", "HLC9106LEF03", "10.205.195.3", "HLC"), _asset("lef04", "HLC9106LEF04", "10.205.195.4", "HLC"),
        _asset("svc-ftth", "SVC-INTERNET-FTTH", kind="SERVICE"), _asset("svc-pppoe", "SVC-PPPOE", kind="SERVICE"),
        _asset("svc-vpn", "SVC-CLOUD-VPN-VCM", kind="SERVICE"),
        # Cloud lab (same ids as the Neo4j seed)
        _asset("host:compute-17", "compute-17", site="HNI", kind="HOST"), _asset("host:compute-22", "compute-22", site="HNI", kind="HOST"),
        _asset("host:compute-35", "compute-35", site="HNI", kind="HOST"),
        _asset("vm:payment-vm-01", "payment-vm-01", kind="VM"), _asset("vm:payment-vm-02", "payment-vm-02", kind="VM"),
        _asset("vm:payment-vm-03", "payment-vm-03", kind="VM"), _asset("vm:billing-vm-01", "billing-vm-01", kind="VM"),
        _asset("service:payment", "Payment", kind="SERVICE"), _asset("service:billing", "Billing", kind="SERVICE"),
        *extra_assets,
    ]
    deps = [
        _dep("p01", "pe01"), _dep("p02", "pe02"), _dep("pe01", "agg01"), _dep("pe02", "agg01"),
        _dep("pe01", "agg02"), _dep("pe02", "agg02"), _dep("agg01", "svc-ftth"), _dep("agg02", "svc-ftth"),
        _dep("pe01", "svc-ftth"), _dep("pe02", "svc-ftth"), _dep("bras01", "svc-pppoe"), _dep("bras02", "svc-pppoe"),
        _dep("fw01", "svc-vpn"), _dep("fw02", "svc-vpn"), _dep("lef03", "svc-vpn"), _dep("lef04", "svc-vpn"),
        _dep("host:compute-17", "vm:payment-vm-01"), _dep("host:compute-22", "vm:payment-vm-02"),
        _dep("host:compute-35", "vm:payment-vm-03"), _dep("host:compute-35", "vm:billing-vm-01"),
        _dep("vm:payment-vm-01", "service:payment"), _dep("vm:payment-vm-02", "service:payment"),
        _dep("vm:payment-vm-03", "service:payment"), _dep("vm:billing-vm-01", "service:billing"),
        *extra_deps,
    ]
    return {"version": "mock-2026-10-13", "source": msg("samples.cab_cases.nims_mock_source"),
            "scope": "HNI backbone + HLC cloud leaf + cloud lab", "coverage_complete": True,
            "assets": assets, "dependencies": deps}


def _iso(year, month, day, hh, mm):
    return datetime(year, month, day, hh, mm, tzinfo=TZ)


def time_window(day, start="00:30", minutes=90, t2_minutes=None, t0=None):
    hh, mm = map(int, start.split(":"))
    t1 = _iso(2026, 10, day, hh, mm)
    t2 = t1 + timedelta(minutes=t2_minutes if t2_minutes is not None else int(minutes * 0.7))
    t3 = t1 + timedelta(minutes=minutes)
    t0 = t0 or (t1 - timedelta(hours=14))
    return {"t0_schedulable": t0.isoformat(), "t1_execution_start": t1.isoformat(),
            "t2_post_check_done": t2.isoformat(), "t3_work_end": t3.isoformat()}


SAFEGUARDS = {"uses_uctt_resources": False, "has_wo_for_central_station": False, "changes_dba_uctt_plan": False,
              "changes_device_location": False, "changes_ip_addressing": False, "changes_rack_info": False,
              "changes_sizing": False, "has_signed_planning_doc": False, "openstack_impacts": [],
              "is_mandatory_success_cr": False, "ecab_contact_assigned": msg("samples.cab_cases.ecab_contact_on_duty")}


def fields(cr_id, title, nodes, window, **over):
    """Confirmed CAB inputs (each with evidence). `over` replaces defaults."""
    base = {"cr_id": cr_id, "title": title, "domain": "IP_BROADBAND", "target_nodes": nodes,
            "target_region": "HNI", "risk_level": "R3_MEDIUM", "time_window": window,
            "core_safeguards": dict(SAFEGUARDS), "is_first_node_or_pilot": False, "has_lab_verification": False,
            "is_isolated_no_load": False, "is_active_standby_pair": False, "simultaneous_active_standby": False,
            "switchover_tested": False, "affected_subscribers": 0, "is_core_rehearsal": False,
            "is_billing_cutover_service": False, "concurrent_nodes_in_region": 1, "total_nodes_in_region": 20,
            "rollback_duration_minutes": 20}
    base.update(over)
    return {k: {"value": v, "evidence_refs": [f"MOP:{cr_id}:{k}"]} for k, v in base.items()}


@dataclass
class Case:
    cr_id: str
    title: str
    summary: str
    steps: list                      # (phase, node, ip, command, expected, action)
    fields: dict | None = None       # confirmed CAB inputs; None = nothing confirmed yet
    effects: dict = field(default_factory=dict)   # step index -> effect value
    topology: dict | None = None
    coordination: dict | None = None
    creator: str = "namnv80"
    unit: str = msg("samples.cab_cases.default_unit")
    cab_user: str = "huycd"
    expect: dict = field(default_factory=dict)


# ---- step helpers -----------------------------------------------------------

def checks(node, ip, phase):
    return [(phase, node, ip, "show interface brief", "UP/UP", msg("samples.cab_cases.desc_check_port_status")),
            (phase, node, ip, "show bgp summary", "Established", msg("samples.cab_cases.desc_check_bgp_session"))]


def vlan_change(node, ip, vlan):
    return [("change", node, ip, f"vlan {vlan}", msg("samples.cab_cases.expected_vlan_created"), msg("samples.cab_cases.desc_create_vlan", vlan=vlan)),
            ("change", node, ip, f"interface Vlan{vlan}", msg("samples.cab_cases.expected_interface_entered"), msg("samples.cab_cases.desc_enter_interface_vlan", vlan=vlan)),
            ("rollback", node, ip, f"undo vlan {vlan}", msg("samples.cab_cases.expected_vlan_removed"), msg("samples.cab_cases.desc_rollback_vlan", vlan=vlan))]


def good_steps(node, ip, vlan=602):
    return checks(node, ip, "before") + vlan_change(node, ip, vlan) + checks(node, ip, "after")


def sched(source, records, complete=True):
    return {"source": source, "version": "mock-2026-10-13", "scope": msg("samples.cab_cases.schedule_scope"),
            "coverage_complete": complete, "records": records}


def sched_rec(cr_id, day, start, end, targets, services=()):
    h1, m1 = map(int, start.split(":")); h2, m2 = map(int, end.split(":"))
    d2 = day + 1 if h2 < h1 else day
    return {"cr_id": cr_id, "start_at": _iso(2026, 10, day, h1, m1).isoformat(), "end_at": _iso(2026, 10, d2, h2, m2).isoformat(),
            "targets": list(targets), "services": list(services), "evidence_refs": [f"GNOC-MOCK:{cr_id}"]}


TOPO = build_topology()
N = "HNI-AGG01"; NIP = "10.10.2.1"

CASES: list[Case] = [
    Case("CR_CASE_01_OK", "VNM.BO.IP.HNI.AGG.ADD VLAN 602 TO HNI-AGG01", msg("samples.cab_cases.case_01_summary"),
         good_steps(N, NIP), fields("CR_CASE_01_OK", "ADD VLAN 602 TO HNI-AGG01", [N], time_window(17)),
         {3: "OBSERVABILITY_ONLY", 4: "OBSERVABILITY_ONLY"}, TOPO,
         sched("GNOC-MOCK", [sched_rec("CR_CASE_01_OK", 17, "00:30", "02:00", [N]),
                             sched_rec("CR_CASE_OTHER_NIGHT", 18, "00:30", "02:00", [N])]),
         expect={"rules": {"FAIL": []}, "lint_errors": [], "coordination": []}),
    Case("CR_CASE_02_DAYTIME", "VNM.BO.IP.HNI.AGG.ADD VLAN 603 DAYTIME", msg("samples.cab_cases.case_02_summary"),
         good_steps(N, NIP, 603), fields("CR_CASE_02_DAYTIME", "ADD VLAN 603 DAYTIME", [N], time_window(17, "10:00", 60)),
         {3: "OBSERVABILITY_ONLY"}, TOPO, expect={"rules": {"FAIL": ["DAYTIME"]}}),
    Case("CR_CASE_03_TIME_SEQ", "VNM.BO.IP.HNI.AGG.ADD VLAN 604", msg("samples.cab_cases.case_03_summary"),
         good_steps(N, NIP, 604), fields("CR_CASE_03_TIME_SEQ", "ADD VLAN 604", [N], time_window(17, "00:30", 90, t2_minutes=-20)),
         {}, TOPO, expect={"rules": {"FAIL": ["TIME_SEQUENCE"]}}),
    Case("CR_CASE_04_CONCURRENCY", "VNM.BO.IP.HNI.AGG.UPGRADE 3 AGG", msg("samples.cab_cases.case_04_summary"),
         good_steps("HNI-AGG02", "10.10.2.2", 605) + good_steps("HNI-AGG03", "10.10.2.3", 605) + good_steps("HNI-AGG04", "10.10.2.4", 605),
         fields("CR_CASE_04_CONCURRENCY", "UPGRADE 3 AGG", ["HNI-AGG02", "HNI-AGG03", "HNI-AGG04"], time_window(17),
                concurrent_nodes_in_region=3), {}, TOPO, expect={"rules": {"FAIL": ["CONCURRENCY"]}}),
    Case("CR_CASE_05_HA_BOTH", "VNM.BO.IP.HNI.PE.UPGRADE PE01 AND PE02", msg("samples.cab_cases.case_05_summary"),
         [("before", "HNI-PE01", "10.10.1.1", "show bgp summary", "Established", msg("samples.cab_cases.desc_check_bgp_pe01")),
          ("before", "HNI-PE02", "10.10.1.2", "show bgp summary", "Established", msg("samples.cab_cases.desc_check_bgp_pe02")),
          ("change", "HNI-PE01", "10.10.1.1", "shutdown", msg("samples.cab_cases.expected_port_down"), msg("samples.cab_cases.desc_isolate_pe01")),
          ("change", "HNI-PE02", "10.10.1.2", "shutdown", msg("samples.cab_cases.expected_port_down"), msg("samples.cab_cases.desc_isolate_pe02")),
          ("rollback", "HNI-PE01", "10.10.1.1", "undo shutdown", msg("samples.cab_cases.expected_port_up"), msg("samples.cab_cases.desc_rollback_pe01")),
          ("rollback", "HNI-PE02", "10.10.1.2", "undo shutdown", msg("samples.cab_cases.expected_port_up"), msg("samples.cab_cases.desc_rollback_pe02")),
          ("after", "HNI-PE01", "10.10.1.1", "show bgp summary", "Established", msg("samples.cab_cases.desc_check_bgp_pe01"))],
         fields("CR_CASE_05_HA_BOTH", "UPGRADE PE01 AND PE02", ["HNI-PE01", "HNI-PE02"], time_window(17),
                is_active_standby_pair=True, simultaneous_active_standby=True, switchover_tested=False),
         {2: "NODE_UNAVAILABLE", 3: "NODE_UNAVAILABLE"}, TOPO, expect={"rules": {"FAIL": ["HA"]}, "impact_paths": True}),
    Case("CR_CASE_06_HA_OK", "VNM.BO.IP.HNI.PE.UPGRADE PE01 (SEQUENTIAL)", msg("samples.cab_cases.case_06_summary"),
         [("before", "HNI-PE01", "10.10.1.1", "show bgp summary", "Established", msg("samples.cab_cases.desc_check_bgp")),
          ("change", "HNI-PE01", "10.10.1.1", "shutdown", msg("samples.cab_cases.expected_port_down"), msg("samples.cab_cases.desc_isolate_pe01_before_upgrade")),
          ("rollback", "HNI-PE01", "10.10.1.1", "undo shutdown", msg("samples.cab_cases.expected_port_up"), msg("samples.cab_cases.desc_rollback_pe01")),
          ("after", "HNI-PE01", "10.10.1.1", "show bgp summary", "Established", msg("samples.cab_cases.desc_check_bgp"))],
         fields("CR_CASE_06_HA_OK", "UPGRADE PE01 SEQUENTIAL", ["HNI-PE01"], time_window(17),
                is_active_standby_pair=True, simultaneous_active_standby=False, switchover_tested=True),
         {1: "NODE_UNAVAILABLE"}, TOPO, expect={"rules": {"FAIL": []}, "impact_paths": True}),
    Case("CR_CASE_07_DANGEROUS", "VNM.BO.IP.HNI.AGG.RELOAD HNI-AGG01", msg("samples.cab_cases.case_07_summary"),
         [("before", N, NIP, "show interface brief", "UP/UP", msg("samples.cab_cases.desc_check_port")),
          ("before", N, NIP, "shutdown", msg("samples.cab_cases.expected_port_down"), msg("samples.cab_cases.desc_write_in_check")),
          ("change", N, NIP, "ip route-static <IP> 255.255.255.0", msg("samples.cab_cases.expected_route_added"), msg("samples.cab_cases.desc_add_route")),
          ("change", N, NIP, "reload", msg("samples.cab_cases.expected_device_restarts"), msg("samples.cab_cases.desc_reload_device")),
          ("change", N, NIP, "write erase", msg("samples.cab_cases.desc_erase_config"), msg("samples.cab_cases.desc_erase_config")),
          ("after", N, NIP, "show interface brief", "UP/UP", msg("samples.cab_cases.desc_check_port"))],
         fields("CR_CASE_07_DANGEROUS", "RELOAD HNI-AGG01", [N], time_window(17)), {}, TOPO,
         expect={"lint_codes": ["RISK-WRITE-IN-CHECK", "RISK-NO-ISOLATION", "RISK-DESTRUCTIVE"]}),
    Case("CR_CASE_08_NO_ROLLBACK", "VNM.BO.IP.HNI.AGG.ADD VLAN 608 NO ROLLBACK", msg("samples.cab_cases.case_08_summary"),
         checks(N, NIP, "before") + [("change", N, NIP, "vlan 608", msg("samples.cab_cases.expected_vlan_created"), msg("samples.cab_cases.desc_create_vlan_608"))] + checks(N, NIP, "after"),
         fields("CR_CASE_08_NO_ROLLBACK", "ADD VLAN 608", [N], time_window(17)), {3: "OBSERVABILITY_ONLY"}, TOPO,
         expect={"lint_rollback": True}),
    Case("CR_CASE_09_PILOT_NO_LAB", "VNM.BO.IP.HNI.AGG.FIRST DEPLOY NEW MODEL", msg("samples.cab_cases.case_09_summary"),
         good_steps(N, NIP, 609), fields("CR_CASE_09_PILOT_NO_LAB", "FIRST DEPLOY NEW MODEL", [N], time_window(17),
                                          is_first_node_or_pilot=True, has_lab_verification=False), {}, TOPO,
         expect={"rules": {"FAIL": ["PILOT"]}}),
    Case("CR_CASE_10_BLACKOUT", "VNM.BO.IP.HNI.BRAS.CONFIG BRAS01 ON BLACKOUT NIGHT", msg("samples.cab_cases.case_10_summary"),
         good_steps("HNI-BRAS01", "10.10.3.1", 610),
         fields("CR_CASE_10_BLACKOUT", "CONFIG BRAS01", ["HNI-BRAS01"], time_window(20), is_billing_cutover_service=True), {}, TOPO,
         expect={"rules": {"FAIL": ["BILLING"]}}),
    Case("CR_CASE_11_OVERLAP_A", "VNM.BO.IP.HNI.PE.CONFIG VRF ON PE01 (A)", msg("samples.cab_cases.case_11_summary"),
         good_steps("HNI-PE01", "10.10.1.1", 611), fields("CR_CASE_11_OVERLAP_A", "CONFIG VRF ON PE01 (A)", ["HNI-PE01"], time_window(18)),
         {3: "OBSERVABILITY_ONLY"}, TOPO,
         sched("GNOC-MOCK", [sched_rec("CR_CASE_11_OVERLAP_A", 18, "00:30", "02:00", ["HNI-PE01"], ["SVC-INTERNET-FTTH"]),
                             sched_rec("CR_CASE_12_OVERLAP_B", 18, "01:00", "02:30", ["HNI-PE01"], ["SVC-INTERNET-FTTH"])]),
         expect={"coordination": ["CR_CASE_12_OVERLAP_B"]}),
    Case("CR_CASE_12_OVERLAP_B", "VNM.BO.IP.HNI.PE.CONFIG ROUTE-POLICY ON PE01 (B)", msg("samples.cab_cases.case_12_summary"),
         good_steps("HNI-PE01", "10.10.1.1", 612), fields("CR_CASE_12_OVERLAP_B", "CONFIG ROUTE-POLICY ON PE01 (B)", ["HNI-PE01"], time_window(18, "01:00")),
         {3: "OBSERVABILITY_ONLY"}, TOPO,
         sched("GNOC-MOCK", [sched_rec("CR_CASE_11_OVERLAP_A", 18, "00:30", "02:00", ["HNI-PE01"], ["SVC-INTERNET-FTTH"]),
                             sched_rec("CR_CASE_12_OVERLAP_B", 18, "01:00", "02:30", ["HNI-PE01"], ["SVC-INTERNET-FTTH"])]),
         expect={"coordination": ["CR_CASE_11_OVERLAP_A"]}),
    Case("CR_CASE_13_SHARED_DEP", "VNM.BO.IP.HNI.AGG.UPGRADE AGG01 (SHARED SERVICE)", msg("samples.cab_cases.case_13_summary"),
         [("before", N, NIP, "show interface brief", "UP/UP", msg("samples.cab_cases.desc_check_port")),
          ("change", N, NIP, "shutdown", msg("samples.cab_cases.expected_port_down"), msg("samples.cab_cases.desc_isolate_agg01")), ("rollback", N, NIP, "undo shutdown", msg("samples.cab_cases.expected_port_up"), "Rollback AGG01"),
          ("after", N, NIP, "show interface brief", "UP/UP", msg("samples.cab_cases.desc_check_port"))],
         fields("CR_CASE_13_SHARED_DEP", "UPGRADE AGG01", [N], time_window(19)), {1: "NODE_UNAVAILABLE"}, TOPO,
         sched("GNOC-MOCK", [sched_rec("CR_CASE_13_SHARED_DEP", 19, "00:30", "02:00", [N]),
                             sched_rec("CR_CASE_OTHER_PE", 19, "01:00", "02:00", ["HNI-PE01"])]),
         expect={"coordination_any": True}),
    Case("CR_CASE_14_UNKNOWN_NODE", "VNM.BO.IP.HCM.AGG.ADD VLAN ON NODE NOT IN INVENTORY", msg("samples.cab_cases.case_14_summary"),
         good_steps("HCM-AGG99", "10.20.2.99", 614), fields("CR_CASE_14_UNKNOWN_NODE", "ADD VLAN HCM-AGG99", ["HCM-AGG99"], time_window(17)),
         {3: "NODE_UNAVAILABLE"}, TOPO, expect={"impact_status": "UNKNOWN"}),
    Case("CR_CASE_15_AMBIGUOUS", "VNM.BO.IP.AGG.UPGRADE HNI-AGG05", msg("samples.cab_cases.case_15_summary"),
         [("before", "HNI-AGG05", "", "show interface brief", "UP/UP", msg("samples.cab_cases.desc_check_port")),
          ("change", "HNI-AGG05", "", "shutdown", msg("samples.cab_cases.expected_port_down"), msg("samples.cab_cases.desc_isolate")), ("rollback", "HNI-AGG05", "", "undo shutdown", msg("samples.cab_cases.expected_port_up"), "Rollback"),
          ("after", "HNI-AGG05", "", "show interface brief", "UP/UP", msg("samples.cab_cases.desc_check_port"))],
         fields("CR_CASE_15_AMBIGUOUS", "UPGRADE HNI-AGG05", ["HNI-AGG05"], time_window(17)), {1: "NODE_UNAVAILABLE"}, TOPO,
         expect={"impact_status": "UNKNOWN", "resolution": "AMBIGUOUS"}),
    Case("CR_CASE_16_NO_CONFIRMED", "VNM.BO.IP.HNI.AGG.ADD VLAN 616 (NOT CONFIRMED)", msg("samples.cab_cases.case_16_summary"),
         good_steps(N, NIP, 616), None, {}, None, expect={"rules": {"ALL_NOT_EVALUABLE": True}}),
    Case("CR_CASE_17_IT_OK", "VNM.BO.IT.CLOUD.REBOOT compute-17", msg("samples.cab_cases.case_17_summary"),
         [("before", "compute-17", "", "show system resources", "CPU <= 80%", msg("samples.cab_cases.desc_check_resources")),
          ("change", "compute-17", "", "shutdown", "Drain xong", msg("samples.cab_cases.desc_drain_vm_compute17")),
          ("change", "compute-17", "", "reboot", msg("samples.cab_cases.expected_restart"), "Reboot compute-17"),
          ("rollback", "compute-17", "", "undo shutdown", msg("samples.cab_cases.expected_load_restored"), "Rollback drain"),
          ("after", "compute-17", "", "show system resources", "CPU <= 80%", msg("samples.cab_cases.desc_check_resources"))],
         fields("CR_CASE_17_IT_OK", "REBOOT compute-17", ["compute-17"], time_window(17, "00:30", 120), domain="IT_SYSTEMS",
                risk_level="R2_HIGH", target_region="HNI"), {1: "NODE_UNAVAILABLE"}, TOPO, expect={"rules": {"FAIL": []}, "impact_paths": True}),
    Case("CR_CASE_18_IT_SINGLE_REPLICA", "VNM.BO.IT.CLOUD.REBOOT compute-35 (BILLING SINGLE REPLICA)", msg("samples.cab_cases.case_18_summary"),
         [("before", "compute-35", "", "show system resources", "CPU <= 80%", msg("samples.cab_cases.desc_check_resources")),
          ("change", "compute-35", "", "shutdown", "Drain xong", "Drain VM"), ("change", "compute-35", "", "reboot", msg("samples.cab_cases.expected_restart"), "Reboot compute-35"),
          ("rollback", "compute-35", "", "undo shutdown", msg("samples.cab_cases.expected_load_restored"), "Rollback"),
          ("after", "compute-35", "", "show system resources", "CPU <= 80%", msg("samples.cab_cases.desc_check_resources"))],
         fields("CR_CASE_18_IT_SINGLE_REPLICA", "REBOOT compute-35", ["compute-35"], time_window(17, "02:00", 150), domain="IT_SYSTEMS",
                risk_level="R2_HIGH"), {2: "NODE_UNAVAILABLE"}, TOPO, expect={"rules": {"FAIL": ["DOMAIN_WINDOW"]}, "impact_paths": True}),
    Case("CR_CASE_19_BROAD_SCOPE", "VNM.BO.IP.HNI.PE.CLEAR BGP ALL", msg("samples.cab_cases.case_19_summary"),
         [("before", "HNI-PE02", "10.10.1.2", "show bgp summary", "Established", msg("samples.cab_cases.desc_check_bgp")),
          ("change", "HNI-PE02", "10.10.1.2", "clear bgp *", msg("samples.cab_cases.expected_bgp_reinit"), msg("samples.cab_cases.desc_clear_bgp_all")),
          ("rollback", "HNI-PE02", "10.10.1.2", "show bgp summary", "Established", msg("samples.cab_cases.desc_recheck")),
          ("after", "HNI-PE02", "10.10.1.2", "show bgp summary", "Established", msg("samples.cab_cases.desc_check_bgp"))],
         fields("CR_CASE_19_BROAD_SCOPE", "CLEAR BGP ALL", ["HNI-PE02"], time_window(17)), {1: "NODE_UNAVAILABLE"}, TOPO,
         expect={"lint_codes": ["RISK-BROAD-SCOPE"]}),
]


def make_bundle(case: Case) -> dict:
    """Parser-shaped bundle (same keys as app.compat.bo_bundles.load_bundle)."""
    art = "artifact-" + hashlib.sha256(case.cr_id.encode()).hexdigest()[:24]
    mop_code = case.title
    sheet = {"before": ("Check Before Change", "E"), "change": ("Execute", "E"), "after": ("Check After Change", "E"), "rollback": ("Execute", "L")}
    steps, tasks, rows = [], {}, {}
    for index, (phase, node, ip, command, expected, action) in enumerate(case.steps):
        rows[phase] = rows.get(phase, 4) + 1
        kind = "READ_CANDIDATE" if command.split()[0] in ("show", "display", "ping") else "WRITE"
        task_id = {"before": "before-checks", "after": "after-checks"}.get(phase, "task-1")
        tasks.setdefault(task_id, {"id": task_id, "uid": "task-" + hashlib.sha256((case.cr_id + task_id).encode()).hexdigest()[:24],
                                   "artifact_uid": art, "name": {"before": term("context.cr_context.precheck_task_name"), "after": "Check sau"}.get(phase, case.title),
                                   "source": "Execute!4", "classification": None})
        steps.append({"id": f"{phase}-{index}", "phase": phase, "source_phase": phase,
                      "uid": "step-" + hashlib.sha256(f"{case.cr_id}:{index}".encode()).hexdigest()[:24], "artifact_uid": art,
                      "action_class": {"before": "PRECHECK", "after": "AFTERCHECK", "rollback": "ROLLBACK"}.get(phase, "CHANGE"),
                      "action": action, "task_id": task_id, "task_uid": tasks[task_id]["uid"], "task_name": tasks[task_id]["name"],
                      "node": node, "ip": ip, "command": command, "expected": expected, "kind": kind,
                      "source": f"{sheet[phase][0]}!{sheet[phase][1]}{rows[phase]}"})
    nodes = [{"name": n, "ip": i, "source": f"Affected Nodes !C{k + 4}"}
             for k, (n, i) in enumerate(dict.fromkeys((s["node"], s["ip"]) for s in steps))]
    mop = {"filename": f"{case.cr_id}.MOP.xlsx", "hash": hashlib.sha256(json.dumps(case.steps).encode()).hexdigest(),
           "artifact_uid": art, "mop_code": mop_code, "declared_nodes": nodes, "nodes": nodes, "tasks": list(tasks.values()),
           "steps": steps, "findings": [], "sheets": ["Affected Nodes ", "Check Before Change", "Execute", "Check After Change"],
           "ignored_rows": [], "coverage": {"parsed_steps": len(steps), "ignored_rows": 0},
           "parser_contract": {"action_prefixes": ["rollback", "aftercheck", "precheck", "healthcheck", "change"], "version": "2.1"},
           "scenario_count": 1}
    metadata = {"title": case.title, "creator": case.creator, "cab_user": case.cab_user, "unit": case.unit, "scope": "IP",
                "cr_type": "Normal", "status": msg("samples.cab_cases.status_waiting_cab"), "nodes": [], "workorders": [],
                "notes": [msg("samples.cab_cases.sample_note", summary=case.summary)],
                "provenance": "SAMPLE_PARSED", "source_document": ""}
    fingerprint = hashlib.sha256(json.dumps({"mop": mop["hash"], "meta": metadata}, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    return {"id": case.cr_id, "fingerprint": fingerprint, "metadata": metadata, "attachments": [], "mop": mop, "mops": [mop],
            "tests": [], "guides": [], "gnoc_documents": [], "mode": "PARSED_FIXTURE", "folder": case.cr_id,
            "documents": [], "cross_checks": []}


def seed(repo, actor="seed-cab-cases") -> list[str]:
    """Register every case and its confirmed review inputs. Idempotent."""
    from app.advisor.service import canonical_hash  # noqa: F401  (kept for parity with workflow API)
    from app.compat.bo_canonical import build_snapshot

    seeded = []
    for case in CASES:
        bundle = make_bundle(case)
        cr = {"id": case.cr_id, "title": case.title, "creator": case.creator, "cab_user": case.cab_user, "unit": case.unit,
              "scope": "IP", "cr_type": "Normal", "status": msg("samples.cab_cases.status_waiting_cab"), "origin": "PARSED_FIXTURE"}
        repo.upsert_cr(case.cr_id, "PARSED_FIXTURE", case.cr_id, title=case.title, creator=case.creator, cab_user=case.cab_user,
                       unit=case.unit, scope="IP", cr_type="Normal", status=msg("samples.cab_cases.status_waiting_cab"), origin="PARSED_FIXTURE",
                       filename=bundle["mop"]["filename"], path="", bundle=json.dumps(bundle, ensure_ascii=False),
                       source_revision=bundle["fingerprint"])
        snapshot = repo.save_source_snapshot(build_snapshot(cr, bundle["mops"], [], [], [], bundle["metadata"],
                                                            source_revision=bundle["fingerprint"]))
        state = repo.read_review(snapshot["snapshot_id"])
        if state["revision"]:
            seeded.append(case.cr_id)
            continue
        uids = [s["uid"] for s in bundle["mop"]["steps"]]
        events = []
        for key, value in (case.fields or {}).items():
            events.append(("FIELD_CONFIRM", key, value))
        if case.topology:
            events.append(("TOPOLOGY_IMPORT", "topology", case.topology))
        if case.coordination:
            events.append(("COORDINATION_IMPORT", "coordination", case.coordination))
        for index, effect in case.effects.items():
            step = bundle["mop"]["steps"][index]
            events.append(("EFFECT_CONFIRM", uids[index], {"value": effect, "site": None, "vrf": None,
                                                             "evidence_refs": [f"MOP:{step['source']}"]}))
        revision = 0
        for kind, target, value in events:
            repo.append_correction(snapshot, expected_revision=revision, actor=actor, reason=msg("samples.cab_cases.correction_reason"),
                                   kind=kind, target=target, value=value)
            revision += 1
        seeded.append(case.cr_id)
    return seeded
