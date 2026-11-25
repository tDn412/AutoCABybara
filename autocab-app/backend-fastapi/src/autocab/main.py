"""Entry point: ``python -m autocab [command]``.

    api [--reload]   serve the API (uvicorn) plus /livez and /readyz on HEALTH_PORT
    worker           run the Hatchet worker (tasks from core/workflows.py)
    migrate          apply SQL migrations (initContainer ``migrate`` on the cluster)
    seed             load the fake sample notes of tests/fixtures/notes_seed.sql and their
                     OpenFGA tuples (local only; safe to run again)
    schedules-sync FILE [--dry-run]
                     apply a schedule file (deploy/<env>/schedules.yaml) to Hatchet
    env-check        check configs/.env.example and configs/.env.local.example

Startup order, exit codes and the config log come from aiops_core.run_cli. This file only
wires the app.
"""

import argparse
import logging
import re
import sys
import uuid
from contextlib import AbstractContextManager
from itertools import pairwise
from pathlib import Path
from typing import Any, LiteralString, Protocol, cast

import aiops_netchat
import aiops_observability as obs
import aiops_orchestrator_hatchet as orch
import uvicorn
from aiops_auth.authz import Authz, AuthzError, AuthzLike
from aiops_core import CliApp, Command, HealthServer, run_cli
from fastapi import FastAPI

from autocab import __version__
from autocab.app import create_app
from autocab.core import config as cfg
from autocab.core.db import open_database, run_migrations
from autocab.core.resources import Resources, WorkerResources
from autocab.core.workflows import workflows
from autocab.modules.notes.repo import NoteRepository, PgNoteRepository
from autocab.modules.notes.service import note_tuples

logger = logging.getLogger(__name__)

USAGE = (
    "usage: python -m autocab [api [--reload] | worker | migrate | seed"
    " | schedules-sync FILE [--dry-run] | env-check]"
)
PACKAGE_DIR = Path(__file__).resolve().parent
# Fake data for local runs; not shipped in the image (tests/ is not copied).
SEED_FILE = PACKAGE_DIR.parents[1] / "tests" / "fixtures" / "notes_seed.sql"
# Import string for uvicorn --reload: the reloader imports it in a fresh process.
RELOAD_FACTORY = "autocab.main:reload_app"
# Runs of any task this worker executes at the same time. note-resend itself runs one at a
# time (overlap policy, max_runs=1); the other slots are for tasks an app adds. Keep it at
# most POSTGRES_POOL_MAX: every running task may hold one connection.
WORKER_SLOTS = 5


def open_authz(config: cfg.AppConfig) -> Authz:
    """OpenFGA client of the API; admins are AUTH_ADMIN_GROUPS. Connects on first call."""
    admins = cfg.auth_config(config.settings).admin_groups
    return Authz(cfg.authz(config), admin_groups=admins)


def build_resources(config: cfg.AppConfig) -> Resources:
    return Resources(settings=config.settings, db=open_database(config), authz=open_authz(config))


def reload_app() -> FastAPI:
    """App factory for ``api --reload``: runs in the reloader's child process, so it loads
    the config and sets up logging again (nothing is inherited from the parent)."""
    config = cfg.load_config(needs=cfg.API_NEEDS)
    start_telemetry(config)
    return serving_app(config)


def serving_app(config: cfg.AppConfig) -> FastAPI:
    """The app with its pool and its /readyz: the lifespan starts the HealthServer in the
    process that serves requests, so readiness pings the pool those requests use."""
    s = config.settings
    return create_app(build_resources(config), root_path=s.root_path, health_port=s.health_port)


def api(config: cfg.AppConfig, args: list[str]) -> None:
    parser = argparse.ArgumentParser(prog="python -m autocab api")
    parser.add_argument("--reload", action="store_true", help="restart on code change (local)")
    ns = parser.parse_args(args)
    s = config.settings
    common = {
        "host": s.api_host,
        "port": s.api_port,
        "log_config": None,  # keep the JSON logging of aiops-observability
        "access_log": False,  # core/http.py writes one line per request
        # Trusting X-Forwarded-* from anyone is acceptable: only the gateway reaches the app
        # (NetworkPolicy), and the app never uses the client IP for a decision.
        "proxy_headers": True,
        "forwarded_allow_ips": "*",
        "server_header": False,
    }
    if ns.reload:
        # The parent only watches files; the child builds the app (pool + health server)
        # through reload_app, again after every restart.
        uvicorn.run(
            RELOAD_FACTORY,
            factory=True,
            reload=True,
            reload_dirs=[str(PACKAGE_DIR)],
            **common,
        )
    else:
        # The app lifespan owns the pool and the health server (start and stop once).
        uvicorn.run(serving_app(config), **common)


def worker(config: cfg.AppConfig, args: list[str]) -> None:
    s = config.settings
    name = f"{s.app_name}-worker"
    orch.setup_telemetry(service=name, version=__version__, env=s.app_env)
    netchat_config = cfg.netchat(config)
    resources = WorkerResources(
        settings=s,
        db=open_database(config),
        netchat=aiops_netchat.Client(netchat_config) if netchat_config else None,
    )
    orch.run_worker(
        name=name,
        slots=WORKER_SLOTS,
        workflows=workflows(),
        lifespan=orch.make_lifespan(resources.checks(), strict=True, value=resources),
        health=HealthServer(s.health_port, resources.checks()),
        on_stop=resources.close,
    )


def migrate(config: cfg.AppConfig, args: list[str]) -> None:
    db = open_database(config)
    try:
        run_migrations(db)
    finally:
        db.close()


class SeedDb(Protocol):
    """What the seed needs from aiops_postgres.Client."""

    def transaction(self) -> AbstractContextManager[Any]: ...


# Note ids of the seed file: quoted UUID literals.
_SEED_ID = re.compile(r"'([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})'")


def seed_note_ids(sql: str) -> list[uuid.UUID]:
    """Ids of the notes the seed file inserts, in file order, without repeats."""
    return list(dict.fromkeys(uuid.UUID(m) for m in _SEED_ID.findall(sql)))


def load_seed(db: SeedDb, authz: AuthzLike, repo: NoteRepository, sql: str) -> int:
    """Insert the sample notes (committed), then write their tuples (owner, app).

    Both steps are idempotent (ON CONFLICT DO NOTHING; OpenFGA ignores duplicate tuples),
    so a run that failed at the tuples is fixed by running it again. The owner is the
    ``created_by`` stored in the database. Returns the number of notes given tuples.
    """
    with db.transaction() as cur:
        # Several statements without parameters: trusted file of the repo.
        cur.execute(cast(LiteralString, sql))
    rows = [row for note_id in seed_note_ids(sql) if (row := repo.get(note_id)) is not None]
    authz.write(writes=[t for row in rows for t in note_tuples(row.created_by, row.note_id)])
    return len(rows)


def seed(config: cfg.AppConfig, args: list[str]) -> None:
    """Run tests/fixtures/notes_seed.sql, then write the OpenFGA tuples of those notes.

    OpenFGA not answering: the notes stay, an ERROR line says to run make seed again,
    exit code 1.
    """
    sql = SEED_FILE.read_text(encoding="utf-8")
    db = open_database(config)
    authz = open_authz(config)
    try:
        count = load_seed(db, authz, PgNoteRepository(db), sql)
    except AuthzError as exc:
        # The cause is named in the line; a traceback adds nothing for this case.
        logger.error(
            "sample notes loaded but their openfga tuples were not written: "
            "start OpenFGA (make up) and run make seed again",
            extra={"event": "seed_tuples_failed", "error": type(exc).__name__},
        )
        sys.exit(1)
    finally:
        authz.close()
        db.close()
    logger.info(
        "sample notes and their openfga tuples loaded",
        extra={"event": "seed_loaded", "file": SEED_FILE.name, "notes": count},
    )


_KEY = re.compile(r"^([A-Z][A-Z0-9_]*)=(.*)$")


def _env_lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8").splitlines()


def env_check(config_dir: Path | None = None) -> int:
    """configs/ rules: every key of .env.local.example and every Settings field is in
    .env.example; a key under a ``# secret`` line has an empty value there."""
    folder = config_dir or cfg.default_config_dir()
    example = _env_lines(folder / ".env.example")
    declared = {m[1] for line in example if (m := _KEY.match(line))}
    problems: list[str] = []
    local = folder / ".env.local.example"
    if local.exists():
        for line in _env_lines(local):
            m = _KEY.match(line)
            if m and m[1] not in declared:
                problems.append(f"{m[1]} is in .env.local.example but not in .env.example")
    for field in cfg.Settings.model_fields:
        if field.upper() not in declared:
            problems.append(f"{field.upper()} (Settings) is not in .env.example")
    for marker, line in pairwise(example):
        m = _KEY.match(line)
        if marker.strip() == "# secret" and m and m[2] != "":
            problems.append(f"{m[1]} is a secret: keep its value empty in .env.example")
    for problem in problems:
        print(f"env-check: {problem}")
    if not problems:
        print("env-check: ok")
    return 1 if problems else 0


def start_telemetry(config: cfg.AppConfig) -> None:
    s = config.settings
    obs.setup(service=s.app_name, version=__version__, env=s.app_env)


def cli_app() -> CliApp:
    commands = {
        "api": Command(cfg.API_NEEDS, api),
        "worker": Command(cfg.WORKER_NEEDS, worker),
        "migrate": Command(("postgres",), migrate),
        "seed": Command(("postgres", "authz"), seed),
        "schedules-sync": orch.schedules_sync_command(workflows),
    }
    # Lambdas look the names up at call time, so tests can patch them.
    return CliApp(
        usage=USAGE,
        commands=commands,
        load_config=lambda needs: cfg.load_config(needs=needs),
        start_telemetry=lambda config: start_telemetry(config),
        stop_telemetry=lambda: obs.shutdown(),
        env_check=lambda: env_check(),
        default="api",
    )


def cli(argv: list[str] | None = None) -> None:
    run_cli(cli_app(), argv)
