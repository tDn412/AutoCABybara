"""Test environment: set before any app module (and so Hatchet()) is imported.

Hatchet() needs a JWT-shaped token with sub, server_url and grpc_broadcast_address;
an unsigned fake is enough because tests never reach an engine (tasks run via mock_run).
"""

from __future__ import annotations

import base64
import json
import os
from collections.abc import Iterator
from pathlib import Path

import pytest


def _b64(data: dict[str, str]) -> str:
    return base64.urlsafe_b64encode(json.dumps(data).encode()).decode().rstrip("=")


FAKE_HATCHET_TOKEN = ".".join(
    [
        _b64({"alg": "none", "typ": "JWT"}),
        _b64(
            {
                "sub": "00000000-0000-0000-0000-000000000000",
                "server_url": "http://localhost:8288",
                "grpc_broadcast_address": "localhost:7277",
            }
        ),
        "signature",
    ]
)

os.environ.setdefault("HATCHET_CLIENT_TOKEN", FAKE_HATCHET_TOKEN)
os.environ.setdefault("HATCHET_CLIENT_TLS_STRATEGY", "none")
os.environ.setdefault("HATCHET_CLIENT_HOST_PORT", "localhost:7277")
os.environ["OTEL_SDK_DISABLED"] = "true"
os.environ["LOG_FORMAT"] = "json"

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_DIR = BACKEND_DIR.parent
CONFIG_DIR = REPO_DIR / "configs"


@pytest.fixture
def clean_environ() -> Iterator[None]:
    """Restore os.environ after a test (load_config writes the env file into it)."""
    saved = dict(os.environ)
    try:
        yield
    finally:
        os.environ.clear()
        os.environ.update(saved)
