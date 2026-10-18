"""Blast radius on the demo DCIM inventory: redundancy-aware propagation and the hard cases."""
import pytest

from app.advisor.cab_adapter import evaluate_confirmed_fields
from app.advisor.coordination import evaluate_coordination
from app.capabilities.blast_radius import analyze, node_effects
from app.connectors import dcim, schedule


@pytest.fixture(scope="session")
def inv():
    inventory = dcim.Inventory(dcim._load(str(dcim.MOCK_FILE), 0))
    return inventory


def mop(*rows):
    """rows: (node, ip, command) change steps."""
    steps = [{"uid": f"s{i}", "node": n, "ip": ip, "phase": "change", "command": c, "source": f"Execute!E{i}"}
             for i, (n, ip, c) in enumerate(rows, 1)]
    return [{"nodes": [{"name": n, "ip": ip} for n, ip, _ in rows], "steps": steps}]


def codes(result):
    return [w["code"] for w in result["warnings"]]


def test_effect_is_the_worst_change_command_and_is_marked_inferred():
    effects = node_effects(mop(("A", "", "show version"), ("A", "", "ip route 1.1.1.0 255.255.255.0 2.2.2.2"), ("A", "", "reload")))
    assert effects["A"]["effect"] == "NODE_UNAVAILABLE" and effects["A"]["change_steps"] == 3
    assert effects["A"]["basis"][0]["command"] == "reload"


def test_spof_reload_reaches_every_service_behind_it(inv):
    result = analyze("CR", mop(("HNI-AGG01", "10.10.2.1", "reload")), inv)
    services = {s["id"]: s for s in result["downstream"] if s["kind"] == "SERVICE"}
    assert {"svc_bb_hn", "svc_ent_hn"} <= set(services) and services["svc_bb_hn"]["depth"] == 2   # via access rings
    assert services["svc_bb_hn"]["effect"] == "NODE_UNAVAILABLE"
    assert "SPOF_DISRUPTIVE" in codes(result) and "CRITICAL_SERVICE" in codes(result)
    assert result["rule_fields"]["is_active_standby_pair"]["value"] is False
    assert result["rule_fields"]["total_nodes_in_region"]["value"] == 16


def test_one_member_of_a_pair_is_protected_by_its_peer(inv):
    result = analyze("CR", mop(("HLC9105PED03", "", "reload")), inv)
    assert not [d for d in result["downstream"] if d["kind"] == "SERVICE"]
    assert [p["id"] for p in result["protected"]] == ["svc_bgp_transit"]
    assert result["nodes"][0]["redundancy"] == "PEER_AVAILABLE"


def test_both_members_disrupted_loses_redundancy_and_feeds_the_ha_rule(inv):
    result = analyze("CR", mop(("PDL9103DCS01", "", "shutdown"), ("PDL9103DCS02", "", "shutdown")), inv)
    assert "HA_BOTH_DISRUPTED" in codes(result)
    assert "svc_intranet_pdl" in {d["id"] for d in result["downstream"]}
    fields = {**result["rule_fields"], "target_nodes": {"state": "EXTRACTED", "value": ["PDL9103DCS01", "PDL9103DCS02"],
                                                        "evidence_refs": ["MOP:Execute"]}}
    assert fields["simultaneous_active_standby"]["value"] is True
    ha = next(g for g in evaluate_confirmed_fields(fields)["groups"] if g["group"] == "HA")
    assert ha["status"] == "FAIL" and ha["violations"][0]["rule_id"] == "RULE-GEN-01-PAIR"


def test_config_on_both_members_is_a_sequencing_warning_not_an_outage(inv):
    result = analyze("CR", mop(("PDL9103VRT01", "", "ip route 10.0.0.0 255.0.0.0 1.1.1.1"),
                               ("PDL9103VRT02", "", "ip route 10.0.0.0 255.0.0.0 1.1.1.1")), inv)
    assert "HA_BOTH_CONFIGURED" in codes(result) and "HA_BOTH_DISRUPTED" not in codes(result)
    assert result["rule_fields"]["simultaneous_active_standby"]["value"] is False
    assert all(d["effect"] == "CONFIG_CHANGE" for d in result["downstream"])


def test_name_drift_unknown_and_ambiguous_nodes(inv):
    result = analyze("CR", mop(("PDL9103BYP04_N3K_OLD", "10.61.251.246", "vlan 10"),
                               ("PVN9103.PECD.MX2020.02", "", "set interfaces xe-0/0/1 disable"),
                               ("HLA9103BGW02P1C02_NEW_OLD", "10.80.25.134", "vlan 20")), inv)
    by = {r["node"]: r for r in result["nodes"]}
    assert by["PDL9103BYP04_N3K_OLD"]["resolution"] == "MATCHED_BY_IP" and by["PDL9103BYP04_N3K_OLD"]["asset_id"] == "PDL9103BYP04"
    assert by["PVN9103.PECD.MX2020.02"]["resolution"] == "NOT_FOUND"
    assert by["HLA9103BGW02P1C02_NEW_OLD"]["resolution"] == "AMBIGUOUS"
    assert {"NAME_MISMATCH", "NODE_NOT_IN_INVENTORY"} <= set(codes(result))
    assert "is_active_standby_pair" not in result["rule_fields"]          # never claim "no pair" with unresolved nodes


def test_unverified_dependency_stops_traversal_and_is_reported(inv):
    result = analyze("CR", mop(("HLC9106PRI01", "", "reload")), inv)
    assert {"provider": "HLC9106PRI01", "consumer": "svc_idc_gw"} in result["unverified_links"]
    assert "svc_idc_gw" not in {d["id"] for d in result["downstream"]}
    assert "UNVERIFIED_DEPENDENCY" in codes(result)


def test_overlapping_related_crs_share_a_service(inv):
    coordination = evaluate_coordination("CR_NORMAL_IP_20025647046", schedule.offline_coordination(inv), inv.offline_topology())
    conflict = next(c for c in coordination["conflicts"] if c["cr_id"] == "CR_NORMAL_IP_20025640213")
    assert "svc_smpp" in conflict["shared_dependencies"]
    result = analyze("CR_NORMAL_IP_20025647046", mop(("PDL9103VRT01", "", "ip route 1.0.0.0 255.0.0.0 2.2.2.2")), inv, coordination)
    assert "SCHEDULE_CONFLICT" in codes(result) and result["summary"]["conflicts"] >= 1


def test_inventory_converts_to_the_engine_topology(inv):
    topology = inv.offline_topology()
    assert len(topology.assets) == len(inv.devices) + len(inv.services)
    assert all(not d.confirmed for d in topology.dependencies if d.provider == "HLC9106PRI01")


def test_peer_down_in_nms_removes_the_redundancy(inv):
    from app.connectors import dcim_live
    rows = mop(("HLC9105PED03", "", "request system reboot"))
    try:
        dcim_live.set_down("PVN9103PEC02", "test")
        live = dcim.Inventory(dcim_live.apply(dcim._load(str(dcim.MOCK_FILE), 0)))
        result = analyze("CR", rows, live)
        assert "svc_bgp_transit" in {d["id"] for d in result["downstream"]}
        assert result["nodes"][0]["redundancy"] == "PEER_DOWN" and "PEER_DOWN" in codes(result)
    finally:
        dcim_live.reset()
    assert analyze("CR", rows, inv)["nodes"][0]["redundancy"] == "PEER_AVAILABLE"
