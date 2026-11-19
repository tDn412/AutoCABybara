"""Unified CR business repository - single source of truth.

This module provides the persistence layer for CR records, file manifests,
source snapshots, and review events. It is SQLite-backed with schema versioning.

Design notes (from PLAN_MERGE sections 3, 6):
- One SQLite DB file (autocab.db) for all business data
- File bytes stored in artifact storage (filesystem), not inline in DB
- UID and ID mapping preserved for legacy CR sources
- Graph (Neo4j) is a projection, NOT the primary CR store
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
from contextlib import AbstractContextManager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.storage.sqlite import sqlite_transaction
from app.text import msg


SCHEMA_VERSION = 3

# The bundle column is only read for PARSED_FIXTURE records; listings never need it (it held >100 MB of
# LOCAL_FOLDER parses that were re-read from disk anyway).
LIST_COLUMNS = ('cr_id', 'source_system', 'source_cr_id', 'title', 'status', 'cr_type', 'creator', 'cab_user',
                'unit', 'scope', 'start_at', 'end_at', 'sync_error', 'synced_at', 'created_at', 'updated_at',
                'filename', 'path', 'origin', 'source_revision')

SCHEMA = """
CREATE TABLE IF NOT EXISTS schema_migrations (
    version INTEGER PRIMARY KEY,
    applied_at TEXT NOT NULL
);

-- CR identity table: one row per unique CR from any source system
CREATE TABLE IF NOT EXISTS cr_records (
    cr_id TEXT PRIMARY KEY,
    source_system TEXT NOT NULL,
    source_cr_id TEXT NOT NULL,
    title TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT '{status_default}',
    cr_type TEXT NOT NULL DEFAULT 'Normal',
    creator TEXT NOT NULL DEFAULT '',
    cab_user TEXT NOT NULL DEFAULT '',
    unit TEXT NOT NULL DEFAULT '',
    scope TEXT NOT NULL DEFAULT 'IP',
    start_at TEXT NOT NULL DEFAULT '',
    end_at TEXT NOT NULL DEFAULT '',
    sync_error TEXT NOT NULL DEFAULT '',
    synced_at TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_cr_source ON cr_records(source_system, source_cr_id);

-- File/artifact manifest: one row per file in a CR
CREATE TABLE IF NOT EXISTS cr_artifacts (
    artifact_id TEXT PRIMARY KEY,
    cr_id TEXT NOT NULL REFERENCES cr_records(cr_id),
    filename TEXT NOT NULL,
    relative_path TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    size_bytes INTEGER NOT NULL,
    purpose TEXT NOT NULL DEFAULT 'UNKNOWN',
    storage_path TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_artifact_cr ON cr_artifacts(cr_id);

-- Source snapshots: immutable parse results keyed by content hash
CREATE TABLE IF NOT EXISTS cr_source_snapshots (
    snapshot_id TEXT PRIMARY KEY,
    cr_id TEXT NOT NULL REFERENCES cr_records(cr_id),
    source_revision TEXT NOT NULL,
    parse_id TEXT NOT NULL,
    payload_hash TEXT NOT NULL,
    payload TEXT NOT NULL,
    captured_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_snapshot_cr_revision ON cr_source_snapshots(cr_id, source_revision);

-- Review events: overlay of corrections, decisions, and revisions
CREATE TABLE IF NOT EXISTS cr_review_events (
    event_id TEXT PRIMARY KEY,
    snapshot_id TEXT NOT NULL REFERENCES cr_source_snapshots(snapshot_id),
    cr_id TEXT NOT NULL REFERENCES cr_records(cr_id),
    revision INTEGER NOT NULL DEFAULT 0,
    kind TEXT NOT NULL,
    actor TEXT NOT NULL DEFAULT '',
    reason TEXT NOT NULL DEFAULT '',
    target TEXT,
    value TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_review_snapshot ON cr_review_events(snapshot_id);
CREATE INDEX IF NOT EXISTS idx_review_cr ON cr_review_events(cr_id);

-- Frozen exports: immutable review+advisory bundles exported at a point in time
CREATE TABLE IF NOT EXISTS cr_frozen_exports (
    export_id TEXT PRIMARY KEY,
    cr_id TEXT NOT NULL REFERENCES cr_records(cr_id),
    snapshot_id TEXT NOT NULL,
    review_revision INTEGER NOT NULL,
    payload TEXT NOT NULL,
    payload_hash TEXT NOT NULL,
    created_at TEXT NOT NULL
);

-- Legacy ID mapping: tracks old IDs from source systems for backward compatibility
CREATE TABLE IF NOT EXISTS cr_legacy_id_map (
    legacy_system TEXT NOT NULL,
    legacy_id TEXT NOT NULL,
    cr_id TEXT NOT NULL REFERENCES cr_records(cr_id),
    mapped_at TEXT NOT NULL,
    PRIMARY KEY (legacy_system, legacy_id)
);
""".format(status_default=msg("cr.repository.status_unverified"))

STUDIO_SCHEMA = """
CREATE TABLE IF NOT EXISTS cr_simulation_runs (
    id TEXT PRIMARY KEY,
    cr_id TEXT NOT NULL REFERENCES cr_records(cr_id),
    payload TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_cr_runs ON cr_simulation_runs(cr_id, created_at);
CREATE TABLE IF NOT EXISTS cr_advisor_jobs (
    job_id TEXT PRIMARY KEY,
    cr_id TEXT NOT NULL REFERENCES cr_records(cr_id),
    snapshot_id TEXT NOT NULL REFERENCES cr_source_snapshots(snapshot_id),
    source_revision TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_cr_jobs ON cr_advisor_jobs(cr_id, created_at);
CREATE INDEX IF NOT EXISTS idx_cr_exports ON cr_frozen_exports(cr_id);
CREATE UNIQUE INDEX IF NOT EXISTS idx_cr_review_revision
    ON cr_review_events(snapshot_id, revision) WHERE kind != 'DECISION';
CREATE TRIGGER IF NOT EXISTS cr_review_events_no_update
    BEFORE UPDATE ON cr_review_events BEGIN SELECT RAISE(ABORT, 'append-only audit'); END;
CREATE TRIGGER IF NOT EXISTS cr_review_events_no_delete
    BEFORE DELETE ON cr_review_events BEGIN SELECT RAISE(ABORT, 'append-only audit'); END;
CREATE TRIGGER IF NOT EXISTS cr_source_snapshots_no_update
    BEFORE UPDATE ON cr_source_snapshots BEGIN SELECT RAISE(ABORT, 'immutable snapshot'); END;
CREATE TRIGGER IF NOT EXISTS cr_source_snapshots_no_delete
    BEFORE DELETE ON cr_source_snapshots BEGIN SELECT RAISE(ABORT, 'immutable snapshot'); END;
CREATE TRIGGER IF NOT EXISTS cr_frozen_exports_no_update
    BEFORE UPDATE ON cr_frozen_exports BEGIN SELECT RAISE(ABORT, 'immutable export'); END;
CREATE TRIGGER IF NOT EXISTS cr_frozen_exports_no_delete
    BEFORE DELETE ON cr_frozen_exports BEGIN SELECT RAISE(ABORT, 'immutable export'); END;
"""


class CRRepository:
    """Thread-safe SQLite-backed business repository for CR records."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        with self._connect() as db:
            db.executescript(SCHEMA)
            self._apply_migrations(db)

    def _connect(self) -> AbstractContextManager[sqlite3.Connection]:
        return sqlite_transaction(self.path)

    def _apply_migrations(self, db: sqlite3.Connection) -> None:
        current = db.execute(
            "SELECT COALESCE(MAX(version), 0) AS v FROM schema_migrations"
        ).fetchone()["v"]
        if current < 1:
            db.execute(
                "INSERT OR IGNORE INTO schema_migrations (version, applied_at) VALUES (?,?)",
                (1, self._now()),
            )
        if current < 2:
            columns = {row['name'] for row in db.execute('PRAGMA table_info(cr_records)')}
            for name, default in [('filename', ''), ('path', ''), ('origin', ''),
                                  ('bundle', '{}'), ('source_revision', '')]:
                if name not in columns:
                    db.execute(f"ALTER TABLE cr_records ADD COLUMN {name} TEXT NOT NULL DEFAULT '{default}'")
            # Additional audit information belongs to the existing event store.
            event_columns = {row['name'] for row in db.execute('PRAGMA table_info(cr_review_events)')}
            for name, default in [('actor_type', 'LOCAL_SELF_DECLARED'), ('previous_value', 'null')]:
                if name not in event_columns:
                    db.execute(f"ALTER TABLE cr_review_events ADD COLUMN {name} TEXT NOT NULL DEFAULT '{default}'")
            db.executescript(STUDIO_SCHEMA)
            db.execute('INSERT INTO schema_migrations VALUES (?,?)', (2, self._now()))
        if current < 3:
            # Folder CRs are parsed from their files; the stored copy was never read. Run VACUUM to reclaim the space.
            db.execute("UPDATE cr_records SET bundle='{}' WHERE origin='LOCAL_FOLDER' AND bundle!='{}'")
            db.execute('INSERT INTO schema_migrations VALUES (?,?)', (3, self._now()))

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    @staticmethod
    def _hash(value: Any) -> str:
        payload = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)
        return hashlib.sha256(payload.encode()).hexdigest()

    # -------------------------------------------------------------------------
    # CR Records
    # -------------------------------------------------------------------------

    def upsert_cr(self, cr_id: str, source_system: str, source_cr_id: str, **fields) -> dict:
        """Insert or update a CR record. Returns the stored record."""
        now = self._now()
        with self._lock, self._connect() as db:
            allowed = {row['name'] for row in db.execute('PRAGMA table_info(cr_records)')} - {
                'cr_id', 'source_system', 'source_cr_id', 'created_at', 'updated_at'}
            if set(fields) - allowed:
                raise ValueError('Unknown CR fields: ' + ', '.join(sorted(set(fields) - allowed)))
            existing = db.execute(
                "SELECT * FROM cr_records WHERE cr_id=?", (cr_id,)
            ).fetchone()
            if existing:
                update_fields = {k: v for k, v in fields.items() if v is not None}
                if update_fields:
                    set_clause = ", ".join(f"{k}=?" for k in update_fields)
                    db.execute(
                        f"UPDATE cr_records SET {set_clause}, updated_at=? WHERE cr_id=?",
                        (*update_fields.values(), now, cr_id),
                    )
                return dict(db.execute("SELECT * FROM cr_records WHERE cr_id=?", (cr_id,)).fetchone())
            else:
                values = {k: v for k, v in fields.items() if v is not None}
                columns = ['cr_id', 'source_system', 'source_cr_id', 'created_at', 'updated_at', *values]
                db.execute(
                    f"INSERT INTO cr_records ({','.join(columns)}) VALUES ({','.join('?' for _ in columns)})",
                    (cr_id, source_system, source_cr_id, now, now, *values.values()),
                )
                return dict(db.execute("SELECT * FROM cr_records WHERE cr_id=?", (cr_id,)).fetchone())

    def get_cr(self, cr_id: str) -> dict | None:
        with self._connect() as db:
            row = db.execute("SELECT * FROM cr_records WHERE cr_id=?", (cr_id,)).fetchone()
        return dict(row) if row else None

    def list_crs(self, source_system: str | None = None) -> list[dict]:
        """Summary rows without the bundle column (use get_cr for one full record)."""
        columns = ','.join(LIST_COLUMNS)
        with self._connect() as db:
            if source_system:
                rows = db.execute(
                    f"SELECT {columns} FROM cr_records WHERE source_system=? ORDER BY updated_at DESC",
                    (source_system,),
                ).fetchall()
            else:
                rows = db.execute(
                    f"SELECT {columns} FROM cr_records ORDER BY updated_at DESC"
                ).fetchall()
        return [dict(r) for r in rows]

    def mark_sync_error(self, cr_id: str, error: str) -> None:
        with self._lock, self._connect() as db:
            db.execute(
                "UPDATE cr_records SET sync_error=?, updated_at=? WHERE cr_id=?",
                (error, self._now(), cr_id),
            )

    # -------------------------------------------------------------------------
    # Artifacts
    # -------------------------------------------------------------------------

    def register_artifact(
        self,
        artifact_id: str,
        cr_id: str,
        filename: str,
        relative_path: str,
        sha256: str,
        size_bytes: int,
        purpose: str = "UNKNOWN",
        storage_path: str = "",
    ) -> dict:
        now = self._now()
        with self._lock, self._connect() as db:
            db.execute(
                """INSERT OR REPLACE INTO cr_artifacts
                   (artifact_id, cr_id, filename, relative_path, sha256, size_bytes, purpose, storage_path, created_at)
                   VALUES (?,?,?,?,?,?,?,?,?)""",
                (artifact_id, cr_id, filename, relative_path, sha256, size_bytes, purpose, storage_path, now),
            )
            row = db.execute("SELECT * FROM cr_artifacts WHERE artifact_id=?", (artifact_id,)).fetchone()
            return dict(row)

    def list_artifacts(self, cr_id: str) -> list[dict]:
        with self._connect() as db:
            rows = db.execute(
                "SELECT * FROM cr_artifacts WHERE cr_id=? ORDER BY created_at", (cr_id,)
            ).fetchall()
        return [dict(r) for r in rows]

    # -------------------------------------------------------------------------
    # Review Events
    # -------------------------------------------------------------------------

    def append_review_event(
        self,
        snapshot_id: str,
        cr_id: str,
        revision: int,
        kind: str,
        actor: str = "",
        reason: str = "",
        target: str | None = None,
        value: str | None = None,
        event_id: str | None = None,
    ) -> dict:
        import uuid
        now = self._now()
        eid = event_id or f"evt-{uuid.uuid4().hex}"
        with self._lock, self._connect() as db:
            db.execute(
                """INSERT OR IGNORE INTO cr_review_events
                   (event_id, snapshot_id, cr_id, revision, kind, actor, reason, target, value, created_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?)""",
                (eid, snapshot_id, cr_id, revision, kind, actor, reason, target, value, now),
            )
            row = db.execute("SELECT * FROM cr_review_events WHERE event_id=?", (eid,)).fetchone()
            return dict(row) if row else {}

    def list_review_events(self, cr_id: str) -> list[dict]:
        with self._connect() as db:
            rows = db.execute(
                "SELECT * FROM cr_review_events WHERE cr_id=? ORDER BY revision, created_at", (cr_id,)
            ).fetchall()
        return [dict(r) for r in rows]

    # -------------------------------------------------------------------------
    # Snapshots
    # -------------------------------------------------------------------------

    def put_snapshot(self, snapshot_id: str, cr_id: str, source_revision: str,
                     parse_id: str, payload: dict, captured_at: str) -> tuple[dict, bool]:
        """Store a snapshot; idempotent on same payload_hash. Returns (row, was_existing)."""
        payload_str = json.dumps(payload, ensure_ascii=False, sort_keys=True)
        payload_hash = hashlib.sha256(payload_str.encode()).hexdigest()
        with self._lock, self._connect() as db:
            row = db.execute(
                "SELECT * FROM cr_source_snapshots WHERE snapshot_id=?", (snapshot_id,)
            ).fetchone()
            if row:
                old_payload = json.loads(row['payload'])
                old_identity = {k: v for k, v in old_payload.items() if k != 'captured_at'}
                identity = {k: v for k, v in payload.items() if k != 'captured_at'}
                if (row['cr_id'], row['source_revision'], row['parse_id']) != (cr_id, source_revision, parse_id) or old_identity != identity:
                    raise ValueError(msg("cr.repository.duplicate_snapshot_id"))
                return dict(row), True
            db.execute(
                """INSERT INTO cr_source_snapshots
                   (snapshot_id, cr_id, source_revision, parse_id, payload_hash, payload, captured_at)
                   VALUES (?,?,?,?,?,?,?)""",
                (snapshot_id, cr_id, source_revision, parse_id, payload_hash, payload_str, captured_at),
            )
        return {"snapshot_id": snapshot_id, "cr_id": cr_id, "source_revision": source_revision,
                "parse_id": parse_id, "payload_hash": payload_hash, "payload": payload_str,
                "captured_at": captured_at}, False

    def get_snapshot(self, snapshot_id: str) -> dict | None:
        with self._connect() as db:
            row = db.execute(
                "SELECT * FROM cr_source_snapshots WHERE snapshot_id=?", (snapshot_id,)
            ).fetchone()
        return dict(row) if row else None

    def get_latest_snapshot(self, cr_id: str) -> dict | None:
        with self._connect() as db:
            row = db.execute(
                "SELECT * FROM cr_source_snapshots WHERE cr_id=? ORDER BY captured_at DESC LIMIT 1",
                (cr_id,),
            ).fetchone()
        return dict(row) if row else None

    # -------------------------------------------------------------------------
    # Frozen exports
    # -------------------------------------------------------------------------

    def put_frozen_export(self, export_id: str, cr_id: str, snapshot_id: str,
                          review_revision: int, payload: str) -> None:
        payload_hash = hashlib.sha256(payload.encode()).hexdigest()
        with self._lock, self._connect() as db:
            db.execute(
                """INSERT OR IGNORE INTO cr_frozen_exports
                   (export_id, cr_id, snapshot_id, review_revision, payload, payload_hash, created_at)
                   VALUES (?,?,?,?,?,?,?)""",
                (export_id, cr_id, snapshot_id, review_revision, payload, payload_hash, self._now()),
            )

    def get_frozen_export(self, export_id: str, cr_id: str) -> dict | None:
        with self._connect() as db:
            row = db.execute(
                "SELECT * FROM cr_frozen_exports WHERE export_id=? AND cr_id=?", (export_id, cr_id)
            ).fetchone()
        return dict(row) if row else None

    # -------------------------------------------------------------------------
    # Legacy ID mapping
    # -------------------------------------------------------------------------

    def map_legacy_id(self, legacy_system: str, legacy_id: str, cr_id: str) -> None:
        with self._lock, self._connect() as db:
            db.execute(
                """INSERT OR IGNORE INTO cr_legacy_id_map
                   (legacy_system, legacy_id, cr_id, mapped_at) VALUES (?,?,?,?)""",
                (legacy_system, legacy_id, cr_id, self._now()),
            )

    def resolve_legacy_id(self, legacy_system: str, legacy_id: str) -> str | None:
        with self._connect() as db:
            row = db.execute(
                "SELECT cr_id FROM cr_legacy_id_map WHERE legacy_system=? AND legacy_id=?",
                (legacy_system, legacy_id),
            ).fetchone()
        return row["cr_id"] if row else None

    # CAB Studio uses these projections to preserve its HTTP contract.
    @staticmethod
    def studio_record(row: dict) -> dict:
        keys = ('title', 'filename', 'path', 'origin', 'created_at', 'creator',
                'cab_user', 'unit', 'scope', 'cr_type', 'status', 'bundle',
                'sync_error', 'synced_at', 'start_at', 'end_at')
        return {'id': row['cr_id'], **{key: row.get(key, '') for key in keys}}

    def get_studio_cr(self, cr_id: str) -> dict:
        row = self.get_cr(cr_id)
        if row is None:
            raise KeyError(msg("cr.repository.cr_not_found"))
        return self.studio_record(row)

    def list_studio_crs(self) -> list[dict]:
        rows = [self.studio_record(row) for row in self.list_crs()]
        return sorted(rows, key=lambda row: (row['origin'] != 'LOCAL_FOLDER', row['id']))

    def save_source_snapshot(self, snapshot: dict) -> dict:
        """Store a snapshot once; return it with the capture time of its first storage.

        snapshot_id is a content hash, so an existing row with the same id and identity is the same snapshot;
        re-reading its (possibly multi-MB) payload on every request is unnecessary.
        """
        identity = (snapshot['source_cr_id'], snapshot['source_revision'], snapshot['parse_id'])
        with self._connect() as db:
            row = db.execute('SELECT cr_id,source_revision,parse_id,captured_at FROM cr_source_snapshots WHERE snapshot_id=?',
                             (snapshot['snapshot_id'],)).fetchone()
        if row is not None and (row['cr_id'], row['source_revision'], row['parse_id']) != identity:
            raise ValueError(msg("cr.repository.duplicate_snapshot_id"))
        if row is None:
            stored, _ = self.put_snapshot(snapshot['snapshot_id'], *identity, snapshot, snapshot['captured_at'])
            captured_at = stored['captured_at']
        else:
            captured_at = row['captured_at']
        with self._connect() as db:
            db.execute('UPDATE cr_records SET source_revision=? WHERE cr_id=? AND source_revision!=?',
                       (snapshot['source_revision'], snapshot['source_cr_id'], snapshot['source_revision']))
        return {**snapshot, 'captured_at': captured_at}

    def register_job(self, cr_id: str, job: dict) -> None:
        with self._lock, self._connect() as db:
            snapshot = db.execute('SELECT cr_id,source_revision FROM cr_source_snapshots WHERE snapshot_id=?',
                                  (job['snapshot_id'],)).fetchone()
            if not snapshot or snapshot['cr_id'] != cr_id:
                raise ValueError('Advisor job belongs to another source snapshot')
            existing = db.execute('SELECT * FROM cr_advisor_jobs WHERE job_id=?', (job['job_id'],)).fetchone()
            if existing:
                if (existing['cr_id'], existing['snapshot_id']) != (cr_id, job['snapshot_id']):
                    raise ValueError('Advisor job belongs to another source snapshot')
                return
            db.execute('INSERT INTO cr_advisor_jobs VALUES (?,?,?,?,?)',
                       (job['job_id'], cr_id, job['snapshot_id'], snapshot['source_revision'], job['created_at']))

    def list_jobs(self, cr_id: str, limit: int = 20) -> list[dict]:
        with self._connect() as db:
            rows = db.execute('SELECT * FROM cr_advisor_jobs WHERE cr_id=? ORDER BY created_at DESC,job_id DESC LIMIT ?',
                              (cr_id, limit)).fetchall()
        return [dict(row) for row in rows]

    def get_job_reference(self, cr_id: str, job_id: str) -> dict | None:
        with self._connect() as db:
            row = db.execute('SELECT * FROM cr_advisor_jobs WHERE cr_id=? AND job_id=?', (cr_id, job_id)).fetchone()
        return dict(row) if row else None

    def list_runs(self, cr_id: str) -> list[dict]:
        with self._connect() as db:
            rows = db.execute('SELECT * FROM cr_simulation_runs WHERE cr_id=? ORDER BY created_at DESC,id DESC',
                              (cr_id,)).fetchall()
        return [dict(row) for row in rows]

    def save_run(self, cr_id: str, run_id: str, payload: dict) -> None:
        with self._lock, self._connect() as db:
            db.execute('INSERT INTO cr_simulation_runs VALUES (?,?,?,?)',
                       (run_id, cr_id, json.dumps(payload, ensure_ascii=False), payload['created_at']))

    @staticmethod
    def _review_state(db: sqlite3.Connection, snapshot_id: str) -> dict:
        from app.compat.bo_review_store import fold_review_events
        rows = db.execute("SELECT * FROM cr_review_events WHERE snapshot_id=? AND kind != 'DECISION' ORDER BY revision",
                          (snapshot_id,)).fetchall()
        events = [{key: row[key] for key in ('snapshot_id', 'revision', 'actor', 'actor_type',
                   'reason', 'kind', 'target', 'previous_value', 'created_at')} | {'new_value': row['value']}
                  for row in rows]
        return fold_review_events(events)

    def read_review(self, snapshot_id: str) -> dict:
        with self._connect() as db:
            return self._review_state(db, snapshot_id)

    def append_correction(self, snapshot: dict, **fields) -> dict:
        from app.compat.bo_review_store import prepare_review_event
        import uuid
        with self._lock, self._connect() as db:
            db.execute('BEGIN IMMEDIATE')
            current = self._review_state(db, snapshot['snapshot_id'])
            event = prepare_review_event(snapshot, current=current, **fields)
            db.execute('''INSERT INTO cr_review_events
                (event_id,snapshot_id,cr_id,revision,kind,actor,reason,target,value,created_at,actor_type,previous_value)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?)''',
                (uuid.uuid4().hex, snapshot['snapshot_id'], snapshot['source_cr_id'],
                 event['revision'], event['kind'], event['actor'], event['reason'], event['target'],
                 json.dumps(event['new_value'], ensure_ascii=False), self._now(), 'LOCAL_SELF_DECLARED',
                 json.dumps(event['previous_value'], ensure_ascii=False)))
            return self._review_state(db, snapshot['snapshot_id'])

    def list_decisions(self, cr_id: str) -> list[dict]:
        with self._connect() as db:
            rows = db.execute("SELECT * FROM cr_review_events WHERE cr_id=? AND kind='DECISION' ORDER BY created_at DESC,event_id DESC",
                              (cr_id,)).fetchall()
        return [{'id': row['event_id'], 'cr_id': cr_id, 'created_at': row['created_at'],
                 'snapshot_id': row['snapshot_id'], **self._decision_value(row)} for row in rows]

    @staticmethod
    def _decision_value(row) -> dict:
        """Version-1 imports stored decision text rather than a JSON object."""
        raw = row['value']
        try:
            value = json.loads(raw) if raw else None
        except (ValueError, TypeError):
            value = raw
        if isinstance(value, dict):
            return value
        return {'decision': value or '', 'note': row['reason'], 'file_hash': '',
                'run_id': None, 'source_revision': None, 'advisory_id': None}

    def save_decision(self, cr_id: str, snapshot_id: str, *, file_hash: str,
                      run_id: str | None, decision: str, note: str,
                      source_revision: str | None, advisory_id: str | None,
                      reason_codes: list[str] | None = None, machine_at_decision: dict | None = None) -> None:
        from app.compat.bo_review_store import ReviewConflict
        import uuid
        with self._lock, self._connect() as db:
            db.execute('BEGIN IMMEDIATE')
            latest = db.execute('SELECT id FROM cr_simulation_runs WHERE cr_id=? ORDER BY created_at DESC,id DESC LIMIT 1',
                                (cr_id,)).fetchone()
            if run_id != (latest['id'] if latest else None):
                raise ReviewConflict(msg("cr.repository.stale_run"))
            value = dict(file_hash=file_hash, run_id=run_id, decision=decision, note=note,
                         source_revision=source_revision, advisory_id=advisory_id,
                         reason_codes=reason_codes or [], machine_at_decision=machine_at_decision)
            db.execute('''INSERT INTO cr_review_events
                (event_id,snapshot_id,cr_id,revision,kind,actor,reason,value,created_at)
                VALUES (?,?,?,?,?,?,?,?,?)''',
                (uuid.uuid4().hex, snapshot_id, cr_id, 0, 'DECISION', '', note,
                 json.dumps(value, ensure_ascii=False), self._now()))

    def overview_data(self) -> tuple[list[dict], dict, dict, dict]:
        """Read queue inputs in one transaction; advisor remains the analysis store."""
        with self._connect() as db:
            db.execute('BEGIN')
            crs = [self.studio_record(dict(row)) for row in db.execute(f"SELECT {','.join(LIST_COLUMNS)} FROM cr_records")]
            jobs, revisions, reviews = {}, {}, {}
            for row in db.execute('SELECT * FROM cr_advisor_jobs ORDER BY created_at DESC,job_id DESC'):
                jobs.setdefault(row['cr_id'], dict(row))
            for row in db.execute('SELECT cr_id,source_revision FROM cr_records'):
                if row['source_revision']:
                    revisions[row['cr_id']] = row['source_revision']
            for row in db.execute('SELECT cr_id,source_revision FROM cr_source_snapshots ORDER BY captured_at DESC,snapshot_id DESC'):
                revisions.setdefault(row['cr_id'], row['source_revision'])
            for row in db.execute("SELECT * FROM cr_review_events WHERE kind='DECISION' ORDER BY created_at DESC,event_id DESC"):
                reviews.setdefault(row['cr_id'], self._decision_value(row))
        return crs, jobs, revisions, reviews
