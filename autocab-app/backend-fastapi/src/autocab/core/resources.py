"""Clients shared by every request (API) or every task (worker), built once per process.

Clients connect on first use. ``main`` builds them; tests build them with fakes.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

import aiops_netchat
from aiops_auth.authz import AuthzLike

from autocab.core.config import Settings


class Database(Protocol):
    """What the app needs from aiops_postgres.Client outside the repositories."""

    def ping(self) -> bool: ...

    def close(self) -> None: ...


@dataclass(frozen=True)
class Resources:
    """Process-wide resources of the API, stored on ``app.state.resources``."""

    settings: Settings
    db: Database
    # OpenFGA client (aiops_auth.authz.Authz; FakeAuthz in tests).
    authz: AuthzLike

    def checks(self) -> dict[str, Callable[[], bool]]:
        """Readiness checks of the API (/readyz). Not OpenFGA: when it is down the API still
        serves reads (``can_write``/``can_edit`` null) and answers writes 503 ``openfga``."""
        return {"postgres": self.db.ping}

    def close(self) -> None:
        try:
            self.authz.close()
        finally:
            self.db.close()


@dataclass(frozen=True)
class WorkerResources:
    """Clients of the worker; tasks read them from ``ctx.lifespan``."""

    settings: Settings
    db: Database
    # None when NETCHAT_BASE_URL is empty: note-resend then skips sending.
    netchat: aiops_netchat.Client | None = None

    def checks(self) -> dict[str, Callable[[], bool]]:
        """Readiness checks of the worker. Netchat is optional, so not a readiness check."""
        return {"postgres": self.db.ping}

    def close(self) -> None:
        if self.netchat is not None:
            self.netchat.close()
        self.db.close()
