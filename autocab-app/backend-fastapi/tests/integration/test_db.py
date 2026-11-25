"""Repositories, keyset paging, stats, resend claims and the seed on a real PostgreSQL."""

from __future__ import annotations

import json
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from aiops_auth import Identity
from aiops_auth.authz import Authz, AuthzConfig
from aiops_netchat import Client as NetchatClient
from aiops_netchat import Config as NetchatConfig
from aiops_postgres import Client, Config

from autocab import main
from autocab.core.db import run_migrations
from autocab.modules.notes.dto import NoteCreate, NoteUpdate
from autocab.modules.notes.repo import PgNoteRepository, PgResendRepository
from autocab.modules.notes.service import NoteResendService, NoteService, load_templates
from tests.unit.fakes import make_authz

pytestmark = pytest.mark.integration


def _identity() -> Identity:
    return Identity(username="nguyen.van.a", groups=("team-aiops",), sub="sub-1")


def test_migrations_on_empty_schema(empty_db: Client) -> None:
    assert run_migrations(empty_db) == [
        "0001_notes",
        "0002_note_resends",
        "0003_note_resends_lease",
    ]
    assert run_migrations(empty_db) == []
    tables = empty_db.fetch_all(
        "SELECT table_name FROM information_schema.tables"
        " WHERE table_schema = 'public' ORDER BY table_name"
    )
    assert {"notes", "note_resends"} <= {r["table_name"] for r in tables}


def test_crud(db: Client) -> None:
    service = NoteService(PgNoteRepository(db), make_authz())
    user = _identity()
    created = service.create(user, NoteCreate(title="  Ghi chu  ", body="x"))
    assert created.title == "Ghi chu"
    assert created.created_at.utcoffset() == timedelta(hours=7)
    updated = service.update(user, created.note_id, NoteUpdate(body="y"))
    assert (updated.title, updated.body) == ("Ghi chu", "y")
    assert updated.updated_at >= created.updated_at
    got = service.get(user, created.note_id)
    assert (got.body, got.can_edit) == ("y", True)
    service.delete(user, created.note_id)
    assert PgNoteRepository(db).get(created.note_id) is None


def test_keyset_across_pages_with_equal_timestamps(db: Client) -> None:
    at = datetime(2026, 11, 2, 3, 0, tzinfo=UTC)
    ids = []
    for i in range(7):
        row = db.fetch_one(
            "INSERT INTO notes (title, created_by, created_at, updated_at)"
            " VALUES (%(t)s, 'nguyen.van.a', %(at)s, %(at)s) RETURNING note_id",
            # three rows share each timestamp: note_id breaks the tie
            {"t": f"n{i}", "at": at - timedelta(minutes=i // 3)},
        )
        assert row is not None
        ids.append(str(row["note_id"]))
    service = NoteService(PgNoteRepository(db), make_authz())
    seen: list[str] = []
    cursor = None
    pages = 0
    while True:
        page = service.list(limit=3, cursor=cursor, q=None)
        seen += [str(n.note_id) for n in page.items]
        pages += 1
        cursor = page.next_cursor
        if cursor is None:
            break
    assert pages == 3
    assert sorted(seen) == sorted(ids) and len(seen) == len(set(seen))
    keys = [
        (n.created_at, str(n.note_id)) for n in service.list(limit=200, cursor=None, q=None).items
    ]
    assert keys == sorted(keys, reverse=True)


def test_search_is_case_insensitive_and_literal(db: Client) -> None:
    repo = PgNoteRepository(db)
    repo.create(title="Bao cao 100% xong", body="", created_by="a")
    repo.create(title="Bao cao 1000 dong", body="", created_by="a")
    repo.create(title="a_b", body="", created_by="a")
    repo.create(title="axb", body="", created_by="a")
    service = NoteService(repo, make_authz())
    assert [n.title for n in service.list(limit=50, cursor=None, q="100%").items] == [
        "Bao cao 100% xong"
    ]
    assert [n.title for n in service.list(limit=50, cursor=None, q="A_B").items] == ["a_b"]
    assert len(service.list(limit=50, cursor=None, q="BAO").items) == 2


def test_stats(db: Client) -> None:
    for i, user in enumerate(["a", "a", "a", "b", "b", "c", "d", "e", "f"]):
        db.execute(
            "INSERT INTO notes (title, created_by, created_at)"
            " VALUES (%(t)s, %(u)s, now() - make_interval(days => %(d)s))",
            {"t": f"n{i}", "u": user, "d": 10 if i == 0 else 1},
        )
    stats = NoteService(PgNoteRepository(db), make_authz()).stats()
    assert stats.total == 9
    assert stats.created_last_7_days == 8
    assert [(a.username, a.count) for a in stats.top_authors] == [
        ("a", 3),
        ("b", 2),
        ("c", 1),
        ("d", 1),
        ("e", 1),
    ]


LEASE = timedelta(minutes=5)


def _age_claim(db: Client, key: str, by: timedelta) -> None:
    """Pretend the claim of ``key`` was taken ``by`` ago."""
    db.execute(
        "UPDATE note_resends SET claimed_at = claimed_at - %(by)s WHERE resend_key = %(key)s",
        {"by": by, "key": key},
    )


def test_resend_claim_states(db: Client) -> None:
    note = PgNoteRepository(db).create(title="x", body="", created_by="a")
    resends = PgResendRepository(db)
    first = resends.claim("k-1", note.note_id, lease=LEASE)
    live = resends.claim("k-1", note.note_id, lease=LEASE)
    assert (first.state, live.state) == ("new", "in_progress")
    _age_claim(db, "k-1", LEASE + timedelta(seconds=1))
    taken_over = resends.claim("k-1", note.note_id, lease=LEASE)
    assert taken_over.state == "retry"
    # The take-over renews the lease: an immediate second claim sees a live claim again.
    assert resends.claim("k-1", note.note_id, lease=LEASE).state == "in_progress"
    row = db.fetch_one("SELECT claims FROM note_resends WHERE resend_key = 'k-1'")
    assert row is not None and row["claims"] == 2
    resends.mark_sent("k-1")
    assert resends.claim("k-1", note.note_id, lease=LEASE).state == "sent"
    other = resends.claim("k-1", uuid.uuid4(), lease=LEASE)
    assert other.note_id == note.note_id  # the caller refuses a key of another note


def test_resend_expired_claim_of_another_note_is_not_taken_over(db: Client) -> None:
    resends = PgResendRepository(db)
    owner = uuid.uuid4()
    resends.claim("k-1", owner, lease=LEASE)
    _age_claim(db, "k-1", LEASE * 2)
    other = resends.claim("k-1", uuid.uuid4(), lease=LEASE)
    assert other.note_id == owner
    row = db.fetch_one("SELECT claims FROM note_resends WHERE resend_key = 'k-1'")
    assert row is not None and row["claims"] == 1


def test_resend_release_lets_the_next_claim_be_new(db: Client) -> None:
    resends = PgResendRepository(db)
    note_id = uuid.uuid4()
    first = resends.claim("k-1", note_id, lease=LEASE)
    resends.release("k-1", first.claimed_at)
    assert resends.claim("k-1", note_id, lease=LEASE).state == "new"


def test_resend_release_by_a_stale_owner_does_nothing(db: Client) -> None:
    resends = PgResendRepository(db)
    note_id = uuid.uuid4()
    stale = resends.claim("k-1", note_id, lease=LEASE)
    _age_claim(db, "k-1", LEASE * 2)
    resends.claim("k-1", note_id, lease=LEASE)  # another attempt took the key over
    resends.release("k-1", stale.claimed_at - LEASE * 2)
    resends.release("k-1", stale.claimed_at)
    assert resends.claim("k-1", note_id, lease=LEASE).state == "in_progress"


def test_resend_two_claims_at_the_same_time_one_wins(pg_config: Config, db: Client) -> None:
    note_id = uuid.uuid4()
    barrier = threading.Barrier(2)

    def claim() -> str:
        with Client(pg_config) as own:  # one connection per thread
            barrier.wait()
            return PgResendRepository(own).claim("k-race", note_id, lease=LEASE).state

    for _ in range(5):
        db.execute("DELETE FROM note_resends WHERE resend_key = 'k-race'")
        with ThreadPoolExecutor(max_workers=2) as pool:
            states = sorted(f.result() for f in [pool.submit(claim), pool.submit(claim)])
        assert states == ["in_progress", "new"]


def test_resend_service_posts_once_per_key(db: Client) -> None:
    posts: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        posts.append(json.loads(request.content))
        return httpx.Response(201, json={"id": f"post-{len(posts)}"})

    netchat = NetchatClient(
        NetchatConfig.model_validate(
            {"base_url": "http://netchat.test", "channel_id": "c", "bot_token": "t"}
        ),
        transport=httpx.MockTransport(handler),
    )
    notes = PgNoteRepository(db)
    note = notes.create(title="Bao cao", body="", created_by="a")
    service = NoteResendService(
        notes=notes,
        resends=PgResendRepository(db),
        netchat=netchat,
        templates=load_templates(),
        env="local",
        lease=LEASE,
    )
    first = service.resend(note.note_id, "k-1")
    second = service.resend(note.note_id, "k-1")
    assert (first.reason_code, second.reason_code) == ("sent", "already_sent")
    assert len(posts) == 1
    row = db.fetch_one("SELECT status, sent_at FROM note_resends WHERE resend_key = 'k-1'")
    assert row is not None and row["status"] == "sent" and row["sent_at"] is not None


def test_seed_twice_loads_eight_fake_notes(
    db: Client, pg_config: Config, fga_store: AuthzConfig, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(main, "open_database", lambda config: Client(pg_config))
    # A new client per run: seed closes what it opens.
    monkeypatch.setattr(
        main, "open_authz", lambda config: Authz(fga_store, admin_groups=("aiops-admins",))
    )
    main.seed(object(), [])  # type: ignore[arg-type]
    main.seed(object(), [])  # type: ignore[arg-type]
    count = db.fetch_one("SELECT count(*) AS n FROM notes")
    assert count is not None and count["n"] == 8
    stats = NoteService(PgNoteRepository(db), make_authz()).stats()
    assert stats.created_last_7_days == 6
