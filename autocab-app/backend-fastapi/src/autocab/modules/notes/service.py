"""Business rules of notes: paging, permissions, audit lines, and the note-resend flow.

Services know nothing about HTTP or Hatchet: routers and tasks call them. Errors meant
for the caller are ``Problem`` (API) or the exceptions below (task).
"""

import base64
import binascii
import functools
import json
import logging
import re
import tomllib
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from importlib.resources import files
from typing import Any

import aiops_netchat
from aiops_auth import Identity
from aiops_auth.authz import AuthzError, AuthzLike, AuthzUnavailableError, TupleKey
from aiops_netchat import MessageFormat

from autocab.core.authz import APP_OBJECT, WRITER
from autocab.core.problems import Problem
from autocab.modules.notes.dto import (
    VN_TZ,
    AuthorCount,
    NoteCreate,
    NoteDetailOut,
    NoteOut,
    NotePage,
    NoteResendOutput,
    NoteStats,
    NoteUpdate,
    ReasonCode,
    ResendStatus,
)
from autocab.modules.notes.repo import NoteRepository, NoteRow, ResendRepository

logger = logging.getLogger(__name__)

TOP_AUTHORS = 5
# Relation of authz/model.fga: owner of the note, or writer of the app it belongs to.
CAN_EDIT = "can_edit"


def note_object(note_id: uuid.UUID) -> str:
    """The note in OpenFGA: ``note:<uuid>``."""
    return f"note:{note_id}"


def note_tuples(username: str, note_id: uuid.UUID) -> list[TupleKey]:
    """Tuples written with a new note: its owner and the app it belongs to."""
    obj = note_object(note_id)
    return [TupleKey(f"user:{username}", "owner", obj), TupleKey(APP_OBJECT, "app", obj)]


# --- cursor (opaque to clients: base64url of the last row's sort key)


class InvalidCursorError(ValueError):
    pass


def encode_cursor(created_at: datetime, note_id: uuid.UUID) -> str:
    raw = json.dumps([created_at.isoformat(), str(note_id)]).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode_cursor(token: str) -> tuple[datetime, uuid.UUID]:
    """Inverse of ``encode_cursor``. Raises InvalidCursorError for anything else."""
    try:
        raw = base64.urlsafe_b64decode(token + "=" * (-len(token) % 4))
        value = json.loads(raw)
    except (binascii.Error, ValueError, RecursionError) as exc:
        raise InvalidCursorError("invalid cursor") from exc
    # Check the shape before using it: a client can send any JSON (["...", 5], {...}).
    if not (
        isinstance(value, list) and len(value) == 2 and all(isinstance(item, str) for item in value)
    ):
        raise InvalidCursorError("invalid cursor")
    try:
        at = datetime.fromisoformat(value[0])
        note_id = uuid.UUID(value[1])
    except ValueError as exc:
        raise InvalidCursorError("invalid cursor") from exc
    if at.tzinfo is None:
        raise InvalidCursorError("invalid cursor")
    return at, note_id


def _out(row: NoteRow) -> NoteOut:
    return NoteOut(
        note_id=row.note_id,
        title=row.title,
        body=row.body,
        created_by=row.created_by,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _audit_view(row: NoteRow | None) -> dict[str, Any] | None:
    """What an audit line keeps of a note: the title and the body size, not the body."""
    if row is None:
        return None
    return {"title": row.title, "body_chars": len(row.body)}


def _audit(
    event: str, user: Identity, note_id: uuid.UUID, before: NoteRow | None, after: NoteRow | None
) -> None:
    logger.info(
        "note %s",
        event.removeprefix("audit_note_"),
        extra={
            "event": event,
            "actor": user.sub,
            "username": user.username,
            "note_id": str(note_id),
            "before": _audit_view(before),
            "after": _audit_view(after),
        },
    )


class NoteService:
    """Notes with their permissions in OpenFGA (authz/model.fga).

    - read: any identified user (the gateway already let them into the app). The detail
      adds ``can_edit`` (same answer as the edit check); OpenFGA failing makes it
      ``null`` and never fails the read. The list and the stats call no OpenFGA;
    - create: ``writer`` on the app; the note and its two tuples (owner, app) are stored
      together: tuples written inside the database transaction, a failed write rolls the
      note back;
    - change, delete: ``can_edit`` on the note. Checked before the note is read, so a
      caller without the right gets 403 whether or not the note exists; writers of the
      app pass too (and then get 404 for a missing note). A note with no tuple (written
      straight to the database) is thus editable by writers only.

    ``AuthzUnavailableError`` goes up (503 ``openfga``), ``AuthzRequestError`` too (500).
    """

    def __init__(self, repo: NoteRepository, authz: AuthzLike) -> None:
        self._repo = repo
        self._authz = authz

    def _require_writer(self, user: Identity) -> None:
        if not self._authz.check(user, WRITER, APP_OBJECT):
            raise Problem.forbidden("requires writer on app")

    def _may_edit(self, user: Identity, note_id: uuid.UUID) -> bool:
        if self._authz.check(user, CAN_EDIT, note_object(note_id)):
            return True
        # Same answer as can_edit for every note with its tuples (API, make seed); also
        # covers notes without tuples, so a writer gets 404 (not 403) for a missing note.
        return self._authz.check(user, WRITER, APP_OBJECT)

    def _require_edit(self, user: Identity, note_id: uuid.UUID) -> None:
        if not self._may_edit(user, note_id):
            raise Problem.forbidden("requires can_edit on note")

    def list(self, *, limit: int, cursor: str | None, q: str | None) -> NotePage:
        try:
            after = decode_cursor(cursor) if cursor else None
        except InvalidCursorError as exc:
            raise Problem.invalid(["query", "cursor"], str(exc)) from exc
        rows = self._repo.list_page(limit=limit + 1, after=after, q=q or None)
        page, more = rows[:limit], len(rows) > limit
        next_cursor = encode_cursor(page[-1].created_at, page[-1].note_id) if more else None
        return NotePage(items=[_out(r) for r in page], next_cursor=next_cursor)

    def get(self, user: Identity, note_id: uuid.UUID) -> NoteDetailOut:
        """The note, then ``can_edit``: a missing note is 404 without asking OpenFGA."""
        row = self._repo.get(note_id)
        if row is None:
            raise Problem.not_found(f"note {note_id}")
        return NoteDetailOut(**_out(row).model_dump(), can_edit=self._can_edit(user, note_id))

    def _can_edit(self, user: Identity, note_id: uuid.UUID) -> bool | None:
        """``_may_edit``, or None when OpenFGA fails: reading a note never depends on it."""
        try:
            return self._may_edit(user, note_id)
        except AuthzError as exc:
            # Unavailable is an outage (the web shows the source error); a refused check
            # is a bug of the app and is logged louder.
            level = logging.INFO if isinstance(exc, AuthzUnavailableError) else logging.WARNING
            logger.log(
                level,
                "can_edit unknown: openfga did not answer",
                extra={
                    "event": "note_can_edit_unknown",
                    "note_id": str(note_id),
                    "error": type(exc).__name__,
                },
            )
            return None

    def create(self, user: Identity, data: NoteCreate) -> NoteOut:
        self._require_writer(user)

        def grant(new: NoteRow) -> None:
            self._authz.write(writes=note_tuples(user.username, new.note_id))

        # If the commit fails after the tuples are written, they point at a note that does
        # not exist and open nothing.
        row = self._repo.create(
            title=data.title, body=data.body, created_by=user.username, before_commit=grant
        )
        _audit("audit_note_created", user, row.note_id, None, row)
        return _out(row)

    def update(self, user: Identity, note_id: uuid.UUID, data: NoteUpdate) -> NoteOut:
        """Change the given fields. Last write wins (no version check, see the router)."""
        self._require_edit(user, note_id)
        given = data.model_dump(exclude_unset=True)
        changed = self._repo.update(note_id, title=given.get("title"), body=given.get("body"))
        if changed is None:
            raise Problem.not_found(f"note {note_id}")
        before, after = changed
        _audit("audit_note_updated", user, note_id, before, after)
        return _out(after)

    def delete(self, user: Identity, note_id: uuid.UUID) -> None:
        """Delete the note (committed), then its tuples. A failed tuple delete is logged
        (``authz_tuple_orphan``) and the call still succeeds: tuples of a deleted note
        open nothing."""
        self._require_edit(user, note_id)
        row = self._repo.delete(note_id)
        if row is None:
            raise Problem.not_found(f"note {note_id}")
        _audit("audit_note_deleted", user, note_id, row, None)
        try:
            self._authz.write(deletes=note_tuples(row.created_by, note_id))
        except AuthzError as exc:
            logger.warning(
                "note deleted but its openfga tuples were not",
                extra={
                    "event": "authz_tuple_orphan",
                    "note_id": str(note_id),
                    "error": type(exc).__name__,
                },
            )

    def stats(self) -> NoteStats:
        row = self._repo.stats(top=TOP_AUTHORS)
        return NoteStats(
            total=row.total,
            created_last_7_days=row.last_7_days,
            top_authors=[AuthorCount(username=u, count=n) for u, n in row.top_authors],
            generated_at=datetime.now(VN_TZ),
        )


# --- note-resend


class NoteNotFoundError(Exception):
    """The note of a resend does not exist: retrying will not help."""


class ResendKeyReusedError(Exception):
    """The resend key was already used for another note: retrying will not help."""


class ResendInProgressError(Exception):
    """Another attempt holds a live claim on the key (it may be sending now): retry later."""


# Zero-width space after "@": "@channel", "@all", "@here" and "@user" no longer ping
# anyone, and the text still reads the same.
_ZWSP = "\u200b"
_LINE_BREAKS = re.compile(r"[\r\n]+")


def neutralise_mentions(text: str) -> str:
    return text.replace("@", "@" + _ZWSP)


def one_line(text: str) -> str:
    """CR/LF runs become one space: a title cannot add lines to the message."""
    return _LINE_BREAKS.sub(" ", text)


# httpx errors raised before a connection exists, so the request never left this
# process. Matched by name: apps do not import httpx (only aiops-* libs do); a unit test
# checks these names against httpx.
NOT_CONNECTED_ERRORS = frozenset({"ConnectError", "ConnectTimeout", "PoolTimeout"})
# Gateway answers: a proxy in front of Netchat may have forwarded the post before failing.
_GATEWAY_STATUSES = frozenset({502, 504})


def not_posted(exc: BaseException) -> bool:
    """True only when the failed send surely did not post the message.

    Definite: Netchat answered with an HTTP error status (4xx, 5xx except 502/504), or
    aiops_netchat raised NetchatConnectionError for a connection that was never made
    (the httpx error is kept as ``__cause__``). Anything else is ambiguous: a read
    timeout, a dropped connection, a gateway status, or an unexpected error may come
    after Netchat stored the post.
    """
    if isinstance(exc, aiops_netchat.NetchatHTTPError):
        return exc.status_code >= 400 and exc.status_code not in _GATEWAY_STATUSES
    if isinstance(exc, aiops_netchat.NetchatConnectionError):
        cause = exc.__cause__
        return cause is not None and type(cause).__name__ in NOT_CONNECTED_ERRORS
    return False


@dataclass(frozen=True)
class MessageTemplates:
    resend: str


@functools.cache
def load_templates() -> MessageTemplates:
    """Read modules/notes/messages.vi.toml once per process (Vietnamese text stays out of
    .py files). The result is frozen, so sharing it is safe."""
    raw = (files("autocab.modules.notes") / "messages.vi.toml").read_text(encoding="utf-8")
    return MessageTemplates(**tomllib.loads(raw))


class NoteResendService:
    """Post a note to Netchat once per resend key, as far as the database can tell.

    Order: note exists? -> Netchat configured? -> claim the key -> send -> mark sent.

    Guarantee: re-runs and retries with the same key do not post again once the key is
    ``sent``, and while an attempt holds a live claim (``in_progress``: raise, retry
    later). A send that surely did not post (``not_posted``: Netchat answered with an
    error status, or no connection was made) releases the claim, so the retry sends at
    once. Any other failure keeps the claim, because the post may have reached Netchat.
    At-least-once in that window: the post reached Netchat but ``mark_sent`` did not run
    (database down, worker killed), or the answer was lost (read timeout, dropped
    connection, gateway 502/504). The claim then expires after ``lease`` and a retry
    posts the note again. The task's retries are set to outlast the lease.
    """

    def __init__(
        self,
        *,
        notes: NoteRepository,
        resends: ResendRepository,
        netchat: aiops_netchat.Client | None,
        templates: MessageTemplates,
        env: str,
        lease: timedelta,
    ) -> None:
        self._notes = notes
        self._resends = resends
        self._netchat = netchat
        self._templates = templates
        self._env = env
        self._lease = lease

    def resend(self, note_id: uuid.UUID, resend_key: str) -> NoteResendOutput:
        note = self._notes.get(note_id)
        if note is None:
            raise NoteNotFoundError(f"note {note_id} does not exist")

        def result(
            status: ResendStatus, reason: ReasonCode, post_id: str | None = None
        ) -> NoteResendOutput:
            return NoteResendOutput(
                status=status,
                reason_code=reason,
                note_id=str(note_id),
                resend_key=resend_key,
                post_id=post_id,
            )

        if self._netchat is None:
            return result(ResendStatus.SKIPPED, ReasonCode.NETCHAT_NOT_CONFIGURED)
        claim = self._resends.claim(resend_key, note_id, lease=self._lease)
        if claim.note_id != note_id:
            raise ResendKeyReusedError(f"resend_key {resend_key!r} belongs to another note")
        if claim.state == "sent":
            return result(ResendStatus.SKIPPED, ReasonCode.ALREADY_SENT)
        if claim.state == "in_progress":
            raise ResendInProgressError(f"resend_key {resend_key!r} is claimed by another attempt")
        logger.debug(
            "sending note",
            extra={"event": "note_resend_sending", "claim": claim.state, "note_id": str(note_id)},
        )
        try:
            response = self._netchat.send(self._message(note), fmt=MessageFormat.PLAIN)
        except Exception as exc:
            if not_posted(exc):
                # Nothing was posted: give the key back so the retry sends at once.
                self._resends.release(resend_key, claim.claimed_at)
            else:
                # The post may have reached Netchat: keep the claim. Retries inside the
                # lease meet ``in_progress``; after the lease one of them posts again.
                logger.warning(
                    "netchat send failed after the request may have been sent",
                    extra={
                        "event": "note_resend_send_ambiguous",
                        "note_id": str(note_id),
                        "resend_key": resend_key,
                        "error": type(exc).__name__,
                    },
                )
            raise
        # If this fails the post stays unrecorded: the claim expires and a retry posts
        # again (the at-least-once window of the class docstring).
        self._resends.mark_sent(resend_key)
        return result(ResendStatus.OK, ReasonCode.SENT, response.post_id)

    def _message(self, note: NoteRow) -> str:
        """Note text is user input: mentions are neutralised, the title kept on one line."""
        return self._templates.resend.format(
            env=self._env.capitalize(),
            title=neutralise_mentions(one_line(note.title)),
            body=neutralise_mentions(note.body),
            created_by=neutralise_mentions(note.created_by),
            created_at=note.created_at.astimezone(VN_TZ),
        )
