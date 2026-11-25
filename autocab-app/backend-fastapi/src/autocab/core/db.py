"""The app database through aiops-postgres.

One pooled ``aiops_postgres.Client`` per process, created at startup. SQL lives in the
``repo.py`` of each module; write it as literal strings with placeholders, never format
values in.

Pool size (``POSTGRES_POOL_MAX``, default 5 in aiops-postgres) against the threadpool:
routes that touch the database are plain ``def``, so FastAPI runs them in the anyio
threadpool, at most 40 at a time per process. Each holds one connection while it runs;
when more than ``POSTGRES_POOL_MAX`` run, the others wait up to
``POSTGRES_CONNECT_TIMEOUT_S`` for a free connection and then answer 503
``source-unavailable``. Rules of thumb:

- keep ``POSTGRES_POOL_MAX`` at most 40 (more connections than threads are never used);
- 5 to 10 is enough for an internal app (queries of a few ms); raise it only when
  requests really wait (503 under load while the database is idle);
- pods x ``POSTGRES_POOL_MAX`` (API + worker) must stay under the connections the
  database role is allowed (ask the database owner).

The worker uses its own pool: ``WORKER_SLOTS`` (main.py) tasks at a time, one connection
each, so ``POSTGRES_POOL_MAX`` >= ``WORKER_SLOTS`` there.
"""

import aiops_postgres

from autocab.core.config import COMPONENT, AppConfig, postgres


def open_database(config: AppConfig) -> aiops_postgres.Client:
    """Pool for the app database. Connections open on first use."""
    return aiops_postgres.Client(postgres(config))


def run_migrations(db: aiops_postgres.Client) -> list[str]:
    """Apply autocab/migrations/*.sql not applied yet; return the versions applied."""
    return aiops_postgres.migrate(db, component=COMPONENT, package="autocab")
