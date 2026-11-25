"""The notes API: shapes, auth (401/403), validation (422), not found (404), audit lines."""

from __future__ import annotations

import base64
import json
import logging
import uuid
from datetime import UTC, datetime

import pytest

from autocab.app import create_app
from autocab.modules.notes.service import decode_cursor, encode_cursor
from tests.unit.fakes import (
    ADMIN,
    READER,
    WRITER,
    FakeDb,
    FakeNoteRepo,
    make_authz,
    make_client,
    make_settings,
)

# Vietnamese test data as escapes: .py files stay ASCII.
REPORT = "B\u00e1o c\u00e1o tu\u1ea7n"
REPORT_UPPER = "B\u00c1O"
NOTE_TITLE = "Ghi ch\u00fa"
NOTE_BODY = "n\u1ed9i dung"

NOTE_KEYS = {"note_id", "title", "body", "created_by", "created_at", "updated_at"}


def audit_lines(caplog: pytest.LogCaptureFixture, event: str) -> list[logging.LogRecord]:
    return [r for r in caplog.records if getattr(r, "event", "") == event]


# --- list


def test_list_shape_and_order() -> None:
    repo = FakeNoteRepo()
    older = repo.add("old", minutes_ago=10)
    newer = repo.add("new", minutes_ago=1)
    body = make_client(repo).get("/api/v1/notes", headers=READER).json()
    assert [n["note_id"] for n in body["items"]] == [str(newer.note_id), str(older.note_id)]
    assert body["next_cursor"] is None
    assert set(body["items"][0]) == NOTE_KEYS


def test_datetimes_are_iso_with_vietnam_offset() -> None:
    repo = FakeNoteRepo()
    repo.add("x")
    item = make_client(repo).get("/api/v1/notes", headers=READER).json()["items"][0]
    assert item["created_at"] == "2026-11-02T10:00:00+07:00"
    assert datetime.fromisoformat(item["updated_at"]).utcoffset() is not None


def test_pagination_walks_every_page_once() -> None:
    repo = FakeNoteRepo()
    ids = {str(repo.add(f"n{i}", minutes_ago=i % 3).note_id) for i in range(7)}
    client = make_client(repo)
    seen: list[str] = []
    cursor: str | None = None
    for _ in range(10):
        params: dict[str, str | int] = {"limit": 3}
        if cursor:
            params["cursor"] = cursor
        page = client.get("/api/v1/notes", params=params, headers=READER).json()
        seen += [n["note_id"] for n in page["items"]]
        cursor = page["next_cursor"]
        if cursor is None:
            break
    assert sorted(seen) == sorted(ids)
    assert len(seen) == len(set(seen))


@pytest.mark.parametrize("limit", [0, 201, -1])
def test_limit_out_of_range_is_422(limit: int) -> None:
    res = make_client().get("/api/v1/notes", params={"limit": limit}, headers=READER)
    assert res.status_code == 422


@pytest.mark.parametrize("cursor", ["not base64 !!", "e30", "WyJ4IiwgInkiXQ", "WzFd"])
def test_bad_cursor_is_422(cursor: str) -> None:
    res = make_client().get("/api/v1/notes", params={"cursor": cursor}, headers=READER)
    assert res.status_code == 422
    assert res.json()["type"] == "urn:aiops:problem:validation-error"


def test_cursor_round_trip() -> None:
    at = datetime.fromisoformat("2026-11-02T10:00:00.123456+07:00")
    note_id = uuid.uuid4()
    token = encode_cursor(at, note_id)
    assert "=" not in token and "+" not in token and "/" not in token
    assert decode_cursor(token) == (at, note_id)


def test_q_filters_title_case_insensitive_and_literal() -> None:
    repo = FakeNoteRepo()
    repo.add(REPORT)
    repo.add("100% xong")
    repo.add("khac")
    client = make_client(repo)

    def titles(q: str) -> list[str]:
        page = client.get("/api/v1/notes", params={"q": q}, headers=READER).json()
        return [n["title"] for n in page["items"]]

    assert titles(REPORT_UPPER) == [REPORT]
    assert titles("%") == ["100% xong"]


def test_list_needs_identity() -> None:
    assert make_client().get("/api/v1/notes").status_code == 401


# --- get


def test_get_one_and_404() -> None:
    repo = FakeNoteRepo()
    note = repo.add("x")
    client = make_client(repo)
    assert client.get(f"/api/v1/notes/{note.note_id}", headers=READER).json()["title"] == "x"
    res = client.get(f"/api/v1/notes/{uuid.uuid4()}", headers=READER)
    assert res.status_code == 404
    assert res.json()["type"] == "urn:aiops:problem:not-found"


def test_get_bad_uuid_is_422() -> None:
    assert make_client().get("/api/v1/notes/abc", headers=READER).status_code == 422


def test_get_needs_identity() -> None:
    assert make_client().get(f"/api/v1/notes/{uuid.uuid4()}").status_code == 401


# --- create


def test_create_201_strips_title_and_audits(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    repo = FakeNoteRepo()
    res = make_client(repo).post(
        "/api/v1/notes", json={"title": f"  {NOTE_TITLE}  ", "body": NOTE_BODY}, headers=WRITER
    )
    assert res.status_code == 201
    body = res.json()
    assert (body["title"], body["body"], body["created_by"]) == (
        NOTE_TITLE,
        NOTE_BODY,
        "nguyen.van.a",
    )
    assert set(body) == NOTE_KEYS
    [line] = audit_lines(caplog, "audit_note_created")
    assert line.levelno == logging.INFO
    assert line.__dict__["username"] == "nguyen.van.a"
    assert line.__dict__["note_id"] == body["note_id"]
    assert line.__dict__["before"] is None
    assert line.__dict__["after"]["title"] == NOTE_TITLE
    assert "actor" in line.__dict__


def test_create_body_defaults_to_empty() -> None:
    res = make_client().post("/api/v1/notes", json={"title": "x"}, headers=WRITER)
    assert res.json()["body"] == ""


@pytest.mark.parametrize(
    "payload",
    [{}, {"title": ""}, {"title": "   "}, {"title": "x" * 201}, {"title": "x", "body": "b" * 5001}],
)
def test_create_invalid_is_422(payload: dict[str, str]) -> None:
    assert make_client().post("/api/v1/notes", json=payload, headers=WRITER).status_code == 422


def test_create_accepts_limits() -> None:
    res = make_client().post(
        "/api/v1/notes", json={"title": "x" * 200, "body": "b" * 5000}, headers=WRITER
    )
    assert res.status_code == 201


def test_create_needs_identity_and_group() -> None:
    client = make_client()
    assert client.post("/api/v1/notes", json={"title": "x"}).status_code == 401
    res = client.post("/api/v1/notes", json={"title": "x"}, headers=READER)
    assert res.status_code == 403
    assert res.json()["type"] == "urn:aiops:problem:forbidden"
    assert res.json()["detail"] == "requires writer on app"


def test_admins_always_pass() -> None:
    assert (
        make_client().post("/api/v1/notes", json={"title": "x"}, headers=ADMIN).status_code == 201
    )


# --- update


def test_patch_changes_given_fields_and_audits(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    repo = FakeNoteRepo()
    note = repo.add("old")
    res = make_client(repo).patch(
        f"/api/v1/notes/{note.note_id}", json={"body": "new body"}, headers=WRITER
    )
    assert res.status_code == 200
    assert (res.json()["title"], res.json()["body"]) == ("old", "new body")
    [line] = audit_lines(caplog, "audit_note_updated")
    assert line.__dict__["before"]["body_chars"] == 0
    assert line.__dict__["after"]["body_chars"] == len("new body")


@pytest.mark.parametrize(
    "payload", [{}, {"title": ""}, {"title": None, "body": None}, {"body": "b" * 5001}]
)
def test_patch_invalid_is_422(payload: dict[str, object]) -> None:
    repo = FakeNoteRepo()
    note = repo.add("x")
    res = make_client(repo).patch(f"/api/v1/notes/{note.note_id}", json=payload, headers=WRITER)
    assert res.status_code == 422


def test_patch_404_401_403() -> None:
    repo = FakeNoteRepo()
    note = repo.add("x")
    client = make_client(repo)
    url = f"/api/v1/notes/{note.note_id}"
    assert (
        client.patch(
            f"/api/v1/notes/{uuid.uuid4()}", json={"title": "y"}, headers=WRITER
        ).status_code
        == 404
    )
    assert client.patch(url, json={"title": "y"}).status_code == 401
    assert client.patch(url, json={"title": "y"}, headers=READER).status_code == 403


# --- delete


def test_delete_204_audits_and_then_404(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    repo = FakeNoteRepo()
    note = repo.add("x")
    client = make_client(repo)
    url = f"/api/v1/notes/{note.note_id}"
    res = client.delete(url, headers=WRITER)
    assert res.status_code == 204
    assert res.content == b""
    [line] = audit_lines(caplog, "audit_note_deleted")
    assert line.__dict__["after"] is None
    assert client.delete(url, headers=WRITER).status_code == 404


def test_delete_401_403() -> None:
    repo = FakeNoteRepo()
    note = repo.add("x")
    client = make_client(repo)
    url = f"/api/v1/notes/{note.note_id}"
    assert client.delete(url).status_code == 401
    assert client.delete(url, headers=READER).status_code == 403
    assert note.note_id in repo.rows


# --- stats


def test_stats_shape() -> None:
    repo = FakeNoteRepo()
    for i in range(3):
        repo.add(f"a{i}", created_by="nguyen.van.a")
    repo.add("b", created_by="tran.thi.b", minutes_ago=60 * 24 * 10)
    body = make_client(repo).get("/api/v1/notes/stats", headers=READER).json()
    assert body["total"] == 4
    assert body["created_last_7_days"] == 3
    assert body["top_authors"] == [
        {"username": "nguyen.van.a", "count": 3},
        {"username": "tran.thi.b", "count": 1},
    ]
    assert body["generated_at"].endswith("+07:00")


def test_stats_top_authors_max_five() -> None:
    repo = FakeNoteRepo()
    for i in range(7):
        repo.add("x", created_by=f"user{i}")
    body = make_client(repo).get("/api/v1/notes/stats", headers=READER).json()
    assert len(body["top_authors"]) == 5


def test_stats_needs_identity() -> None:
    assert make_client().get("/api/v1/notes/stats").status_code == 401


def _b64url_json(value: object) -> str:
    return base64.urlsafe_b64encode(json.dumps(value).encode()).decode().rstrip("=")


@pytest.mark.parametrize(
    "value",
    [
        ["2026-01-01T00:00:00+00:00", 5],
        ["2026-01-01T00:00:00+00:00", None],
        ["2026-01-01T00:00:00+00:00", ["x"]],
        [5, "00000000-0000-0000-0000-000000000001"],
        [{"a": 1}, "00000000-0000-0000-0000-000000000001"],
        [None, None],
        {"a": 1, "b": 2},
        ["2026-01-01T00:00:00+00:00", "00000000-0000-0000-0000-000000000001", 3],
        "just a string",
        12,
    ],
)
def test_cursor_with_wrong_types_is_422_problem(value: object) -> None:
    res = make_client().get("/api/v1/notes", params={"cursor": _b64url_json(value)}, headers=READER)
    assert res.status_code == 422
    assert res.headers["content-type"].startswith("application/problem+json")
    assert res.json()["type"] == "urn:aiops:problem:validation-error"


# --- review fixes: Location, PATCH null, OpenAPI, dependencies, list SQL


def test_create_returns_location_of_the_new_note() -> None:
    res = make_client().post("/api/v1/notes", json={"title": "x"}, headers=WRITER)
    assert res.status_code == 201
    assert res.headers["location"] == f"/api/v1/notes/{res.json()['note_id']}"


def test_openapi_documents_location_header() -> None:
    op = create_app().openapi()["paths"]["/api/v1/notes"]["post"]
    assert "Location" in op["responses"]["201"]["headers"]


def test_create_location_carries_root_path() -> None:
    client = make_client(settings=make_settings(root_path="/a/autocab"))
    res = client.post("/a/autocab/api/v1/notes", json={"title": "x"}, headers=WRITER)
    assert res.headers["location"] == f"/a/autocab/api/v1/notes/{res.json()['note_id']}"


@pytest.mark.parametrize("payload", [{"title": None}, {"body": None}, {"title": "y", "body": None}])
def test_patch_explicit_null_is_422(payload: dict[str, object]) -> None:
    repo = FakeNoteRepo()
    note = repo.add("x")
    res = make_client(repo).patch(f"/api/v1/notes/{note.note_id}", json=payload, headers=WRITER)
    assert res.status_code == 422
    assert repo.rows[note.note_id].title == "x"


def test_note_update_fields_are_not_nullable_in_the_schema() -> None:
    schema = create_app().openapi()["components"]["schemas"]["NoteUpdate"]
    for name in ("title", "body"):
        prop = schema["properties"][name]
        assert "anyOf" not in prop and prop["type"] == "string", prop
    assert "required" not in schema


def test_openapi_documents_415_on_writes_and_500_everywhere() -> None:
    paths = create_app().openapi()["paths"]
    for path, ops in paths.items():
        for method, op in ops.items():
            assert "500" in op["responses"], (method, path)
            has_body = method in ("post", "patch", "put")
            assert ("415" in op["responses"]) == has_body, (method, path)


def test_operation_ids_are_unique_camel_case() -> None:
    import re

    paths = create_app().openapi()["paths"]
    ids = [op["operationId"] for ops in paths.values() for op in ops.values()]
    assert len(ids) == len(set(ids))
    assert all(re.fullmatch(r"[a-z][a-zA-Z0-9]*", i) for i in ids), ids


def test_pure_memory_dependencies_are_async() -> None:
    import inspect

    from autocab.core import deps
    from autocab.modules.notes import router

    for fn in (
        deps.get_resources,
        deps.get_settings,
        deps.get_authz,
        deps.request_id,
        router.get_note_repo,
        router.get_note_service,
    ):
        assert inspect.iscoroutinefunction(fn), fn.__name__


def test_note_repo_refuses_a_database_that_is_not_aiops_postgres() -> None:
    import asyncio

    from autocab.core.resources import Resources
    from autocab.modules.notes.router import get_note_repo

    resources = Resources(settings=make_settings(), db=FakeDb(), authz=make_authz())
    with pytest.raises(RuntimeError, match=r"aiops_postgres\.Client"):
        asyncio.run(get_note_repo(resources))  # type: ignore[arg-type]


class RecordingPg:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, object]]] = []

    def fetch_all(self, sql: str, params: dict[str, object]) -> list[dict[str, object]]:
        self.calls.append((sql, params))
        return []


@pytest.mark.parametrize("q", [None, "bao"])
@pytest.mark.parametrize("after", [False, True])
def test_list_sql_is_fixed_per_case_without_null_tests(q: str | None, after: bool) -> None:
    from typing import Any, cast

    from autocab.modules.notes.repo import PgNoteRepository

    db = RecordingPg()
    cursor = (datetime(2026, 11, 2, tzinfo=UTC), uuid.uuid4()) if after else None
    PgNoteRepository(cast(Any, db)).list_page(limit=3, after=cursor, q=q)
    [(sql, params)] = db.calls
    assert "IS NULL" not in sql
    assert ("ILIKE" in sql) == (q is not None)
    assert ("(created_at, note_id) <" in sql) == after
    expected = (
        {"limit"} | ({"pattern"} if q else set()) | ({"after_at", "after_id"} if after else set())
    )
    assert set(params) == expected
