"""Integration tests: a real PostgreSQL and a real OpenFGA (deploy/compose.yml, ``make up``).

They use the database autocab_test and drop every table in it before each test.

    PG_TEST_HOST (127.0.0.1)   PG_TEST_PORT (5452)   PG_TEST_DB (autocab_test)
    PG_TEST_USER (autocab) PG_TEST_PASSWORD (autocab)

OpenFGA: one new store per test session (authz/model.json + authz/seed.yaml), deleted at
the end; the store of make fga-init is never touched.

    AUTHZ_TEST_URL (http://127.0.0.1:8095)   AUTHZ_TEST_KEY (autocab-dev-key)

Skipped, with the reason, when a server cannot be reached.
"""

from __future__ import annotations

import os
import uuid
from collections.abc import Iterator

import httpx
import pytest
from aiops_auth.authz import Authz, AuthzConfig
from aiops_auth.authz.bootstrap import bootstrap
from aiops_postgres import Client, Config
from pydantic import SecretStr

from autocab.core.config import Settings, auth_config
from autocab.core.db import run_migrations
from tests.unit.fakes import AUTHZ_DIR

pytestmark = pytest.mark.integration


@pytest.fixture(scope="session")
def pg_config() -> Config:
    config = Config.model_validate(
        {
            "host": os.environ.get("PG_TEST_HOST", "127.0.0.1"),
            "port": int(os.environ.get("PG_TEST_PORT", "5452")),
            "db": os.environ.get("PG_TEST_DB", "autocab_test"),
            "user": os.environ.get("PG_TEST_USER", "autocab"),
            "password": os.environ.get("PG_TEST_PASSWORD", "autocab"),
            "sslmode": "disable",
            "application_name": "autocab-tests",
            "pool_min": 0,
            "pool_max": 2,
            "connect_timeout_s": 2,
        }
    )
    with Client(config) as probe:
        if not probe.ping():
            pytest.skip(
                f"PostgreSQL {config.host}:{config.port}/{config.db} not reachable: run make up"
            )
    return config


@pytest.fixture
def empty_db(pg_config: Config) -> Iterator[Client]:
    """The test database with no table at all."""
    with Client(pg_config) as client:
        client.execute("DROP TABLE IF EXISTS notes, note_resends, aiops_schema_migrations")
        yield client


@pytest.fixture
def db(empty_db: Client) -> Client:
    """The test database with every migration applied and no rows."""
    run_migrations(empty_db)
    return empty_db


@pytest.fixture(scope="session")
def fga_store() -> Iterator[AuthzConfig]:
    """A new OpenFGA store with the app's model and seed; deleted after the session."""
    url = os.environ.get("AUTHZ_TEST_URL", "http://127.0.0.1:8095").rstrip("/")
    key = os.environ.get("AUTHZ_TEST_KEY", "autocab-dev-key")
    try:
        httpx.get(f"{url}/healthz", timeout=2.0).raise_for_status()
    except httpx.HTTPError as exc:
        pytest.skip(f"OpenFGA not reachable at {url} ({type(exc).__name__}): run make up")
    # ASCII only (trap 53), unique per session.
    name = f"autocab-test-{uuid.uuid4().hex[:12]}"
    result = bootstrap(
        api_url=url,
        api_key=key,
        store_name=name,
        model_path=AUTHZ_DIR / "model.json",
        seed_path=AUTHZ_DIR / "seed.yaml",
    )
    try:
        # No check cache: a test reads the effect of a write at once.
        yield AuthzConfig(
            api_url=url,
            store_id=result.store_id,
            model_id=result.model_id,
            api_key=SecretStr(key),
            check_cache_ttl_s=0,
        )
    finally:
        httpx.delete(
            f"{url}/stores/{result.store_id}",
            headers={"Authorization": f"Bearer {key}"},
            timeout=5.0,
        )


@pytest.fixture
def authz(fga_store: AuthzConfig) -> Iterator[Authz]:
    """Client of the session store; admins are the default AUTH_ADMIN_GROUPS."""
    admins = auth_config(Settings.model_validate({"app_env": "local"})).admin_groups
    with Authz(fga_store, admin_groups=admins) as client:
        yield client
