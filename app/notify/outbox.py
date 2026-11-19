"""Outbox for returning a rejected CR to GNOC and notifying its creator on NetChat (via an n8n flow).

Delivery is at-least-once with a dedupe key per (CR, kind, revision, decision), so a double
click never sends twice. With no URL configured nothing leaves the machine and the row stays
NOT_CONFIGURED, visible to the engineer and retryable.
"""
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import httpx

from app.storage.sqlite import sqlite_transaction
from app.text import msg

GNOC_RETURN = "GNOC_RETURN"
NETCHAT_NOTIFY = "NETCHAT_NOTIFY"
URL_ENV = {GNOC_RETURN: "AUTOCAB_GNOC_RETURN_URL", NETCHAT_NOTIFY: "AUTOCAB_NETCHAT_FLOW_URL"}

SCHEMA = """
CREATE TABLE IF NOT EXISTS cr_outbox (
    id TEXT PRIMARY KEY,
    cr_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    dedupe_key TEXT NOT NULL,
    payload TEXT NOT NULL,
    status TEXT NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    last_error TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    sent_at TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_cr_outbox_dedupe ON cr_outbox(cr_id, kind, dedupe_key);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _post(url: str, payload: dict, token: str) -> int:
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    with httpx.Client(timeout=httpx.Timeout(5.0, connect=2.0)) as client:
        return client.post(url, json=payload, headers=headers).status_code


class Outbox:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        with sqlite_transaction(self.path) as db:
            db.executescript(SCHEMA)

    def enqueue(self, cr_id: str, kind: str, payload: dict) -> str:
        dedupe = hashlib.sha256(json.dumps(
            [payload.get("source_revision"), payload.get("advisory_id"), payload.get("decision")],
            sort_keys=True).encode()).hexdigest()
        row_id = hashlib.sha256(f"{cr_id}:{kind}:{dedupe}".encode()).hexdigest()[:24]
        with sqlite_transaction(self.path) as db:
            db.execute("INSERT OR IGNORE INTO cr_outbox (id,cr_id,kind,dedupe_key,payload,status,created_at) "
                       "VALUES (?,?,?,?,?,?,?)",
                       (row_id, cr_id, kind, dedupe, json.dumps(payload, ensure_ascii=False), "PENDING", _now()))
        return row_id

    def list(self, cr_id: str) -> list[dict]:
        with sqlite_transaction(self.path) as db:
            rows = db.execute("SELECT id,kind,status,attempts,last_error,created_at,sent_at FROM cr_outbox "
                              "WHERE cr_id=? ORDER BY created_at DESC, id", (cr_id,)).fetchall()
        return [dict(row) for row in rows]

    def dispatch(self, row_id: str) -> str:
        with sqlite_transaction(self.path) as db:
            row = db.execute("SELECT kind,payload,status FROM cr_outbox WHERE id=?", (row_id,)).fetchone()
        if row is None or row["status"] == "SENT":
            return row["status"] if row else "MISSING"
        url = os.getenv(URL_ENV[row["kind"]], "").strip()
        status, error = "NOT_CONFIGURED", msg("notify.outbox.not_configured", env=URL_ENV[row['kind']])
        if url:
            try:
                code = _post(url, json.loads(row["payload"]), os.getenv("AUTOCAB_NOTIFY_TOKEN", "").strip())
                status, error = ("SENT", "") if 200 <= code < 300 else ("FAILED", f"HTTP {code}")
            except httpx.HTTPError as exc:
                status, error = "FAILED", type(exc).__name__
        with sqlite_transaction(self.path) as db:
            db.execute("UPDATE cr_outbox SET status=?, attempts=attempts+1, last_error=?, "
                       "sent_at=CASE WHEN ?='SENT' THEN ? ELSE sent_at END WHERE id=?",
                       (status, error, status, _now(), row_id))
        return status

    def retry_open(self, cr_id: str) -> list[str]:
        with sqlite_transaction(self.path) as db:
            ids = [r["id"] for r in db.execute(
                "SELECT id FROM cr_outbox WHERE cr_id=? AND status IN ('PENDING','FAILED','NOT_CONFIGURED')", (cr_id,))]
        return [self.dispatch(i) for i in ids]
