"""Health of the sources an answer depends on, reported to the web in ``sources``.

    {"name": "openfga", "state": "unavailable", "checked_at": "2026-11-02T10:00:05+07:00",
     "detail": null}

Same shape as the portal (portal/api/src/aiops_portal/core/sources.py); the web shows every
source that is not ``ok`` with components/common/SourceError.vue.
"""

from datetime import datetime, timedelta, timezone
from typing import Literal

from pydantic import BaseModel, Field

# Asia/Ho_Chi_Minh has no daylight saving time: a fixed offset needs no tz database.
VN_TZ = timezone(timedelta(hours=7), "Asia/Ho_Chi_Minh")

SourceState = Literal["ok", "stale", "unavailable"]


def now_vn() -> datetime:
    return datetime.now(VN_TZ)


class SourceStatus(BaseModel):
    name: str
    state: SourceState
    checked_at: datetime = Field(description="When the source was asked, +07:00")
    detail: str | None = None
