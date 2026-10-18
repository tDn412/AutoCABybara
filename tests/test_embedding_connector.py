import httpx
import pytest

from app.connectors import embedding


def vec_response(request, dim=3):
    inputs = __import__("json").loads(request.content)["input"]
    return httpx.Response(200, json={"data": [{"index": i, "embedding": [float(i)] * dim} for i in range(len(inputs))]})


def client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    monkeypatch.setattr("app.connectors.embedding.time.sleep", lambda s: None)
    monkeypatch.setenv("AUTOCAB_EMBEDDING_SOURCE", "http")


def test_off_returns_none_and_empty_input_is_empty(monkeypatch):
    monkeypatch.setenv("AUTOCAB_EMBEDDING_SOURCE", "off")
    assert embedding.embed(["a"]) is None and not embedding.enabled()
    assert embedding.embed([]) == []


def test_batches_have_the_configured_size(monkeypatch):
    monkeypatch.setenv("AUTOCAB_EMBEDDING_BATCH", "2")
    sizes = []

    def handler(request):
        sizes.append(len(__import__("json").loads(request.content)["input"]))
        return vec_response(request)
    out = embedding.embed(["a", "b", "c", "d", "e"], client=client(handler))
    assert sizes == [2, 2, 1] and len(out) == 5


def test_retries_then_succeeds():
    calls = []

    def handler(request):
        calls.append(1)
        return httpx.Response(503) if len(calls) < 3 else vec_response(request)
    assert embedding.embed(["a"], client=client(handler)) == [[0.0, 0.0, 0.0]] and len(calls) == 3


def test_gives_up_after_three_attempts_with_none():
    calls = []

    def handler(request):
        calls.append(1)
        raise httpx.ConnectError("down")
    assert embedding.embed(["a"], client=client(handler)) is None and len(calls) == 3


def test_mixed_dimensions_raise():
    state = {"n": 0}

    def handler(request):
        state["n"] += 1
        return vec_response(request, dim=3 if state["n"] == 1 else 4)
    import os
    os.environ["AUTOCAB_EMBEDDING_BATCH"] = "1"
    try:
        with pytest.raises(ValueError):
            embedding.embed(["a", "b"], client=client(handler))
    finally:
        del os.environ["AUTOCAB_EMBEDDING_BATCH"]


def test_mock_is_deterministic_and_normalised(monkeypatch):
    monkeypatch.setenv("AUTOCAB_EMBEDDING_SOURCE", "mock")
    first, second = embedding.embed(["quy tắc 1 node"]), embedding.embed(["quy tắc 1 node"])
    assert first == second and len(first[0]) == embedding.MOCK_DIM
    assert sum(v * v for v in first[0]) == pytest.approx(1.0)


def test_health_reports_embedding_status(monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import app
    monkeypatch.setenv("AUTOCAB_EMBEDDING_SOURCE", "mock")
    with TestClient(app) as c:
        body = c.get("/api/health").json()
    assert body["embedding"] == {"source": "mock", "model": "mock", "dim": 64}
