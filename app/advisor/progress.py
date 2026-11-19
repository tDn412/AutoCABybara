"""Durable, user-facing progress; never store provider credentials or raw responses."""
from __future__ import annotations

import re

from app.text import msg

STEPS = (
    ("INTAKE", msg("advisor.progress.step_intake")),
    ("POLICY", msg("advisor.progress.step_policy")),
    ("CAB_RULES", msg("advisor.progress.step_cab_rules")),
    ("MOP", msg("advisor.progress.step_mop")),
    ("IMPACT", msg("advisor.progress.step_impact")),
    ("COORDINATION", msg("advisor.progress.step_coordination")),
    ("AI_REVIEW", msg("advisor.progress.step_ai_review")),
    ("SUMMARY", msg("advisor.progress.step_summary")),
)


def safe_message(message: str) -> str:
    # Defensive redaction in addition to callers using fixed, bounded messages.
    message = re.sub(r"(?i)(bearer\s+)\S+", r"\1[REDACTED]", str(message))
    message = re.sub(r"(?i)((?:api[_-]?key|token|secret|authorization)\s*[:=]\s*)\S+", r"\1[REDACTED]", message)
    return message[:1200]


def _safe_data(value, depth=0):
    """Bound and redact structured event data: it is stored and shown to users."""
    if value is None:
        return None
    if isinstance(value, str):
        return safe_message(value)[:600]
    if isinstance(value, (int, float, bool)):
        return value
    if depth > 3:
        return None
    if isinstance(value, dict):
        return {str(k)[:60]: _safe_data(v, depth + 1) for k, v in list(value.items())[:40]}
    if isinstance(value, (list, tuple)):
        return [_safe_data(v, depth + 1) for v in list(value)[:40]]
    return str(value)[:200]


class LeaseLost(RuntimeError):
    pass


class ProgressReporter:
    def __init__(self, store, job_id: str, owner: str, attempt: int):
        self.store, self.job_id, self.owner, self.attempt = store, job_id, owner, attempt

    def emit(self, step: str, message: str, *, status=None, outcome=None,
             level="INFO", code="PROGRESS", evaluated=None, total=None, data=None):
        self.store.append_event(self.job_id, self.owner, self.attempt, step,
                                safe_message(message), status=status, outcome=outcome,
                                level=level, code=code, evaluated=evaluated, total=total, data=_safe_data(data))

    def start(self, step: str, message: str):
        self.emit(step, message, status="RUNNING", code="STEP_STARTED")

    def finish(self, step: str, message: str, outcome="COMPLETE"):
        self.emit(step, message, status="SKIPPED" if outcome == "DISABLED" else "COMPLETE", outcome=outcome,
                  level="WARN" if outcome in {"PARTIAL", "NOT_EVALUABLE", "VIOLATIONS"} else "INFO",
                  code="STEP_FINISHED")

    def cached(self, step, key, producer):
        cached = self.store.checkpoint(self.job_id, key)
        if cached is not None:
            self.emit(step, msg('advisor.progress.checkpoint_restored_message'), code='CHECKPOINT_RESTORED')
            return cached
        value = producer()
        self.store.save_checkpoint(self.job_id, self.owner, self.attempt, key, value)
        return value
