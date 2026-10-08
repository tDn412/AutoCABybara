"""Adapt an approved SSH runner's result into evaluator evidence."""
from __future__ import annotations

from datetime import datetime

from app.advisor.test_evaluation import EvidenceCapture


def from_ssh_result(*, capture_id: str, source_ref: str, node: str, command: str,
                    stdout: str, stderr: str, exit_code: int | None,
                    captured_at: datetime, timed_out: bool = False,
                    truncated: bool = False, transport_error: bool = False,
                    baseline: bool = False) -> EvidenceCapture:
    if timed_out:
        status = "TIMEOUT"
    elif transport_error or exit_code is None or exit_code == 255:
        status = "TRANSPORT_ERROR"
    else:
        status = "COMPLETE"
    output = stdout if stdout else stderr or "No output captured"
    return EvidenceCapture(
        capture_id=capture_id, source_ref=source_ref,
        kind="BASELINE_OUTPUT" if baseline else "SSH_OUTPUT",
        text=output[:32000],
        node=node, command=command, captured_at=captured_at,
        exit_code=exit_code, complete=bool(stdout or stderr) and not (truncated or len(output) > 32000),
        collection_status=status,
    )
