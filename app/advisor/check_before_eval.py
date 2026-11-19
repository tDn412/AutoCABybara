"""Check Before Change log comparison engine using LLM with deterministic fallback."""
from __future__ import annotations

import json
import re
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field

from app.llm.gateway import settings
from app.advisor.test_evaluation import (
    EvidenceCapture,
    EvaluationInput,
    evaluate_test,
)
from app.parsers.manual_contract import known
from app.text import msg, terms


class CheckBeforeItem(BaseModel):
    model_config = ConfigDict(extra="ignore")

    step_id: str
    node: str
    command: str
    expected: str
    action: str = ""
    source: str = ""
    actual_output: str = ""
    verdict: Literal["PASS", "FAIL", "INCONCLUSIVE", "PENDING"] = "PENDING"
    reason: str = ""
    evidence_quote: str = ""
    evaluated_at: str | None = None
    evaluated_by: str = "LLM_ADVISOR"


class CheckBeforeEvaluationResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")

    cr_id: str
    total_steps: int
    passed_count: int
    failed_count: int
    inconclusive_count: int
    evaluated_at: str
    items: list[CheckBeforeItem]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _get_cache_db() -> Path:
    db_path = Path(__file__).resolve().parents[2] / "data" / "check_before_cache.db"
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS check_before_eval_cache (
                cr_id TEXT NOT NULL,
                source_revision TEXT NOT NULL,
                payload TEXT NOT NULL,
                evaluated_at TEXT NOT NULL,
                PRIMARY KEY(cr_id, source_revision)
            )
        """)
    return db_path


def get_cached_evaluation(cr_id: str, source_revision: str) -> CheckBeforeEvaluationResponse | None:
    try:
        db_path = _get_cache_db()
        with sqlite3.connect(db_path) as conn:
            row = conn.execute(
                "SELECT payload FROM check_before_eval_cache WHERE cr_id = ? AND source_revision = ?",
                (cr_id, source_revision or ""),
            ).fetchone()
            if row:
                data = json.loads(row[0])
                return CheckBeforeEvaluationResponse.model_validate(data)
    except Exception:
        pass
    return None


def set_cached_evaluation(res: CheckBeforeEvaluationResponse, source_revision: str) -> None:
    try:
        db_path = _get_cache_db()
        with sqlite3.connect(db_path) as conn:
            conn.execute(
                "INSERT OR REPLACE INTO check_before_eval_cache (cr_id, source_revision, payload, evaluated_at) VALUES (?, ?, ?, ?)",
                (res.cr_id, source_revision or "", res.model_dump_json(), res.evaluated_at),
            )
    except Exception:
        pass


def _smart_heuristic_evaluate(
    command: str,
    expected: str,
    output: str,
    node: str,
) -> tuple[Literal["PASS", "FAIL", "INCONCLUSIVE"], str, str]:
    """Fallback rule-based semantic evaluation when LLM key is not configured."""
    clean_expected = (expected or "").strip()
    clean_output = (output or "").strip()

    if not clean_expected or clean_expected.upper() in set(terms("advisor.check_before_eval.expected_placeholder_values")):
        return "INCONCLUSIVE", msg("advisor.check_before_eval.expected_missing_reason"), ""

    if not clean_output:
        return "INCONCLUSIVE", msg("advisor.check_before_eval.no_capture_reason", node=node), ""

    # Check for CPU / Memory threshold condition: e.g. "CPU <= 80%", "MEM < 90%"
    metric_match = re.search(r"(CPU|MEM|MEMORY)\s*(<=|>=|<|>)\s*(\d+(?:\.\d+)?)\s*%", clean_expected, re.I)
    if metric_match:
        metric_name = metric_match.group(1).upper()
        op = metric_match.group(2)
        limit = float(metric_match.group(3))
        # Look for e.g. "CPU usage: 28%" or "Memory usage: 46%" in output
        val_match = re.search(rf"{metric_name}.*?(\d+(?:\.\d+)?)\s*%", clean_output, re.I)
        if val_match:
            val = float(val_match.group(1))
            quote = val_match.group(0)
            passed = {
                "<": val < limit,
                ">": val > limit,
                "<=": val <= limit,
                ">=": val >= limit,
            }.get(op, False)
            if passed:
                return "PASS", msg("advisor.check_before_eval.metric_pass_reason", metric_name=metric_name, val=val, op=op, limit=limit), quote
            return "FAIL", msg("advisor.check_before_eval.metric_fail_reason", metric_name=metric_name, val=val, op=op, limit=limit), quote

    # Check for interface up/up condition
    if re.search(r"\bUP\s*/?\s*UP\b", clean_expected, re.I):
        if re.search(r"\bDOWN\b", clean_output, re.I):
            down_match = re.search(r".*DOWN.*", clean_output, re.I)
            quote = down_match.group(0).strip() if down_match else "DOWN"
            return "FAIL", msg("advisor.check_before_eval.port_down_reason", node=node), quote
        if re.search(r"\bUP\b", clean_output, re.I):
            up_match = re.search(r".*UP.*", clean_output, re.I)
            quote = up_match.group(0).strip() if up_match else "UP"
            return "PASS", msg("advisor.check_before_eval.port_up_reason", node=node), quote

    # Check for BGP Established
    if re.search(r"Established", clean_expected, re.I):
        if re.search(r"\bEstablished\b", clean_output, re.I):
            est_match = re.search(r".*Established.*", clean_output, re.I)
            quote = est_match.group(0).strip() if est_match else "Established"
            return "PASS", msg("advisor.check_before_eval.bgp_established_reason", node=node), quote
        if re.search(r"\b(Active|Idle|Connect)\b", clean_output, re.I):
            st_match = re.search(r"\b(Active|Idle|Connect)\b", clean_output, re.I)
            quote = st_match.group(0) if st_match else ""
            return "FAIL", msg("advisor.check_before_eval.bgp_not_established_reason", node=node, quote=quote), quote

    # NOT NULL check
    if clean_expected.upper() == "NOT NULL":
        first_line = clean_output.splitlines()[0] if clean_output else ""
        return "PASS", msg("advisor.check_before_eval.not_null_reason", node=node), first_line[:120]

    # Substring matching (case-insensitive)
    if clean_expected.lower() in clean_output.lower():
        idx = clean_output.lower().find(clean_expected.lower())
        quote = clean_output[idx : idx + len(clean_expected)]
        return "PASS", msg("advisor.check_before_eval.substring_match_reason", clean_expected=clean_expected), quote

    # If output indicates error or timeout
    if re.search(r"\b(error|timeout|failed|refused|unreachable)\b", clean_output, re.I):
        err_match = re.search(r".*(error|timeout|failed|refused|unreachable).*", clean_output, re.I)
        quote = err_match.group(0).strip() if err_match else ""
        return "FAIL", msg("advisor.check_before_eval.command_error_reason", node=node), quote

    return "INCONCLUSIVE", msg("advisor.check_before_eval.inconclusive_semantic_reason", clean_expected=clean_expected), clean_output[:120]


def evaluate_single_step(
    cr_id: str,
    source_revision: str,
    step: dict,
    output: str,
) -> CheckBeforeItem:
    """Evaluate one Check Before step against its expected result using LLM or smart heuristic."""
    step_id = str(step.get("uid") or step.get("id") or "")
    node = str(step.get("node") or "Unknown")
    command = str(step.get("command") or "")
    expected = str(step.get("expected") or "")
    action = str(step.get("action") or "")
    source = str(step.get("source") or "")

    has_llm = settings().configured

    verdict: Literal["PASS", "FAIL", "INCONCLUSIVE", "PENDING"] = "INCONCLUSIVE"
    reason = ""
    evidence_quote = ""
    evaluated_by = "LLM_ADVISOR" if has_llm else "HEURISTIC_RULE"

    if has_llm and command and expected and output and known(command) and known(expected):
        now_dt = datetime.now(timezone.utc)
        capture = EvidenceCapture(
            capture_id=f"cap_{step_id}_{int(now_dt.timestamp())}",
            source_ref=step_id,
            kind="SSH_OUTPUT",
            text=output,
            node=node,
            command=command,
            captured_at=now_dt,
            exit_code=0,
            complete=True,
            collection_status="COMPLETE",
        )
        input_data = EvaluationInput(
            cr_id=cr_id,
            source_revision=source_revision,
            step_uid=step_id,
            expected_source="MOP:Check Before Change",
            step=step_id,
            action=action,
            command=command,
            expected=expected,
            node=node,
            phase="before",
            context=msg("advisor.check_before_eval.context_label", cr_id=cr_id),
            captures=[capture],
        )
        try:
            with httpx.Client(timeout=httpx.Timeout(6.0, connect=2.0)) as fast_client:
                llm_res = evaluate_test(input_data, client=fast_client)
            if llm_res.status == "COMPLETE" and llm_res.verdict in {"PASS", "FAIL", "INCONCLUSIVE"}:
                verdict = llm_res.verdict
                reason = llm_res.reason
                evidence_quote = llm_res.evidence[0].quote if llm_res.evidence else ""
                evaluated_by = f"LLM:{llm_res.model or 'default'}"
            else:
                verdict, reason, evidence_quote = _smart_heuristic_evaluate(command, expected, output, node)
                evaluated_by = "HEURISTIC_FALLBACK"
        except Exception:
            verdict, reason, evidence_quote = _smart_heuristic_evaluate(command, expected, output, node)
            evaluated_by = "HEURISTIC_FALLBACK"
    else:
        verdict, reason, evidence_quote = _smart_heuristic_evaluate(command, expected, output, node)

    return CheckBeforeItem(
        step_id=step_id,
        node=node,
        command=command,
        expected=expected,
        action=action,
        source=source,
        actual_output=output,
        verdict=verdict,
        reason=reason,
        evidence_quote=evidence_quote,
        evaluated_at=_now(),
        evaluated_by=evaluated_by,
    )


def evaluate_cr_check_before(
    cr_id: str,
    mop: dict,
    latest_run: dict | None = None,
    source_revision: str = "",
    force_recheck: bool = False,
) -> CheckBeforeEvaluationResponse:
    """Evaluate all Check Before Change steps for a given CR."""
    rev_key = source_revision or str(mop.get("hash") or "")
    if not force_recheck:
        cached = get_cached_evaluation(cr_id, rev_key)
        if cached is not None:
            return cached

    steps = mop.get("steps") or []
    nodes = mop.get("nodes") or []

    before_steps = [
        s for s in steps
        if s.get("source_phase") == "before" or s.get("phase") == "before"
    ]

    # Map existing output from latest_run if available
    outputs_by_step_id: dict[str, str] = {}
    if latest_run and isinstance(latest_run.get("results"), list):
        for res in latest_run["results"]:
            s_id = str(res.get("step_id") or "")
            if s_id and res.get("output"):
                outputs_by_step_id[s_id] = str(res["output"])

    # No synthetic evidence: a step without a real capture stays INCONCLUSIVE (BRD FR-08, RULE-02).

    def _eval_one(step: dict) -> CheckBeforeItem:
        s_id = str(step.get("id") or step.get("uid") or "")
        out = outputs_by_step_id.get(s_id, "")
        return evaluate_single_step(cr_id, rev_key, step, out)

    with ThreadPoolExecutor(max_workers=6) as executor:
        items = list(executor.map(_eval_one, before_steps))

    passed = sum(1 for item in items if item.verdict == "PASS")
    failed = sum(1 for item in items if item.verdict == "FAIL")
    inconclusive = sum(1 for item in items if item.verdict == "INCONCLUSIVE")

    response = CheckBeforeEvaluationResponse(
        cr_id=cr_id,
        total_steps=len(items),
        passed_count=passed,
        failed_count=failed,
        inconclusive_count=inconclusive,
        evaluated_at=_now(),
        items=items,
    )
    set_cached_evaluation(response, rev_key)
    return response
