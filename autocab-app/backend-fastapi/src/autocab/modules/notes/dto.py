"""Shapes of the notes API and of the note-resend task.

API datetimes are ISO 8601 with the Vietnam offset (+07:00). Task input and output carry
``schema_version``: an incompatible change bumps it and the task keeps accepting the
previous version for one release (queued runs and schedules may still hold it).
"""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)
from pydantic.config import JsonDict
from pydantic.json_schema import SkipJsonSchema

from autocab.core.sources import VN_TZ

TITLE_MAX = 200
BODY_MAX = 5000


def to_vn(value: datetime) -> datetime:
    """Same instant, shown with +07:00. Naive values are refused (DB columns are timestamptz)."""
    if value.tzinfo is None:
        raise ValueError("datetime must include a time zone")
    return value.astimezone(VN_TZ)


def _uuid_text(value: str) -> str:
    """Canonical text of a UUID (lower case, with dashes)."""
    return str(uuid.UUID(value))


UuidText = Annotated[str, AfterValidator(_uuid_text)]
VnDatetime = Annotated[datetime, AfterValidator(to_vn)]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=TITLE_MAX)]
Body = Annotated[str, StringConstraints(max_length=BODY_MAX)]


class NoteOut(BaseModel):
    note_id: uuid.UUID
    title: str
    body: str
    created_by: str
    created_at: VnDatetime
    updated_at: VnDatetime


class NoteDetailOut(NoteOut):
    """One note (``GET /notes/{id}``) with the caller's right to change it. The list does
    not carry ``can_edit``: one OpenFGA check per row is too many."""

    can_edit: bool | None = Field(
        description="May the caller change and delete this note; null when OpenFGA did "
        "not answer (unknown, not a refusal)"
    )


class NoteCreate(BaseModel):
    title: Title
    body: Body = ""


class NoteUpdate(BaseModel):
    """Fields to change; at least one. Leave a field out to keep it; ``null`` is refused."""

    # The schema shows plain optional strings: SkipJsonSchema hides the Python default
    # None. Read the given fields with model_dump(exclude_unset=True).
    title: Title | SkipJsonSchema[None] = None
    body: Body | SkipJsonSchema[None] = None

    @field_validator("title", "body", mode="before")
    @classmethod
    def _no_null(cls, value: object) -> object:
        if value is None:
            raise ValueError("null is not allowed: leave the field out to keep it")
        return value

    @model_validator(mode="after")
    def _not_empty(self) -> Self:
        if not self.model_fields_set & {"title", "body"}:
            raise ValueError("give at least one of title, body")
        return self


class NotePage(BaseModel):
    items: list[NoteOut]
    # Pass it back as ?cursor= for the next page; null on the last page.
    next_cursor: str | None


class AuthorCount(BaseModel):
    username: str
    count: int


class NoteStats(BaseModel):
    total: int
    created_last_7_days: int
    top_authors: list[AuthorCount] = Field(max_length=5)
    generated_at: VnDatetime


# --- note-resend task


class ResendStatus(StrEnum):
    OK = "ok"
    SKIPPED = "skipped"
    FAILED = "failed"


class ReasonCode(StrEnum):
    """Closed set written on the run summary line and in the task output."""

    SENT = "sent"
    ALREADY_SENT = "already_sent"
    NETCHAT_NOT_CONFIGURED = "netchat_not_configured"
    NOTE_NOT_FOUND = "note_not_found"
    KEY_REUSED = "resend_key_reused"
    CLAIM_IN_PROGRESS = "claim_in_progress"
    NETCHAT_ERROR = "netchat_error"
    DATABASE_ERROR = "database_error"


def _ui_examples(*examples: tuple[str, JsonDict]) -> ConfigDict:
    """Ready-made inputs for the "Trigger run" box of the Hatchet UI.

    Ctrl+Space on an empty box offers ``defaultSnippets``; ``examples`` documents them.
    Each example must be a valid input (tests/unit/test_task.py).
    """
    return ConfigDict(
        json_schema_extra={
            "examples": [body for _, body in examples],
            "defaultSnippets": [{"label": label, "body": body} for label, body in examples],
        }
    )


class NoteResendInput(BaseModel):
    """Post one note to Netchat. Re-runs with the same ``resend_key`` do not post again."""

    model_config = _ui_examples(
        (
            "resend one note",
            {
                "schema_version": 1,
                "note_id": "00000000-0000-4000-8000-000000000001",
                "resend_key": "manual-2026-11-02",
            },
        ),
    )

    schema_version: Literal[1] = 1
    # The example above is a note of tests/fixtures/notes_seed.sql (make seed).
    note_id: UuidText
    resend_key: str = Field(min_length=1, max_length=200, description="Idempotency key")


class NoteResendOutput(BaseModel):
    schema_version: Literal[1] = 1
    status: ResendStatus
    reason_code: ReasonCode
    note_id: str
    resend_key: str
    post_id: str | None = None
