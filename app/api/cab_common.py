"""Shared pieces of the CAB Studio API: local-portal guards, store accessors, file locations and the CR view.

Routers call these through the module (`common._detail(...)`), so tests can replace one function for all routes.
"""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path

from fastapi import HTTPException, Request

from app.advisor import criteria as criteria_mod
from app.kb.feedback import KBStore
from app.advisor import decision_opinion
from app.advisor.store import AdvisorStore
from app.cr import detail as cr_detail
from app.cr.repository import CRRepository
from app.text import msg


_DATA_DIR_LOCK = threading.Lock()


_DATA_DIR: Path | None = None


MAX_UPLOAD = 8_000_000


DECISIONS = {"APPROVED", "REJECTED", "NEEDS_UPDATE", "REVIEWED_DEMO"}


BLOCKING_SEVERITIES = {"HIGH", "CRITICAL", "ERROR", "BLOCKING"}


REJECT_REASONS = {
    "MISSING_ROLLBACK": msg("reason.MISSING_ROLLBACK"),
    "WRONG_WINDOW": msg("reason.WRONG_WINDOW"),
    "UNCLEAR_IMPACT": msg("reason.UNCLEAR_IMPACT"),
    "DANGEROUS_COMMAND": msg("reason.DANGEROUS_COMMAND"),
    "INCOMPLETE_DOCS": msg("reason.INCOMPLETE_DOCS"),
    "CONFLICT": msg("reason.CONFLICT"),
    "OTHER": msg("reason.OTHER"),
}



def _advisor_store(request: Request) -> AdvisorStore:
    return request.app.state.advisor_store



def _get_data_dir() -> Path:
    global _DATA_DIR
    if _DATA_DIR is None:
        with _DATA_DIR_LOCK:
            if _DATA_DIR is None:
                _DATA_DIR = Path(os.getenv("AUTOCAB_CAB_DATA_DIR", str(Path(__file__).resolve().parents[2] / "data" / "cab")))
                _DATA_DIR.mkdir(parents=True, exist_ok=True)
                (_DATA_DIR / "uploads").mkdir(exist_ok=True)
    return _DATA_DIR



def _cr_repository(request: Request) -> CRRepository:
    return request.app.state.cr_repository



def _detail(cr_id: str, request: Request) -> dict:
    return _build_detail(cr_id, _cr_repository(request), _advisor_store(request))



def _now():
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat()



def _check_origin(request: Request):
    """Validate Host header to prevent DNS rebinding (mirrors server.py)."""
    host = request.headers.get("host", "")
    host_part = host.split(":")[0]
    if host_part not in {"127.0.0.1", "localhost", "testserver"}:
        raise HTTPException(status_code=403, detail="Local host only")



def _check_post_origin(request: Request):
    """Validate POST requests come from the local portal."""
    _check_origin(request)
    x_cab_demo = request.headers.get("x-cab-demo")
    if x_cab_demo != "1":
        raise HTTPException(status_code=403, detail=msg("api.cab_common.local_portal_required"))
    origin = request.headers.get("origin", "")
    if origin and not (
        origin.startswith("http://127.0.0.1")
        or origin.startswith("http://localhost")
        or origin.startswith("http://testserver")
    ):
        raise HTTPException(status_code=403, detail=msg("api.cab_common.invalid_origin"))



def _workspace_root() -> Path:
    """Resolve the AutoCAB project workspace root across host and container environments."""
    env_ws = os.getenv("AUTOCAB_WORKSPACE")
    if env_ws and Path(env_ws).is_dir():
        return Path(env_ws)
    file_path = Path(__file__).resolve()
    for parent in file_path.parents:
        if (parent / "cab-assistant").is_dir():
            return parent
    for parent in file_path.parents:
        if parent.name in ("cloud-impact-lab", "workspace"):
            if (parent.parent / "cab-assistant").is_dir():
                return parent.parent
            return parent
    return file_path.parents[3] if len(file_path.parents) > 3 else file_path.parents[-1]



def _packages_dir() -> Path:
    """Folders created by the browser import (see app/compat/package_import.py)."""
    return _get_data_dir() / "packages"



def _resolve_cr_dir(cr_id: str) -> Path:
    """Resolve CR bundle directory, searching cab-assistant/ and repository root."""
    root = _workspace_root()
    env_dir = os.getenv("AUTOCAB_WORKSPACE_DIR")
    candidates = [
        _packages_dir() / cr_id,
        root / "cab-assistant" / cr_id,
        root / cr_id,
    ]
    if env_dir:
        candidates.insert(0, Path(env_dir) / "cab-assistant" / cr_id)
        candidates.insert(1, Path(env_dir) / cr_id)
    candidates.extend([
        Path("/workspace/cab-assistant") / cr_id,
    ])
    for candidate in candidates:
        if candidate.is_dir():
            return candidate
    return root / "cab-assistant" / cr_id



def _require_cr_job(cr_id, job_id, repo):
    if repo.get_job_reference(cr_id, job_id) is None:
        raise HTTPException(404, msg("api.common.job_not_found"))



def _return_payload(cr_id, current, decision, reason_codes, note, advisory_id, advisory) -> dict:
    issues = [{"code": f.get("code"), "title": f.get("title"), "detail": f.get("detail"), "step_uid": f.get("step_uid")}
              for f in (advisory or {}).get("findings", []) if f.get("severity") in BLOCKING_SEVERITIES][:20]
    cr = current.get("cr", {})
    return {"event": "CR_RETURNED", "cr_id": cr_id, "title": cr.get("title"), "decision": decision,
            "creator": cr.get("creator") or None, "unit": cr.get("unit") or None,
            "reasons": [{"code": c, "label": REJECT_REASONS.get(c, c)} for c in reason_codes],
            "note": note, "issues": issues, "advisory_id": advisory_id,
            "source_revision": current["snapshot"]["source_revision"], "decided_at": _now()}



def _opinion_source(cr_id: str, request: Request) -> tuple[str, str]:
    """Text the LLM reads: the real Office files when they exist, else the parser output."""
    detail = _detail(cr_id, request)
    cr = _cr_repository(request).get_studio_cr(cr_id)
    folder = Path(cr["path"]) if cr.get("path") else None
    if cr["origin"] == "LOCAL_FOLDER" and folder and folder.is_dir():
        text = decision_opinion.render_sources(folder)
    else:
        text = decision_opinion.render_parsed(detail["mop"]["steps"], detail["cr"]["title"])
    return text, detail["snapshot"]["source_revision"]



def _criteria_store(request: Request) -> criteria_mod.CriteriaStore:
    store = getattr(request.app.state, "criteria_store", None)
    return store or criteria_mod.CriteriaStore(_cr_repository(request).path)



def _my_kb_answers(kb: KBStore, criterion_id: str, cr_id: str) -> dict:
    """The BO's latest answer for this criterion on this CR, for both feedback kinds of the knowledge base."""
    verdict = kb.latest_verdicts(criterion_id).get(cr_id)
    applicability = kb.latest_applicability(criterion_id).get(cr_id)
    return {"my_verdict": {"bo_verdict": verdict["bo_verdict"], "reason": verdict["reason"]} if verdict else None,
            "my_applicability": {"choice": applicability["choice"], "depends_on": json.loads(applicability["depends_on"]), "reason": applicability["reason"]} if applicability else None}


def _criteria_queue(store: criteria_mod.CriteriaStore, cr_id: str, advisory: dict | None) -> dict:
    """Every criterion graded on this CR, grouped by what the BO has to do about it (computed now, from the current votes).

    pending     not settled and the CR fails it or the machine is unsure -> BO chooses Required / Not applicable / Contextual
    violations  settled as Required and the CR fails it -> reported, no question
    passed      not settled, the CR passes it or it does not apply
    settled     everything else that is settled (a settled 'not applicable' is hidden except for the periodic audit sample)
    """
    ai = (advisory or {}).get("ai_review") or {}
    instances = {row["criterion_id"]: row["instances"] for row in ai.get("criteria", [])}
    board = ai.get("scoreboard") or [
        {"criterion_id": cid, "verdict": "FAIL", "reason": "", "evidence": "", "method": "rule", "agreement": None, "statement": (store.get(cid) or {}).get("statement", cid),
         "category": (store.get(cid) or {}).get("category", "OTHER")} for cid in instances]
    out = {"pending": [], "violations": [], "passed": [], "settled": []}
    kb = KBStore(store.path)
    for row in board:
        cid = row["criterion_id"]
        status = store.status(cid)
        item = {**row, "instances": instances.get(cid, []), "status": status, "my_vote": store.my_vote(cid, cr_id), **_my_kb_answers(kb, cid, cr_id)}
        if status["settled"]:
            if status["state"] == "REQUIRED" and row["verdict"] == "FAIL":
                out["violations"].append(item)
            elif status["state"] == "NOT_APPLICABLE" and not criteria_mod.audit_surfaces(cid, cr_id):
                out["settled"].append(item)
            elif status["state"] == "NOT_APPLICABLE":
                out["pending"].append({**item, "audit": True})
            else:
                out["settled"].append(item)
        elif row["verdict"] in ("FAIL", "UNSURE"):
            out["pending"].append(item)
        else:
            out["passed"].append(item)
    out["pending"].sort(key=lambda x: (x["my_vote"] is not None, x["verdict"] != "FAIL", -len(x["instances"])))
    return {**out, "thresholds": {"min_votes": criteria_mod.MIN_VOTES, "min_confidence": criteria_mod.MIN_CONFIDENCE}, "labels": criteria_mod.CHOICE_LABEL}



def _locator() -> cr_detail.Locator:
    def upload_dirs():
        root = _workspace_root()
        return [root / "cab-assistant", root, Path("/workspace/cab-assistant"), _get_data_dir() / "uploads"]
    return cr_detail.Locator(_resolve_cr_dir, upload_dirs, _workspace_root)



def _current_mop(cr: dict):
    return cr_detail.current_mop(cr, _locator())



def _build_detail(cr_id: str, repo: CRRepository, advisor_store: AdvisorStore) -> dict:
    return cr_detail.build_view(
        cr_id, repo, advisor_store, _locator(),
        criteria_queue=lambda cid, advisory: _criteria_queue(criteria_mod.CriteriaStore(repo.path), cid, advisory),
        feedback=lambda cid, advisory_id: decision_opinion.FeedbackStore(repo.path).latest(cid, advisory_id))



def _job_freshness(cr_id: str, request: Request):
    """Current snapshot and review revision without building the whole view (job polling runs every 2 s)."""
    _, snapshot, review = cr_detail.current_state(cr_id, _cr_repository(request), _locator())
    return snapshot, review



def _build_report(cr_id: str, d: dict) -> str:
    lines = [
        msg("api.cab_common.report_title"),
        "",
        msg("api.cab_common.report_demo_notice"),
        "",
        msg("api.cab_common.report_cr_line", cr_id=cr_id, title=d['cr']['title']),
        f"File: {d['mop']['filename']}",
        f"SHA-256: {d['mop']['hash']}",
        msg("api.cab_common.report_exported_at", now=_now()),
        "",
        msg("api.cab_common.report_file_findings_heading"),
    ]
    for f in d["mop"]["findings"]:
        lines.append(msg("api.cab_common.report_finding_line", severity=f['severity'], title=f['title'], source=f['source'], node=f['node'], detail=f['detail']))
    if not d["mop"]["findings"]:
        lines.append(msg("api.cab_common.report_no_findings"))

    advisory = d.get("autocab", {}).get("latest")
    lines += ["", "## AutoCAB advisor"]
    if advisory:
        lines.append(f"Advisory: {advisory['advisory_id']} | status={advisory['status']} | stale={advisory.get('stale', False)}")
        for stage in advisory.get("stages", []):
            reasons = "; ".join(stage.get("reasons", []))
            lines.append(msg("api.cab_common.report_stage_line", stage=stage['stage'], status=stage['status'], reasons_suffix=(msg("api.cab_common.report_stage_reasons_suffix", reasons=reasons) if reasons else "")))
    else:
        lines.append(msg("api.cab_common.report_no_autocab_result"))

    lines += ["", msg("api.cab_common.report_simulation_heading")]
    if d["latest"]:
        r = d["latest"]
        lines += [
            msg("api.cab_common.report_run_line", id=r['id'], created_at=r['created_at'], scenario_label=r['scenario_label']),
            msg("api.cab_common.report_stale_line", stale=r['stale']), r["message"],
        ]
        for s in r["results"]:
            lines.append(msg("api.cab_common.report_result_line", status=s['status'], node=s['node'], source=s['source'], command=s['command'], reason=s['reason']))
    else:
        lines.append(msg("api.cab_common.report_no_simulation"))

    lines += ["", msg("api.cab_common.report_reviews_heading")]
    for r in d["reviews"]:
        lines.append(f"- {r['created_at']} | {r['decision']} | {r['note']}")

    lines += ["", msg("api.cab_common.report_limits_heading")]
    lines.append(msg("api.cab_common.report_limits_text"))
    return "\n".join(lines)

