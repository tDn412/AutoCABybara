import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.advisor import criteria as C
from app.advisor.store import AdvisorStore
from app.api import cab_common, cab_compat, cab_kb
from app.cr.repository import CRRepository
from app.kb.feedback import KBStore
from app.samples.cab_cases import seed
from app.storage.artifact_store import ArtifactStore

CR = "CR_CASE_05_HA_BOTH"
POST = {"Origin": "http://127.0.0.1:8000", "X-CAB-Demo": "1"}
LATEST = {"advisory_id": "adv-1", "stale": False, "ai_review": {"scoreboard": [{"criterion_id": "crit-blast-radius", "verdict": "FAIL", "method": "llm"}]}}


class FakeRuntime:
    def __init__(self, *a, **k):
        self.ctx = {"gnoc": {"scope": "IP"}, "nodes": [], "mops": [{"steps": [{"phase": "change", "command": "reload", "node": "N1"}]}]}
        self.inventory = None


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(cab_common, "_DATA_DIR", tmp_path / "cab")
    (tmp_path / "cab" / "uploads").mkdir(parents=True)
    monkeypatch.setattr(cab_kb, "CRRuntime", FakeRuntime)
    state = {"latest": dict(LATEST)}
    monkeypatch.setattr(cab_common, "_detail", lambda cr_id, request: {"autocab": {"latest": state["latest"]}})
    app = FastAPI()
    app.include_router(cab_compat.router)
    app.state.cr_repository = CRRepository(tmp_path / "a.db")
    app.state.advisor_store = AdvisorStore(tmp_path / "adv.db")
    app.state.artifact_store = ArtifactStore(tmp_path / "art")
    app.state.criteria_store = C.CriteriaStore(tmp_path / "a.db")
    seed(app.state.cr_repository)
    client = TestClient(app, headers={"Host": "127.0.0.1:8000"})
    return client, KBStore(tmp_path / "a.db"), state, app


def verdict(client, **body):
    base = {"bo_verdict": "FAIL", "advisory_id": "adv-1", "reason": ""}
    return client.post(f"/api/crs/{CR}/criteria/crit-blast-radius/verdict", json={**base, **body}, headers=POST)


def test_verdict_agreeing_with_machine_needs_no_reason(env):
    client, store, _, _ = env
    r = verdict(client)
    assert r.status_code == 200 and r.json()["saved"] and "IP|reload|UNKNOWN" in r.json()["buckets"]
    row = store.latest_verdicts("crit-blast-radius")[CR]
    assert row["machine_verdict"] == "FAIL" and row["bo_verdict"] == "FAIL" and "IP|reload" in json.loads(row["bucket_keys"])


def test_verdict_differing_from_machine_requires_reason(env):
    client, store, _, _ = env
    assert verdict(client, bo_verdict="PASS").status_code == 422
    assert verdict(client, bo_verdict="PASS", reason="ok").status_code == 422          # dưới 3 ký tự
    assert verdict(client, bo_verdict="PASS", reason="Đã có mô tả ở Guide").status_code == 200
    assert store.latest_verdicts("crit-blast-radius")[CR]["reason"] == "Đã có mô tả ở Guide"
    assert verdict(client, bo_verdict="MAYBE").status_code == 422


def test_verdict_rejects_stale_or_wrong_advisory_and_unknown_ids(env):
    client, _, state, _ = env
    assert verdict(client, advisory_id="adv-old").status_code == 409
    state["latest"]["stale"] = True
    assert verdict(client).status_code == 409
    state["latest"]["stale"] = False
    assert client.post("/api/crs/NOPE/criteria/crit-blast-radius/verdict", json={"bo_verdict": "FAIL"}, headers=POST).status_code == 404
    assert client.post(f"/api/crs/{CR}/criteria/nope/verdict", json={"bo_verdict": "FAIL"}, headers=POST).status_code == 404
    assert client.post(f"/api/crs/{CR}/criteria/crit-blast-radius/verdict", json={"bo_verdict": "FAIL"}).status_code == 403


def test_changing_mind_keeps_history_and_latest_wins(env):
    client, store, _, _ = env
    verdict(client)
    verdict(client, bo_verdict="PASS", reason="Đổi ý sau khi xem Guide")
    assert store.latest_verdicts("crit-blast-radius")[CR]["bo_verdict"] == "PASS"
    import sqlite3
    assert sqlite3.connect(store.path).execute("select count(*) from kb_verdicts").fetchone()[0] == 2


def applicability(client, **body):
    return client.post(f"/api/crs/{CR}/criteria/crit-blast-radius/applicability", json=body, headers=POST)


def test_contextual_needs_a_known_dependency(env):
    client, store, _, app = env
    assert applicability(client, choice="CONTEXTUAL").status_code == 422
    assert applicability(client, choice="CONTEXTUAL", reason="ok").status_code == 422
    assert applicability(client, choice="CONTEXTUAL", depends_on=["colour"]).status_code == 422
    assert applicability(client, choice="MAYBE").status_code == 422
    ok = applicability(client, choice="CONTEXTUAL", depends_on=["actions", "node_roles"])
    assert ok.status_code == 200
    row = store.latest_applicability("crit-blast-radius")[CR]
    assert json.loads(row["depends_on"]) == ["actions", "node_roles"] and row["choice"] == "CONTEXTUAL"
    assert app.state.criteria_store.counts("crit-blast-radius")["CONTEXTUAL"] == 1       # phiếu cũ vẫn được ghi song song


def test_applicability_unknown_cr_or_criterion(env):
    client, *_ = env
    assert client.post("/api/crs/NOPE/criteria/crit-blast-radius/applicability", json={"choice": "REQUIRED"}, headers=POST).status_code == 404
    assert client.post(f"/api/crs/{CR}/criteria/nope/applicability", json={"choice": "REQUIRED"}, headers=POST).status_code == 404


def test_migration_copies_old_votes_once(env):
    client, store, _, app = env
    app.state.criteria_store.vote("crit-blast-radius", CR, "REQUIRED", "bo1")
    app.state.criteria_store.vote("crit-check-measurable", CR, "CONTEXTUAL", "bo1")
    assert store.migrate_old_votes() == 2 and store.migrate_old_votes() == 0
    assert store.latest_applicability("crit-blast-radius")[CR]["source"] == "migrated"
    assert json.loads(store.latest_applicability("crit-check-measurable")[CR]["depends_on"]) == ["unspecified"]


def test_contextual_with_only_a_reason_marks_a_missing_feature(env):
    client, store, _, _ = env
    assert applicability(client, choice="CONTEXTUAL", reason="Tùy lưu lượng thực tế của tuyến").status_code == 200
    row = store.latest_applicability("crit-blast-radius")[CR]
    assert json.loads(row["depends_on"]) == [] and row["reason"] == "Tùy lưu lượng thực tế của tuyến"


def test_queue_items_carry_my_latest_kb_answers(env):
    client, store, _, app = env
    verdict(client, bo_verdict="PASS", reason="Đã có mô tả ở Guide")
    applicability(client, choice="REQUIRED")
    queue = cab_common._criteria_queue(app.state.criteria_store, CR, {"ai_review": {"criteria": [{"criterion_id": "crit-blast-radius", "instances": []}]}})
    item = (queue["pending"] + queue["violations"] + queue["passed"] + queue["settled"])[0]
    assert item["my_verdict"] == {"bo_verdict": "PASS", "reason": "Đã có mô tả ở Guide"}
    assert item["my_applicability"] == {"choice": "REQUIRED", "depends_on": [], "reason": ""}
