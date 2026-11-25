"""Cross-cutting HTTP behaviour: problem bodies, request log line, CSRF guard, ROOT_PATH."""

from __future__ import annotations

import logging

import pytest
from fastapi import APIRouter

from autocab.app import create_app
from autocab.core.resources import Resources
from autocab.modules.notes.repo import StatsRow
from tests.unit.fakes import (
    WRITER,
    FakeDb,
    FakeNoteRepo,
    make_authz,
    make_client,
    make_settings,
)


def http_lines(caplog: pytest.LogCaptureFixture) -> list[logging.LogRecord]:
    return [r for r in caplog.records if getattr(r, "event", "") == "http_request"]


def test_one_log_line_per_request_with_route_template(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    repo = FakeNoteRepo()
    note = repo.add("Bao cao")
    client = make_client(repo)
    res = client.get(f"/api/v1/notes/{note.note_id}?x=secret", headers=WRITER)
    assert res.status_code == 200
    [line] = http_lines(caplog)
    assert line.levelno == logging.INFO
    fields = line.__dict__
    assert fields["method"] == "GET"
    assert fields["route"] == "/api/v1/notes/{note_id}"
    assert fields["status"] == 200
    assert fields["username"] == "nguyen.van.a"
    assert fields["request_id"] == res.headers["x-request-id"]
    assert isinstance(fields["duration_ms"], float)
    assert "secret" not in line.getMessage() + str(fields["route"])


def test_request_id_is_taken_from_header(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    res = make_client().get("/api/v1/me", headers={**WRITER, "x-request-id": "req-1"})
    assert res.headers["x-request-id"] == "req-1"
    assert http_lines(caplog)[0].__dict__["request_id"] == "req-1"


def test_401_also_logs_exactly_one_line(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    make_client().get("/api/v1/me")
    [line] = http_lines(caplog)
    assert line.__dict__["status"] == 401
    assert line.__dict__.get("username") is None


def test_unhandled_error_is_500_internal_without_trace_and_one_line(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    router = APIRouter()

    @router.get("/api/v1/boom")
    def boom() -> dict[str, str]:
        raise RuntimeError("secret detail in traceback")

    settings = make_settings()
    app = create_app(Resources(settings=settings, db=FakeDb(), authz=make_authz()))
    app.include_router(router)
    from fastapi.testclient import TestClient

    res = TestClient(app, raise_server_exceptions=False).get("/api/v1/boom", headers=WRITER)
    assert res.status_code == 500
    body = res.json()
    assert body["type"] == "urn:aiops:problem:internal"
    assert "secret" not in res.text and "Traceback" not in res.text
    [line] = http_lines(caplog)
    assert line.__dict__["status"] == 500
    assert line.__dict__["route"] == "/api/v1/boom"
    assert "x-request-id" in res.headers


def test_unknown_route_is_404_problem(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    res = make_client().get("/api/v1/nothing?q=1", headers=WRITER)
    assert res.status_code == 404
    assert res.json()["type"] == "urn:aiops:problem:not-found"
    [line] = http_lines(caplog)
    assert "?" not in line.__dict__["route"]


def test_validation_error_shape() -> None:
    res = make_client().post("/api/v1/notes", json={"title": ""}, headers=WRITER)
    assert res.status_code == 422
    body = res.json()
    assert body["type"] == "urn:aiops:problem:validation-error"
    assert body["instance"] == "/api/v1/notes"
    assert body["errors"][0]["loc"] == ["body", "title"]


def test_database_down_is_503_source_postgres() -> None:
    from aiops_postgres import PostgresConnectionError

    class DownRepo(FakeNoteRepo):
        def stats(self, *, top: int) -> StatsRow:
            raise PostgresConnectionError("down")

    res = make_client(DownRepo()).get("/api/v1/notes/stats", headers=WRITER)
    assert res.status_code == 503
    assert res.json()["type"] == "urn:aiops:problem:source-unavailable"
    assert res.json()["source"] == "postgres"


def test_statement_timeout_is_503_source_postgres() -> None:
    from aiops_postgres import PostgresQueryError

    class SlowRepo(FakeNoteRepo):
        def stats(self, *, top: int) -> StatsRow:
            raise PostgresQueryError("canceling statement due to statement timeout", "57014")

    res = make_client(SlowRepo()).get("/api/v1/notes/stats", headers=WRITER)
    assert res.status_code == 503
    assert res.headers["content-type"] == "application/problem+json"
    assert res.json()["type"] == "urn:aiops:problem:source-unavailable"
    assert res.json()["source"] == "postgres"


def test_other_query_error_is_500_internal(caplog: pytest.LogCaptureFixture) -> None:
    from aiops_postgres import PostgresQueryError

    class BrokenRepo(FakeNoteRepo):
        def stats(self, *, top: int) -> StatsRow:
            raise PostgresQueryError("relation secret_table does not exist", "42P01")

    res = make_client(BrokenRepo(), raise_server_exceptions=False).get(
        "/api/v1/notes/stats", headers=WRITER
    )
    assert res.status_code == 500
    assert res.json()["type"] == "urn:aiops:problem:internal"
    assert "secret_table" not in res.text


@pytest.mark.parametrize(
    ("headers", "status", "slug"),
    [
        ({"sec-fetch-site": "cross-site"}, 403, "csrf"),
        ({"origin": "http://evil.example"}, 403, "csrf"),
        ({"content-type": "text/plain"}, 415, "unsupported-media-type"),
    ],
)
def test_csrf_guard_blocks_cross_site_writes(
    headers: dict[str, str], status: int, slug: str
) -> None:
    res = make_client().post(
        "/api/v1/notes",
        content=b'{"title": "x"}',
        headers={"content-type": "application/json", **WRITER, **headers},
    )
    assert res.status_code == status
    assert res.json()["type"] == f"urn:aiops:problem:{slug}"


def test_csrf_guard_allows_same_origin_json() -> None:
    res = make_client().post(
        "/api/v1/notes",
        json={"title": "x"},
        headers={**WRITER, "sec-fetch-site": "same-origin", "origin": "http://testserver"},
    )
    assert res.status_code == 201


def test_delete_without_body_needs_no_content_type() -> None:
    repo = FakeNoteRepo()
    note = repo.add("x")
    res = make_client(repo).delete(f"/api/v1/notes/{note.note_id}", headers=WRITER)
    assert res.status_code == 204


@pytest.mark.parametrize("path", ["/a/autocab/api/v1/me", "/api/v1/me"])
def test_root_path_served_with_or_without_prefix(path: str) -> None:
    client = make_client(settings=make_settings(root_path="/a/autocab"))
    res = client.get(path, headers=WRITER)
    assert res.status_code == 200


def test_problem_instance_carries_root_path() -> None:
    client = make_client(settings=make_settings(root_path="/a/autocab"))
    assert client.get("/api/v1/me").json()["instance"] == "/a/autocab/api/v1/me"


def test_docs_only_locally() -> None:
    assert make_client().get("/api/v1/openapi.json").status_code == 200
    dev = make_client(settings=make_settings(app_env="dev"))
    assert dev.get("/api/v1/openapi.json", headers=WRITER).status_code == 404


@pytest.mark.parametrize(
    ("path", "root_path"),
    [
        ("/not-api/thing", ""),
        ("/api/v2/notes", ""),
        ("/a/autocab/other", "/a/autocab"),
        ("/other", "/a/autocab"),
    ],
)
@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE"])
def test_csrf_guard_applies_to_every_unsafe_method_on_any_path(
    path: str, root_path: str, method: str
) -> None:
    client = make_client(settings=make_settings(root_path=root_path))
    res = client.request(method, path, headers={**WRITER, "sec-fetch-site": "cross-site"})
    assert res.status_code == 403
    assert res.json()["type"] == "urn:aiops:problem:csrf"


@pytest.mark.parametrize("rid", ["a" * 65, "has space", "<script>", "a/b", "semi;colon"])
def test_bad_client_request_id_is_replaced(caplog: pytest.LogCaptureFixture, rid: str) -> None:
    caplog.set_level(logging.DEBUG)
    res = make_client().get("/api/v1/me", headers={**WRITER, "x-request-id": rid})
    got = res.headers["x-request-id"]
    assert got != rid
    assert len(got) == 32 and all(c in "0123456789abcdef" for c in got)
    assert http_lines(caplog)[0].__dict__["request_id"] == got


@pytest.mark.parametrize("rid", ["a" * 64, "req-1.A_b", "0"])
def test_good_client_request_id_is_kept(rid: str) -> None:
    res = make_client().get("/api/v1/me", headers={**WRITER, "x-request-id": rid})
    assert res.headers["x-request-id"] == rid


def test_unmatched_route_is_truncated_in_log(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    res = make_client().get("/" + "x" * 500, headers=WRITER)
    assert res.status_code == 404
    [line] = http_lines(caplog)
    assert len(line.__dict__["route"]) == 200
