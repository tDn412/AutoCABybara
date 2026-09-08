from __future__ import annotations

import json
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from app.impact.models import BatchRunRequest, BatchRunSummary, ImpactState, ProductionChangeRequest
from app.impact.scheduler import ChangeScheduler


BANGKOK = ZoneInfo("Asia/Bangkok")


class BatchRunner:
    """Idempotent daily triage/schedule orchestration over the Neo4j repositories."""

    def __init__(self, repository) -> None:
        self.repository = repository

    def run(self, request: BatchRunRequest) -> BatchRunSummary:
        batch_id = f"batch:{request.batch_date.isoformat()}"
        existing = self.repository.get_batch_run(batch_id) if not request.dry_run and hasattr(self.repository, "get_batch_run") else None
        if existing is not None:
            existing.replayed = True
            return existing
        raw = self.repository.list_change_requests()
        statuses = {status.upper() for status in request.include_statuses}
        allowed = set(ProductionChangeRequest.model_fields)
        crs: list[ProductionChangeRequest] = []
        for item in raw:
            try:
                cr = ProductionChangeRequest.model_validate({key: value for key, value in item.items() if key in allowed})
            except Exception:
                continue
            if cr.status.value not in statuses:
                continue
            if cr.start_time.astimezone(BANGKOK).date() != request.batch_date:
                continue
            crs.append(cr)
        window_start = datetime.combine(request.batch_date, time(hour=request.window_start_hour), tzinfo=BANGKOK)
        window_end = window_start + timedelta(hours=request.window_duration_hours)
        schedule = ChangeScheduler(self.repository).schedule(crs, window_start, window_end, request.recovery_buffer_seconds)
        green = sum(item.triage_state in {ImpactState.HEALTHY, ImpactState.UNAFFECTED} for item in schedule.entries)
        red = sum(item.triage_state == ImpactState.UNAVAILABLE for item in schedule.entries)
        yellow = len(schedule.entries) - green - red
        summary = BatchRunSummary(batch_id=batch_id, batch_date=request.batch_date, status="DRY_RUN" if request.dry_run else "COMPLETED", cr_ids=[cr.id for cr in crs], green_count=green, yellow_count=yellow, red_count=red, schedule=schedule)
        if not request.dry_run:
            self.repository.save_batch_run(summary)
        return summary
