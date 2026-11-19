"""Builds the Overview page model from CAB Studio data and cached advisor results.

Honesty rule: a CR is never "ready" unless every evaluated stage is COMPLETE;
missing or partial evaluation is reported as INCOMPLETE, never as a pass.
"""
from __future__ import annotations

from datetime import datetime

from app.advisor.store import AdvisorStore
from app.cr.repository import CRRepository
from app.overview.schemas import (
    Bucket, BucketCount, GateStatus, OverviewItem, OverviewResponse,
)
from app.text import msg, term

BUCKET_LABELS: dict[str, str] = {
    "BLOCKED": msg("overview.service.label_blocked"),
    "INCOMPLETE": msg("overview.service.label_incomplete"),
    "STALE": msg("overview.service.label_stale"),
    "NOT_EVALUATED": msg("overview.service.label_not_evaluated"),
    "JOB_FAILED": msg("overview.service.label_job_failed"),
    "RUNNING": msg("overview.service.label_running"),
    "READY": msg("overview.service.label_ready"),
    "RETURNED": msg("overview.service.label_returned"),
    "CLOSED": msg("overview.service.label_closed"),
}
# Display and sort order: most urgent first.
BUCKET_ORDER: list[str] = list(BUCKET_LABELS)
ACTION_BUCKETS = {"BLOCKED", "INCOMPLETE", "STALE", "NOT_EVALUATED", "JOB_FAILED", "READY"}
CLOSED_STATUSES = {term("overview.service.closed_status_name")}
GOOD_STAGE = {"COMPLETE", "DISABLED"}


def _sort_time(value: str) -> str:
    """Sortable key for GNOC dd/mm/yyyy HH:MM:SS; CRs without a window sort last."""
    for fmt in ("%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M"):
        try:
            return datetime.strptime(value, fmt).isoformat()
        except ValueError:
            continue
    return "9999"


def _reason_for(bucket: str, stages: list[dict], high: int) -> str:
    if bucket == "BLOCKED":
        failed = [s for s in stages if s.get("status") == "FAILED"]
        if failed:
            return msg("overview.service.stage_failed", stage=failed[0]['stage'])
        return msg("overview.service.high_findings", count=high)
    if bucket == "INCOMPLETE":
        for stage in stages:
            if stage.get("status") in {"NOT_EVALUABLE", "PARTIAL"} and stage.get("reasons"):
                return f"{stage['stage']}: {stage['reasons'][0]}"[:200]
        return msg("overview.service.some_stages_not_evaluable")
    if bucket == "STALE":
        return msg("overview.service.changed_since_last_evaluation")
    if bucket == "NOT_EVALUATED":
        return msg("overview.service.autocab_not_run")
    if bucket == "RETURNED":
        return msg("overview.service.waiting_for_creator")
    return ""


def classify(cr: dict, job: dict | None, digest: dict | None,
             latest_revision: str | None, review: dict | None) -> tuple[str, str]:
    """Return (bucket, reason) for one CR."""
    if cr["status"] in CLOSED_STATUSES:
        return "CLOSED", ""
    if job is None:
        return "NOT_EVALUATED", _reason_for("NOT_EVALUATED", [], 0)
    job_status = (digest or {}).get("job_status") or job["status"]
    if job_status in {"QUEUED", "RUNNING"}:
        return "RUNNING", ""
    if job_status == "FAILED" or digest is None or digest.get("advisory_status") is None:
        return "JOB_FAILED", (digest or {}).get("error_code") or msg("overview.service.no_evaluation_result")
    if latest_revision and job["source_revision"] != latest_revision:
        return "STALE", _reason_for("STALE", [], 0)
    stages = digest["stages"]
    high = digest.get("high_findings") or 0
    if high or any(s.get("status") == "FAILED" for s in stages):
        return "BLOCKED", _reason_for("BLOCKED", stages, high)
    if review and review["decision"] in {"NEEDS_UPDATE", "REJECTED"} and review["source_revision"] == job["source_revision"]:
        return "RETURNED", _reason_for("RETURNED", stages, high)
    if any(s.get("status") not in GOOD_STAGE for s in stages) or not stages:
        return "INCOMPLETE", _reason_for("INCOMPLETE", stages, high)
    return "READY", ""


def build_overview(repository: CRRepository, advisor_store: AdvisorStore,
                   sources: dict[str, str]) -> OverviewResponse:
    crs, jobs, revisions, reviews = repository.overview_data()
    digests = advisor_store.job_digests([j["job_id"] for j in jobs.values()])

    items: list[OverviewItem] = []
    for cr in crs:
        job = jobs.get(cr["id"])
        digest = digests.get(job["job_id"]) if job else None
        if job:
            job = {**job, 'status': digest['job_status'] if digest else 'FAILED'}
        bucket, reason = classify(cr, job, digest, revisions.get(cr["id"]), reviews.get(cr["id"]))
        stages = digest["stages"] if digest else []
        items.append(OverviewItem(
            cr_id=cr["id"], title=cr["title"], creator=cr["creator"], unit=cr["unit"],
            cr_type=cr["cr_type"], gnoc_status=cr["status"],
            start_at=cr["start_at"] or "", end_at=cr["end_at"] or "",
            bucket=bucket, bucket_label=BUCKET_LABELS[bucket], reason=reason,
            gates=[GateStatus(stage=s["stage"], status=s["status"]) for s in stages],
            high_findings=(digest or {}).get("high_findings") or 0,
            findings_count=(digest or {}).get("findings_count") or 0,
            evaluated_at=(digest or {}).get("evaluated_at"),
            job_id=job["job_id"] if job else None,
        ))
    items.sort(key=lambda i: (BUCKET_ORDER.index(i.bucket), _sort_time(i.start_at), i.cr_id))
    counts = {b: 0 for b in BUCKET_ORDER}
    for item in items:
        counts[item.bucket] += 1
    return OverviewResponse(
        total=len(items),
        open_total=len(items) - counts["CLOSED"],
        needs_action=sum(counts[b] for b in ACTION_BUCKETS),
        buckets=[BucketCount(bucket=b, label=BUCKET_LABELS[b], count=counts[b]) for b in BUCKET_ORDER],
        items=items,
        sources=sources,
    )
