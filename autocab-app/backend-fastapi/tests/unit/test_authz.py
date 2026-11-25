"""Permissions with OpenFGA (FakeAuthz on the app's own model.json and seed.yaml).

- create: writer on app:autocab (group team-aiops through the seed tuple);
- change, delete: can_edit on note:<id> (owner, or writer of the app);
- read: any identified user, no OpenFGA call;
- admins (AUTH_ADMIN_GROUPS) pass every check;
- OpenFGA down: writes 503 source openfga, /me can_write null.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Sequence

import pytest
from aiops_auth import Identity
from aiops_auth.authz import AuthzRequestError, AuthzUnavailableError, TupleKey
from aiops_auth.authz.fga_dsl import assert_same
from aiops_auth.authz.testing import FakeAuthz

from autocab.core.authz import APP_OBJECT
from autocab.core.resources import Resources
from tests.unit.fakes import (
    ADMIN,
    AUTHZ_DIR,
    OWNER,
    READER,
    WRITER,
    FakeDb,
    FakeNoteRepo,
    make_authz,
    make_client,
    make_settings,
)


def note_object(note_id: uuid.UUID | str) -> str:
    return f"note:{note_id}"


class WriteFails(FakeAuthz):
    """Checks answer from the model; every write raises ``error``."""

    error: Exception = AuthzUnavailableError("openfga down")

    def write(
        self,
        writes: Sequence[TupleKey] = (),
        deletes: Sequence[TupleKey] = (),
        *,
        store: str | None = None,
        timeout_s: float | None = None,
    ) -> None:
        raise self.error


class CheckRefused(FakeAuthz):
    """Every check is refused by OpenFGA as invalid (400)."""

    def check(
        self,
        identity: Identity,
        relation: str,
        obj: str,
        *,
        store: str | None = None,
        timeout_s: float | None = None,
    ) -> bool:
        raise AuthzRequestError("invalid relation")


def write_fails(error: Exception) -> WriteFails:
    fake = make_authz(cls=WriteFails)
    fake.error = error
    return fake


def owned_note(repo: FakeNoteRepo, username: str = "binh") -> tuple[uuid.UUID, FakeAuthz]:
    row = repo.add("mine", created_by=username)
    obj = note_object(row.note_id)
    authz = make_authz([(f"user:{username}", "owner", obj), (APP_OBJECT, "app", obj)])
    return row.note_id, authz


# --- model files


def test_model_fga_and_json_are_the_same_model() -> None:
    assert_same(AUTHZ_DIR / "model.fga", AUTHZ_DIR / "model.json")


def test_seed_makes_team_aiops_writer_of_the_app() -> None:
    assert TupleKey("group:team-aiops#member", "writer", APP_OBJECT) in make_authz().tuples()


# --- create


def test_writer_creates_and_the_two_tuples_are_written() -> None:
    authz = make_authz()
    res = make_client(authz=authz).post("/api/v1/notes", json={"title": "x"}, headers=WRITER)
    assert res.status_code == 201
    obj = note_object(res.json()["note_id"])
    assert TupleKey("user:nguyen.van.a", "owner", obj) in authz.tuples()
    assert TupleKey(APP_OBJECT, "app", obj) in authz.tuples()


def test_non_writer_cannot_create() -> None:
    repo = FakeNoteRepo()
    res = make_client(repo).post("/api/v1/notes", json={"title": "x"}, headers=OWNER)
    assert res.status_code == 403
    assert res.json()["type"] == "urn:aiops:problem:forbidden"
    assert res.json()["detail"] == "requires writer on app"
    assert repo.rows == {}


def test_direct_writer_tuple_is_enough() -> None:
    authz = make_authz([("user:binh", "writer", APP_OBJECT)])
    res = make_client(authz=authz).post("/api/v1/notes", json={"title": "x"}, headers=OWNER)
    assert res.status_code == 201


def test_admin_creates_without_any_tuple() -> None:
    res = make_client().post("/api/v1/notes", json={"title": "x"}, headers=ADMIN)
    assert res.status_code == 201


def test_openfga_down_on_create_is_503_and_no_note() -> None:
    repo = FakeNoteRepo()
    authz = make_authz()
    authz.set_unavailable()
    res = make_client(repo, authz=authz).post("/api/v1/notes", json={"title": "x"}, headers=WRITER)
    assert res.status_code == 503
    assert res.headers["content-type"].startswith("application/problem+json")
    body = res.json()
    assert (body["type"], body["source"]) == ("urn:aiops:problem:source-unavailable", "openfga")
    assert repo.rows == {}


def test_tuple_write_failing_rolls_the_note_back() -> None:
    repo = FakeNoteRepo()
    client = make_client(repo, authz=write_fails(AuthzUnavailableError("down")))
    res = client.post("/api/v1/notes", json={"title": "x"}, headers=WRITER)
    assert res.status_code == 503
    assert res.json()["source"] == "openfga"
    assert repo.rows == {}


def test_tuple_refused_by_openfga_is_500_and_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.ERROR)
    repo = FakeNoteRepo()
    client = make_client(repo, authz=write_fails(AuthzRequestError("400 invalid tuple")))
    res = client.post("/api/v1/notes", json={"title": "x"}, headers=WRITER)
    assert res.status_code == 500
    assert res.json()["type"] == "urn:aiops:problem:internal"
    assert "invalid tuple" not in res.text
    assert any(r.levelno == logging.ERROR for r in caplog.records)
    assert repo.rows == {}


# --- change, delete


def test_owner_changes_and_deletes_own_note() -> None:
    repo = FakeNoteRepo()
    note_id, authz = owned_note(repo)
    client = make_client(repo, authz=authz)
    url = f"/api/v1/notes/{note_id}"
    assert client.patch(url, json={"title": "y"}, headers=OWNER).status_code == 200
    assert client.delete(url, headers=OWNER).status_code == 204
    obj = note_object(note_id)
    assert [t for t in authz.tuples() if t.object == obj] == []


def test_owner_cannot_touch_a_note_of_someone_else() -> None:
    repo = FakeNoteRepo()
    note_id, authz = owned_note(repo, username="nguyen.van.b")
    client = make_client(repo, authz=authz)
    url = f"/api/v1/notes/{note_id}"
    assert client.patch(url, json={"title": "y"}, headers=OWNER).status_code == 403
    assert client.delete(url, headers=OWNER).status_code == 403
    assert note_id in repo.rows


def test_writer_changes_any_note_of_the_app() -> None:
    repo = FakeNoteRepo()
    note_id, authz = owned_note(repo)
    res = make_client(repo, authz=authz).patch(
        f"/api/v1/notes/{note_id}", json={"title": "y"}, headers=WRITER
    )
    assert res.status_code == 200


def test_writer_changes_a_note_without_tuples() -> None:
    """Notes loaded by make seed have no tuple: writers of the app still edit them."""
    repo = FakeNoteRepo()
    row = repo.add("seeded")
    client = make_client(repo)
    assert (
        client.patch(
            f"/api/v1/notes/{row.note_id}", json={"title": "y"}, headers=WRITER
        ).status_code
        == 200
    )


def test_missing_note_is_404_for_a_writer_and_403_for_others() -> None:
    client = make_client()
    url = f"/api/v1/notes/{uuid.uuid4()}"
    assert client.patch(url, json={"title": "y"}, headers=WRITER).status_code == 404
    assert client.delete(url, headers=WRITER).status_code == 404
    assert client.patch(url, json={"title": "y"}, headers=OWNER).status_code == 403
    assert client.delete(url, headers=OWNER).status_code == 403


def test_admin_changes_any_note() -> None:
    repo = FakeNoteRepo()
    note_id, authz = owned_note(repo)
    client = make_client(repo, authz=authz)
    assert (
        client.patch(f"/api/v1/notes/{note_id}", json={"title": "y"}, headers=ADMIN).status_code
        == 200
    )
    assert client.delete(f"/api/v1/notes/{note_id}", headers=ADMIN).status_code == 204


def test_openfga_down_on_change_and_delete_is_503_and_the_note_stays() -> None:
    repo = FakeNoteRepo()
    note_id, authz = owned_note(repo)
    authz.set_unavailable()
    client = make_client(repo, authz=authz)
    url = f"/api/v1/notes/{note_id}"
    for res in (
        client.patch(url, json={"title": "y"}, headers=OWNER),
        client.delete(url, headers=OWNER),
    ):
        assert res.status_code == 503
        assert res.json()["source"] == "openfga"
    assert repo.rows[note_id].title == "mine"


def test_delete_answers_204_when_the_tuples_cannot_be_removed(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.WARNING)
    repo = FakeNoteRepo()
    row = repo.add("x")
    client = make_client(repo, authz=write_fails(AuthzUnavailableError("down")))
    res = client.delete(f"/api/v1/notes/{row.note_id}", headers=WRITER)
    assert res.status_code == 204
    assert row.note_id not in repo.rows
    [line] = [r for r in caplog.records if getattr(r, "event", "") == "authz_tuple_orphan"]
    assert line.levelno == logging.WARNING
    assert line.__dict__["note_id"] == str(row.note_id)


def test_list_and_stats_never_call_openfga() -> None:
    repo = FakeNoteRepo()
    repo.add("x")
    authz = make_authz()
    authz.set_unavailable()
    client = make_client(repo, authz=authz)
    for path in ("/api/v1/notes", "/api/v1/notes/stats"):
        res = client.get(path, headers=READER)
        assert res.status_code == 200, path
    assert authz.calls == []
    # The list carries no permission field (only the detail does).
    [item] = client.get("/api/v1/notes", headers=READER).json()["items"]
    assert "can_edit" not in item


# --- detail: can_edit


def detail(client: object, note_id: uuid.UUID, headers: dict[str, str]) -> dict[str, object]:
    res = client.get(f"/api/v1/notes/{note_id}", headers=headers)  # type: ignore[attr-defined]
    assert res.status_code == 200
    return res.json()


def test_detail_can_edit_for_the_owner_and_not_for_others() -> None:
    repo = FakeNoteRepo()
    note_id, authz = owned_note(repo)
    client = make_client(repo, authz=authz)
    assert detail(client, note_id, OWNER)["can_edit"] is True
    assert detail(client, note_id, READER)["can_edit"] is False
    other = {"x-aiops-username": "nguyen.van.b", "x-aiops-groups": "aiops-users"}
    assert detail(client, note_id, other)["can_edit"] is False


@pytest.mark.parametrize("headers", [WRITER, ADMIN], ids=["writer", "admin"])
def test_detail_can_edit_for_writers_and_admins(headers: dict[str, str]) -> None:
    repo = FakeNoteRepo()
    note_id, authz = owned_note(repo)
    assert detail(make_client(repo, authz=authz), note_id, headers)["can_edit"] is True


def test_detail_can_edit_matches_patch_for_a_note_without_tuples() -> None:
    """A writer may PATCH a note without tuples, so the detail says so too."""
    repo = FakeNoteRepo()
    row = repo.add("no tuples")
    client = make_client(repo)
    assert detail(client, row.note_id, WRITER)["can_edit"] is True
    assert detail(client, row.note_id, OWNER)["can_edit"] is False


def test_detail_when_openfga_is_down_still_reads_the_note() -> None:
    repo = FakeNoteRepo()
    note_id, authz = owned_note(repo)
    authz.set_unavailable()
    body = detail(make_client(repo, authz=authz), note_id, OWNER)
    assert body["title"] == "mine"
    assert body["can_edit"] is None


def test_detail_when_openfga_refuses_the_check_still_reads_the_note(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.WARNING)
    repo = FakeNoteRepo()
    row = repo.add("x")
    authz = make_authz(cls=CheckRefused)
    body = detail(make_client(repo, authz=authz), row.note_id, OWNER)
    assert body["can_edit"] is None
    [line] = [r for r in caplog.records if getattr(r, "event", "") == "note_can_edit_unknown"]
    assert line.__dict__["error"] == "AuthzRequestError"


def test_detail_of_a_missing_note_is_404_without_openfga() -> None:
    authz = make_authz()
    res = make_client(authz=authz).get(f"/api/v1/notes/{uuid.uuid4()}", headers=OWNER)
    assert res.status_code == 404
    assert authz.calls == []


# --- /me


@pytest.mark.parametrize(
    ("headers", "expected"),
    [(WRITER, True), (ADMIN, True), (READER, False), (OWNER, False)],
    ids=["writer", "admin", "reader", "owner-only"],
)
def test_me_can_write(headers: dict[str, str], expected: bool) -> None:
    body = make_client().get("/api/v1/me", headers=headers).json()
    assert body["can_write"] is expected
    assert body["sources"] == [
        {
            "name": "openfga",
            "state": "ok",
            "checked_at": body["sources"][0]["checked_at"],
            "detail": None,
        }
    ]


def test_me_when_openfga_is_down() -> None:
    authz = make_authz()
    authz.set_unavailable()
    res = make_client(authz=authz).get("/api/v1/me", headers=WRITER)
    assert res.status_code == 200
    body = res.json()
    assert body["username"] == "nguyen.van.a"
    assert body["can_write"] is None
    [source] = body["sources"]
    assert (source["name"], source["state"]) == ("openfga", "unavailable")
    assert source["checked_at"].endswith("+07:00")


def test_me_when_openfga_refuses_the_check_is_not_a_500(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.WARNING)
    res = make_client(authz=make_authz(cls=CheckRefused)).get("/api/v1/me", headers=WRITER)
    assert res.status_code == 200
    body = res.json()
    assert body["can_write"] is None
    assert body["sources"][0]["state"] == "unavailable"
    [line] = [r for r in caplog.records if getattr(r, "event", "") == "me_can_write_unknown"]
    assert (line.levelno, line.__dict__["error"]) == (logging.WARNING, "AuthzRequestError")


# --- readiness, lifecycle


def test_readiness_does_not_depend_on_openfga() -> None:
    """OpenFGA down must not take the pods out of the Service: reads still work (01, 03/11)."""
    authz = make_authz()
    authz.set_unavailable()
    resources = Resources(settings=make_settings(), db=FakeDb(), authz=authz)
    checks = resources.checks()
    assert set(checks) == {"postgres"}
    assert all(check() for check in checks.values())


def test_close_closes_authz_and_db() -> None:
    db, authz = FakeDb(), make_authz()
    Resources(settings=make_settings(), db=db, authz=authz).close()
    assert db.closed
    assert authz.ping() is False
