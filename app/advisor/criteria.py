"""Criteria catalog: canonical review criteria, BO votes on them, and a confidence score that decides when a criterion is settled.

Every AI/rule finding is mapped to ONE canonical criterion (different wordings of the same essence share one criterion). The BO answers per
criterion, once per CR: REQUIRED / NOT_APPLICABLE / CONTEXTUAL. Votes accumulate; when the leading answer has enough distinct CRs behind it and a
high enough confidence, the criterion is "settled" and stops asking (REQUIRED keeps reporting violations; NOT_APPLICABLE is suppressed;
CONTEXTUAL is informational). Blocking deterministic rules are never settled away.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

from app.storage.sqlite import sqlite_transaction

CHOICES = ("REQUIRED", "NOT_APPLICABLE", "CONTEXTUAL")
CHOICE_LABEL = {"REQUIRED": "Bắt buộc", "NOT_APPLICABLE": "Không áp dụng", "CONTEXTUAL": "Tùy trường hợp"}
MIN_VOTES = int(os.getenv("AUTOCAB_CRITERIA_MIN_VOTES", "5"))       # distinct CRs behind the leading answer
MIN_CONFIDENCE = float(os.getenv("AUTOCAB_CRITERIA_MIN_CONFIDENCE", "0.6"))
AUDIT_EVERY = 10                                                      # a settled NOT_APPLICABLE resurfaces for ~1 in N CRs as a drift check

# (id, category, canonical statement) — the controlled vocabulary. New criteria proposed by the model join it as PROPOSED.
SEED = [
    ("crit-rollback-post-check", "MISSING_ROLLBACK", "Rollback phải có bước kiểm tra sau để xác nhận trạng thái cũ đã được khôi phục."),
    ("crit-rollback-symmetric", "MISSING_ROLLBACK", "Mỗi lệnh thay đổi phải có lệnh hoàn tác tương ứng trong rollback, đủ và đúng giá trị."),
    ("crit-rollback-order", "MISSING_ROLLBACK", "Thứ tự rollback giữa các node phải được nêu rõ để rollback một phần không gây lặp đường hay đứt dịch vụ."),
    ("crit-check-measurable", "INCOMPLETE_DOCS", "Kết quả mong muốn của bước kiểm tra phải đo được (giá trị/ngưỡng cụ thể), không chỉ ghi chung chung như 'thành công'."),
    ("crit-kpi-per-node", "INCOMPLETE_DOCS", "Kiểm tra KPI (CPU/MEM/băng thông/delay/lỗi gói) phải gắn với node chịu tác động, có ngưỡng và người thực hiện."),
    ("crit-blast-radius", "UNCLEAR_IMPACT", "Hồ sơ phải mô tả bán kính ảnh hưởng và luồng lưu lượng trong lúc CR đang thực hiện dở dang."),
    ("crit-pair-sequence", "UNCLEAR_IMPACT", "Với node thuộc cặp dự phòng, phải thay đổi tuần tự từng node và có kiểm tra giữa hai node."),
    ("crit-test-proves-change", "INCOMPLETE_DOCS", "Ca test dịch vụ phải chứng minh đối tượng đã thay đổi hoạt động đúng (ping/traceroute/test dịch vụ tới đích đã đổi)."),
    ("crit-pre-check-baseline", "INCOMPLETE_DOCS", "Trước khi thay đổi phải đọc trạng thái hiện tại của đối tượng sẽ đổi để có đường cơ sở."),
    ("crit-post-check-targeted", "INCOMPLETE_DOCS", "Kiểm tra sau phải xem đúng đối tượng, bảng định tuyến/VRF đã thay đổi."),
    ("crit-health-check-all-nodes", "INCOMPLETE_DOCS", "Mỗi node bị tác động phải có health-check trước và sau trong sheet Check."),
    ("crit-personnel-filled", "INCOMPLETE_DOCS", "Danh sách nhân sự thực hiện và kiểm tra chéo phải được điền đầy đủ."),
    ("crit-no-manual-in-config", "INCOMPLETE_DOCS", "Bước thủ công hoặc vật lý phải có mô tả, kết quả kiểm chứng và rollback; không chen ghi chú vào MOP cấu hình."),
    ("crit-title-matches-action", "UNCLEAR_IMPACT", "Tiêu đề và mô tả CR phải phản ánh đúng hành động thực tế (thêm/xoá/thay thế tuyến) và mức ảnh hưởng dịch vụ."),
    ("crit-make-before-break", "UNCLEAR_IMPACT", "Khi thay thế tuyến phải thêm tuyến mới trước rồi mới xoá tuyến cũ để không có khoảnh khắc mất đường."),
    ("crit-service-impact-commands", "DANGEROUS_COMMAND", "Lệnh có thể làm gián đoạn dịch vụ phải thực hiện đúng khung giờ, có cô lập và có phương án dự phòng."),
]

# Deterministic findings that BO can also vote on (non-blocking ones only; blocking rules can never be settled away).
CODE_TO_CRITERION = {
    "XCHK-ROLLBACK-ASYM": "crit-rollback-symmetric", "XCHK-ROLLBACK-ORDER": "crit-make-before-break", "XCHK-REMOVE-BEFORE-ADD": "crit-make-before-break",
    "XCHK-NO-TARGETED-PRECHECK": "crit-pre-check-baseline", "XCHK-NO-TARGETED-POSTCHECK": "crit-post-check-targeted", "XCHK-NO-CHECKS": "crit-health-check-all-nodes",
    "XCHK-MANUAL-STEP": "crit-no-manual-in-config", "XCHK-IMPACT-CLAIM": "crit-title-matches-action", "XCHK-TEST-NOT-ABOUT-CHANGE": "crit-test-proves-change",
    "RISK-SERVICE-IMPACT": "crit-service-impact-commands",
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS criteria (
    id TEXT PRIMARY KEY, category TEXT NOT NULL, statement TEXT NOT NULL, origin TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'ACTIVE', created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS criteria_votes (
    id INTEGER PRIMARY KEY AUTOINCREMENT, criterion_id TEXT NOT NULL, cr_id TEXT NOT NULL, choice TEXT NOT NULL, actor TEXT NOT NULL,
    advisory_id TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_criteria_votes ON criteria_votes(criterion_id, cr_id, id)
"""


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFC", str(text)).casefold()
    return re.sub(r"\s+", " ", text).strip()


def tokens(text: str) -> set[str]:
    """Words of a statement without node names, IPs and other identifiers, so two wordings of one idea overlap."""
    return {t for t in re.findall(r"[^\W\d_]{3,}", _norm(text))}


def jaccard(a: str, b: str) -> float:
    ta, tb = tokens(a), tokens(b)
    return len(ta & tb) / max(1, len(ta | tb))


def wilson_lower(k: int, n: int, z: float = 1.28) -> float:
    """Lower confidence bound (~80%) of the share k/n: 5/5 -> 0.75, 4/5 -> 0.51, 8/9 -> 0.69, 5/9 -> 0.35. `assess` additionally requires MIN_VOTES agreeing CRs, so 3/3 never settles."""
    if n <= 0:
        return 0.0
    p = k / n
    denom = 1 + z * z / n
    centre = p + z * z / (2 * n)
    margin = z * math.sqrt((p * (1 - p) + z * z / (4 * n)) / n)
    return max(0.0, (centre - margin) / denom)


def assess(counts: dict[str, int]) -> dict:
    """Leading answer, its confidence and whether the criterion is settled."""
    n = sum(counts.values())
    leader, k = max(counts.items(), key=lambda kv: kv[1]) if n else (None, 0)
    confidence = wilson_lower(k, n) if n else 0.0
    settled = bool(n and k >= MIN_VOTES and confidence >= MIN_CONFIDENCE)
    return {"counts": counts, "votes": n, "leader": leader if n else None, "confidence": round(confidence, 3),
            "settled": settled, "state": leader if settled else None, "needs": max(0, MIN_VOTES - k)}


class CriteriaStore:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        with sqlite_transaction(self.path) as db:
            db.executescript(SCHEMA)
            now = datetime.now(timezone.utc).isoformat()
            for cid, category, statement in SEED:
                db.execute("INSERT OR IGNORE INTO criteria (id,category,statement,origin,created_at) VALUES (?,?,?,?,?)", (cid, category, statement, "SEED", now))

    def list(self) -> list[dict]:
        with sqlite_transaction(self.path) as db:
            return [dict(r) for r in db.execute("SELECT * FROM criteria WHERE status='ACTIVE' ORDER BY created_at, id")]

    def get(self, cid: str) -> dict | None:
        with sqlite_transaction(self.path) as db:
            row = db.execute("SELECT * FROM criteria WHERE id=?", (cid,)).fetchone()
        return dict(row) if row else None

    def propose(self, statement: str, category: str = "OTHER") -> str:
        """Add a model-proposed criterion unless it is essentially an existing one (then return that one)."""
        statement = " ".join(statement.split())[:240]
        best = max(self.list(), key=lambda c: jaccard(statement, c["statement"]), default=None)
        if best and jaccard(statement, best["statement"]) >= 0.5:
            return best["id"]
        cid = "crit-p-" + hashlib.sha256(_norm(statement).encode()).hexdigest()[:10]
        with sqlite_transaction(self.path) as db:
            db.execute("INSERT OR IGNORE INTO criteria (id,category,statement,origin,created_at) VALUES (?,?,?,?,?)",
                       (cid, category if category else "OTHER", statement, "PROPOSED", datetime.now(timezone.utc).isoformat()))
        return cid

    def vote(self, criterion_id: str, cr_id: str, choice: str, actor: str = "", advisory_id: str = "") -> None:
        if choice not in CHOICES:
            raise ValueError("choice must be one of " + ", ".join(CHOICES))
        if self.get(criterion_id) is None:
            raise KeyError("unknown criterion")
        with sqlite_transaction(self.path) as db:
            db.execute("INSERT INTO criteria_votes (criterion_id,cr_id,choice,actor,advisory_id,created_at) VALUES (?,?,?,?,?,?)",
                       (criterion_id, cr_id, choice, (actor or "local")[:120], advisory_id, datetime.now(timezone.utc).isoformat()))

    def counts(self, criterion_id: str) -> dict[str, int]:
        """Latest vote per CR (a BO can change their mind on a CR; one CR is one vote)."""
        with sqlite_transaction(self.path) as db:
            rows = db.execute("SELECT cr_id, choice FROM criteria_votes WHERE criterion_id=? ORDER BY id", (criterion_id,)).fetchall()
        latest = {r["cr_id"]: r["choice"] for r in rows}
        out = {c: 0 for c in CHOICES}
        for choice in latest.values():
            out[choice] += 1
        return out

    def my_vote(self, criterion_id: str, cr_id: str) -> str | None:
        with sqlite_transaction(self.path) as db:
            row = db.execute("SELECT choice FROM criteria_votes WHERE criterion_id=? AND cr_id=? ORDER BY id DESC LIMIT 1", (criterion_id, cr_id)).fetchone()
        return row["choice"] if row else None

    def status(self, criterion_id: str) -> dict:
        return assess(self.counts(criterion_id))


def audit_surfaces(criterion_id: str, cr_id: str) -> bool:
    """Deterministic ~1-in-AUDIT_EVERY sample of CRs for which a settled 'not applicable' criterion is shown anyway (drift check)."""
    return int(hashlib.sha256(f"{criterion_id}:{cr_id}".encode()).hexdigest()[:8], 16) % AUDIT_EVERY == 0


CANON_SYSTEM = (
    "You normalise review findings on network Change Requests into CANONICAL CRITERIA. You get a CATALOG of existing criteria (id + general statement) "
    "and a list of FINDINGS (title, detail). For every finding choose the ONE catalog criterion that expresses the same essential requirement, even if the "
    "finding names specific nodes, IPs, VRFs or uses different words. Only if no catalog criterion truly expresses it, answer NEW with a general statement: "
    "Vietnamese, imperative, <= 25 words, no node names, IPs or vendor-specific commands, phrased as a rule that would apply to many CRs. Choose an existing "
    "id ONLY when the finding is a direct instance of that criterion; a finding that is merely related must get NEW (a wrong grouping is worse than a new criterion). "
    "Rate the fit 1-5 (5 = the finding is exactly this criterion, 2 or less = loosely related). Return only JSON "
    "{\"mapping\":[{\"i\":<finding index>,\"fit\":<1-5>,\"criterion_id\":\"<id or NEW>\",\"new_statement\":\"...\","
    "\"category\":\"MISSING_ROLLBACK|WRONG_WINDOW|UNCLEAR_IMPACT|DANGEROUS_COMMAND|INCOMPLETE_DOCS|CONFLICT|OTHER\"}]}."
)


def canonicalize(issues: list[dict], store: CriteriaStore, *, chat=None, log=None) -> list[str]:
    """Map each finding {title, detail} to a criterion id (same order). `chat(system, user) -> json text`; lexical fallback if it fails."""
    catalog = store.list()
    by_id = {c["id"]: c for c in catalog}
    result: list[str | None] = [None] * len(issues)

    def lexical(issue) -> str | None:
        text = issue["title"] + " " + issue.get("detail", "")[:200]
        best = max(catalog, key=lambda c: jaccard(text, c["statement"]), default=None)
        return best["id"] if best and jaccard(text, best["statement"]) >= 0.22 else None

    if chat and issues:
        listing = "\n".join(f"- {c['id']}: {c['statement']}" for c in catalog)
        findings = "\n".join(f"{i}. {x['title']} — {x.get('detail', '')[:220]}" for i, x in enumerate(issues))
        try:
            raw = json.loads(chat(CANON_SYSTEM, f"CATALOG:\n{listing}\n\nFINDINGS:\n{findings}"))
            for item in raw.get("mapping", []):
                i = item.get("i")
                if not isinstance(i, int) or not 0 <= i < len(issues):
                    continue
                cid = item.get("criterion_id")
                weak = isinstance(item.get("fit"), (int, float)) and item["fit"] <= 2
                if cid in by_id and not weak:
                    result[i] = cid
                elif weak and str(item.get("new_statement", "")).strip():
                    result[i] = store.propose(str(item["new_statement"]), str(item.get("category", "OTHER")))
                elif cid == "NEW" and str(item.get("new_statement", "")).strip():
                    result[i] = store.propose(str(item["new_statement"]), str(item.get("category", "OTHER")))
        except Exception as error:  # noqa: BLE001 - the lexical fallback keeps the review going
            if log:
                log("WARN", "AI_CRITERIA_FALLBACK", f"Không ép được về tiêu chí chuẩn bằng LLM ({type(error).__name__}); dùng so khớp từ khoá", None)
    for i, issue in enumerate(issues):
        if result[i] is None:
            result[i] = lexical(issue) or store.propose(re.sub(r"\b\w*\d\w*\b", "", issue["title"]).strip() or issue["title"], issue.get("category", "OTHER"))
    return result  # type: ignore[return-value]
