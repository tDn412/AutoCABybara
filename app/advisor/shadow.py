"""Shadow-mode comparison: what the machine recommended versus what the BO decided, plus the one-click AI-finding labels.

The machine verdict is frozen into each BO decision when it is recorded (`machine_at_decision`), so the report
does not depend on advisor.db retention and shows whether the BO saw a current or a stale result. Decisions
recorded before that existed fall back to the advisory they reference. It asks nothing extra of the BO.

Read it as BRD section 10.2 metrics: agreement, false clears ("machine did not block but the BO did not approve",
the false-PASS risk to inspect case by case), false alarms, coverage (decisions that had a machine result), and
the precision of AI findings from engineer labels.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any

from pydantic import BaseModel, Field

from app.advisor.decision_opinion import FeedbackStore
from app.storage.sqlite import sqlite_transaction

BLOCKING = {"ERROR", "HIGH", "CRITICAL", "BLOCKING"}


def _get(item, key, default=None):
    return item.get(key, default) if isinstance(item, dict) else getattr(item, key, default)


def machine_recommendation(advisory) -> str:
    """REJECT when code found a blocking problem or the AI review (confirmed findings only) recommends it, else NO_BLOCKER.
    Accepts an AdvisoryResult or its JSON form. Results with the five-step conclusion use it: only a blocking problem found by
    code on real data counts as REJECT (app/advisor/evaluation.py); "the BO must confirm" is not a machine rejection."""
    conclusion = ((_get(advisory, "evaluation") or {}).get("conclusion") or {}).get("hint")
    if conclusion:
        return "REJECT" if conclusion == "RETURN" else "NO_BLOCKER"
    if any(_get(f, "severity") in BLOCKING and _get(f, "origin") != "AUTOCAB_AI" for f in _get(advisory, "findings", []) or []):
        return "REJECT"
    hint = (_get(advisory, "ai_review") or {}).get("decision_hint")
    return "REJECT" if hint == "REJECT" else "NO_BLOCKER"


def machine_at_decision(advisory: dict | None) -> dict | None:
    """What the BO had in front of them when deciding; stored inside the decision."""
    if not advisory:
        return None
    blocking = sorted({f.get("code") for f in advisory.get("findings", []) if f.get("severity") in BLOCKING and f.get("origin") != "AUTOCAB_AI"})
    return {"advisory_id": advisory.get("advisory_id"), "recommendation": machine_recommendation(advisory),
            "stale": bool(advisory.get("stale")), "blocking_codes": blocking[:20],
            "ai_decision_hint": (advisory.get("ai_review") or {}).get("decision_hint"),
            "conclusion": ((advisory.get("evaluation") or {}).get("conclusion") or {}).get("hint"),
            "evaluation_versions": advisory.get("evaluation_versions", {})}


def bo_outcome(decision: str) -> str | None:
    return {"REJECTED": "REJECT", "NEEDS_UPDATE": "REJECT", "APPROVED": "APPROVE"}.get(decision)


class ShadowRow(BaseModel):
    cr_id: str
    decided_at: str
    machine: str
    bo: str
    agree: bool
    stale_machine_result: bool
    bo_reasons: list[str] = Field(default_factory=list)
    blocking_codes: list[str] = Field(default_factory=list)
    advisory_id: str | None = None


class ShadowReport(BaseModel):
    decisions: int = Field(description="Latest APPROVED / REJECTED / NEEDS_UPDATE decision per CR")
    compared: int = Field(description="Decisions that had a machine result to compare with")
    coverage: float | None
    agreement: float | None
    machine_reject_bo_approve: int = Field(description="False alarms: machine blocked, BO approved")
    machine_clear_bo_reject: int = Field(description="False clears: machine had no blocker, BO rejected; inspect each one")
    false_clear_cr_ids: list[str]
    stale_at_decision: int
    not_compared_cr_ids: list[str]
    rows: list[ShadowRow]
    ai_feedback: dict[str, int] = Field(description="TRUE/FALSE engineer labels on AI findings, all CRs")
    ai_feedback_by_category: dict[str, dict[str, Any]]
    criteria_votes: dict[str, int]


def _criteria_progress(path) -> dict[str, int]:
    try:
        with sqlite_transaction(path) as db:
            votes = db.execute("SELECT COUNT(*) AS n, COUNT(DISTINCT cr_id) AS crs, COUNT(DISTINCT criterion_id) AS criteria FROM criteria_votes").fetchone()
    except Exception:  # noqa: BLE001 - table appears only once the criteria store has been opened
        return {"votes": 0, "crs": 0, "criteria": 0}
    return {"votes": votes["n"], "crs": votes["crs"], "criteria": votes["criteria"]}


def _feedback(path, advisor_store) -> tuple[Counter, dict[str, Counter]]:
    """Latest label per (advisory, finding) on every CR, grouped by the finding's AI category."""
    FeedbackStore(path)  # creates the table on a fresh database
    with sqlite_transaction(path) as db:
        rows = db.execute("SELECT cr_id, advisory_id, finding_id, verdict FROM cr_ai_feedback ORDER BY id").fetchall()
    latest = {(r["advisory_id"], r["finding_id"]): r["verdict"] for r in rows}
    totals, by_category = Counter(), defaultdict(Counter)
    codes: dict[str, dict[str, str]] = {}
    for (advisory_id, finding_id), verdict in latest.items():
        totals[verdict] += 1
        if advisory_id not in codes:
            advisory = advisor_store.get_advisory(advisory_id) if advisor_store else None
            codes[advisory_id] = {f.id: f.code for f in advisory.findings} if advisory else {}
        by_category[codes[advisory_id].get(finding_id, "UNKNOWN")][verdict] += 1
    return totals, by_category


def report(repo, advisor_store) -> dict:
    rows, confusion, not_compared, decided = [], Counter(), [], 0
    for cr in repo.list_crs():
        decisions = [d for d in repo.list_decisions(cr["cr_id"]) if bo_outcome(d.get("decision", ""))]
        if not decisions:
            continue
        decided += 1
        decision = decisions[0]                       # latest
        machine = decision.get("machine_at_decision")
        if machine is None and decision.get("advisory_id"):
            advisory = advisor_store.get_advisory(decision["advisory_id"])
            if advisory is not None:
                machine = {"advisory_id": advisory.advisory_id, "recommendation": machine_recommendation(advisory), "stale": False,
                           "blocking_codes": sorted({f.code for f in advisory.findings if f.severity in BLOCKING and f.origin != "AUTOCAB_AI"})}
        if machine is None:
            not_compared.append(cr["cr_id"])            # decided without a machine result: counts against coverage
            continue
        human = bo_outcome(decision["decision"])
        confusion[(machine["recommendation"], human)] += 1
        rows.append(ShadowRow(cr_id=cr["cr_id"], decided_at=decision.get("created_at", ""), machine=machine["recommendation"], bo=human,
                              agree=(machine["recommendation"] == "REJECT") == (human == "REJECT"), stale_machine_result=bool(machine.get("stale")),
                              bo_reasons=decision.get("reason_codes", []), blocking_codes=machine.get("blocking_codes", []),
                              advisory_id=machine.get("advisory_id")).model_dump())
    totals, by_category = _feedback(repo.path, advisor_store)
    n = len(rows)
    return ShadowReport(
        decisions=decided, compared=n, coverage=(n / decided) if decided else None,
        agreement=(sum(r["agree"] for r in rows) / n) if n else None, rows=rows,
        machine_reject_bo_approve=confusion[("REJECT", "APPROVE")], machine_clear_bo_reject=confusion[("NO_BLOCKER", "REJECT")],
        false_clear_cr_ids=[r["cr_id"] for r in rows if r["machine"] == "NO_BLOCKER" and r["bo"] == "REJECT"],
        stale_at_decision=sum(r["stale_machine_result"] for r in rows), not_compared_cr_ids=not_compared,
        ai_feedback=dict(totals),
        ai_feedback_by_category={code: {**counts, "precision": round(counts["TRUE"] / (counts["TRUE"] + counts["FALSE"]), 2)}
                                 for code, counts in sorted(by_category.items())},
        criteria_votes=_criteria_progress(repo.path),
    ).model_dump()
