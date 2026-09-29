from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from app.advisor.models import AdvisoryCreateRequest, AdvisoryJob, AdvisoryResult, BOSnapshot


SCHEMA = """
CREATE TABLE IF NOT EXISTS schema_migrations(version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS snapshots(
  snapshot_id TEXT PRIMARY KEY, source_cr_id TEXT NOT NULL, source_revision TEXT NOT NULL,
  payload_hash TEXT NOT NULL, payload TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS advisories(
  advisory_id TEXT PRIMARY KEY, snapshot_id TEXT NOT NULL, idempotency_key TEXT NOT NULL UNIQUE,
  request_hash TEXT NOT NULL, payload TEXT NOT NULL, created_at TEXT NOT NULL,
  FOREIGN KEY(snapshot_id) REFERENCES snapshots(snapshot_id)
);
CREATE TABLE IF NOT EXISTS advisory_jobs(
  job_id TEXT PRIMARY KEY, snapshot_id TEXT NOT NULL, idempotency_key TEXT NOT NULL UNIQUE,
  request_hash TEXT NOT NULL, request_payload TEXT NOT NULL, status TEXT NOT NULL,
  attempts INTEGER NOT NULL DEFAULT 0, lease_owner TEXT, lease_until TEXT,
  advisory_id TEXT, error_code TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
  FOREIGN KEY(snapshot_id) REFERENCES snapshots(snapshot_id)
);
CREATE INDEX IF NOT EXISTS idx_snapshots_cr_revision ON snapshots(source_cr_id, source_revision);
CREATE INDEX IF NOT EXISTS idx_advisories_snapshot ON advisories(snapshot_id);
CREATE INDEX IF NOT EXISTS idx_advisory_jobs_status ON advisory_jobs(status, created_at);
"""


class SnapshotConflict(ValueError):
    pass


class IdempotencyConflict(ValueError):
    pass


class QueueFull(RuntimeError):
    pass


class AdvisorStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        with self._connect() as db:
            db.executescript(SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=5)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA busy_timeout=5000")
        return db

    @staticmethod
    def _json(value) -> str:
        return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))

    def put_snapshot(self, snapshot: BOSnapshot, payload_hash: str) -> tuple[BOSnapshot, bool]:
        payload = self._json(snapshot.model_dump(mode="json"))
        with self._lock, self._connect() as db:
            row = db.execute("SELECT payload_hash,payload FROM snapshots WHERE snapshot_id=?", (snapshot.snapshot_id,)).fetchone()
            if row:
                if row["payload_hash"] != payload_hash:
                    raise SnapshotConflict("snapshot_id already exists with different content")
                return BOSnapshot.model_validate_json(row["payload"]), True
            db.execute("INSERT INTO snapshots VALUES (?,?,?,?,?,?)", (
                snapshot.snapshot_id, snapshot.source_cr_id, snapshot.source_revision,
                payload_hash, payload, snapshot.captured_at.isoformat(),
            ))
        return snapshot, False

    def get_snapshot(self, snapshot_id: str) -> BOSnapshot | None:
        with self._connect() as db:
            row = db.execute("SELECT payload FROM snapshots WHERE snapshot_id=?", (snapshot_id,)).fetchone()
        return BOSnapshot.model_validate_json(row["payload"]) if row else None

    def put_advisory(self, result: AdvisoryResult, idempotency_key: str, request_hash: str) -> tuple[AdvisoryResult, bool]:
        payload = self._json(result.model_dump(mode="json"))
        with self._lock, self._connect() as db:
            row = db.execute("SELECT request_hash,payload FROM advisories WHERE idempotency_key=?", (idempotency_key,)).fetchone()
            if row:
                if row["request_hash"] != request_hash:
                    raise IdempotencyConflict("Idempotency-Key was reused for a different advisory request")
                return AdvisoryResult.model_validate_json(row["payload"]), True
            db.execute("INSERT INTO advisories VALUES (?,?,?,?,?,?)", (
                result.advisory_id, result.snapshot_id, idempotency_key, request_hash,
                payload, result.created_at.isoformat(),
            ))
        return result, False

    def get_advisory(self, advisory_id: str) -> AdvisoryResult | None:
        with self._connect() as db:
            row = db.execute("SELECT payload FROM advisories WHERE advisory_id=?", (advisory_id,)).fetchone()
        return AdvisoryResult.model_validate_json(row["payload"]) if row else None

    def enqueue_job(self, request: AdvisoryCreateRequest, idempotency_key: str, request_hash: str) -> tuple[AdvisoryJob, bool]:
        now = datetime.now(timezone.utc).isoformat()
        payload = self._json(request.model_dump(mode="json"))
        job_id = "job-" + str(uuid5(NAMESPACE_URL, f"autocab-job:{idempotency_key}:{request_hash}"))
        with self._lock, self._connect() as db:
            row = db.execute(
                "SELECT request_hash FROM advisory_jobs WHERE idempotency_key=?", (idempotency_key,),
            ).fetchone()
            if row:
                if row["request_hash"] != request_hash:
                    raise IdempotencyConflict("Idempotency-Key was reused for a different advisory request")
                return self.get_job_by_key(idempotency_key), True
            active = db.execute(
                "SELECT COUNT(*) AS count FROM advisory_jobs WHERE status IN ('QUEUED','RUNNING')",
            ).fetchone()["count"]
            if active >= 100:
                raise QueueFull("Advisor queue is full")
            db.execute(
                """INSERT INTO advisory_jobs
                   (job_id,snapshot_id,idempotency_key,request_hash,request_payload,status,created_at,updated_at)
                   VALUES (?,?,?,?,?,'QUEUED',?,?)""",
                (job_id, request.snapshot_id, idempotency_key, request_hash, payload, now, now),
            )
        return self.get_job(job_id), False

    def _job_from_row(self, row: sqlite3.Row) -> AdvisoryJob:
        advisory = self.get_advisory(row["advisory_id"]) if row["advisory_id"] else None
        return AdvisoryJob(
            job_id=row["job_id"], snapshot_id=row["snapshot_id"], status=row["status"],
            attempts=row["attempts"], advisory_id=row["advisory_id"], error_code=row["error_code"],
            created_at=row["created_at"], updated_at=row["updated_at"], advisory=advisory,
        )

    def get_job(self, job_id: str) -> AdvisoryJob | None:
        with self._connect() as db:
            row = db.execute("SELECT * FROM advisory_jobs WHERE job_id=?", (job_id,)).fetchone()
        return self._job_from_row(row) if row else None

    def get_job_by_key(self, idempotency_key: str) -> AdvisoryJob | None:
        with self._connect() as db:
            row = db.execute("SELECT * FROM advisory_jobs WHERE idempotency_key=?", (idempotency_key,)).fetchone()
        return self._job_from_row(row) if row else None

    def claim_job(self, owner: str, lease_seconds: int = 30) -> dict | None:
        now_dt = datetime.now(timezone.utc)
        now = now_dt.isoformat()
        lease_until = (now_dt + timedelta(seconds=lease_seconds)).isoformat()
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                """SELECT * FROM advisory_jobs
                   WHERE status='QUEUED' OR (status='RUNNING' AND lease_until < ?)
                   ORDER BY created_at LIMIT 1""", (now,),
            ).fetchone()
            if not row:
                return None
            db.execute(
                """UPDATE advisory_jobs SET status='RUNNING', attempts=attempts+1,
                   lease_owner=?, lease_until=?, updated_at=? WHERE job_id=?""",
                (owner, lease_until, now, row["job_id"]),
            )
            return dict(db.execute("SELECT * FROM advisory_jobs WHERE job_id=?", (row["job_id"],)).fetchone())

    def complete_job(self, job_id: str, advisory_id: str) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as db:
            db.execute(
                """UPDATE advisory_jobs SET status='COMPLETE', advisory_id=?, error_code=NULL,
                   lease_owner=NULL, lease_until=NULL, updated_at=? WHERE job_id=?""",
                (advisory_id, now, job_id),
            )

    def fail_job(self, job_id: str, error_code: str, max_attempts: int = 3) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as db:
            row = db.execute("SELECT attempts FROM advisory_jobs WHERE job_id=?", (job_id,)).fetchone()
            retry = bool(row and row["attempts"] < max_attempts)
            db.execute(
                """UPDATE advisory_jobs SET status=?, error_code=?, lease_owner=NULL,
                   lease_until=NULL, updated_at=? WHERE job_id=?""",
                ("QUEUED" if retry else "FAILED", error_code[:120], now, job_id),
            )
