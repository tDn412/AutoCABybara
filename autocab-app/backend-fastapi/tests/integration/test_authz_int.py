"""Notes with a real PostgreSQL and a real OpenFGA: tuples written and removed with the note.

Evidence is read from OpenFGA itself (``POST /stores/{id}/read``), not from the client.
"""

from __future__ import annotations

from collections.abc import Sequence

import httpx
import pytest
from aiops_auth.authz import Authz, AuthzConfig, AuthzUnavailableError, TupleKey
from aiops_postgres import Client
from fastapi.testclient import TestClient

from autocab import main
from autocab.app import create_app
from autocab.core.authz import APP_OBJECT
from autocab.core.resources import Resources
from autocab.modules.notes.repo import PgNoteRepository
from tests.unit.fakes import ADMIN, OWNER, READER, WRITER, make_settings

pytestmark = pytest.mark.integration


def read_tuples(config: AuthzConfig, obj: str) -> set[tuple[str, str, str]]:
    """Every tuple stored on ``obj``, straight from the OpenFGA API."""
    response = httpx.post(
        f"{config.api_url}/stores/{config.store_id}/read",
        json={"tuple_key": {"object": obj}},
        headers={"Authorization": f"Bearer {config.api_key.get_secret_value()}"},
        timeout=5.0,
    )
    response.raise_for_status()
    return {
        (t["key"]["user"], t["key"]["relation"], t["key"]["object"])
        for t in response.json()["tuples"]
    }


def client_for(db: Client, authz: object) -> TestClient:
    resources = Resources(settings=make_settings(), db=db, authz=authz)  # type: ignore[arg-type]
    return TestClient(create_app(resources))


def test_note_lifecycle_writes_and_removes_its_tuples(
    db: Client, authz: Authz, fga_store: AuthzConfig
) -> None:
    client = client_for(db, authz)
    assert client.get("/api/v1/me", headers=WRITER).json()["can_write"] is True
    assert client.get("/api/v1/me", headers=READER).json()["can_write"] is False

    created = client.post("/api/v1/notes", json={"title": "e2e"}, headers=WRITER)
    assert created.status_code == 201
    note_id = created.json()["note_id"]
    obj = f"note:{note_id}"
    assert read_tuples(fga_store, obj) == {
        ("user:nguyen.van.a", "owner", obj),
        (APP_OBJECT, "app", obj),
    }

    page = client.get("/api/v1/notes", params={"q": "E2E"}, headers=READER).json()
    assert [n["note_id"] for n in page["items"]] == [note_id]
    url = f"/api/v1/notes/{note_id}"
    assert client.patch(url, json={"title": "x"}, headers=OWNER).status_code == 403
    assert client.patch(url, json={"title": "admin"}, headers=ADMIN).status_code == 200
    assert client.patch(url, json={"title": "own"}, headers=WRITER).status_code == 200

    assert client.delete(url, headers=WRITER).status_code == 204
    assert client.get(url, headers=READER).status_code == 404
    assert read_tuples(fga_store, obj) == set()


def test_owner_without_writer_role_edits_own_note(db: Client, authz: Authz) -> None:
    client = client_for(db, authz)
    # binh is writer only for a while: creates the note, then loses the direct tuple.
    grant = TupleKey("user:binh", "writer", APP_OBJECT)
    authz.write(writes=[grant])
    created = client.post("/api/v1/notes", json={"title": "mine"}, headers=OWNER)
    assert created.status_code == 201
    authz.write(deletes=[grant])
    assert client.get("/api/v1/me", headers=OWNER).json()["can_write"] is False
    url = f"/api/v1/notes/{created.json()['note_id']}"
    assert client.get(url, headers=OWNER).json()["can_edit"] is True
    assert client.get(url, headers=READER).json()["can_edit"] is False
    assert client.patch(url, json={"title": "still mine"}, headers=OWNER).status_code == 200
    assert client.delete(url, headers=OWNER).status_code == 204


class WriteDown:
    """The real client, except that writes fail as if OpenFGA went down mid-request."""

    def __init__(self, inner: Authz) -> None:
        self._inner = inner

    def __getattr__(self, name: str) -> object:
        return getattr(self._inner, name)

    def write(
        self, writes: Sequence[TupleKey] = (), deletes: Sequence[TupleKey] = (), **_: object
    ) -> None:
        raise AuthzUnavailableError("openfga went away")


def test_failed_tuple_write_rolls_the_insert_back(db: Client, authz: Authz) -> None:
    client = client_for(db, WriteDown(authz))
    res = client.post("/api/v1/notes", json={"title": "lost"}, headers=WRITER)
    assert res.status_code == 503
    assert res.json()["source"] == "openfga"
    count = db.fetch_one("SELECT count(*) AS n FROM notes")
    assert count is not None and count["n"] == 0


def test_openfga_unreachable_answers_503_and_null_can_write(db: Client) -> None:
    dead = AuthzConfig(
        api_url="http://127.0.0.1:9",
        store_id="01JAAAAAAAAAAAAAAAAAAAAAAA",
        timeout_s=1,
        check_cache_ttl_s=0,
    )
    with Authz(dead, admin_groups=("aiops-admins",)) as authz:
        client = client_for(db, authz)
        me = client.get("/api/v1/me", headers=WRITER).json()
        assert me["can_write"] is None
        assert me["sources"][0]["state"] == "unavailable"
        res = client.post("/api/v1/notes", json={"title": "x"}, headers=WRITER)
        assert res.status_code == 503
        assert res.json()["source"] == "openfga"
    count = db.fetch_one("SELECT count(*) AS n FROM notes")
    assert count is not None and count["n"] == 0


# Fake users of tests/fixtures/notes_seed.sql; neither is in team-aiops.
SEED_AUTHOR = {"x-aiops-username": "tran.thi.b", "x-aiops-groups": "aiops-users"}
NOTE_OF_SEED_AUTHOR = "00000000-0000-4000-8000-000000000002"
NOTE_OF_SOMEONE_ELSE = "00000000-0000-4000-8000-000000000001"


def test_seed_writes_the_tuples_and_runs_again_safely(
    db: Client, authz: Authz, fga_store: AuthzConfig
) -> None:
    sql = main.SEED_FILE.read_text(encoding="utf-8")
    ids = main.seed_note_ids(sql)
    assert main.load_seed(db, authz, PgNoteRepository(db), sql) == len(ids) == 8
    # Again: ON CONFLICT DO NOTHING and duplicate tuples ignored, so no error, no change.
    assert main.load_seed(db, authz, PgNoteRepository(db), sql) == 8
    count = db.fetch_one("SELECT count(*) AS n FROM notes")
    assert count is not None and count["n"] == 8
    obj = f"note:{NOTE_OF_SEED_AUTHOR}"
    assert read_tuples(fga_store, obj) == {
        ("user:tran.thi.b", "owner", obj),
        (APP_OBJECT, "app", obj),
    }

    client = client_for(db, authz)
    mine = client.get(f"/api/v1/notes/{NOTE_OF_SEED_AUTHOR}", headers=SEED_AUTHOR).json()
    other = client.get(f"/api/v1/notes/{NOTE_OF_SOMEONE_ELSE}", headers=SEED_AUTHOR).json()
    assert (mine["can_edit"], other["can_edit"]) == (True, False)
    assert client.get("/api/v1/me", headers=SEED_AUTHOR).json()["can_write"] is False
    url = f"/api/v1/notes/{NOTE_OF_SEED_AUTHOR}"
    assert client.patch(url, json={"title": "x"}, headers=SEED_AUTHOR).status_code == 200
    other_url = f"/api/v1/notes/{NOTE_OF_SOMEONE_ELSE}"
    assert client.patch(other_url, json={"title": "x"}, headers=SEED_AUTHOR).status_code == 403
    assert client.get(other_url, headers=WRITER).json()["can_edit"] is True


def test_seed_with_openfga_down_keeps_the_notes_and_raises(db: Client, authz: Authz) -> None:
    sql = main.SEED_FILE.read_text(encoding="utf-8")
    with pytest.raises(AuthzUnavailableError):
        main.load_seed(db, WriteDown(authz), PgNoteRepository(db), sql)  # type: ignore[arg-type]
    count = db.fetch_one("SELECT count(*) AS n FROM notes")
    assert count is not None and count["n"] == 8


def test_detail_with_openfga_unreachable_reads_the_note_with_null_can_edit(
    db: Client, authz: Authz
) -> None:
    dead = AuthzConfig(
        api_url="http://127.0.0.1:9",
        store_id="01JAAAAAAAAAAAAAAAAAAAAAAA",
        timeout_s=1,
        check_cache_ttl_s=0,
    )
    main.load_seed(db, authz, PgNoteRepository(db), main.SEED_FILE.read_text("utf-8"))
    with Authz(dead, admin_groups=("aiops-admins",)) as down:
        res = client_for(db, down).get(f"/api/v1/notes/{NOTE_OF_SEED_AUTHOR}", headers=SEED_AUTHOR)
    assert res.status_code == 200
    assert res.json()["can_edit"] is None
