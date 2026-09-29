"""Unified CR business repository — single source of truth.

This module provides the persistence layer for CR records, file manifests,
source snapshots, and review events. It is SQLite-backed with schema versioning.

Design notes (from PLAN_MERGE §3, §6):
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
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


SCHEMA_VERSION = 1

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
    status TEXT NOT NULL DEFAULT 'Chưa xác minh',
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

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA busy_timeout=10000")
        db.execute("PRAGMA journal_mode=WAL")
        return db

    def _apply_migrations(self, db: sqlite3.Connection) -> None:
        current = db.execute(
            "SELECT COALESCE(MAX(version), 0) AS v FROM schema_migrations"
        ).fetchone()["v"]
        if current < SCHEMA_VERSION:
            db.execute(
                "INSERT OR IGNORE INTO schema_migrations (version, applied_at) VALUES (?,?)",
                (SCHEMA_VERSION, datetime.now(timezone.utc).isoformat()),
            )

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
                db.execute(
                    """INSERT INTO cr_records
                       (cr_id, source_system, source_cr_id, title, status, cr_type,
                        creator, cab_user, unit, scope, start_at, end_at,
                        sync_error, synced_at, created_at, updated_at)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        cr_id, source_system, source_cr_id,
                        fields.get("title", ""), fields.get("status", "Chưa xác minh"),
                        fields.get("cr_type", "Normal"), fields.get("creator", ""),
                        fields.get("cab_user", ""), fields.get("unit", ""),
                        fields.get("scope", "IP"), fields.get("start_at", ""),
                        fields.get("end_at", ""), fields.get("sync_error", ""),
                        fields.get("synced_at", ""), now, now,
                    ),
                )
                return dict(db.execute("SELECT * FROM cr_records WHERE cr_id=?", (cr_id,)).fetchone())

    def get_cr(self, cr_id: str) -> dict | None:
        with self._connect() as db:
            row = db.execute("SELECT * FROM cr_records WHERE cr_id=?", (cr_id,)).fetchone()
        return dict(row) if row else None

    def list_crs(self, source_system: str | None = None) -> list[dict]:
        with self._connect() as db:
            if source_system:
                rows = db.execute(
                    "SELECT * FROM cr_records WHERE source_system=? ORDER BY updated_at DESC",
                    (source_system,),
                ).fetchall()
            else:
                rows = db.execute(
                    "SELECT * FROM cr_records ORDER BY updated_at DESC"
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
