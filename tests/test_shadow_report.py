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
