"""Results of LLM calls keyed by (kind, input hash, model, prompt version), so the same input is never sent twice.

claim() marks a run as started (False when one is running or already done); finish() stores the outcome,
failures included. A PENDING row older than PENDING_TIMEOUT counts as interrupted and may be claimed again.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.storage.sqlite import sqlite_transaction
from app.text import msg

PENDING_TIMEOUT = timedelta(minutes=10)
SCHEMA = """
CREATE TABLE IF NOT EXISTS llm_results (
    kind TEXT NOT NULL, input_hash TEXT NOT NULL, model TEXT NOT NULL, prompt_version TEXT NOT NULL,
    status TEXT NOT NULL, payload TEXT NOT NULL DEFAULT '{}', updated_at TEXT NOT NULL,
    PRIMARY KEY (kind, input_hash, model, prompt_version));
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class LLMCache:
    def __init__(self, path: Path, kind: str, prompt_version: str) -> None:
        self.path, self.kind, self.prompt_version = Path(path), kind, prompt_version
        with sqlite_transaction(self.path) as db:
            db.executescript(SCHEMA)

    def _key(self, input_hash: str, model: str) -> tuple:
        return (self.kind, input_hash, model, self.prompt_version)

    def state(self, input_hash: str, model: str) -> dict | None:
        with sqlite_transaction(self.path) as db:
            row = db.execute("SELECT status,payload,updated_at FROM llm_results WHERE kind=? AND input_hash=? AND model=? AND prompt_version=?",
                             self._key(input_hash, model)).fetchone()
        if row is None:
            return None
        state = {"status": row["status"], "updated_at": row["updated_at"], **json.loads(row["payload"])}
        if state["status"] == "PENDING" and datetime.fromisoformat(row["updated_at"]) < datetime.now(timezone.utc) - PENDING_TIMEOUT:
            state.update(status="FAILED", reason=msg("storage.llm_cache.run_interrupted"))
        return state

    def claim(self, input_hash: str, model: str, refresh: bool = False) -> bool:
        with sqlite_transaction(self.path) as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT status,updated_at FROM llm_results WHERE kind=? AND input_hash=? AND model=? AND prompt_version=?",
                             self._key(input_hash, model)).fetchone()
            if row is not None:
                running = row["status"] == "PENDING" and datetime.fromisoformat(row["updated_at"]) >= datetime.now(timezone.utc) - PENDING_TIMEOUT
                if running or (row["status"] == "COMPLETE" and not refresh):
                    return False
            db.execute("INSERT OR REPLACE INTO llm_results VALUES (?,?,?,?,?,?,?)", (*self._key(input_hash, model), "PENDING", "{}", _now()))
        return True

    def finish(self, input_hash: str, model: str, status: str, payload: dict) -> None:
        with sqlite_transaction(self.path) as db:
            db.execute("INSERT OR REPLACE INTO llm_results VALUES (?,?,?,?,?,?,?)",
                       (*self._key(input_hash, model), status, json.dumps(payload, ensure_ascii=False), _now()))
