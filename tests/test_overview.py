"""Overview bucket classification and aggregation (no network, no real DBs)."""
from __future__ import annotations

import json
from app.cr.repository import CRRepository

import pytest

from app.overview.service import build_overview, classify

CR_OPEN = {"id": "CR-1", "status": "Chưa xác minh"}


def stage(name: str, status: str, reasons: list[str] | None = None) -> dict:
    return {"stage": name, "status": status, "reasons": reasons or []}


def digest(stages: list[dict], high: int = 0, job_status: str = "COMPLETE", advisory_status: str | None = "COMPLETE") -> dict:
    return {"job_status": job_status, "advisory_status": advisory_status, "stages": stages,
            "high_findings": high, "findings_count": high, "error_code": None, "evaluated_at": "2026-10-07T00:00:00"}


JOB = {"job_id": "j1", "status": "COMPLETE", "source_revision": "r1"}


@pytest.mark.parametrize(
    ("cr", "job", "dig", "revision", "review", "bucket"),
    [
        ({"id": "x", "status": "Đóng"}, None, None, None, None, "CLOSED"),
        (CR_OPEN, None, None, None, None, "NOT_EVALUATED"),
        (CR_OPEN, {**JOB, "status": "QUEUED"}, digest([], job_status="QUEUED", advisory_status=None), "r1", None, "RUNNING"),
        (CR_OPEN, {**JOB, "status": "FAILED"}, digest([], job_status="FAILED", advisory_status=None), "r1", None, "JOB_FAILED"),
        (CR_OPEN, JOB, digest([stage("LINT", "COMPLETE")]), "r2", None, "STALE"),
        (CR_OPEN, JOB, digest([stage("LINT", "COMPLETE")], high=3), "r1", None, "BLOCKED"),
        (CR_OPEN, JOB, digest([stage("LINT", "FAILED")]), "r1", None, "BLOCKED"),
        (CR_OPEN, JOB, digest([stage("LINT", "COMPLETE"), stage("CAB_RULES", "NOT_EVALUABLE", ["thiếu time_window"])]), "r1", None, "INCOMPLETE"),
        (CR_OPEN, JOB, digest([stage("LINT", "COMPLETE"), stage("CAB_RULES", "COMPLETE")]), "r1", None, "READY"),
        (CR_OPEN, JOB, digest([stage("LINT", "COMPLETE")]), "r1", {"decision": "NEEDS_UPDATE", "source_revision": "r1"}, "RETURNED"),
        # A return for an older revision must not hide a CR that has since changed.
        (CR_OPEN, JOB, digest([stage("LINT", "COMPLETE")]), "r1", {"decision": "NEEDS_UPDATE", "source_revision": "r0"}, "READY"),
    ],
)
def test_classify(cr, job, dig, revision, review, bucket) -> None:
    assert classify(cr, job, dig, revision, review)[0] == bucket


def test_missing_evaluation_is_never_ready() -> None:
    assert classify(CR_OPEN, JOB, digest([]), "r1", None)[0] == "INCOMPLETE"


def test_incomplete_reason_names_the_missing_input() -> None:
    _, reason = classify(CR_OPEN, JOB, digest([stage("CAB_RULES", "NOT_EVALUABLE", ["thiếu time_window"])]), "r1", None)
    assert "CAB_RULES" in reason and "time_window" in reason


class FakeStore:
    def __init__(self, digests: dict[str, dict]) -> None:
        self._digests = digests

    def job_digests(self, job_ids: list[str]) -> dict[str, dict]:
        return {j: self._digests[j] for j in job_ids if j in self._digests}


@pytest.fixture
def cab_db(tmp_path) -> CRRepository:
    repo = CRRepository(tmp_path / 'autocab.db')
    rows = [
        ("A", "CR có cửa sổ muộn", "Đang CAB", {"start_at": "02/10/2026 00:00:00", "end_at": "02/10/2026 03:00:00"}),
        ("B", "CR có cửa sổ sớm", "Đang CAB", {"start_at": "01/10/2026 00:00:00", "end_at": "01/10/2026 03:00:00"}),
        ("C", "CR không có cửa sổ", "Đang CAB", {}),
        ("D", "CR đã đóng", "Đóng", {}),
    ]
    for cr_id, title, status, meta in rows:
        repo.upsert_cr(cr_id, 'LOCAL_FOLDER', cr_id, title=title, creator='u', unit='unit',
                       status=status, start_at=meta.get('start_at', ''), end_at=meta.get('end_at', ''))
        snapshot_id = 'snapshot-' + cr_id
        repo.put_snapshot(snapshot_id, cr_id, 'r1', 'p1', {}, '2026-10-07')
        repo.register_job(cr_id, {'job_id': f'job-{cr_id}', 'snapshot_id': snapshot_id, 'created_at': '2026-10-07'})
    return repo



def test_build_overview_counts_orders_and_hides_closed_from_action(cab_db) -> None:
    ready = digest([stage("LINT", "COMPLETE")])
    store = FakeStore({"job-A": ready, "job-B": ready, "job-C": digest([stage("CAB_RULES", "NOT_EVALUABLE")]), "job-D": ready})
    overview = build_overview(cab_db, store, {"advisor": "ready"})  # type: ignore[arg-type]

    assert overview.total == 4
    assert overview.open_total == 3
    assert overview.needs_action == 3  # READY x2 + INCOMPLETE; CLOSED excluded
    counts = {b.bucket: b.count for b in overview.buckets}
    assert counts["READY"] == 2 and counts["INCOMPLETE"] == 1 and counts["CLOSED"] == 1
    # Most urgent bucket first; within a bucket, earliest change window first (dd/mm/yyyy parsed, not string-sorted).
    assert [i.cr_id for i in overview.items] == ["C", "B", "A", "D"]
    assert overview.sources == {"advisor": "ready"}


def test_store_job_digests_summarises_without_full_payload(tmp_path) -> None:
    from app.advisor.store import AdvisorStore

    store = AdvisorStore(tmp_path / "advisor.db")
    payload = {
        "status": "PARTIAL", "created_at": "2026-10-07T00:00:00",
        "stages": [{"stage": "LINT", "status": "COMPLETE", "reasons": []}],
        "findings": [{"severity": "HIGH"}, {"severity": "LOW"}, {"severity": "HIGH"}],
    }
    with store._connect() as db:
        db.execute("INSERT INTO snapshots VALUES ('s1','CR-1','r1','h','{}','t')")
        db.execute("INSERT INTO advisories VALUES ('a1','s1','k','h',?, 't')", (json.dumps(payload),))
        db.execute("INSERT INTO advisory_jobs (job_id,snapshot_id,idempotency_key,request_hash,request_payload,status,advisory_id,created_at,updated_at)"
                   " VALUES ('j1','s1','k1','h','{}','COMPLETE','a1','t','t')")
        db.execute("INSERT INTO advisory_jobs (job_id,snapshot_id,idempotency_key,request_hash,request_payload,status,created_at,updated_at)"
                   " VALUES ('j2','s1','k2','h','{}','QUEUED','t','t')")

    digests = store.job_digests(["j1", "j2"])
    assert digests["j1"]["advisory_status"] == "PARTIAL"
    assert digests["j1"]["high_findings"] == 2 and digests["j1"]["findings_count"] == 3
    assert digests["j1"]["stages"][0]["stage"] == "LINT"
    assert digests["j2"]["job_status"] == "QUEUED" and digests["j2"]["stages"] == []
    assert store.job_digests([]) == {}
