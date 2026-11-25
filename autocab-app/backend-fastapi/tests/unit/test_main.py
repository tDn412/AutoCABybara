"""The CLI wiring (main.py) and the OpenAPI dump, without network or database."""

from __future__ import annotations

import json
import logging
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any, ClassVar, cast

import pytest
from aiops_auth.authz import TupleKey
from aiops_auth.authz.testing import FakeAuthz
from fastapi import FastAPI
from fastapi.testclient import TestClient

from autocab import app as app_module
from autocab import main, openapi_dump
from autocab.core import config as cfg
from autocab.core.authz import APP_OBJECT
from autocab.modules.notes.repo import NoteRow
from tests.conftest import BACKEND_DIR
from tests.unit.fakes import NOW, FakeDb, FakeNoteRepo, make_authz, make_settings

COMPONENT_NAMES = {
    "MeOut",
    "SourceStatus",
    "NoteOut",
    "NoteDetailOut",
    "NoteCreate",
    "NoteUpdate",
    "NotePage",
    "NoteStats",
    "AuthorCount",
    "ProblemBody",
    "ProblemError",
}


class FakeHealth:
    instances: ClassVar[list[FakeHealth]] = []

    def __init__(self, port: int, checks: dict[str, Any]) -> None:
        self.port, self.checks = port, checks
        self.started = self.stopped = False
        FakeHealth.instances.append(self)

    def start(self) -> None:
        self.started = True

    def stop(self) -> None:
        self.stopped = True


def fake_config(**settings: object) -> cfg.AppConfig:
    return cast(cfg.AppConfig, type("C", (), {"settings": make_settings(**settings), "libs": {}}))


@pytest.fixture
def wired(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Patch the outside world of main: uvicorn, HealthServer, the database."""
    calls: dict[str, Any] = {}
    FakeHealth.instances = []
    db = FakeDb()
    calls["opened"] = 0

    def open_database(config: object) -> FakeDb:
        calls["opened"] += 1
        return db

    monkeypatch.setattr(app_module, "HealthServer", FakeHealth)
    monkeypatch.setattr(main, "open_database", open_database)
    authz = make_authz()
    monkeypatch.setattr(main, "open_authz", lambda config: authz)
    calls["authz"] = authz
    monkeypatch.setattr(main.uvicorn, "run", lambda app, **kw: calls.update(app=app, **kw))
    calls["db"] = db
    return calls


def test_commands_and_default() -> None:
    app = main.cli_app()
    assert set(app.commands) == {"api", "worker", "migrate", "seed", "schedules-sync"}
    assert app.default == "api"
    assert tuple(app.commands["api"].needs) == cfg.API_NEEDS
    assert tuple(app.commands["worker"].needs) == cfg.WORKER_NEEDS
    assert tuple(app.commands["migrate"].needs) == ("postgres",)
    assert tuple(app.commands["seed"].needs) == ("postgres", "authz")


def _serve(app: FastAPI) -> FakeHealth:
    """Run the app's lifespan (what uvicorn does) and return the health server it ran."""
    assert FakeHealth.instances == [], "health server built outside the serving lifespan"
    with TestClient(app):
        [health] = FakeHealth.instances
        assert health.started and not health.stopped
    assert health.stopped
    return health


def test_api_serves_app_with_health_and_no_access_log(wired: dict[str, Any]) -> None:
    main.api(fake_config(api_port=8123, health_port=8124), [])
    app = wired["app"]
    assert isinstance(app, FastAPI)
    assert wired["port"] == 8123
    assert wired["access_log"] is False
    assert wired["log_config"] is None
    health = _serve(app)
    assert health.port == 8124
    assert set(health.checks) == {"postgres"}
    # /readyz pings the pool that serves the requests.
    assert health.checks["postgres"] == app.state.resources.db.ping
    assert app.state.resources.db is wired["db"]
    assert wired["db"].closed
    assert wired["authz"].ping() is False  # closed with the server


def test_api_reload_uses_import_string_factory(wired: dict[str, Any]) -> None:
    main.api(fake_config(), ["--reload"])
    assert wired["app"] == "autocab.main:reload_app"
    assert wired["factory"] is True
    assert wired["reload"] is True
    assert all(Path(d).is_dir() for d in wired["reload_dirs"])
    # The reloader parent serves nothing: no pool, no health server of its own.
    assert FakeHealth.instances == []
    assert wired["opened"] == 0


def test_reload_child_runs_health_on_its_own_pool(
    monkeypatch: pytest.MonkeyPatch, wired: dict[str, Any]
) -> None:
    monkeypatch.setattr(main.cfg, "load_config", lambda needs: fake_config(health_port=8125))
    monkeypatch.setattr(main, "start_telemetry", lambda config: None)
    app = main.reload_app()
    health = _serve(app)
    assert health.port == 8125
    assert health.checks["postgres"] == app.state.resources.db.ping


def test_api_rejects_unknown_argument(wired: dict[str, Any]) -> None:
    with pytest.raises(SystemExit):
        main.api(fake_config(), ["--nope"])


def test_reload_app_builds_from_config(
    monkeypatch: pytest.MonkeyPatch, wired: dict[str, Any]
) -> None:
    seen: list[object] = []
    monkeypatch.setattr(main.cfg, "load_config", lambda needs: seen.append(needs) or fake_config())
    monkeypatch.setattr(main, "start_telemetry", lambda config: None)
    app = main.reload_app()
    assert isinstance(app, FastAPI)
    assert seen == [cfg.API_NEEDS]
    assert app.state.resources.db is wired["db"]


class RecordingDb(FakeDb):
    def __init__(self) -> None:
        super().__init__()
        self.sql: list[str] = []

    @contextmanager
    def transaction(self, **kwargs: object):
        db = self

        class Cur:
            def execute(self, sql: str, params: object = None) -> None:
                db.sql.append(sql)

        yield Cur()


SEED_IDS = [uuid.UUID(f"00000000-0000-4000-8000-{n:012d}") for n in range(1, 9)]


def seeded_repo() -> FakeNoteRepo:
    """What the database holds after the seed SQL: the eight notes, each with its author."""
    repo = FakeNoteRepo()
    for n, note_id in enumerate(SEED_IDS, start=1):
        repo.rows[note_id] = NoteRow(note_id, f"t{n}", "", f"author{n % 3}", NOW, NOW)
    return repo


@pytest.fixture
def seed_wiring(monkeypatch: pytest.MonkeyPatch) -> tuple[RecordingDb, FakeAuthz, FakeNoteRepo]:
    db, authz, repo = RecordingDb(), make_authz(), seeded_repo()
    monkeypatch.setattr(main, "open_database", lambda config: db)
    monkeypatch.setattr(main, "open_authz", lambda config: authz)
    monkeypatch.setattr(main, "PgNoteRepository", lambda database: repo)
    return db, authz, repo


def expected_seed_tuples(repo: FakeNoteRepo) -> set[TupleKey]:
    out: set[TupleKey] = set()
    for row in repo.rows.values():
        obj = f"note:{row.note_id}"
        out |= {TupleKey(f"user:{row.created_by}", "owner", obj), TupleKey(APP_OBJECT, "app", obj)}
    return out


def note_tuples_of(authz: FakeAuthz) -> set[TupleKey]:
    return {t for t in authz.tuples() if t.object.startswith("note:")}


def test_seed_note_ids_are_the_fixture_notes() -> None:
    assert main.seed_note_ids(main.SEED_FILE.read_text(encoding="utf-8")) == SEED_IDS


def test_seed_runs_the_fixture_file_then_writes_owner_and_app_tuples(
    seed_wiring: tuple[RecordingDb, FakeAuthz, FakeNoteRepo],
) -> None:
    db, authz, repo = seed_wiring
    main.seed(fake_config(), [])
    assert db.sql == [main.SEED_FILE.read_text(encoding="utf-8")]
    assert note_tuples_of(authz) == expected_seed_tuples(repo)
    assert len(note_tuples_of(authz)) == 16
    assert db.closed


def test_seed_twice_is_safe_and_changes_nothing(
    seed_wiring: tuple[RecordingDb, FakeAuthz, FakeNoteRepo],
) -> None:
    _, authz, repo = seed_wiring
    main.load_seed(RecordingDb(), authz, repo, main.SEED_FILE.read_text(encoding="utf-8"))
    first = note_tuples_of(authz)
    main.load_seed(RecordingDb(), authz, repo, main.SEED_FILE.read_text(encoding="utf-8"))
    assert note_tuples_of(authz) == first == expected_seed_tuples(repo)


def test_seed_skips_ids_missing_from_the_database() -> None:
    repo = seeded_repo()
    del repo.rows[SEED_IDS[0]]
    authz = make_authz()
    count = main.load_seed(RecordingDb(), authz, repo, main.SEED_FILE.read_text(encoding="utf-8"))
    assert count == 7
    assert not any(t.object == f"note:{SEED_IDS[0]}" for t in authz.tuples())


def test_seed_exits_1_with_a_clear_error_when_openfga_is_down(
    seed_wiring: tuple[RecordingDb, FakeAuthz, FakeNoteRepo],
    caplog: pytest.LogCaptureFixture,
) -> None:
    db, authz, _ = seed_wiring
    authz.set_unavailable()
    with pytest.raises(SystemExit) as exc:
        main.seed(fake_config(), [])
    assert exc.value.code == 1
    # The notes are committed first; running make seed again adds the tuples.
    assert db.sql == [main.SEED_FILE.read_text(encoding="utf-8")]
    assert db.closed
    [line] = [r for r in caplog.records if getattr(r, "event", "") == "seed_tuples_failed"]
    assert line.levelno == logging.ERROR
    assert "make seed" in line.getMessage()
    assert line.__dict__["error"] == "AuthzUnavailableError"


def test_seed_file_is_fake_data_and_idempotent() -> None:
    text = (BACKEND_DIR / "tests" / "fixtures" / "notes_seed.sql").read_text(encoding="utf-8")
    assert main.SEED_FILE == BACKEND_DIR / "tests" / "fixtures" / "notes_seed.sql"
    assert "ON CONFLICT (note_id) DO NOTHING" in text
    assert "00000000-0000-4000-8000-000000000001" in text  # example input of note-resend
    assert "nguyen.van.a" in text
    assert text.count("'0000000") >= 8


def test_env_check_passes_on_the_starter_configs(capsys: pytest.CaptureFixture[str]) -> None:
    assert main.env_check() == 0
    assert "ok" in capsys.readouterr().out


def test_openapi_dump_sorted_with_trailing_newline(capsys: pytest.CaptureFixture[str]) -> None:
    openapi_dump.main()
    out = capsys.readouterr().out
    assert out.endswith("}\n")
    document = json.loads(out)
    assert out == json.dumps(document, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    assert set(document["components"]["schemas"]) >= COMPONENT_NAMES
    assert "/api/v1/notes/{note_id}" in document["paths"]


def test_committed_openapi_matches_code(capsys: pytest.CaptureFixture[str]) -> None:
    openapi_dump.main()
    # Same rule as the Makefile: in the starter (.starter present) each backend keeps its own
    # openapi.json; after make init it lives at the repo root.
    repo_root = BACKEND_DIR.parent
    in_starter = (repo_root / ".starter").exists()
    path = BACKEND_DIR / "openapi.json" if in_starter else repo_root / "openapi.json"
    committed = path.read_text(encoding="utf-8")
    assert committed == capsys.readouterr().out, "openapi.json is stale, run make openapi"
