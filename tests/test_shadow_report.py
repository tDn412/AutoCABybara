from datetime import datetime, timezone

from app.advisor.models import AdvisoryFinding, AdvisoryResult, BOSnapshot
from app.advisor.service import canonical_hash
from app.advisor.shadow import bo_outcome, machine_recommendation, report
from app.advisor.store import AdvisorStore
from app.cr.repository import CRRepository
from app.samples.cab_cases import seed
from tests.test_advisor_api import snapshot


def advisory(adv_id, severity=None, hint=None, origin="AUTOCAB_LINT"):
    findings = [AdvisoryFinding(id="f1", origin=origin, code="X", severity=severity, title="t", detail="d")] if severity else []
    return AdvisoryResult(advisory_id=adv_id, snapshot_id=snapshot()["snapshot_id"], source_cr_id="CR", source_revision="r", parse_id="p", review_revision=0, status="COMPLETE",
                          created_at=datetime.now(timezone.utc), stages=[], findings=findings, result_hash="h", ai_review={"decision_hint": hint} if hint else {})


def test_machine_recommendation_and_bo_mapping():
    assert machine_recommendation(advisory("a", "ERROR")) == "REJECT"
    assert machine_recommendation(advisory("a", "WARNING")) == "NO_BLOCKER"
    assert machine_recommendation(advisory("a", None, "REJECT")) == "REJECT"
    # an AI finding can never be the blocker by itself, whatever severity it carries
    assert machine_recommendation(advisory("a", "ERROR", origin="AUTOCAB_AI")) == "NO_BLOCKER"
    assert [bo_outcome(x) for x in ("APPROVED", "REJECTED", "NEEDS_UPDATE", "REVIEWED_DEMO")] == ["APPROVE", "REJECT", "REJECT", None]


def test_report_compares_decisions_with_machine_and_counts_feedback(tmp_path):
    repo = CRRepository(tmp_path / "a.db")
    store = AdvisorStore(tmp_path / "adv.db")
    seed(repo)
    bo = BOSnapshot.model_validate(snapshot())
    store.put_snapshot(bo, canonical_hash(bo.model_dump(mode="json")))
    snap = repo.get_latest_snapshot("CR_CASE_01_OK")["snapshot_id"]
    snap2 = repo.get_latest_snapshot("CR_CASE_02_DAYTIME")["snapshot_id"]
    for adv in (advisory("adv-1", "ERROR"), advisory("adv-2")):
        # persist through the store's own table so get_advisory finds it
        with store._connect() as db:
            db.execute("INSERT INTO advisories VALUES (?,?,?,?,?,?)", (adv.advisory_id, adv.snapshot_id, adv.advisory_id, "h", store._json(adv.model_dump(mode="json")), adv.created_at.isoformat()))
    for cr, snap_id, decision, adv_id in (("CR_CASE_01_OK", snap, "REJECTED", "adv-1"), ("CR_CASE_02_DAYTIME", snap2, "APPROVED", "adv-2")):
        repo.save_decision(cr, snap_id, file_hash="f", run_id=None, decision=decision, note="x", source_revision="r", advisory_id=adv_id, reason_codes=["OTHER"] if decision == "REJECTED" else [])
    out = report(repo, store)
    assert out["compared"] == 2 and out["agreement"] == 1.0                      # machine blocked what BO rejected, cleared what BO approved
    assert out["machine_reject_bo_approve"] == 0 and out["machine_clear_bo_reject"] == 0


def test_machine_verdict_frozen_at_decision_drives_report_coverage_and_false_clears(tmp_path):
    from app.advisor.criteria import CriteriaStore
    from app.advisor.decision_opinion import FeedbackStore
    from app.advisor.shadow import machine_at_decision
    repo = CRRepository(tmp_path / "a.db")
    store = AdvisorStore(tmp_path / "adv.db")
    seed(repo)
    snap = lambda cr: repo.get_latest_snapshot(cr)["snapshot_id"]  # noqa: E731
    shown = {"advisory_id": "adv-gone", "stale": True, "findings": [{"severity": "WARNING", "origin": "AUTOCAB_LINT", "code": "W"}],
             "ai_review": {"decision_hint": "APPROVE"}}
    frozen = machine_at_decision(shown)
    assert frozen["recommendation"] == "NO_BLOCKER" and frozen["stale"] is True and machine_at_decision(None) is None
    # the advisory is not in advisor.db: the frozen copy is what the report uses
    repo.save_decision("CR_CASE_01_OK", snap("CR_CASE_01_OK"), file_hash="f", run_id=None, decision="REJECTED", note="xyz",
                       source_revision="r", advisory_id="adv-gone", reason_codes=["OTHER"], machine_at_decision=frozen)
    repo.save_decision("CR_CASE_02_DAYTIME", snap("CR_CASE_02_DAYTIME"), file_hash="f", run_id=None, decision="NEEDS_UPDATE",
                       note="xyz", source_revision="r", advisory_id=None)
    FeedbackStore(repo.path).add("CR_ANY_UNDECIDED", "adv-x", "ai:1", "TRUE")
    FeedbackStore(repo.path).add("CR_ANY_UNDECIDED", "adv-x", "ai:2", "FALSE")
    store_c = CriteriaStore(repo.path)
    store_c.vote(store_c.list()[0]["id"], "CR_CASE_01_OK", "REQUIRED")
    out = report(repo, store)
    assert out["decisions"] == 2 and out["compared"] == 1 and out["coverage"] == 0.5
    assert out["not_compared_cr_ids"] == ["CR_CASE_02_DAYTIME"]
    assert out["false_clear_cr_ids"] == ["CR_CASE_01_OK"] and out["machine_clear_bo_reject"] == 1
    assert out["stale_at_decision"] == 1 and out["rows"][0]["stale_machine_result"] is True
    assert out["ai_feedback"] == {"TRUE": 1, "FALSE": 1}                      # labels count on every CR, decided or not
    assert out["ai_feedback_by_category"]["UNKNOWN"]["precision"] == 0.5
    assert out["criteria_votes"] == {"votes": 1, "crs": 1, "criteria": 1}


def test_shadow_report_endpoint(tmp_path, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.api import cab_compat
    app = FastAPI(); app.include_router(cab_compat.router)
    app.state.cr_repository = CRRepository(tmp_path / "a.db"); app.state.advisor_store = AdvisorStore(tmp_path / "adv.db")
    with TestClient(app, headers={"Host": "127.0.0.1:8000"}) as client:
        body = client.get("/api/shadow-report").json()
    assert body["decisions"] == 0 and body["coverage"] is None and body["rows"] == []
