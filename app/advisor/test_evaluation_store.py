"""Immutable local records of contextual test assessments."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field
from typing import Literal

from app.advisor.test_evaluation import EvaluationInput, EvaluationResult
from app.storage.sqlite import sqlite_transaction


class StoredEvaluation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evaluation_id: str
    cr_id: str
    source_revision: str
    step_uid: str
    expected_source: str
    input_sha256: str
    capture_refs: list[str]
    capture_sha256: dict[str, str]
    evaluated_at: datetime
    result: EvaluationResult


class EvaluationReview(BaseModel):
    model_config = ConfigDict(extra="forbid")

    review_id: str
    evaluation_id: str
    cr_id: str
    source_revision: str
    decision: Literal["ACCEPT", "REJECT"]
    actor: str = Field(min_length=1, max_length=120)
    reason: str = Field(min_length=3, max_length=2000)
    created_at: datetime


class EvaluationStore:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite_transaction(self.path) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS test_evaluations(
                  evaluation_id TEXT PRIMARY KEY, cr_id TEXT NOT NULL,
                  source_revision TEXT NOT NULL, step_uid TEXT NOT NULL,
                  evaluated_at TEXT NOT NULL, payload TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_test_evaluations_step
                  ON test_evaluations(cr_id, step_uid, evaluated_at);
                CREATE INDEX IF NOT EXISTS idx_test_evaluations_revision
                  ON test_evaluations(cr_id, source_revision, step_uid, evaluated_at);
                CREATE TABLE IF NOT EXISTS test_evaluation_reviews(
                  review_id TEXT PRIMARY KEY, evaluation_id TEXT NOT NULL,
                  cr_id TEXT NOT NULL, source_revision TEXT NOT NULL,
                  created_at TEXT NOT NULL, payload TEXT NOT NULL,
                  FOREIGN KEY(evaluation_id) REFERENCES test_evaluations(evaluation_id)
                );
                CREATE INDEX IF NOT EXISTS idx_test_reviews_revision
                  ON test_evaluation_reviews(cr_id, source_revision, created_at);
            """)

    @staticmethod
    def _digest(value: str) -> str:
        return hashlib.sha256(value.encode("utf-8")).hexdigest()

    def save(self, source: EvaluationInput, result: EvaluationResult) -> StoredEvaluation:
        if result.step_uid != source.step_uid or result.expected_source != source.expected_source:
            raise ValueError("Result does not belong to this checklist step")
        record = StoredEvaluation(
            evaluation_id="test-eval-" + uuid4().hex,
            cr_id=source.cr_id, source_revision=source.source_revision,
            step_uid=source.step_uid, expected_source=source.expected_source,
            input_sha256=self._digest(json.dumps(source.model_dump(mode="json"), ensure_ascii=False,
                                                 sort_keys=True, separators=(",", ":"))),
            capture_refs=[item.source_ref for item in source.captures],
            capture_sha256={item.capture_id: self._digest(item.text) for item in source.captures},
            evaluated_at=datetime.now(timezone.utc), result=result,
        )
        with sqlite_transaction(self.path) as db:
            db.execute("INSERT INTO test_evaluations VALUES (?,?,?,?,?,?)",
                       (record.evaluation_id, record.cr_id, record.source_revision,
                        record.step_uid, record.evaluated_at.isoformat(),
                        record.model_dump_json()))
        return record

    def get(self, evaluation_id: str) -> StoredEvaluation | None:
        with sqlite_transaction(self.path) as db:
            row = db.execute("SELECT payload FROM test_evaluations WHERE evaluation_id=?",
                             (evaluation_id,)).fetchone()
        return StoredEvaluation.model_validate_json(row["payload"]) if row else None

    def for_step(self, cr_id: str, step_uid: str, source_revision: str,
                 limit: int = 100) -> list[StoredEvaluation]:
        """Return history; callers must check the stored revision against the current CR."""
        if not 1 <= limit <= 100:
            raise ValueError("limit must be between 1 and 100")
        with sqlite_transaction(self.path) as db:
            rows = db.execute(
                "SELECT payload FROM test_evaluations WHERE cr_id=? AND step_uid=? "
                "AND source_revision=? ORDER BY evaluated_at DESC, evaluation_id DESC LIMIT ?",
                (cr_id, step_uid, source_revision, limit),
            ).fetchall()
        return [StoredEvaluation.model_validate_json(row["payload"]) for row in rows]

    def latest_for_revision(self, cr_id: str, source_revision: str) -> dict[str, StoredEvaluation]:
        """Return one latest assessment per step for the current source revision."""
        with sqlite_transaction(self.path) as db:
            rows = db.execute(
                """SELECT payload FROM (
                     SELECT payload, step_uid,
                            ROW_NUMBER() OVER (PARTITION BY step_uid
                               ORDER BY evaluated_at DESC, evaluation_id DESC) AS rank
                     FROM test_evaluations WHERE cr_id=? AND source_revision=?
                   ) WHERE rank=1""",
                (cr_id, source_revision),
            ).fetchall()
        results = [StoredEvaluation.model_validate_json(row["payload"]) for row in rows]
        return {item.step_uid: item for item in results}

    def append_review(self, evaluation_id: str, *, cr_id: str, source_revision: str,
                      decision: Literal["ACCEPT", "REJECT"], actor: str,
                      reason: str) -> EvaluationReview:
        review = EvaluationReview(
            review_id="test-review-" + uuid4().hex,
            evaluation_id=evaluation_id, cr_id=cr_id, source_revision=source_revision,
            decision=decision, actor=actor.strip(), reason=reason.strip(),
            created_at=datetime.now(timezone.utc),
        )
        with sqlite_transaction(self.path) as db:
            row = db.execute("SELECT payload FROM test_evaluations WHERE evaluation_id=?",
                             (evaluation_id,)).fetchone()
            if row is None:
                raise ValueError("Test evaluation not found")
            saved = StoredEvaluation.model_validate_json(row["payload"])
            if saved.cr_id != cr_id or saved.source_revision != source_revision:
                raise ValueError("Test evaluation does not match current CR revision")
            db.execute("INSERT INTO test_evaluation_reviews VALUES (?,?,?,?,?,?)",
                       (review.review_id, evaluation_id, cr_id, source_revision,
                        review.created_at.isoformat(), review.model_dump_json()))
        return review

    def reviews_for_revision(self, cr_id: str, source_revision: str) -> dict[str, list[EvaluationReview]]:
        with sqlite_transaction(self.path) as db:
            rows = db.execute(
                "SELECT payload FROM test_evaluation_reviews WHERE cr_id=? AND source_revision=? "
                "ORDER BY created_at DESC, review_id DESC",
                (cr_id, source_revision),
            ).fetchall()
        by_id: dict[str, list[EvaluationReview]] = {}
        for row in rows:
            review = EvaluationReview.model_validate_json(row["payload"])
            by_id.setdefault(review.evaluation_id, []).append(review)
        return by_id
