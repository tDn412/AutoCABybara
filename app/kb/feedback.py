"""Phản hồi của BO, lưu thành hai loại riêng:

kb_verdicts      kết luận cho MỘT CR: tiêu chí này CR đạt / không đạt / không áp dụng (so với kết luận của máy)
kb_applicability tính áp dụng chung của tiêu chí: Bắt buộc / Không áp dụng / Tùy (Tùy thì phải nói tùy vào đặc trưng nào)

Mỗi dòng giữ đặc trưng ngữ cảnh của CR tại thời điểm quyết định, nên về sau tính lại được theo nhóm. Chỉ thêm dòng mới, không sửa;
phiếu mới nhất của mỗi (tiêu chí, CR) là phiếu có hiệu lực.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from app.kb.schemas import CRFeatures, bucket_keys
from app.storage.sqlite import sqlite_transaction

VERDICTS = ("PASS", "FAIL", "NOT_APPLICABLE")
CHOICES = ("REQUIRED", "NOT_APPLICABLE", "CONTEXTUAL")
FEATURE_NAMES = tuple(CRFeatures.model_fields)
KB_VERSION = "seed"   # sẽ thành số phiên bản kho khi có quy trình xuất bản (giai đoạn 4)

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
    """Dữ liệu phản hồi không hợp lệ (API trả 422)."""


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
            raise FeedbackError("bo_verdict phải là PASS, FAIL hoặc NOT_APPLICABLE.")
        if machine_verdict in VERDICTS and machine_verdict != bo_verdict and len(reason) < 3:
            raise FeedbackError("Cần ghi lý do (từ 3 ký tự) khi kết luận khác với máy.")
        with sqlite_transaction(self.path) as db:
            db.execute("INSERT INTO kb_verdicts (criterion_id,cr_id,advisory_id,bucket_keys,features_json,machine_verdict,machine_method,bo_verdict,reason,actor,kb_version,created_at)"
                       " VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                       (criterion_id, cr_id, advisory_id, json.dumps(bucket_keys(features)), features.model_dump_json(), machine_verdict, machine_method,
                        bo_verdict, reason[:500], (actor or "local")[:120], KB_VERSION, _now()))

    def record_applicability(self, criterion_id: str, cr_id: str, features: CRFeatures, *, choice: str, depends_on: list[str] | None = None,
                             reason: str = "", actor: str = "", source: str = "ui") -> None:
        depends_on = list(dict.fromkeys(depends_on or []))
        if choice not in CHOICES:
            raise FeedbackError("choice phải là REQUIRED, NOT_APPLICABLE hoặc CONTEXTUAL.")
        unknown = [d for d in depends_on if d not in FEATURE_NAMES]
        if unknown:
            raise FeedbackError("depends_on có đặc trưng không tồn tại: " + ", ".join(unknown))
        if choice == "CONTEXTUAL" and not depends_on and len(" ".join(reason.split())) < 3:
            raise FeedbackError("Chọn 'Phụ thuộc' thì phải chọn đặc trưng (depends_on) hoặc ghi lý do (từ 3 ký tự). Chỉ ghi lý do nghĩa là hồ sơ còn thiếu đặc trưng.")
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
        """Chép phiếu cũ (criteria_votes) sang kb_applicability với nhóm '*'; chạy lại không sinh trùng. Trả về số dòng mới."""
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
                # phiếu 'Tùy' cũ không nói tùy vào gì: giữ làm CONTEXTUAL với điều kiện chưa rõ
                db.execute("INSERT INTO kb_applicability (criterion_id,cr_id,bucket_keys,features_json,choice,depends_on,reason,actor,kb_version,source,created_at)"
                           " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                           (v["criterion_id"], v["cr_id"], '["*"]', "{}", v["choice"], '["unspecified"]' if v["choice"] == "CONTEXTUAL" else "[]",
                            "", v["actor"], KB_VERSION, "migrated", v["created_at"]))
                added += 1
        return added
