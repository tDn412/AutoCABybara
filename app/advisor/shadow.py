"""Shadow-mode comparison: what the machine recommended versus what the BO decided, plus the one-click AI-finding labels.

Pure read-side reporting over data that is stored anyway (BO decisions carry the advisory id; findings carry their origin);
it asks nothing extra of the BO.
"""
from __future__ import annotations

from collections import Counter, defaultdict

from app.advisor.decision_opinion import FeedbackStore

BLOCKING = {"ERROR", "HIGH", "CRITICAL", "BLOCKING"}


def machine_recommendation(advisory) -> str:
    """REJECT when code found a blocking problem or the AI review (confirmed findings only) recommends it, else NO_BLOCKER."""
    if any(f.severity in BLOCKING and f.origin != "AUTOCAB_AI" for f in advisory.findings):
        return "REJECT"
    hint = (advisory.ai_review or {}).get("decision_hint")
    return "REJECT" if hint == "REJECT" else "NO_BLOCKER"


def bo_outcome(decision: str) -> str | None:
    return {"REJECTED": "REJECT", "NEEDS_UPDATE": "REJECT", "APPROVED": "APPROVE"}.get(decision)


def report(repo, advisor_store) -> dict:
    rows, confusion = [], Counter()
    for cr in repo.list_crs():
        decisions = [d for d in repo.list_decisions(cr["cr_id"]) if bo_outcome(d.get("decision", ""))]
        if not decisions:
            continue
        decision = decisions[0]                       # latest
        advisory = advisor_store.get_advisory(decision.get("advisory_id") or "") if decision.get("advisory_id") else None
        if advisory is None:
            continue                                  # decided without a machine result: nothing to compare
        machine, human = machine_recommendation(advisory), bo_outcome(decision["decision"])
        confusion[(machine, human)] += 1
        rows.append({"cr_id": cr["cr_id"], "machine": machine, "bo": human, "bo_reasons": decision.get("reason_codes", []),
                     "agree": (machine == "REJECT") == (human == "REJECT")})
    labels: dict[str, Counter] = defaultdict(Counter)
    for cr in repo.list_crs():
        for decision in repo.list_decisions(cr["cr_id"]):
            adv_id = decision.get("advisory_id")
            if not adv_id:
                continue
            for finding_id, verdict in FeedbackStore(repo.path).latest(cr["cr_id"], adv_id).items():
                labels["AUTOCAB_AI"][verdict] += 1
    n = len(rows)
    return {"compared": n, "agreement": (sum(r["agree"] for r in rows) / n) if n else None, "rows": rows,
            "machine_reject_bo_approve": confusion[("REJECT", "APPROVE")], "machine_clear_bo_reject": confusion[("NO_BLOCKER", "REJECT")],
            "ai_feedback": dict(labels.get("AUTOCAB_AI", {}))}
