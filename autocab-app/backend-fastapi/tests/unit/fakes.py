"""In-memory stand-ins for the database and the repositories (no network, no DB)."""

from __future__ import annotations

import json
import uuid
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

from aiops_auth.authz import TupleKey
from aiops_auth.authz.bootstrap import load_seed
from aiops_auth.authz.testing import FakeAuthz
from aiops_postgres import PostgresConnectionError
from fastapi.testclient import TestClient

from autocab.app import create_app
from autocab.core.config import Settings, auth_config
from autocab.core.resources import Resources
from autocab.modules.notes.repo import ClaimResult, NoteRow, StatsRow, like_pattern
from autocab.modules.notes.router import get_note_repo

NOW = datetime(2026, 11, 2, 3, 0, tzinfo=UTC)

# Writer of the app through the seed tuple (group:team-aiops#member writer app:...).
WRITER = {"x-aiops-username": "nguyen.van.a", "x-aiops-groups": "aiops-users,team-aiops"}
ADMIN = {"x-aiops-username": "admin.only", "x-aiops-groups": "aiops-admins"}
READER = {"x-aiops-username": "khong.nhom"}
# Not a writer of the app; edits only the notes it owns (tuple user:binh owner note:...).
OWNER = {"x-aiops-username": "binh", "x-aiops-groups": "aiops-users"}

AUTHZ_DIR = Path(__file__).resolve().parents[2] / "authz"


class FakeDb:
    def __init__(self, up: bool = True) -> None:
        self.up = up
        self.closed = False

    def ping(self) -> bool:
        return self.up

    def close(self) -> None:
        self.closed = True


@dataclass
class FakeNoteRepo:
    """Same contract as PgNoteRepository; ordering and filters done in Python."""

    rows: dict[uuid.UUID, NoteRow] = field(default_factory=dict)
    clock: datetime = NOW

    def add(self, title: str, created_by: str = "nguyen.van.a", minutes_ago: int = 0) -> NoteRow:
        at = self.clock - timedelta(minutes=minutes_ago)
        row = NoteRow(uuid.uuid4(), title, "", created_by, at, at)
        self.rows[row.note_id] = row
        return row

    def list_page(
        self, *, limit: int, after: tuple[datetime, uuid.UUID] | None, q: str | None
    ) -> list[NoteRow]:
        rows = sorted(self.rows.values(), key=lambda r: (r.created_at, r.note_id), reverse=True)
        if q is not None:
            # like_pattern escapes wildcards; matching here is a plain substring test.
            assert like_pattern(q).startswith("%")
            rows = [r for r in rows if q.lower() in r.title.lower()]
        if after is not None:
            rows = [r for r in rows if (r.created_at, r.note_id) < after]
        return rows[:limit]

    def get(self, note_id: uuid.UUID) -> NoteRow | None:
        return self.rows.get(note_id)

    def create(
        self,
        *,
        title: str,
        body: str,
        created_by: str,
        before_commit: Callable[[NoteRow], None] | None = None,
    ) -> NoteRow:
        row = NoteRow(uuid.uuid4(), title, body, created_by, self.clock, self.clock)
        if before_commit is not None:
            before_commit(row)  # raising here leaves no row, like a rolled back transaction
        self.rows[row.note_id] = row
        return row

    def update(
        self, note_id: uuid.UUID, *, title: str | None, body: str | None
    ) -> tuple[NoteRow, NoteRow] | None:
        before = self.rows.get(note_id)
        if before is None:
            return None
        after = replace(
            before,
            title=before.title if title is None else title,
            body=before.body if body is None else body,
            updated_at=self.clock + timedelta(minutes=1),
        )
        self.rows[note_id] = after
        return before, after

    def delete(self, note_id: uuid.UUID) -> NoteRow | None:
        return self.rows.pop(note_id, None)

    def stats(self, *, top: int) -> StatsRow:
        recent = [r for r in self.rows.values() if r.created_at >= self.clock - timedelta(days=7)]
        counts = Counter(r.created_by for r in self.rows.values())
        authors = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:top]
        return StatsRow(total=len(self.rows), last_7_days=len(recent), top_authors=authors)


@dataclass
class FakeResendRepo:
    """note_resends in memory: claim/release/mark_sent with the same states as the SQL.

    ``clock`` is the database ``now()``; move it forward to let a lease expire.
    """

    rows: dict[str, tuple[uuid.UUID, str]] = field(default_factory=dict)
    claimed_at: dict[str, datetime] = field(default_factory=dict)
    clock: datetime = NOW
    fail_mark_sent: bool = False

    def claim(self, resend_key: str, note_id: uuid.UUID, *, lease: timedelta) -> ClaimResult:
        if resend_key not in self.rows:
            self.rows[resend_key] = (note_id, "claimed")
            self.claimed_at[resend_key] = self.clock
            return ClaimResult(state="new", note_id=note_id, claimed_at=self.clock)
        stored_note, status = self.rows[resend_key]
        at = self.claimed_at[resend_key]
        if status == "sent":
            return ClaimResult(state="sent", note_id=stored_note, claimed_at=at)
        if stored_note == note_id and at < self.clock - lease:
            self.claimed_at[resend_key] = self.clock
            return ClaimResult(state="retry", note_id=stored_note, claimed_at=self.clock)
        return ClaimResult(state="in_progress", note_id=stored_note, claimed_at=at)

    def release(self, resend_key: str, claimed_at: datetime) -> None:
        row = self.rows.get(resend_key)
        if row and row[1] == "claimed" and self.claimed_at[resend_key] == claimed_at:
            del self.rows[resend_key]
            del self.claimed_at[resend_key]

    def mark_sent(self, resend_key: str) -> None:
        if self.fail_mark_sent:
            raise PostgresConnectionError("connection lost")
        note_id, _ = self.rows[resend_key]
        self.rows[resend_key] = (note_id, "sent")


def make_authz[F: FakeAuthz](
    extra: Iterable[TupleKey | tuple[str, str, str]] = (), *, cls: type[F] = FakeAuthz
) -> F:
    """FakeAuthz (or subclass ``cls``) on the app's own model.json and seed.yaml, plus
    ``extra`` tuples; admins are the default AUTH_ADMIN_GROUPS."""
    model = json.loads((AUTHZ_DIR / "model.json").read_text(encoding="utf-8"))
    seed = load_seed(AUTHZ_DIR / "seed.yaml")
    admins = auth_config(make_settings()).admin_groups
    return cls(model, admin_groups=admins, tuples=[*seed, *extra])


def make_settings(**overrides: object) -> Settings:
    values: dict[str, object] = {"app_env": "local", "dev_identity": "", "root_path": ""}
    values.update(overrides)
    return Settings.model_validate(values)


def make_client(
    repo: FakeNoteRepo | None = None,
    *,
    settings: Settings | None = None,
    db: FakeDb | None = None,
    authz: FakeAuthz | None = None,
    raise_server_exceptions: bool = True,
) -> TestClient:
    settings = settings or make_settings()
    resources = Resources(
        settings=settings, db=db or FakeDb(), authz=authz if authz is not None else make_authz()
    )
    app = create_app(resources, root_path=settings.root_path)
    fake = repo if repo is not None else FakeNoteRepo()
    app.dependency_overrides[get_note_repo] = lambda: fake
    return TestClient(app, raise_server_exceptions=raise_server_exceptions)
