"""GET /api/v1/me: who the caller is and whether they may write notes.

``can_write`` is ``check(writer, app:<id>)`` in OpenFGA. When OpenFGA does not answer it is
``null`` (not ``false``: a failed source must not look like "no permission") and
``sources`` reports ``openfga`` as ``unavailable``; the web then hides the write buttons
and shows the source error.
"""

import logging

from aiops_auth.authz import AuthzError, AuthzUnavailableError
from aiops_auth.fastapi import CurrentUser
from fastapi import APIRouter
from pydantic import BaseModel

from autocab.core.authz import APP_OBJECT, AUTHZ_SOURCE, WRITER
from autocab.core.deps import AuthzDep
from autocab.core.problems import PROBLEM_RESPONSES
from autocab.core.sources import SourceState, SourceStatus, now_vn

logger = logging.getLogger(__name__)

router = APIRouter(tags=["me"], responses=PROBLEM_RESPONSES)


class MeOut(BaseModel):
    username: str
    groups: list[str]
    # writer on the app in OpenFGA; null when OpenFGA did not answer (see sources).
    can_write: bool | None
    sources: list[SourceStatus]


@router.get("/me", operation_id="getMe")
def get_me(user: CurrentUser, authz: AuthzDep) -> MeOut:
    """The caller: username, groups, and whether they may create notes."""
    checked_at = now_vn()
    try:
        can_write: bool | None = authz.check(user, WRITER, APP_OBJECT)
        state: SourceState = "ok"
    except AuthzError as exc:
        # Unavailable is an outage (the web shows the source error); a refused check is a
        # bug or a wrong AUTHZ_STORE_ID/MODEL_ID and is logged louder. Neither breaks /me.
        level = logging.INFO if isinstance(exc, AuthzUnavailableError) else logging.WARNING
        logger.log(
            level,
            "can_write unknown: openfga did not answer",
            extra={"event": "me_can_write_unknown", "error": type(exc).__name__},
        )
        can_write, state = None, "unavailable"
    return MeOut(
        username=user.username,
        groups=list(user.groups),
        can_write=can_write,
        sources=[SourceStatus(name=AUTHZ_SOURCE, state=state, checked_at=checked_at)],
    )
