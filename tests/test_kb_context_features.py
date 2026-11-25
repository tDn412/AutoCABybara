from pathlib import Path

import pytest

from app.kb.context_features import _action_of, features
from app.kb.schemas import bucket_keys

FOLDER = Path(__file__).resolve().parents[1] / "cab-assistant"


@pytest.mark.parametrize("command,expected", [
    ("show ip route", None), ("configure terminal", None), ("end", None), ("copy running-config startup-config", None),
    ("no ip route 10.1.0.0/24 Vlan3 1.1.1.1", "route_change"), ("undo ip route-static vpn-instance X 10.0.0.0 24 1.1.1.1", "route_change"),
    ("ip route-static 10.0.0.0 24 1.1.1.1", "route_change"), ("reload", "reload"), ("router bgp 65000", "bgp_change"),
    ("interface Ethernet1/49", "interface_change"), ("shutdown", "interface_change"), ("vrf context ABC", "vrf_change"),
    ("ip access-list EXT1", "acl_policy_change"), ("install add filename x.bin", "software_upgrade"), ("vlan 242", "vlan_change"),
    # kiểu lệnh hay gặp trong 13 CR thật mà trước đây rơi vào other_config
    ("no ip redirects", "interface_change"), ("ip forward", "interface_change"), ("set interfaces reth0 unit 157 description X", "interface_change"),
    ("set interface xe-1/0/6 disable", "interface_change"), ("delete interface xe-1/0/0 disable", "interface_change"),
    ("router ospf 99", "routing_protocol_change"), ("address-family ipv4 unicast", "routing_protocol_change"), ("ip ospf network point-to-point", "routing_protocol_change"),
    ("ip prefix-list INTRANET permit 10.0.0.0/8", "acl_policy_change"), ("no ip prefix-list X permit 1.0.0.0/24 le 32", "acl_policy_change"),
    ("set policy-options prefix-list ADV 1.1.1.0/24", "acl_policy_change"), ("set firewall family inet filter F", "acl_policy_change"), ("end-policy", "acl_policy_change"),
    ("set routing-instances L2VPN instance-type vpls", "vrf_change"), ("set services service-set CGNAT syslog mode stream", "service_config"),
    ("delete system syslog file messages", "system_config"), ("deactivate chassis redundancy", "system_config"),
    ("set gateway 10.1.1.1", "route_change"), ("set dst 10.0.0.0 255.255.0.0", "route_change"), ("member vni 11750890", "vlan_change"),
    # lưu, commit, chuyển ngữ cảnh không phải thao tác thay đổi
    ("copy run start", None), ("commit synchronize", None), ("edit 8002", None), ("write memory", None),
    # mơ hồ thì để nguyên other_config, không đoán
    ("address 10.224.71.106", "other_config"), ('set comment "MYTEL"', "other_config"),
])
def test_command_to_action(command, expected):
    assert _action_of(command) == expected


class Inv:
    group_of = {"A1": "g"}

    def resolve(self, name, ip=""):
        return {"id": {"N1": "A1", "N2": "A2"}[name]} if name in ("N1", "N2") else {"id": None}

    def asset(self, i):
        return {"A1": {"role": "PE", "vendor": "Juniper"}, "A2": {"role": "AGG", "vendor": "Cisco"}}[i]


def ctx(scope="IP", steps=(), first="False"):
    return {"gnoc": {"scope": scope, "first_time": first}, "nodes": [{"name": "N1", "ip": "1.1.1.1"}],
            "mops": [{"steps": list(steps)}]}


def step(cmd, node="N1", phase="change"):
    return {"command": cmd, "node": node, "phase": phase}


def test_features_from_commands_and_inventory():
    f = features(ctx(steps=[step("no ip route 1.0.0.0/24 V1 2.2.2.2"), step("reload", "N2"), step("show ip route", "N3", "before")]), Inv())
    assert f.domain == "IP" and f.actions == ("reload", "route_change")
    assert f.node_roles == ("AGG", "PE") and f.vendors == ("Cisco", "Juniper") and f.has_ha_pair and not f.first_time


def test_unknowns_do_not_crash():
    f = features(ctx(scope="", steps=[step("reload", "NX")]), None)
    assert f.domain == "UNKNOWN" and f.node_roles == ("UNKNOWN",) and not f.has_ha_pair
    assert features({"gnoc": {}, "mops": [], "nodes": []}).actions == ()


def test_first_time_flag():
    assert features(ctx(first="true", steps=[step("reload")])).first_time is True


def test_bucket_keys_are_shared_between_crs():
    a = features(ctx(steps=[step("reload"), step("no ip route 1.0.0.0/24 V1 2.2.2.2", "N2")]), Inv())
    b = features(ctx(steps=[step("no ip route 9.0.0.0/24 V1 2.2.2.2", "N2")]), Inv())
    shared = set(bucket_keys(a)) & set(bucket_keys(b))
    assert "IP|route_change|AGG" in shared and "IP|route_change" in shared and "IP" in shared and "*" in shared
    assert bucket_keys(a)[0].count("|") == 2 and bucket_keys(a)[-1] == "*"


def test_real_crs_have_expected_features():
    from fastapi.testclient import TestClient
    from app.api import cab_common as common
    from app.chat import workspace as w
    from app.main import app
    if not (FOLDER / "CR_NORMAL_IP_20025404408").is_dir():
        pytest.skip("sample CR folders missing")
    with TestClient(app) as c:
        c.post("/api/sync", headers={"Origin": "http://testserver", "X-CAB-Demo": "1"})
        ws = w.Workspace(app.state.cr_repository, common._locator())
        got = {}
        for cr in ("404408", "603307", "FAIL_02"):
            rt = ws.runtime(ws.resolve(cr))
            got[cr] = features(rt.ctx, rt.inventory)
    assert {"route_change", "vrf_change", "acl_policy_change"} <= set(got["404408"].actions) and "other_config" not in got["404408"].actions and "CORE_SWITCH" in got["404408"].node_roles and got["404408"].has_ha_pair
    assert got["603307"].actions == ("interface_change", "reload", "software_upgrade", "system_config") and got["603307"].node_roles == ("PE",) and got["603307"].first_time
    assert got["FAIL_02"].actions == ("reload", "route_change") and got["FAIL_02"].node_roles == ("AGG",) and not got["FAIL_02"].has_ha_pair
