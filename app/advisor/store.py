from __future__ import annotations

import json
import sqlite3
from contextlib import AbstractContextManager
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from app.storage.sqlite import sqlite_transaction

from app.advisor.models import AdvisoryCreateRequest, AdvisoryJob, AdvisoryResult, BOSnapshot
from app.advisor.progress import STEPS, LeaseLost
from app.text import msg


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
CREATE TABLE IF NOT EXISTS advisory_step_progress(
  job_id TEXT NOT NULL REFERENCES advisory_jobs(job_id), step TEXT NOT NULL,
  title TEXT NOT NULL, position INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'PENDING',
  outcome TEXT, message TEXT NOT NULL DEFAULT '', evaluated INTEGER, total INTEGER,
  started_at TEXT, finished_at TEXT, PRIMARY KEY(job_id,step)
);
CREATE TABLE IF NOT EXISTS advisory_events(
  seq INTEGER PRIMARY KEY AUTOINCREMENT, job_id TEXT NOT NULL REFERENCES advisory_jobs(job_id),
  attempt INTEGER NOT NULL, step TEXT NOT NULL, timestamp TEXT NOT NULL,
  level TEXT NOT NULL, code TEXT NOT NULL, message TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_advisory_events_job ON advisory_events(job_id,seq);
CREATE TABLE IF NOT EXISTS advisory_checkpoints(
 job_id TEXT NOT NULL REFERENCES advisory_jobs(job_id), cache_key TEXT NOT NULL,
 payload TEXT NOT NULL, PRIMARY KEY(job_id,cache_key)
);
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
            # structured payload of an event (counts, per-call timings, verdicts); added after the table first shipped
            if 'data' not in {row['name'] for row in db.execute('PRAGMA table_info(advisory_events)')}:
                db.execute('ALTER TABLE advisory_events ADD COLUMN data TEXT')

    def _connect(self) -> AbstractContextManager[sqlite3.Connection]:
        return sqlite_transaction(self.path)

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

    def job_digests(self, job_ids: list[str]) -> dict[str, dict]:
        """Cheap per-job summary for list views; avoids loading full advisory payloads."""
        if not job_ids:
            return {}
        marks = ",".join("?" for _ in job_ids)
        sql = f"""
            SELECT j.job_id, j.status AS job_status, j.error_code, j.advisory_id, j.updated_at,
                   json_extract(a.payload, '$.status') AS advisory_status,
                   json_extract(a.payload, '$.created_at') AS evaluated_at,
                   json_extract(a.payload, '$.stages') AS stages,
                   json_array_length(a.payload, '$.findings') AS findings_count,
                   (SELECT COUNT(*) FROM json_each(a.payload, '$.findings')
                     WHERE json_extract(value, '$.severity') = 'HIGH') AS high_findings
              FROM advisory_jobs j LEFT JOIN advisories a ON a.advisory_id = j.advisory_id
             WHERE j.job_id IN ({marks})"""
        with self._connect() as db:
            rows = db.execute(sql, job_ids).fetchall()
        digests = {}
        for row in rows:
            value = dict(row)
            value["stages"] = json.loads(value["stages"]) if value["stages"] else []
            digests[value.pop("job_id")] = value
        return digests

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
            db.execute('BEGIN IMMEDIATE')
            row = db.execute(
                "SELECT request_hash FROM advisory_jobs WHERE idempotency_key=?", (idempotency_key,),
            ).fetchone()
            if row:
                if row["request_hash"] != request_hash:
                    raise IdempotencyConflict("Idempotency-Key was reused for a different advisory request")
                return self.get_job_by_key(idempotency_key), True
            active_match = db.execute("SELECT * FROM advisory_jobs WHERE snapshot_id=? AND request_hash=? AND status IN ('QUEUED','RUNNING') LIMIT 1", (request.snapshot_id, request_hash)).fetchone()
            if active_match:
                return self._job_from_row(active_match), True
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

    def renew_lease(self, job_id: str, owner: str, attempt: int, seconds: int = 30) -> bool:
        now = datetime.now(timezone.utc)
        with self._connect() as db:
            return db.execute(
                "UPDATE advisory_jobs SET lease_until=? WHERE job_id=? AND lease_owner=? AND attempts=? AND status='RUNNING' AND lease_until>?",
                ((now + timedelta(seconds=seconds)).isoformat(), job_id, owner, attempt, now.isoformat()),
            ).rowcount == 1

    def checkpoint(self, job_id, cache_key):
        with self._connect() as db:
            row = db.execute('SELECT payload FROM advisory_checkpoints WHERE job_id=? AND cache_key=?', (job_id, cache_key)).fetchone()
        return json.loads(row['payload']) if row else None

    def save_checkpoint(self, job_id, owner, attempt, cache_key, payload):
        with self._connect() as db:
            db.execute('BEGIN IMMEDIATE')
            self._assert_owner(db, job_id, owner, attempt)
            db.execute('INSERT OR REPLACE INTO advisory_checkpoints VALUES (?,?,?)', (job_id, cache_key, self._json(payload)))

    @staticmethod
    def _assert_owner(db, job_id, owner, attempt):
        row = db.execute("SELECT 1 FROM advisory_jobs WHERE job_id=? AND lease_owner=? AND attempts=? AND status='RUNNING' AND lease_until>?",
                         (job_id, owner, attempt, datetime.now(timezone.utc).isoformat())).fetchone()
        if not row:
            raise LeaseLost("Worker no longer owns this attempt")

    def append_event(self, job_id, owner, attempt, step, message, *, status=None, outcome=None,
                     level='INFO', code='PROGRESS', evaluated=None, total=None, data=None):
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as db:
            db.execute('BEGIN IMMEDIATE')
            self._assert_owner(db, job_id, owner, attempt)
            if status:
                db.execute("""UPDATE advisory_step_progress SET status=?,outcome=?,message=?,
                    evaluated=COALESCE(?,evaluated),total=COALESCE(?,total),
                    started_at=CASE WHEN ?='RUNNING' THEN COALESCE(started_at,?) ELSE started_at END,
                    finished_at=CASE WHEN ? IN ('COMPLETE','FAILED','BLOCKED','SKIPPED') THEN ? ELSE NULL END
                    WHERE job_id=? AND step=?""",
                    (status, outcome, message, evaluated, total, status, now, status, now, job_id, step))
            elif evaluated is not None or total is not None:
                db.execute('UPDATE advisory_step_progress SET evaluated=COALESCE(?,evaluated),total=COALESCE(?,total),message=? WHERE job_id=? AND step=?',
                           (evaluated, total, message, job_id, step))
            db.execute('INSERT INTO advisory_events(job_id,attempt,step,timestamp,level,code,message,data) VALUES (?,?,?,?,?,?,?,?)',
                       (job_id, attempt, step, now, level, code, message, self._json(data) if data is not None else None))

    def events(self, job_id: str, after_seq: int = 0, limit: int = 100) -> list[dict]:
        with self._connect() as db:
            rows = [dict(row) for row in db.execute(
                'SELECT * FROM advisory_events WHERE job_id=? AND seq>? ORDER BY seq LIMIT ?',
                (job_id, max(0, after_seq), min(max(limit, 1), 500)))]
        for row in rows:
            row['data'] = json.loads(row['data']) if row.get('data') else None
        return rows

    def finish_owned(self, job_id, owner, attempt, result, idempotency_key, request_hash):
        # Persist result and terminal state in one fenced transaction.
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as db:
            db.execute('BEGIN IMMEDIATE')
            self._assert_owner(db, job_id, owner, attempt)
            db.execute('INSERT OR IGNORE INTO advisories VALUES (?,?,?,?,?,?)',
                       (result.advisory_id, result.snapshot_id, idempotency_key, request_hash,
                        self._json(result.model_dump(mode='json')), result.created_at.isoformat()))
            db.execute("UPDATE advisory_jobs SET status='COMPLETE',advisory_id=?,error_code=NULL,lease_owner=NULL,lease_until=NULL,updated_at=? WHERE job_id=?",
                       (result.advisory_id, now, job_id))
            db.execute('INSERT INTO advisory_events(job_id,attempt,step,timestamp,level,code,message) VALUES (?,?,?,?,?,?,?)',
                       (job_id, attempt, 'SUMMARY', now, 'INFO', 'JOB_COMPLETED', msg('advisor.store.job_completed_message')))

    def fail_owned(self, job_id, owner, attempt, error_code, max_attempts=3):
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as db:
            db.execute('BEGIN IMMEDIATE')
            self._assert_owner(db, job_id, owner, attempt)
            retry = attempt < max_attempts
            db.execute("UPDATE advisory_jobs SET status=?,error_code=?,lease_owner=NULL,lease_until=NULL,updated_at=? WHERE job_id=?",
                       ('QUEUED' if retry else 'FAILED', error_code, now, job_id))
            db.execute("UPDATE advisory_step_progress SET status='FAILED',outcome='FAILED',finished_at=? WHERE job_id=? AND status='RUNNING'", (now, job_id))
            if not retry:
                db.execute("UPDATE advisory_step_progress SET status='BLOCKED',message=? WHERE job_id=? AND status='PENDING'", (msg('advisor.store.blocked_message'), job_id))

    def _job_from_row(self, row: sqlite3.Row) -> AdvisoryJob:
        advisory = self.get_advisory(row["advisory_id"]) if row["advisory_id"] else None
        with self._connect() as db:
            progress = [dict(item) for item in db.execute('SELECT * FROM advisory_step_progress WHERE job_id=? ORDER BY position', (row['job_id'],))]
            seq = db.execute('SELECT COALESCE(MAX(seq),0) FROM advisory_events WHERE job_id=?', (row['job_id'],)).fetchone()[0]
        return AdvisoryJob(
            job_id=row["job_id"], snapshot_id=row["snapshot_id"], status=row["status"],
            attempts=row["attempts"], advisory_id=row["advisory_id"], error_code=row["error_code"],
            created_at=row["created_at"], updated_at=row["updated_at"], advisory=advisory,
            progress=progress, last_event_seq=seq,
        )

    def get_job(self, job_id: str) -> AdvisoryJob | None:
        with self._connect() as db:
            row = db.execute("SELECT * FROM advisory_jobs WHERE job_id=?", (job_id,)).fetchone()
        return self._job_from_row(row) if row else None

    def get_job_by_key(self, idempotency_key: str) -> AdvisoryJob | None:
        with self._connect() as db:
            row = db.execute("SELECT * FROM advisory_jobs WHERE idempotency_key=?", (idempotency_key,)).fetchone()
        return self._job_from_row(row) if row else None

    def queue_state(self, job_id):
        with self._connect() as db:
            row = db.execute('SELECT created_at,status FROM advisory_jobs WHERE job_id=?',(job_id,)).fetchone()
            if not row or row['status'] != 'QUEUED':return None
            ahead = db.execute("SELECT count(*) FROM advisory_jobs WHERE status='QUEUED' AND created_at<?",(row['created_at'],)).fetchone()[0]
            running = db.execute("SELECT count(*) FROM advisory_jobs WHERE status='RUNNING'").fetchone()[0]
            return {'ahead':ahead,'running':running}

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
            for position, (step, title) in enumerate(STEPS, 1):
                db.execute('INSERT OR IGNORE INTO advisory_step_progress(job_id,step,title,position) VALUES (?,?,?,?)',
                           (row['job_id'], step, title, position))
            db.execute("UPDATE advisory_step_progress SET status='PENDING',outcome=NULL,started_at=NULL,finished_at=NULL,evaluated=NULL,total=NULL WHERE job_id=?", (row['job_id'],))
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
