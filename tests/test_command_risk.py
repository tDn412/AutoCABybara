from app.mop.command_risk import (CONFIG, CONTEXT, DESTRUCTIVE, READ_ONLY, REBOOT, SERVICE_IMPACT,
                                  UNCLASSIFIED, assess_steps, classify)


def step(uid, phase, command, node="PE1"):
    return {"uid": uid, "phase": phase, "command": command, "node": node}


def codes(steps):
    return [(f.step_uid, f.code, f.severity) for f in assess_steps(steps)]


def test_classification_across_vendors():
    assert classify("show bgp summary") == READ_ONLY
    assert classify("display interface brief") == READ_ONLY
    assert classify("ping 10.0.0.1") == READ_ONLY
    assert classify("reload") == REBOOT
    assert classify("write erase") == DESTRUCTIVE
    assert classify("request system zeroize") == DESTRUCTIVE
    assert classify("undo bgp 65000") == DESTRUCTIVE
    assert classify("clear bgp *") == SERVICE_IMPACT
    assert classify("shutdown") == SERVICE_IMPACT
    assert classify("undo ip route-static 10.0.0.0 24") == SERVICE_IMPACT
    assert classify("ip address 10.1.1.1 255.255.255.0") == CONFIG
    assert classify("frobnicate the thing") == UNCLASSIFIED
    assert classify("") == UNCLASSIFIED


def test_write_command_in_check_phase_is_blocking():
    result = codes([step("s1", "before", "shutdown"), step("s2", "after", "ip address 1.1.1.1 255.255.255.0")])
    assert result == [("s1", "RISK-WRITE-IN-CHECK", "ERROR"), ("s2", "RISK-WRITE-IN-CHECK", "ERROR")]


def test_show_in_check_phase_is_clean():
    assert codes([step("s1", "before", "show running-config"), step("s2", "after", "display ip routing-table")]) == []


def test_reload_without_isolation_is_blocking():
    assert codes([step("s1", "change", "reload")]) == [("s1", "RISK-NO-ISOLATION", "ERROR")]


def test_reload_after_isolation_on_same_node_passes_isolation_rule():
    result = codes([step("s1", "change", "shutdown"), step("s2", "change", "reload")])
    assert ("s2", "RISK-NO-ISOLATION", "ERROR") not in result


def test_isolation_on_other_node_does_not_cover_reload():
    result = codes([step("s1", "change", "shutdown", node="PE2"), step("s2", "change", "reload", node="PE1")])
    assert ("s2", "RISK-NO-ISOLATION", "ERROR") in result


def test_destructive_and_broad_scope():
    result = codes([step("s1", "change", "write erase"), step("s2", "change", "clear bgp *")])
    assert ("s1", "RISK-DESTRUCTIVE", "ERROR") in result
    assert ("s2", "RISK-BROAD-SCOPE", "WARNING") in result


def test_unknown_command_is_flagged_not_assumed_safe():
    assert codes([step("s1", "change", "frobnicate")]) == [("s1", "RISK-UNCLASSIFIED", "INFO")]


def test_rollback_phase_writes_are_allowed():
    assert codes([step("s1", "rollback", "ip address 1.1.1.1 255.255.255.0")]) == []


def test_mode_switch_and_save_commands_are_not_writes():
    for cmd in ("end", "exit", "configure terminal", "conf t", "system-view", "copy running-config startup-config", "write memory"):
        assert classify(cmd) == CONTEXT, cmd
    assert codes([step("s1", "before", "configure terminal"), step("s2", "after", "end")]) == []
    # the command that follows the mode switch is still judged
    assert codes([step("s1", "before", "configure terminal"), step("s2", "before", "ip route 10.0.0.0/8 Vlan1 1.1.1.1")]) == [("s2", "RISK-WRITE-IN-CHECK", "ERROR")]
    # saving config is not a reload and must not need isolation
    assert codes([step("s1", "change", "copy running-config startup-config")]) == []
