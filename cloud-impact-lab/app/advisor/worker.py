from __future__ import annotations

import json
import threading
from uuid import uuid4

from app.advisor.models import AdvisoryCreateRequest
from app.advisor.service import AdvisorService
from app.advisor.store import AdvisorStore


class AdvisorWorker:
    """Single pilot worker backed by SQLite leases and restart-safe jobs."""

    def __init__(self, store: AdvisorStore, service: AdvisorService, poll_seconds: float = 0.1) -> None:
        self.store = store
        self.service = service
        self.poll_seconds = poll_seconds
        self.owner = "worker-" + uuid4().hex
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="autocab-advisor-worker", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=5)

    def _run(self) -> None:
        while not self._stop.is_set():
            row = self.store.claim_job(self.owner)
            if not row:
                self._stop.wait(self.poll_seconds)
                continue
            try:
                request = AdvisoryCreateRequest.model_validate(json.loads(row["request_payload"]))
                snapshot = self.store.get_snapshot(request.snapshot_id)
                if snapshot is None or snapshot.source_revision != request.expected_source_revision:
                    raise ValueError("SNAPSHOT_STALE_OR_MISSING")
                result = self.service.evaluate(snapshot, request, row["request_hash"])
                saved, _ = self.store.put_advisory(result, row["idempotency_key"], row["request_hash"])
                self.store.complete_job(row["job_id"], saved.advisory_id)
            except Exception as error:
                self.store.fail_job(row["job_id"], type(error).__name__)
