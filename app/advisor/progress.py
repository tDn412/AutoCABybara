"""Durable, user-facing progress; never store provider credentials or raw responses."""
from __future__ import annotations

import re

STEPS = (
    ("INTAKE", "Kiểm tra hồ sơ"),
    ("POLICY", "Quy định áp dụng"),
    ("CAB_RULES", "Đánh giá tuân thủ"),
    ("MOP", "Kiểm tra MOP"),
    ("IMPACT", "Phân tích ảnh hưởng"),
    ("COORDINATION", "Kiểm tra phối hợp"),
    ("SUMMARY", "Tổng hợp đánh giá"),
)


def safe_message(message: str) -> str:
    # Defensive redaction in addition to callers using fixed, bounded messages.
    message = re.sub(r"(?i)(bearer\s+)\S+", r"\1[REDACTED]", str(message))
    message = re.sub(r"(?i)((?:api[_-]?key|token|secret|authorization)\s*[:=]\s*)\S+", r"\1[REDACTED]", message)
    return message[:1200]


class LeaseLost(RuntimeError):
    pass


class ProgressReporter:
    def __init__(self, store, job_id: str, owner: str, attempt: int):
        self.store, self.job_id, self.owner, self.attempt = store, job_id, owner, attempt

    def emit(self, step: str, message: str, *, status=None, outcome=None,
             level="INFO", code="PROGRESS", evaluated=None, total=None):
        self.store.append_event(self.job_id, self.owner, self.attempt, step,
                                safe_message(message), status=status, outcome=outcome,
                                level=level, code=code, evaluated=evaluated, total=total)

    def start(self, step: str, message: str):
        self.emit(step, message, status="RUNNING", code="STEP_STARTED")

    def finish(self, step: str, message: str, outcome="COMPLETE"):
        self.emit(step, message, status="SKIPPED" if outcome == "DISABLED" else "COMPLETE", outcome=outcome,
                  level="WARN" if outcome in {"PARTIAL", "NOT_EVALUABLE", "VIOLATIONS"} else "INFO",
                  code="STEP_FINISHED")

    def cached(self, step, key, producer):
        cached = self.store.checkpoint(self.job_id, key)
        if cached is not None:
            self.emit(step, 'Khôi phục kết quả đã lưu của bước này.', code='CHECKPOINT_RESTORED')
            return cached
        value = producer()
        self.store.save_checkpoint(self.job_id, self.owner, self.attempt, key, value)
        return value
