from pathlib import Path

import pytest

from app.compat.bo_bundles import load_bundle
from app.mop.crosscheck import analyze, build_table

CR = Path(__file__).resolve().parents[2] / "cab-assistant" / "CR_NORMAL_IP_20025594869"


def step(phase, node, command, expected="", source="Execute!E1", uid=None):
    return {"phase": phase, "node": node, "command": command, "expected": expected, "source": source, "uid": uid or f"{phase}-{command[:12]}",
            "kind": "READ_CANDIDATE" if command.split()[0] in ("show", "get") else "WRITE"}


def codes(findings):
    return sorted(f.code for f in findings)


def test_after_check_must_look_at_the_changed_vrf():
    steps = [step("change", "N1", "configure terminal"), step("change", "N1", "vrf context A"), step("change", "N1", "ip route 10.1.0.0/16 Vlan1 1.1.1.1"), step("change", "N1", "end"),
             step("rollback", "N1", "no ip route 10.1.0.0/16 Vlan1 1.1.1.1"),
             step("after", "N1", "show ip route 10.1.0.0/16 vrf B")]
    assert "XCHK-AFTER-VRF" in codes(analyze(steps))
    steps[-1] = step("after", "N1", "show ip route 10.1.0.0/16 vrf A")
    assert "XCHK-AFTER-VRF" not in codes(analyze(steps))


def test_expected_next_hop_must_match_configured_next_hop():
    steps = [step("change", "N2", "ip route 10.1.0.0/16 Vlan9 10.240.242.6"), step("rollback", "N2", "no ip route 10.1.0.0/16 Vlan9 10.240.242.6"),
             step("after", "N2", "show ip route 10.1.0.0/16", "Có route về next-hop 10.240.242.2")]
    found = [f for f in analyze(steps) if f.code == "XCHK-EXPECTED-NEXTHOP"]
    assert found and "10.240.242.6" in found[0].title


def test_remove_before_add_and_rollback_symmetry():
    steps = [step("change", "N3", "no ip route 10.1.0.0/16 Vlan1 1.1.1.1"), step("change", "N3", "ip route 10.1.0.0/16 Vlan2 2.2.2.2"),
             step("rollback", "N3", "ip route 10.1.0.0/16 Vlan1 1.1.1.1")]
    got = codes(analyze(steps))
    assert "XCHK-REMOVE-BEFORE-ADD" in got and got.count("XCHK-ROLLBACK-ASYM") == 1  # the added route has no inverse
    steps = [step("change", "N3", "ip route 10.1.0.0/16 Vlan2 2.2.2.2"), step("change", "N3", "no ip route 10.1.0.0/16 Vlan1 1.1.1.1"),
             step("rollback", "N3", "ip route 10.1.0.0/16 Vlan1 1.1.1.1"), step("rollback", "N3", "no ip route 10.1.0.0/16 Vlan2 2.2.2.2")]
    assert "XCHK-REMOVE-BEFORE-ADD" not in codes(analyze(steps)) and "XCHK-ROLLBACK-ASYM" not in codes(analyze(steps))


def test_manual_step_and_health_check_coverage():
    steps = [step("change", "N4", "# FT thực hiện đấu nối dây"), step("before", "N4", "show version", source="Check Before Change!E9")]
    got = codes(analyze(steps, [{"name": "N4", "ip": "10.0.0.4"}, {"name": "N5", "ip": "10.0.0.5"}]))
    assert "XCHK-MANUAL-STEP" in got and got.count("XCHK-NO-CHECKS") == 2  # N4 lacks the after sheet check, N5 lacks both


def test_context_commands_are_not_rollback_gaps():
    steps = [step("change", "N6", "configure terminal"), step("change", "N6", "end"), step("change", "N6", "copy running-config startup-config")]
    assert "XCHK-ROLLBACK-ASYM" not in codes(analyze(steps))


def test_table_groups_by_node_and_phase():
    text = build_table([step("before", "N7", "show a", source="S!E1"), step("change", "N7", "ip route 1.0.0.0/8 Vlan1 9.9.9.9", source="S!E2")])
    assert "### NODE N7" in text and "[S!E1] show a" in text and "ROLLBACK (theo thứ tự): (không có)" in text


@pytest.mark.skipif(not CR.is_dir(), reason="sample CR folder missing")
def test_real_cr_findings():
    bundle = load_bundle(CR)
    mop = bundle["mop"]
    findings = analyze(mop["steps"], mop["declared_nodes"], bundle["tests"], bundle["guides"])
    by = {}
    for f in findings:
        by.setdefault(f.code, []).append(f.title)
    # wrong-table ERROR only where a post-check looks at the changed prefix in another VRF (BYP03/04: VRF_IPMS_CORE vs OUTSIDE)
    assert sorted({t.split(":")[0] for t in by["XCHK-AFTER-VRF"]}) == ["PDL9103BYP03", "PDL9103BYP04"]
    assert any(t.startswith("PDL9103DCS02") and "10.240.242.6" in t for t in by["XCHK-EXPECTED-NEXTHOP"])
    assert sorted(t.split()[0] for t in by["XCHK-NO-CHECKS"]) == ["PDL9103FWD03", "PDL9103IFW09"]
    assert len(by["XCHK-REMOVE-BEFORE-ADD"]) == 6 and len(by["XCHK-MANUAL-STEP"]) == 1 and "XCHK-ROLLBACK-ASYM" not in by


def _fake_llm(responses):
    """httpx client whose chat completions return canned JSON per perspective (identified by the system prompt)."""
    import json

    import httpx

    def handler(request):
        body = json.loads(request.content)
        system = body["messages"][0]["content"]
        key = next(k for k in ("what does this CR actually do", "is the order of operations", "do the pre-checks") if k in system)
        calls = responses[key]
        item = calls.pop(0) if len(calls) > 1 else calls[0]
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(item)}}], "usage": {"total_tokens": 10}})
    return httpx.Client(transport=httpx.MockTransport(handler))


@pytest.mark.skipif(not CR.is_dir(), reason="sample CR folder missing")
def test_structured_opinion_votes_filters_and_caps_llm_severity(monkeypatch):
    from app.advisor import decision_opinion as d
    monkeypatch.setenv("LLM_MODEL_NAME", "m")
    monkeypatch.setenv("LLM_API_KEY", "k")
    real_evidence = "Không ảnh hưởng dịch vụ"
    safety_a = {"issues": [
        {"title": "Không mô tả bán kính ảnh hưởng khi CR dở dang", "severity": "BLOCKING", "category": "UNCLEAR_IMPACT", "detail": "d", "evidence": "terminal length 0"},
        {"title": "Chỉ một lượt nêu", "severity": "MAJOR", "category": "OTHER", "detail": "d", "evidence": "show logging"},
        {"title": "Bịa dẫn chứng", "severity": "MAJOR", "category": "OTHER", "detail": "d", "evidence": "reload device now"},
        {"title": "Thiếu rollback cho FWD03", "severity": "MAJOR", "category": "MISSING_ROLLBACK", "detail": "d", "evidence": "config router static"}]}
    safety_b = {"issues": [{"title": "Không mô tả bán kính ảnh hưởng khi CR dở dang", "severity": "BLOCKING", "category": "UNCLEAR_IMPACT", "detail": "d", "evidence": "terminal length 0"}]}
    empty = {"summary": "CR thêm tuyến cho MYTEL.", "issues": [], "uncertainties": ["cần LLD"]}
    out = d.ask_structured(CR, runs=2, client=_fake_llm({
        "what does this CR actually do": [empty], "is the order of operations": [safety_a, safety_b], "do the pre-checks": [empty]}))
    assert out["status"] == "COMPLETE" and out["calls"] == 6
    op = out["opinion"]
    llm = {i["title"]: i for i in op["issues"] if i["source"].startswith("llm")}
    confirmed = llm["Không mô tả bán kính ảnh hưởng khi CR dở dang"]
    assert confirmed["severity"] == "MAJOR" and confirmed["votes"] == "2/2"          # model cannot block
    assert llm["Chỉ một lượt nêu"]["severity"] == "MINOR" and llm["Chỉ một lượt nêu"].get("confirmed") is False
    assert "Bịa dẫn chứng" not in llm and op["dropped_unverified_issues"] >= 1        # evidence must exist in the CR
    assert "Thiếu rollback cho FWD03" not in llm and out["dropped_contradicted"] == 1  # code proved every change has its rollback
    rules = [i for i in op["issues"] if i["source"].startswith("rule:XCHK")]
    assert rules and op["decision"] == "REJECT" and "INCOMPLETE_DOCS" in op["reason_codes"]
    assert op["summary"] == "CR thêm tuyến cho MYTEL."


def test_tests_not_about_the_change_and_unparsed_test_files():
    steps = [step("change", "N8", "ip route 10.136.0.0/16 Vlan1 1.1.1.1"), step("rollback", "N8", "no ip route 10.136.0.0/16 Vlan1 1.1.1.1")]
    assert "XCHK-TEST-NOT-ABOUT-CHANGE" in codes(analyze(steps, None, [], None, "Access web site voffice.viettel.vn; login ASW09"))
    assert "XCHK-TEST-NOT-ABOUT-CHANGE" not in codes(analyze(steps, None, [], None, "ping 10.136.1.1 expect success"))
    unparsed = [{"filename": "f.Formtest.xlsx", "cases": [], "warnings": ["Chưa khớp cấu trúc bảng được hỗ trợ"]}]
    assert "XCHK-TEST-UNPARSED" in codes(analyze(steps, None, unparsed, None))


def test_placeholder_and_hash_comment_steps_are_flagged_even_with_an_expected_result():
    steps = [step("change", "N9", "ip route 10.5.0.0/16 Vlan1 <NEXT-HOP>", "ok"), step("change", "N9", "# FT thực hiện đấu nối dây", "Tác động thành công"),
             step("rollback", "N9", "no ip route 10.5.0.0/16 Vlan1 <NEXT-HOP>")]
    got = codes(analyze(steps))
    assert "XCHK-PLACEHOLDER" in got and "XCHK-MANUAL-STEP" in got


def test_rollback_order_targeted_precheck_and_verified_ok_lines():
    from app.mop.crosscheck import verified_ok
    good = [step("before", "N10", "show ip route 10.7.0.0/16", source="Execute!E1"), step("before", "N10", "show version", source="Check Before Change!E9"),
            step("change", "N10", "ip route 10.7.0.0/16 Vlan1 2.2.2.2"), step("change", "N10", "no ip route 10.7.0.0/16 Vlan1 1.1.1.1"),
            step("rollback", "N10", "ip route 10.7.0.0/16 Vlan1 1.1.1.1"), step("rollback", "N10", "no ip route 10.7.0.0/16 Vlan1 2.2.2.2"),
            step("after", "N10", "show ip route 10.7.0.0/16", source="Check After Change!E9")]
    assert not [c for c in codes(analyze(good, [{"name": "N10"}])) if c in ("XCHK-ROLLBACK-ORDER", "XCHK-NO-TARGETED-PRECHECK")]
    text = " ".join(verified_ok(good, [{"name": "N10"}]))
    assert "rollback order is safe" in text and "reads the current state" in text
    bad = [s for s in good if s["phase"] != "rollback"] + [step("rollback", "N10", "no ip route 10.7.0.0/16 Vlan1 2.2.2.2"), step("rollback", "N10", "ip route 10.7.0.0/16 Vlan1 1.1.1.1")]
    assert "XCHK-ROLLBACK-ORDER" in codes(analyze(bad))
    assert "rollback order is safe" not in " ".join(verified_ok(bad, [{"name": "N10"}]))
    no_pre = [s for s in good if not (s["phase"] == "before" and str(s["source"]).startswith("Execute"))]
    assert "XCHK-NO-TARGETED-PRECHECK" in codes(analyze(no_pre))


@pytest.mark.skipif(not CR.is_dir(), reason="sample CR folder missing")
def test_structured_review_writes_a_run_log_and_a_trail_per_issue(monkeypatch):
    from app.advisor import decision_opinion as d
    monkeypatch.setenv("LLM_MODEL_NAME", "m")
    monkeypatch.setenv("LLM_API_KEY", "k")
    issue = {"title": "Không mô tả bán kính ảnh hưởng", "severity": "MAJOR", "category": "UNCLEAR_IMPACT", "detail": "d", "evidence": "terminal length 0"}
    answer = {"summary": "s", "issues": [issue], "uncertainties": []}
    verdict_calls = []

    def handler(request):
        import json
        import httpx
        system = json.loads(request.content)["messages"][0]["content"]
        if "skeptical verifier" in system:
            verdict_calls.append(1)
            return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps({"verdict": "TRUE", "reason": "r", "proof": ""})}}], "usage": {"total_tokens": 5}})
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(answer)}}], "usage": {"total_tokens": 10}})
    import httpx
    events = []
    out = d.ask_structured(CR, runs=2, perspectives=["safety", "tests"], accurate=True, verifiers=2, client=httpx.Client(transport=httpx.MockTransport(handler)),
                           log=lambda level, code, message, data=None: events.append((level, code, message, data)))
    codes_logged = [e[1] for e in events]
    assert codes_logged[0] == "AI_FACTS" and codes_logged.count("AI_CALL") == 4 and "AI_CLUSTER" in codes_logged and "AI_VERIFY" in codes_logged and codes_logged[-1] == "AI_RESULT"
    assert next(e for e in events if e[1] == "AI_CALL")[3]["perspective"] in ("safety", "tests")
    mine = next(i for i in out["opinion"]["issues"] if i["source"].startswith("llm"))
    assert mine["confirmed"] is True and any("Nêu bởi" in line for line in mine["trail"]) and any("Kiểm chứng" in line for line in mine["trail"])
    assert len(verdict_calls) == 2 and out["calls"] == 4 + 2   # the same claim from both questions is one cluster, verified twice


def test_real_world_syntaxes_do_not_produce_false_errors():
    # Huawei: 'undo ... ' change, rollback re-adds with a trailing description
    hw = [step("change", "H1", "undo ip route-static vpn-instance VRF_A 10.60.170.0 24 Vlan-interface3023 10.29.88.164"),
          step("rollback", "H1", "ip route-static vpn-instance VRF_A 10.60.170.0 24 Vlan-interface3023 10.29.88.164 description APP")]
    assert "XCHK-ROLLBACK-ASYM" not in codes(analyze(hw))
    # a post-check that shows the changed VRF's configuration is a valid check even without the prefix in the command
    steps = [step("change", "N", "vrf context V1"), step("change", "N", "ip route 10.9.0.0/16 Vlan1 1.1.1.1"), step("rollback", "N", "no ip route 10.9.0.0/16 Vlan1 1.1.1.1"),
             step("after", "N", "show running-config vrf V1", source="Check After Change!E9")]
    got = codes(analyze(steps))
    assert "XCHK-AFTER-VRF" not in got and "XCHK-NO-TARGETED-POSTCHECK" not in got
    # generic health-checks only: warning (not error), since nothing is proven wrong
    generic = steps[:-1] + [step("after", "N", "show interface brief", source="Check After Change!E9")]
    got = codes(analyze(generic))
    assert "XCHK-NO-TARGETED-POSTCHECK" in got and "XCHK-AFTER-VRF" not in got
    # looking at the prefix in another table IS an error
    wrong = steps[:-1] + [step("after", "N", "show ip route 10.9.0.0/16 vrf V2", source="Check After Change!E9")]
    assert "XCHK-AFTER-VRF" in codes(analyze(wrong))
    # header junk in the declared node list is not a node
    assert "XCHK-NO-CHECKS" not in codes(analyze([], [{"name": "STT"}, {"name": "DANH SÁCH NODE", "ip": ""}]))


def test_fortios_config_context_is_not_a_write():
    from app.mop.command_risk import CONTEXT, classify
    for cmd in ("config global", "config vdom", "config router static", "config system interface", "configure terminal"):
        assert classify(cmd) == CONTEXT, cmd
    assert classify("configure replace flash:backup.cfg") != CONTEXT


def test_write_commands_under_a_check_named_task_stay_changes():
    import pytest as _pytest
    from pathlib import Path as _Path
    from app.compat.bo_bundles import load_bundle
    folder = _Path(__file__).resolve().parents[2] / "cab-assistant" / "CR_NORMAL_IP_20025603307"
    if not folder.is_dir():
        _pytest.skip("sample CR folder missing")
    steps = load_bundle(folder)["mop"]["steps"]
    deletes = [s for s in steps if s["command"].startswith("delete ") and s["source"].startswith("Execute!E")]
    assert deletes and {s["phase"] for s in deletes} == {"change"}


def test_chat_retries_stalled_and_failed_calls_with_a_slightly_different_request(monkeypatch):
    import json
    import httpx
    from app.advisor import decision_opinion as d
    monkeypatch.setenv("LLM_MODEL_NAME", "m")
    monkeypatch.setenv("LLM_API_KEY", "k")
    monkeypatch.setattr("app.llm.gateway.time.sleep", lambda s: None)
    seen = []

    def handler(request):
        seen.append(json.loads(request.content)["messages"][-1]["content"])
        if len(seen) == 1:
            raise httpx.ReadTimeout("stalled", request=request)
        if len(seen) == 2:
            return httpx.Response(503, json={})
        return httpx.Response(200, json={"choices": [{"message": {"content": "{\"ok\":true}"}}], "usage": {"total_tokens": 7}})
    content, used = d._chat(httpx.Client(transport=httpx.MockTransport(handler)), "sys", [{"role": "user", "content": "q"}])
    assert json.loads(content) == {"ok": True} and used == 7
    assert seen == ["q", "q\n(attempt 2)", "q\n(attempt 3)"]          # each retry differs, so a cached stuck answer cannot be returned again
    bad = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(401, json={})))
    import pytest as _p
    with _p.raises(httpx.HTTPStatusError):
        d._chat(bad, "sys", [{"role": "user", "content": "q"}])      # auth errors are not retried


def test_file_name_in_test_text_and_generic_running_config_do_not_count():
    steps = [step("change", "N", "ip route 10.50.0.0/16 Vlan1 1.1.1.1"), step("rollback", "N", "no ip route 10.50.0.0/16 Vlan1 1.1.1.1"),
             step("after", "N", "show running-config", source="Check After Change!E9"), step("after", "N", "show ip route 10.50.0.0/16 vrf CORE", source="Execute!E9")]
    got = codes(analyze(steps, None, [], None, "##### FILE ADD ROUTE 10.50.0.0-16.Formtest.xlsx\nI2=Ping and login to http://voffice.viettel.vn/"))
    assert "XCHK-TEST-NOT-ABOUT-CHANGE" in got                 # the file name is a header, not test content
    assert "XCHK-AFTER-VRF" in got                              # default-table change, but the only prefix check looks at vrf CORE


def test_rollback_that_repeats_the_change_is_blocking():
    steps = [step("change", "N4", "no ip route 10.1.0.0/16 Vlan1 1.1.1.1", source="Execute!E5"),
             step("rollback", "N4", "no ip route 10.1.0.0/16 Vlan1 1.1.1.1", source="Execute!L5")]
    found = [f for f in analyze(steps) if f.code.startswith("XCHK-ROLLBACK")]
    assert [(f.code, f.severity) for f in found] == [("XCHK-ROLLBACK-REPEATS-CHANGE", "ERROR")]
    assert "ip route 10.1.0.0/16 vlan1 1.1.1.1" in found[0].detail and found[0].refs == ("Execute!E5", "Execute!L5")
    # re-entering a container in the rollback (interface X, then its own sub-commands) is normal, not a repeat
    steps = [step("change", "N4", "interface Ethernet1/1"), step("rollback", "N4", "interface Ethernet1/1")]
    assert "XCHK-ROLLBACK-REPEATS-CHANGE" not in codes(analyze(steps))


def test_wrong_vrf_is_one_finding_at_the_context_line_and_names_the_likely_typo():
    steps = [step("before", "N5", f"show ip route 10.6.{i}.0/24 vrf APP_T6", source=f"Execute!E{i}") for i in range(2)]
    steps += [step("change", "N5", "vrf context APP_T5", source="Execute!E10", uid="ctx")]
    steps += [step("change", "N5", f"no ip route 10.6.{i}.0/24 Vlan1 1.1.1.1", source=f"Execute!E1{i + 1}") for i in range(2)]
    steps += [step("change", "N5", "end"), step("rollback", "N5", "ip route 10.6.0.0/24 Vlan1 1.1.1.1")]
    steps += [step("after", "N5", f"show ip route 10.6.{i}.0/24 vrf APP_T6", source=f"Execute!E2{i}") for i in range(2)]
    found = [f for f in analyze(steps) if f.code == "XCHK-AFTER-VRF"]
    assert len(found) == 1 and found[0].step_uid == "ctx" and found[0].refs[0] == "Execute!E10"
    assert "APP_T5 ↔ APP_T6" in found[0].title and "10.6.0.0/24, 10.6.1.0/24" in found[0].detail
    # a different VRF that is not a near name is still reported, without the typo claim
    steps[2] = step("change", "N5", "vrf context OTHER", source="Execute!E10", uid="ctx")
    found = [f for f in analyze(steps) if f.code == "XCHK-AFTER-VRF"]
    assert len(found) == 1 and "gõ nhầm" not in found[0].title


def test_moving_gateway_idc_cr_points_at_the_wrong_vrf_cell_and_the_repeated_rollback():
    folder = Path(__file__).resolve().parents[2] / "cab-assistant" / "CR_NORMAL_IP_20025404408"
    if not folder.is_dir():
        pytest.skip("sample CR folder missing")
    mop = load_bundle(folder)["mop"]
    found = analyze(mop["steps"], mop["declared_nodes"])
    vrf = [f for f in found if f.code == "XCHK-AFTER-VRF"]
    assert len(vrf) == 1 and vrf[0].refs[0] == "Execute!E143" and "VRF_APP_BSS_T5_PRI ↔ VRF_APP_BSS_T6_PRI" in vrf[0].title
    repeats = [f for f in found if f.code == "XCHK-ROLLBACK-REPEATS-CHANGE"]
    assert {f.refs for f in repeats} == {(f"Execute!E{r}", f"Execute!L{r}") for r in (144, 145, 146, 147)}
