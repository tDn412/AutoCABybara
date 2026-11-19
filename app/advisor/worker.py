from __future__ import annotations

import json
import os
import logging
import time
import threading
from uuid import uuid4

from app.advisor.models import AdvisoryCreateRequest
from app.advisor.service import AdvisorService
from app.advisor.store import AdvisorStore
from app.advisor.progress import ProgressReporter, LeaseLost
from app.advisor.versions import current_versions
from app.text import msg


logger = logging.getLogger(__name__)


class AdvisorWorker:
    """Bounded worker pool backed by SQLite leases and restart-safe jobs."""

    def __init__(self, store: AdvisorStore, service: AdvisorService, poll_seconds: float = 0.1, concurrency: int | None = None) -> None:
        self.store = store
        self.service = service
        self.poll_seconds = poll_seconds
        self.owner = "worker-" + uuid4().hex
        self._stop = threading.Event()
        self.concurrency = max(1, min(4, concurrency if concurrency is not None else int(os.getenv('AUTOCAB_WORKER_CONCURRENCY', '3'))))
        self._threads = [threading.Thread(target=self._run, name=f"autocab-advisor-worker-{i}", daemon=True) for i in range(self.concurrency)]

    def start(self) -> None:
        for thread in self._threads:
            thread.start()

    @property
    def is_running(self) -> bool:
        return not self._stop.is_set() and all(thread.is_alive() for thread in self._threads)

    def stop(self) -> None:
        self._stop.set()
        deadline = time.monotonic() + 5
        for thread in self._threads:
            thread.join(timeout=max(0, deadline-time.monotonic()))

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                row = self.store.claim_job(self.owner)
            except Exception:
                logger.exception("Advisor queue claim failed; retrying")
                self._stop.wait(2)
                continue
            if not row:
                self._stop.wait(self.poll_seconds)
                continue
            progress = ProgressReporter(self.store, row['job_id'], self.owner, row['attempts'])
            heartbeat_stop = threading.Event()

            def heartbeat(stop=heartbeat_stop, job_id=row['job_id'], attempt=row['attempts']):
                while not stop.wait(5):
                    if not self.store.renew_lease(job_id, self.owner, attempt):
                        break

            heartbeat_thread = threading.Thread(target=heartbeat, daemon=True)
            heartbeat_thread.start()
            try:
                progress.emit('INTAKE', msg('advisor.worker.job_started_message', attempts=row['attempts']), code='JOB_STARTED')
                request = AdvisoryCreateRequest.model_validate(json.loads(row["request_payload"]))
                if request.evaluation_versions and request.evaluation_versions != current_versions():
                    raise ValueError("EVALUATION_INPUTS_CHANGED")
                snapshot = self.store.get_snapshot(request.snapshot_id)
                if snapshot is None or snapshot.source_revision != request.expected_source_revision:
                    raise ValueError("SNAPSHOT_STALE_OR_MISSING")
                result = self.service.evaluate(snapshot, request, row["request_hash"], progress=progress)
                progress.emit('SUMMARY', msg('advisor.worker.result_saving_message'), code='RESULT_SAVING')
                self.store.finish_owned(row['job_id'], self.owner, row['attempts'], result,
                                        row['idempotency_key'], row['request_hash'])
            except LeaseLost:
                pass  # A newer attempt owns all subsequent writes.
            except Exception as error:
                try:
                    progress.emit('SUMMARY', msg('advisor.worker.error_processing_message', error_type=type(error).__name__) +
                                  (msg('advisor.worker.retry_suffix') if row['attempts'] < 3 else msg('advisor.worker.exhausted_suffix')),
                                  level='ERROR', code='JOB_ERROR')
                    self.store.fail_owned(row['job_id'], self.owner, row['attempts'], type(error).__name__)
                except LeaseLost:
                    pass
            finally:
                heartbeat_stop.set()
                heartbeat_thread.join(timeout=1)
