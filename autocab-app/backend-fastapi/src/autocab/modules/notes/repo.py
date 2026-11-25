"""SQL of the notes module: tables ``notes`` and ``note_resends`` (migrations/).

The only file of the module that talks to PostgreSQL. SQL is literal text with
placeholders (``%(name)s``); values always go through ``params``.
"""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Literal, Protocol

import aiops_postgres


@dataclass(frozen=True)
class NoteRow:
    note_id: uuid.UUID
    title: str
    body: str
    created_by: str
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class StatsRow:
    total: int
    last_7_days: int
    top_authors: list[tuple[str, int]]


@dataclass(frozen=True)
class ClaimResult:
    """Outcome of claiming a resend key.

    - ``new``: first claim (row inserted), send now.
    - ``retry``: claimed before, never marked sent, and the lease is over (the attempt
      died or hung): taken over and renewed, send now.
    - ``in_progress``: claimed and the lease still runs: another attempt may be sending
      right now (for example one whose execution_timeout fired while its thread still
      runs). Do not send; try again later.
    - ``sent``: already sent, do nothing.

    ``note_id`` is the note stored with the key (may differ from the one asked: the caller
    checks). ``claimed_at`` identifies this claim for ``release``.
    """

    state: Literal["new", "retry", "in_progress", "sent"]
    note_id: uuid.UUID
    claimed_at: datetime


class NoteRepository(Protocol):
    def list_page(
        self, *, limit: int, after: tuple[datetime, uuid.UUID] | None, q: str | None
    ) -> list[NoteRow]: ...

    def get(self, note_id: uuid.UUID) -> NoteRow | None: ...

    def create(
        self,
        *,
        title: str,
        body: str,
        created_by: str,
        before_commit: Callable[[NoteRow], None] | None = None,
    ) -> NoteRow: ...

    def update(
        self, note_id: uuid.UUID, *, title: str | None, body: str | None
    ) -> tuple[NoteRow, NoteRow] | None: ...

    def delete(self, note_id: uuid.UUID) -> NoteRow | None: ...

    def stats(self, *, top: int) -> StatsRow: ...


class ResendRepository(Protocol):
    def claim(self, resend_key: str, note_id: uuid.UUID, *, lease: timedelta) -> ClaimResult: ...

    def release(self, resend_key: str, claimed_at: datetime) -> None: ...

    def mark_sent(self, resend_key: str) -> None: ...


def like_pattern(text: str) -> str:
    """``%text%`` for ILIKE with the wildcards of ``text`` escaped (``100%`` stays literal)."""
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _row(row: dict[str, Any]) -> NoteRow:
    return NoteRow(
        note_id=row["note_id"],
        title=row["title"],
        body=row["body"],
        created_by=row["created_by"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


# One literal query per case (first/next page, with/without search) instead of
# "(%(x)s IS NULL OR ...)": each one gets a plain plan on notes_created_at_note_id_idx, and
# SQL stays literal (psycopg + basedpyright want LiteralString).
_LIST_FIRST = """
SELECT note_id, title, body, created_by, created_at, updated_at
FROM notes
ORDER BY created_at DESC, note_id DESC
LIMIT %(limit)s
"""
_LIST_NEXT = """
SELECT note_id, title, body, created_by, created_at, updated_at
FROM notes
WHERE (created_at, note_id) < (%(after_at)s, %(after_id)s)
ORDER BY created_at DESC, note_id DESC
LIMIT %(limit)s
"""
_SEARCH_FIRST = """
SELECT note_id, title, body, created_by, created_at, updated_at
FROM notes
WHERE title ILIKE %(pattern)s ESCAPE '\\'
ORDER BY created_at DESC, note_id DESC
LIMIT %(limit)s
"""
_SEARCH_NEXT = """
SELECT note_id, title, body, created_by, created_at, updated_at
FROM notes
WHERE title ILIKE %(pattern)s ESCAPE '\\'
  AND (created_at, note_id) < (%(after_at)s, %(after_id)s)
ORDER BY created_at DESC, note_id DESC
LIMIT %(limit)s
"""


class PgNoteRepository:
    def __init__(self, db: aiops_postgres.Client) -> None:
        self._db = db

    def list_page(
        self, *, limit: int, after: tuple[datetime, uuid.UUID] | None, q: str | None
    ) -> list[NoteRow]:
        """Newest first; ``after`` is the (created_at, note_id) of the last row of the page
        before (keyset pagination, index notes_created_at_note_id_idx).

        ``created_at`` defaults to ``now()``, the start time of the inserting transaction:
        a row of a slow transaction can commit with a time older than a cursor already
        handed out, and that row then never shows on the next pages. Acceptable for the
        sample; an app that must not miss rows pages on a sequence or rereads the head.
        """
        params: dict[str, object] = {"limit": limit}
        if q is not None:
            params["pattern"] = like_pattern(q)
        if after is not None:
            params["after_at"], params["after_id"] = after
        if q is None:
            sql = _LIST_FIRST if after is None else _LIST_NEXT
        else:
            sql = _SEARCH_FIRST if after is None else _SEARCH_NEXT
        return [_row(r) for r in self._db.fetch_all(sql, params)]

    def get(self, note_id: uuid.UUID) -> NoteRow | None:
        row = self._db.fetch_one(
            "SELECT note_id, title, body, created_by, created_at, updated_at"
            " FROM notes WHERE note_id = %(note_id)s",
            {"note_id": note_id},
        )
        return _row(row) if row else None

    def create(
        self,
        *,
        title: str,
        body: str,
        created_by: str,
        before_commit: Callable[[NoteRow], None] | None = None,
    ) -> NoteRow:
        """Insert a note. ``before_commit(row)`` runs inside the transaction, after the
        insert: if it raises, the insert is rolled back and the error goes on."""
        with self._db.transaction() as cur:
            cur.execute(
                "INSERT INTO notes (title, body, created_by)"
                " VALUES (%(title)s, %(body)s, %(created_by)s)"
                " RETURNING note_id, title, body, created_by, created_at, updated_at",
                {"title": title, "body": body, "created_by": created_by},
            )
            found = cur.fetchone()
            assert found is not None
            row = _row(found)
            if before_commit is not None:
                before_commit(row)
        return row

    def update(
        self, note_id: uuid.UUID, *, title: str | None, body: str | None
    ) -> tuple[NoteRow, NoteRow] | None:
        """(before, after) in one transaction; None when the note does not exist."""
        with self._db.transaction() as cur:
            cur.execute(
                "SELECT note_id, title, body, created_by, created_at, updated_at"
                " FROM notes WHERE note_id = %(note_id)s FOR UPDATE",
                {"note_id": note_id},
            )
            before = cur.fetchone()
            if before is None:
                return None
            cur.execute(
                "UPDATE notes SET title = COALESCE(%(title)s, title),"
                " body = COALESCE(%(body)s, body), updated_at = now()"
                " WHERE note_id = %(note_id)s"
                " RETURNING note_id, title, body, created_by, created_at, updated_at",
                {"note_id": note_id, "title": title, "body": body},
            )
            after = cur.fetchone()
        assert after is not None
        return _row(before), _row(after)

    def delete(self, note_id: uuid.UUID) -> NoteRow | None:
        row = self._db.fetch_one(
            "DELETE FROM notes WHERE note_id = %(note_id)s"
            " RETURNING note_id, title, body, created_by, created_at, updated_at",
            {"note_id": note_id},
        )
        return _row(row) if row else None

    def stats(self, *, top: int) -> StatsRow:
        totals = self._db.fetch_one(
            "SELECT count(*) AS total,"
            " count(*) FILTER (WHERE created_at >= now() - interval '7 days') AS last_7_days"
            " FROM notes"
        )
        assert totals is not None
        authors = self._db.fetch_all(
            "SELECT created_by, count(*) AS n FROM notes"
            " GROUP BY created_by ORDER BY n DESC, created_by ASC LIMIT %(top)s",
            {"top": top},
        )
        return StatsRow(
            total=int(totals["total"]),
            last_7_days=int(totals["last_7_days"]),
            top_authors=[(r["created_by"], int(r["n"])) for r in authors],
        )


# (xmax = 0) is true for a freshly inserted row, false for an updated one (trap 48).
# The take-over only matches a claim of the same note whose lease is over.
_CLAIM = """
INSERT INTO note_resends (resend_key, note_id, status)
VALUES (%(key)s, %(note_id)s, 'claimed')
ON CONFLICT (resend_key) DO UPDATE
    SET claimed_at = now(), claims = note_resends.claims + 1
    WHERE note_resends.status = 'claimed'
      AND note_resends.note_id = EXCLUDED.note_id
      AND note_resends.claimed_at < now() - %(lease)s::interval
RETURNING note_id, claimed_at, (xmax = 0) AS inserted
"""


class PgResendRepository:
    """Idempotency of note-resend: one row per resend_key in ``note_resends``."""

    def __init__(self, db: aiops_postgres.Client) -> None:
        self._db = db

    def claim(self, resend_key: str, note_id: uuid.UUID, *, lease: timedelta) -> ClaimResult:
        """Insert the key, or take over a claim of the same note whose lease is over, in
        one statement: two attempts at the same time cannot both get ``new``/``retry``
        (the second waits on the primary key, then sees the fresh claim)."""
        taken = self._db.fetch_one(_CLAIM, {"key": resend_key, "note_id": note_id, "lease": lease})
        if taken is not None:
            return ClaimResult(
                state="new" if taken["inserted"] else "retry",
                note_id=taken["note_id"],
                claimed_at=taken["claimed_at"],
            )
        # Not inserted, not taken over (trap 48: such rows are not returned): read why.
        row = self._db.fetch_one(
            "SELECT note_id, status, claimed_at FROM note_resends WHERE resend_key = %(key)s",
            {"key": resend_key},
        )
        if row is None:  # released between the two statements: claim again
            return self.claim(resend_key, note_id, lease=lease)
        state: Literal["in_progress", "sent"] = "sent" if row["status"] == "sent" else "in_progress"
        return ClaimResult(state=state, note_id=row["note_id"], claimed_at=row["claimed_at"])

    def release(self, resend_key: str, claimed_at: datetime) -> None:
        """Give the key back after a send that failed, so a retry sends at once. Only the
        holder's own claim goes (same ``claimed_at``): a claim taken over meanwhile stays."""
        self._db.execute(
            "DELETE FROM note_resends WHERE resend_key = %(key)s"
            " AND status = 'claimed' AND claimed_at = %(claimed_at)s",
            {"key": resend_key, "claimed_at": claimed_at},
        )

    def mark_sent(self, resend_key: str) -> None:
        self._db.execute(
            "UPDATE note_resends SET status = 'sent', sent_at = now() WHERE resend_key = %(key)s",
            {"key": resend_key},
        )
