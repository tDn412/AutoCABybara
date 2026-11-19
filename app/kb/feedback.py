"""BO feedback, stored as two separate kinds:

kb_verdicts      conclusion for ONE CR: this CR passes / fails / not applicable for the criterion (compared with the machine's conclusion)
kb_applicability general applicability of the criterion: Required / Not applicable / Contextual (Contextual must name the feature it depends on)

Each row keeps the CR's context features at decision time, so it can be regrouped later. Append-only, never edited;
the latest vote per (criterion, CR) is the one in force.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from app.kb.schemas import CRFeatures, bucket_keys
from app.storage.sqlite import sqlite_transaction
from app.text import msg

VERDICTS = ("PASS", "FAIL", "NOT_APPLICABLE")
CHOICES = ("REQUIRED", "NOT_APPLICABLE", "CONTEXTUAL")
FEATURE_NAMES = tuple(CRFeatures.model_fields)
KB_VERSION = "seed"   # becomes the store version number once there is a publishing process (phase 4)

SCHEMA = """
CREATE TABLE IF NOT EXISTS kb_verdicts (
    id INTEGER PRIMARY KEY AUTOINCREMENT, criterion_id TEXT NOT NULL, cr_id TEXT NOT NULL, advisory_id TEXT NOT NULL DEFAULT '',
    bucket_keys TEXT NOT NULL, features_json TEXT NOT NULL, machine_verdict TEXT, machine_method TEXT,
    bo_verdict TEXT NOT NULL, reason TEXT NOT NULL DEFAULT '', actor TEXT NOT NULL, kb_version TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_kb_verdicts ON kb_verdicts(criterion_id, cr_id, id);
CREATE TABLE IF NOT EXISTS kb_applicability (
    id INTEGER PRIMARY KEY AUTOINCREMENT, criterion_id TEXT NOT NULL, cr_id TEXT NOT NULL, bucket_keys TEXT NOT NULL, features_json TEXT NOT NULL,
    choice TEXT NOT NULL, depends_on TEXT NOT NULL DEFAULT '[]', reason TEXT NOT NULL DEFAULT '', actor TEXT NOT NULL,
    kb_version TEXT NOT NULL, source TEXT NOT NULL DEFAULT 'ui', created_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_kb_applicability ON kb_applicability(criterion_id, cr_id, id)
"""


class FeedbackError(ValueError):
    """Invalid feedback data (the API returns 422)."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class KBStore:
    def __init__(self, path: Path):
        self.path = Path(path)
        with sqlite_transaction(self.path) as db:
            db.executescript(SCHEMA)

    def record_verdict(self, criterion_id: str, cr_id: str, features: CRFeatures, *, bo_verdict: str, machine_verdict: str | None = None,
                       machine_method: str | None = None, reason: str = "", actor: str = "", advisory_id: str = "") -> None:
        reason = " ".join(reason.split())
        if bo_verdict not in VERDICTS:
            raise FeedbackError(msg("kb.feedback.invalid_bo_verdict"))
        if machine_verdict in VERDICTS and machine_verdict != bo_verdict and len(reason) < 3:
            raise FeedbackError(msg("kb.feedback.reason_required_when_differs"))
        with sqlite_transaction(self.path) as db:
            db.execute("INSERT INTO kb_verdicts (criterion_id,cr_id,advisory_id,bucket_keys,features_json,machine_verdict,machine_method,bo_verdict,reason,actor,kb_version,created_at)"
                       " VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                       (criterion_id, cr_id, advisory_id, json.dumps(bucket_keys(features)), features.model_dump_json(), machine_verdict, machine_method,
                        bo_verdict, reason[:500], (actor or "local")[:120], KB_VERSION, _now()))

    def record_applicability(self, criterion_id: str, cr_id: str, features: CRFeatures, *, choice: str, depends_on: list[str] | None = None,
                             reason: str = "", actor: str = "", source: str = "ui") -> None:
        depends_on = list(dict.fromkeys(depends_on or []))
        if choice not in CHOICES:
            raise FeedbackError(msg("kb.feedback.invalid_choice"))
        unknown = [d for d in depends_on if d not in FEATURE_NAMES]
        if unknown:
            raise FeedbackError(msg("kb.feedback.unknown_depends_on_prefix") + ", ".join(unknown))
        if choice == "CONTEXTUAL" and not depends_on and len(" ".join(reason.split())) < 3:
            raise FeedbackError(msg("kb.feedback.contextual_needs_depends_on"))
        with sqlite_transaction(self.path) as db:
            db.execute("INSERT INTO kb_applicability (criterion_id,cr_id,bucket_keys,features_json,choice,depends_on,reason,actor,kb_version,source,created_at)"
                       " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                       (criterion_id, cr_id, json.dumps(bucket_keys(features)), features.model_dump_json(), choice, json.dumps(depends_on),
                        " ".join(reason.split())[:500], (actor or "local")[:120], KB_VERSION, source, _now()))

    def latest_verdicts(self, criterion_id: str) -> dict[str, dict]:
        with sqlite_transaction(self.path) as db:
            rows = db.execute("SELECT * FROM kb_verdicts WHERE criterion_id=? ORDER BY id", (criterion_id,)).fetchall()
        return {r["cr_id"]: dict(r) for r in rows}

    def latest_applicability(self, criterion_id: str) -> dict[str, dict]:
        with sqlite_transaction(self.path) as db:
            rows = db.execute("SELECT * FROM kb_applicability WHERE criterion_id=? ORDER BY id", (criterion_id,)).fetchall()
        return {r["cr_id"]: dict(r) for r in rows}

    def migrate_old_votes(self) -> int:
        """Copy old votes (criteria_votes) into kb_applicability under bucket '*'; re-running adds no duplicates. Returns the number of new rows."""
        added = 0
        with sqlite_transaction(self.path) as db:
            has_old = db.execute("SELECT 1 FROM sqlite_master WHERE name='criteria_votes'").fetchone()
            if not has_old:
                return 0
            for v in db.execute("SELECT * FROM criteria_votes ORDER BY id").fetchall():
                exists = db.execute("SELECT 1 FROM kb_applicability WHERE source='migrated' AND criterion_id=? AND cr_id=? AND created_at=?",
                                    (v["criterion_id"], v["cr_id"], v["created_at"])).fetchone()
                if exists:
                    continue
                # an old 'Contextual' vote does not say what it depends on: keep it as CONTEXTUAL with an unspecified condition
                db.execute("INSERT INTO kb_applicability (criterion_id,cr_id,bucket_keys,features_json,choice,depends_on,reason,actor,kb_version,source,created_at)"
                           " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                           (v["criterion_id"], v["cr_id"], '["*"]', "{}", v["choice"], '["unspecified"]' if v["choice"] == "CONTEXTUAL" else "[]",
                            "", v["actor"], KB_VERSION, "migrated", v["created_at"]))
                added += 1
        return added
