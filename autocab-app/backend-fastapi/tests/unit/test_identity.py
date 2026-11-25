"""Who is calling, end to end through the app (the details are tested in aiops-auth).

Kept here: what the app adds around the library (problem+json body, WWW-Authenticate,
DEV_IDENTITY wiring from Settings) and a few dirty values.
"""

from __future__ import annotations

import base64
import json

import pytest
from pydantic import ValidationError

from tests.unit.fakes import make_client, make_settings


def b64_json(value: object) -> str:
    return base64.b64encode(json.dumps(value).encode()).decode()


def test_missing_header_is_401_problem_with_www_authenticate() -> None:
    res = make_client().get("/api/v1/me")
    assert res.status_code == 401
    assert res.headers["content-type"].startswith("application/problem+json")
    assert res.headers["www-authenticate"] == 'Bearer realm="aiops"'
    body = res.json()
    assert body["type"] == "urn:aiops:problem:unauthenticated"
    assert body["detail"] == "missing x-aiops-username"
    assert body["title"]


def test_me_reads_dirty_and_base64_groups() -> None:
    client = make_client()
    plain = client.get(
        "/api/v1/me",
        headers={"x-aiops-username": "nguyen.van.a", "x-aiops-groups": " team-aiops , ,team-aiops"},
    )
    assert plain.json()["groups"] == ["team-aiops"]
    encoded = client.get(
        "/api/v1/me", headers={"x-aiops-username": "an", "x-aiops-groups": b64_json(["x", " y "])}
    )
    assert encoded.json()["groups"] == ["x", "y"]


@pytest.mark.parametrize(
    "groups",
    ["g" * 4097, ",".join(f"g{i}" for i in range(101))],
    ids=["over-4096-chars", "101-groups"],
)
def test_dirty_groups_are_401(groups: str) -> None:
    res = make_client().get(
        "/api/v1/me", headers={"x-aiops-username": "an", "x-aiops-groups": groups}
    )
    assert res.status_code == 401
    assert res.json()["detail"] == "invalid x-aiops-groups"
    assert res.headers["www-authenticate"] == 'Bearer realm="aiops"'


@pytest.mark.parametrize("username", ["an toan", "a" * 65, "../x", "   "])
def test_dirty_username_is_401(username: str) -> None:
    res = make_client().get("/api/v1/me", headers={"x-aiops-username": username})
    assert res.status_code == 401
    assert res.headers["www-authenticate"] == 'Bearer realm="aiops"'


def test_dev_identity_used_locally_when_header_absent() -> None:
    client = make_client(settings=make_settings(dev_identity="an,team-aiops;aiops-users"))
    body = client.get("/api/v1/me").json()
    assert (body["username"], body["groups"]) == ("an", ["team-aiops", "aiops-users"])


def test_header_beats_dev_identity() -> None:
    client = make_client(settings=make_settings(dev_identity="an,team-aiops"))
    body = client.get("/api/v1/me", headers={"x-aiops-username": "khong.nhom"}).json()
    assert (body["username"], body["groups"]) == ("khong.nhom", [])


@pytest.mark.parametrize("env", ["dev", "prod"])
def test_dev_identity_refused_outside_local(env: str) -> None:
    with pytest.raises(ValidationError, match="DEV_IDENTITY"):
        make_settings(app_env=env, dev_identity="an,team-aiops")


def test_dev_identity_empty_outside_local_means_401() -> None:
    client = make_client(settings=make_settings(app_env="dev"))
    assert client.get("/api/v1/me").status_code == 401
