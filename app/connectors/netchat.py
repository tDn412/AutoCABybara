"""NetChat bot channel. The bot API exists but is not usable yet, so the connector is a documented stub:
inbound messages go to POST /api/channels/netchat/webhook (answers 501 until AUTOCAB_NETCHAT_BOT_TOKEN is set)
and outbound notifications already go through app/notify/outbox.py (NETCHAT_NOTIFY)."""
from __future__ import annotations

import os


def enabled() -> bool:
    return bool(os.getenv('AUTOCAB_NETCHAT_BOT_TOKEN', '').strip())
