"""Replay captured checklist observations against their source workbook."""
from __future__ import annotations

import hashlib
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.advisor.test_evaluation import EvidenceCapture, from_checklist_record
from app.advisor.test_evaluation_service import evaluate_checklist_record
from app.advisor.test_evaluation_store import EvaluationStore, StoredEvaluation
from app.parsers.manual_package import parse_document


class ReplayRow(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source: str = Field(min_length=1)
    captures: list[EvidenceCapture] = Field(min_length=1)


class ReplayManifest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    rows: list[ReplayRow] = Field(min_length=1)

    @model_validator(mode="after")
    def unique_rows(self) -> "ReplayManifest":
        sources = [row.source for row in self.rows]
        if len(sources) != len(set(sources)):
            raise ValueError("Replay manifest contains duplicate checklist rows")
        return self


def prepare_replay(workbook_path: Path, manifest: ReplayManifest, *, cr_id: str) -> list[tuple[dict, ReplayRow]]:
    digest = hashlib.sha256(workbook_path.read_bytes()).hexdigest()
    if digest != manifest.source_sha256:
        raise ValueError("Replay manifest does not match workbook SHA-256")
    document = parse_document(workbook_path, "CHECKLIST")
    records = {record["source"]: record for record in document["records"]}
    selected = []
    for row in manifest.rows:
        record = records.get(row.source)
        if record is None:
            raise ValueError(f"Checklist row {row.source} was not found")
        # Validate placeholders, source references, target and command before any model call.
        source = from_checklist_record(record, cr_id=cr_id, source_revision=digest,
                                       captures=row.captures)
        if source.node and any(capture.node and capture.node != source.node for capture in row.captures):
            raise ValueError(f"Capture target mismatch for {row.source}")
        if source.command and any(capture.kind == "SSH_OUTPUT" and capture.command != source.command
                                  for capture in row.captures):
            raise ValueError(f"Capture command mismatch for {row.source}")
        selected.append((record, row))
    return selected


def run_replay(workbook_path: Path, manifest: ReplayManifest, *, cr_id: str,
               store: EvaluationStore) -> list[StoredEvaluation]:
    selected = prepare_replay(workbook_path, manifest, cr_id=cr_id)
    return [evaluate_checklist_record(
        record, cr_id=cr_id, source_revision=manifest.source_sha256,
        captures=row.captures, store=store,
    ) for record, row in selected]
