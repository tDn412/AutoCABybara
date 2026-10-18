"""Capability endpoints: overview, blast radius, scenario review (code + cited AI), chat with tools, MCP, NetChat stub."""
import json
import shutil
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.advisor.store import AdvisorStore
from app.api import cab_common, cab_compat
from app.capabilities import scenario_review
from app.cr import detail as cr_detail
from app.cr.repository import CRRepository
from app.cr.sources import upsert_folder_cr
from app.knowledge import index as knowledge
from app.llm import gateway
from app.storage.artifact_store import ArtifactStore

CASE = Path(__file__).resolve().parents[1] / "data" / "benchmarks" / "cases" / "CR_BM_BASE"
HEADERS = {"Host": "127.0.0.1:8000", "X-CAB-Demo": "1"}
URL = "/api/crs/CR_BM_BASE"


@pytest.fixture
def client(tmp_path, monkeypatch):
    if not CASE.is_dir():
        pytest.skip("benchmark CR folder missing")
    cr_detail.SOURCES.clear()
    cr_detail.BUNDLES.clear()
    folder = tmp_path / "CR_BM_BASE"
    shutil.copytree(CASE, folder)
    monkeypatch.setattr(cab_common, "_DATA_DIR", tmp_path / "cab")
    monkeypatch.setenv("LLM_API_KEY", "")
    monkeypatch.delenv("AUTOCAB_NETCHAT_BOT_TOKEN", raising=False)
    repo = CRRepository(tmp_path / "autocab.db")
    upsert_folder_cr("CR_BM_BASE", folder, repo, ArtifactStore(tmp_path / "artifacts"))
    app = FastAPI()
    app.include_router(cab_compat.router)
    app.state.cr_repository = repo
    app.state.advisor_store = AdvisorStore(tmp_path / "advisor.db")
    with TestClient(app, headers=HEADERS) as test_client:
        yield test_client
    cr_detail.SOURCES.clear()


@pytest.fixture
def llm_on(monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "https://gw.test/v1")
    monkeypatch.setenv("LLM_MODEL_NAME", "m")
    monkeypatch.setenv("LLM_API_KEY", "k")


def test_catalogue_lists_capabilities_and_vipa_tools(client):
    names = [c["name"] for c in client.get("/api/capabilities").json()]
    assert {"get_cr_overview", "get_blast_radius", "get_scenario_review", "search_documents", "get_mop_steps"} <= set(names)
    assert "vipa_run_show" in names


def test_overview_counts_qd1703_groups_and_cross_checks(client):
    body = client.get(URL + "/overview").json()
    assert body["counts"]["steps"] > 0 and body["counts"]["units"] >= 1
    assert len(body["qd1703"]["groups"]) == 10
    assert {g["status"] for g in body["qd1703"]["groups"]} <= {"PASS", "FAIL", "NOT_EVALUABLE", "NOT_APPLICABLE"}
    assert body["cross_checks"]
    assert client.get("/api/crs/CR_UNKNOWN/overview").status_code == 404


def test_blast_radius_and_disabled_inventory(client, monkeypatch):
    body = client.get(URL + "/blast-radius").json()
    assert body["nodes"] and {"resolution", "effect", "redundancy"} <= set(body["nodes"][0])
    monkeypatch.setenv("AUTOCAB_DCIM_SOURCE", "off")
    assert client.get(URL + "/blast-radius").status_code == 409


def test_scenario_review_code_layer_and_llm_required(client):
    body = client.get(URL + "/scenario-review").json()
    assert body["units"] and all("code_findings" in u for u in body["units"])
    assert body["units"][0]["llm"]["status"] == "UNAVAILABLE"
    assert client.post(URL + "/scenario-review", json={}).status_code == 503


def test_ai_review_keeps_only_issues_that_quote_their_step(client, llm_on, monkeypatch):
    def fake_chat(_client, _system, messages, *args):
        request = json.loads(messages[-1]["content"])
        first = request["steps"][0].split(" | ")
        quote = first[3][:12] if len(first) > 3 and first[3].strip() else None
        issues = [{"type": "SYNTAX", "severity": "HIGH", "ref": "S1", "quote": quote, "problem": "p", "suggestion": "s"},
                  {"type": "FIT", "severity": "LOW", "ref": "S1", "quote": "không có trong bước", "problem": "x", "suggestion": ""},
                  {"type": "COMPLETENESS", "severity": "MEDIUM", "ref": None, "quote": None, "problem": "Thiếu kiểm tra sau", "suggestion": "Thêm"}]
        return json.dumps({"verdict": "CAN_SUA", "summary": "tóm tắt", "issues": issues}), 5

    monkeypatch.setattr(gateway, "chat", fake_chat)
    started = client.post(URL + "/scenario-review", json={})
    assert started.status_code == 202 and started.json()["started"] >= 1
    units = [u for u in client.get(URL + "/scenario-review").json()["units"] if u["llm"].get("status") == "COMPLETE"]
    assert units
    llm = units[0]["llm"]
    assert llm["dropped"] >= 1 and all(i["type"] != "FIT" for i in llm["issues"])
    assert any(i["type"] == "COMPLETENESS" and i["source"] is None for i in llm["issues"])
    assert client.post(URL + "/scenario-review", json={}).json()["started"] == 0           # cached


def test_chat_runs_tools_and_marks_unverified_citations(client, llm_on, monkeypatch):
    calls = []

    def fake_complete(_client, messages, tools=None, *args, **kwargs):
        calls.append(messages)
        if len(calls) == 1:
            assert any(t["function"]["name"] == "search_documents" for t in tools)
            return {"role": "assistant", "content": "", "tool_calls": [{"id": "c1", "type": "function",
                    "function": {"name": "search_documents", "arguments": json.dumps({"query": "cặp dự phòng active standby", "scope": "policy"})}}]}, 3
        tool = json.loads(messages[-1]["content"])
        ref = tool["passages"][0]["ref"]
        return {"role": "assistant", "content": f"Tôi đã tra cứu xong.\n\nTheo quy định [{ref}] và [Không:Có]."}, 4

    monkeypatch.setattr(gateway, "complete", fake_complete)
    body = client.post(URL + "/chat", json={"messages": [{"role": "user", "content": "Quy định về cặp dự phòng?"}]}).json()
    assert body["status"] == "COMPLETE", body
    assert body["tools"][0]["name"] == "search_documents"
    assert body["answer"].startswith("Theo quy định")                                     # lead-in removed
    verified = {c["ref"]: c["verified"] for c in body["citations"]}
    assert verified.pop("Không:Có") is False and all(verified.values()) and verified
    assert client.post(URL + "/chat", json={"messages": [{"role": "assistant", "content": "x"}]}).status_code == 422


def test_mcp_vipa_is_read_only(client):
    rpc = lambda method, params=None: client.post("/api/mcp/vipa", json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}).json()
    assert rpc("initialize")["result"]["serverInfo"]["name"] == "vipa-demo"
    assert "vipa_run_show" in {t["name"] for t in rpc("tools/list")["result"]["tools"]}
    ok = rpc("tools/call", {"name": "vipa_run_show", "arguments": {"node": "PDL9103DCS01", "command": "show version"}})["result"]
    assert not ok["isError"] and "MÔ PHỎNG" in ok["content"][0]["text"]
    refused = rpc("tools/call", {"name": "vipa_run_show", "arguments": {"node": "PDL9103DCS01", "command": "reload"}})["result"]
    assert refused["isError"]
    assert "error" in rpc("nope")


def test_mcp_autocab_takes_cr_id(client):
    result = client.post("/api/mcp/autocab", json={"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                                                   "params": {"name": "get_cr_overview", "arguments": {"cr_id": "CR_BM_BASE"}}}).json()["result"]
    assert not result["isError"] and json.loads(result["content"][0]["text"])["cr_id"] == "CR_BM_BASE"


def test_netchat_webhook_is_off_until_configured(client, monkeypatch):
    assert client.post("/api/channels/netchat/webhook", json={"text": "/autocab CR_BM_BASE"}).status_code == 501
    monkeypatch.setenv("AUTOCAB_NETCHAT_BOT_TOKEN", "t")
    assert client.post("/api/channels/netchat/webhook", json={"text": "/autocab CR_BM_BASE"}, headers={"X-NetChat-Token": "x"}).status_code == 401
    reply = client.post("/api/channels/netchat/webhook", json={"text": "/autocab CR_BM_BASE"}, headers={"X-NetChat-Token": "t"}).json()
    assert reply["cr_id"] == "CR_BM_BASE" and "QĐ 1703" in reply["text"]


def test_policy_search_returns_cited_passages():
    hits = knowledge.Index(knowledge.policy_passages()).search("tác động đồng thời cả 2 node active standby", k=3)
    assert hits and hits[0]["ref"].startswith("QĐ1703:L")


def test_command_family_detection():
    assert scenario_review.family("set interfaces xe-0/0/1 disable") == "Juniper"
    assert scenario_review.family("interface Vlanif242") == "Huawei"
    assert scenario_review.family("interface GigabitEthernet1/0/9") == "Cisco"
    assert scenario_review.family("config router static") == "Fortinet"
    assert scenario_review.family("commit") is None and scenario_review.family("show version") is None


def test_missing_check_claims_are_checked_against_the_mop():
    unit = {"nodes": ["A", "B"], "steps": [{"node": "A", "phase": "after"}, {"node": "A", "phase": "change"}, {"node": "B", "phase": "change"}]}
    shared = {"before": [], "after": ["B"]}
    wrong = {"type": "COMPLETENESS", "problem": "Thiếu bước kiểm tra sau tác động cho A, B"}
    right = {"type": "COMPLETENESS", "problem": "Thiếu bước kiểm tra trước tác động cho A"}
    result = scenario_review.filter_contradicted({"issues": [wrong, right]}, unit, shared)
    assert result["issues"] == [right] and result["contradicted"] == 1


def test_impact_map_lists_scheduled_crs_and_follows_live_changes(client, monkeypatch, tmp_path):
    from app.compat import gnoc_source
    from app.connectors import dcim_live
    mock = tmp_path / "gnoc.json"
    mock.write_text(json.dumps({"CR_BM_BASE": {"title": "BM", "start_at": "20/10/2026 00:00:00", "end_at": "20/10/2026 03:00:00",
                                               "nodes": [], "status": "Chờ CAB thẩm định"}}), encoding="utf-8")
    monkeypatch.setattr(gnoc_source, "MOCK_FILE", mock)
    cr_detail.SOURCES.clear(); cr_detail.BUNDLES.clear()
    upsert_folder_cr("CR_BM_BASE", tmp_path / "CR_BM_BASE", client.app.state.cr_repository, ArtifactStore(tmp_path / "artifacts"))
    body = client.get("/api/impact-map").json()
    assert body["available"] and body["devices"] and body["services"]
    assert [c["cr_id"] for c in body["crs"]] == ["CR_BM_BASE"] and body["nights"][0]["date"] == "2026-10-20"
    try:
        event = client.post("/api/impact-map/simulate", json={"action": "device_down", "device": "PVN9103PEC02"}).json()
        assert event["kind"] == "DEVICE_DOWN"
        down = {d["id"]: d["status"] for d in client.get("/api/impact-map").json()["devices"]}
        assert down["PVN9103PEC02"] == "DOWN"
        assert client.post("/api/impact-map/simulate", json={"action": "device_down", "device": "NOPE"}).status_code == 400
        assert client.post("/api/impact-map/simulate", json={"action": "add_device"}).json()["kind"] == "DEVICE_ADDED"
        assert "PVN9103PEC03" in {d["id"] for d in client.get("/api/impact-map").json()["devices"]}
    finally:
        dcim_live.reset()
    assert all(d["status"] == "UP" for d in client.get("/api/impact-map").json()["devices"])


def test_workspace_chat_looks_up_crs_by_device_and_cites_cr_passages(client, llm_on, monkeypatch, tmp_path):
    """Tổng quan chat: per-CR tools take a short cr_id; search covers every CR with CR-prefixed refs; SSE streams tool steps."""
    from app.compat import gnoc_source
    mock = tmp_path / "gnoc.json"
    mock.write_text(json.dumps({"CR_BM_BASE": {"title": "BM", "start_at": "20/10/2026 00:00:00", "end_at": "20/10/2026 03:00:00",
                                               "nodes": [], "status": "Chờ CAB thẩm định"}}), encoding="utf-8")
    monkeypatch.setattr(gnoc_source, "MOCK_FILE", mock)
    cr_detail.SOURCES.clear(); cr_detail.BUNDLES.clear()
    upsert_folder_cr("CR_BM_BASE", tmp_path / "CR_BM_BASE", client.app.state.cr_repository, ArtifactStore(tmp_path / "artifacts"))
    script = [("list_crs", {"night": "2026-10-20"}), ("get_cr_overview", {"cr_id": "BM_BASE"}),
              ("search_knowledge", {"query": "rollback", "scope": "cr"}), ("get_blast_radius", {"cr_id": "CR_NOPE"})]
    seen = []

    def fake_complete(_client, messages, tools=None, *args, **kwargs):
        names = {t["function"]["name"] for t in tools}
        assert {"list_crs", "find_crs_by_device", "search_knowledge", "get_cr_overview"} <= names and "search_documents" not in names
        if messages[-1]["role"] == "tool":
            seen.append(json.loads(messages[-1]["content"]))
        if len(seen) < len(script):
            name, args = script[len(seen)]
            return {"role": "assistant", "content": "", "tool_calls": [{"id": f"c{len(seen)}", "type": "function",
                    "function": {"name": name, "arguments": json.dumps(args)}}]}, 1
        ref = seen[2]["passages"][0]["ref"]
        return {"role": "assistant", "content": f"CR_BM_BASE chạy đêm 20/10 [AutoCAB], rollback [{ref}]."}, 1

    monkeypatch.setattr(gateway, "complete", fake_complete)
    body = client.post("/api/chat", json={"messages": [{"role": "user", "content": "Đêm 20/10 có CR nào?"}]}).json()
    assert body["status"] == "COMPLETE", body
    assert [c["cr_id"] for c in seen[0]["crs"]] == ["CR_BM_BASE"]
    assert seen[1]["cr_id"] == "CR_BM_BASE" and seen[1]["qd1703"]                       # short id resolved
    assert seen[2]["passages"] and all(p["ref"].startswith("CR_BM_BASE/") for p in seen[2]["passages"])
    assert "error" in seen[3]                                                           # unknown CR is reported, not raised
    assert [t["ok"] for t in body["tools"]] == [True, True, True, False]
    assert all(c["verified"] for c in body["citations"]) and len(body["citations"]) == 2

    seen.clear()
    with client.stream("POST", "/api/chat/stream", json={"messages": [{"role": "user", "content": "x"}]}) as response:
        text = "".join(response.iter_text())
    events = [json.loads(line[6:]) for line in text.splitlines() if line.startswith("data: ")]
    assert [e["type"] for e in events] == ["tool"] * 4 + ["answer"] and events[0]["name"] == "list_crs"
    assert client.post("/api/chat", json={"messages": [{"role": "assistant", "content": "x"}]}).status_code == 422


def test_workspace_chat_without_llm_is_unavailable(client):
    body = client.post("/api/chat", json={"messages": [{"role": "user", "content": "x"}]}).json()
    assert body["status"] == "UNAVAILABLE"


def test_title_tags_are_not_citations():
    from app.chat import service
    cites = service.citations("CR (" "[Manual] Khai báo) [AutoCAB] [Bịa:Ref]", {"AutoCAB": {"kind": "AutoCAB", "title": "t", "text": ""}}, set())
    assert [(c["ref"], c["verified"]) for c in cites] == [("AutoCAB", True), ("Bịa:Ref", False)]
