import json
from pathlib import Path

import httpx
import pytest

from app.advisor import criteria as C
from app.advisor import criteria_eval
from app.kb import precedents
from app.kb.feedback import KBStore
from app.kb.schemas import CRFeatures, bucket_keys

FOLDER = Path(__file__).resolve().parents[1] / "cab-assistant" / "CR_CASE_FOLDER_OK_01"


def feats(actions=("route_change",), roles=("AGG",), domain="IP"):
    return CRFeatures(domain=domain, actions=actions, node_roles=roles)


def put(store, cid, cr, f, verdict, reason="", machine="PASS"):
    store.record_verdict(cid, cr, f, bo_verdict=verdict, machine_verdict=machine, reason=reason or "đã xem xét kỹ")


def test_most_specific_group_comes_first_and_own_cr_is_excluded(tmp_path):
    store = KBStore(tmp_path / "a.db")
    put(store, "c1", "CR_A", feats(roles=("PE",)), "FAIL")                      # chỉ chung IP|route_change
    put(store, "c1", "CR_B", feats(roles=("AGG",)), "FAIL")                     # chung cả vai trò AGG
    put(store, "c1", "CR_SELF", feats(roles=("AGG",)), "FAIL")
    put(store, "c1", "CR_OTHER", feats(actions=("reload",), domain="CNTT"), "FAIL")   # khác hẳn
    got = precedents.similar(tmp_path / "a.db", "c1", bucket_keys(feats()), exclude_cr="CR_SELF")
    assert [g["cr_id"] for g in got] == ["CR_B", "CR_A"] and got[0]["bucket"] == "IP|route_change|AGG" and got[1]["bucket"] == "IP|route_change"


def test_both_sides_are_kept_when_decisions_disagree(tmp_path):
    store = KBStore(tmp_path / "a.db")
    for i in range(4):
        put(store, "c1", f"CR_F{i}", feats(), "FAIL")
    put(store, "c1", "CR_P", feats(roles=("PE",)), "PASS", reason="Đã có mô tả ở Guide", machine="FAIL")
    got = precedents.similar(tmp_path / "a.db", "c1", bucket_keys(feats()), exclude_cr="X")
    assert len(got) == 3 and {g["bo_verdict"] for g in got} == {"FAIL", "PASS"}


def test_no_precedent_means_empty_text_and_other_criteria_are_not_mixed(tmp_path):
    store = KBStore(tmp_path / "a.db")
    put(store, "other", "CR_A", feats(), "FAIL")
    assert precedents.for_criteria(tmp_path / "a.db", ["c1"], bucket_keys(feats()), exclude_cr="X") == {}
    assert precedents.render({}) == ""
    text = precedents.render({"c1": [{"cr_id": "CR_A", "bucket": "IP", "bo_verdict": "PASS", "machine_verdict": "FAIL", "reason": "ổn"}]})
    assert text.startswith("##### PRECEDENTS") and "BO: PASS (máy: FAIL) · lý do: ổn" in text


@pytest.fixture
def llm(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "k")
    monkeypatch.setenv("LLM_MODEL_NAME", "m")
    monkeypatch.setenv("LLM_BASE_URL", "https://fixture.invalid/v1")
    seen = []

    def handler(request):
        seen.append(json.loads(request.content)["messages"])
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps({"grades": []})}}], "usage": {"total_tokens": 1}})
    return httpx.Client(transport=httpx.MockTransport(handler)), seen


@pytest.mark.skipif(not FOLDER.is_dir(), reason="sample CR folder missing")
def test_prompt_is_unchanged_without_precedents_and_gains_one_section_with_them(tmp_path, llm):
    client, seen = llm
    catalog = C.CriteriaStore(tmp_path / "a.db").list()
    criteria_eval.evaluate(FOLDER, catalog, client=client, runs=1)
    assert seen, "LLM phải được gọi cho tiêu chí code chưa chấm được"
    plain_system, plain_user = seen[0][0]["content"], seen[0][1]["content"]
    assert "PRECEDENTS" not in plain_system and "PRECEDENTS" not in plain_user
    pending = [line.split(":")[0][2:] for line in plain_user.split("##### CRITERIA TO GRADE\n")[1].split("\n\n")[0].split("\n")]
    seen.clear()
    prec = {pending[0]: [{"cr_id": "CR_A", "bucket": "IP", "bo_verdict": "FAIL", "machine_verdict": "PASS", "reason": "thiếu mô tả"}]}
    criteria_eval.evaluate(FOLDER, catalog, client=client, runs=1, precedents=prec)
    system, user = seen[0][0]["content"], seen[0][1]["content"]
    assert system.startswith(plain_system) and "PRECEDENTS: earlier decisions" in system
    assert user.count("##### PRECEDENTS") == 1 and "thiếu mô tả" in user
    assert user.replace(precedents.render(prec) + "\n\n", "") == plain_user


def test_engine_version_was_bumped_for_the_prompt_change():
    from app.advisor.versions import ENGINE_VERSION
    assert ENGINE_VERSION >= "2026.10.18.1"


def test_service_collects_precedents_by_the_cr_own_features(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from app.advisor.service import AdvisorService
    monkeypatch.setenv("AUTOCAB_DCIM_SOURCE", "off")
    store = C.CriteriaStore(tmp_path / "a.db")
    kb = KBStore(tmp_path / "a.db")
    put(kb, "crit-blast-radius", "CR_OLD", CRFeatures(domain="IP", actions=("reload",), node_roles=("UNKNOWN",)), "FAIL", "Không mô tả bán kính ảnh hưởng")
    snapshot = SimpleNamespace(source_cr_id="CR_NEW", parsed={"gnoc": {"scope": "IP"}, "scripts": [{"steps": [{"phase": "change", "command": "reload", "node": "N1"}], "nodes": []}]})
    got = AdvisorService()._precedents(snapshot, store)
    assert list(got) == ["crit-blast-radius"] and got["crit-blast-radius"][0]["cr_id"] == "CR_OLD"
    snapshot.parsed = {"gnoc": {"scope": "CNTT"}, "scripts": []}
    assert AdvisorService()._precedents(snapshot, store) == {}
