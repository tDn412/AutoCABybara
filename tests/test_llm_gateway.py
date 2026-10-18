"""Shared LLM gateway: one configuration, one concurrency limit, retries and counters."""
import json
import threading
import time

import httpx
import pytest

from app.llm import gateway


def response(status=200, content='{"ok": true}', tokens=7):
    request = httpx.Request("POST", "https://gw.test/v1/chat/completions")
    return httpx.Response(status, request=request, json={"choices": [{"message": {"content": content}}], "usage": {"total_tokens": tokens}})


class FakeClient:
    def __init__(self, replies, delay=0.0):
        self.replies, self.delay, self.calls, self.urls = list(replies), delay, 0, []
        self.active = self.peak = 0
        self.lock = threading.Lock()

    def post(self, url, headers=None, json=None, timeout=None):
        with self.lock:
            self.calls += 1
            self.urls.append(url)
            self.active += 1
            self.peak = max(self.peak, self.active)
        time.sleep(self.delay)
        with self.lock:
            self.active -= 1
        reply = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if isinstance(reply, Exception):
            raise reply
        return reply


@pytest.fixture(autouse=True)
def configured(monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "https://gw.test/aigw/ai/v1/")
    monkeypatch.setenv("LLM_MODEL_NAME", "model-x")
    monkeypatch.setenv("LLM_API_KEY", "secret-key")
    monkeypatch.setattr(gateway.time, "sleep", lambda _: None)
    gateway.STATS.reset()


def test_settings_build_one_chat_url_and_header():
    s = gateway.settings()
    assert s.configured and s.chat_url == "https://gw.test/aigw/ai/v1/chat/completions"
    assert gateway.Settings("https://h.test", "", "").chat_url == "https://h.test/v1/chat/completions"
    assert s.headers == {"Authorization": "Bearer secret-key"}


def test_chat_retries_transient_errors_and_strips_fences():
    client = FakeClient([response(503), httpx.ReadTimeout("slow"), response(content='```json\n{"a": 1}\n```', tokens=11)])
    text, tokens = gateway.chat(client, "sys", [{"role": "user", "content": "q"}])
    assert (text, tokens, client.calls) == ('{"a": 1}', 11, 3)
    stats = gateway.stats()
    assert stats["requests"] == 3 and stats["failed"] == 2 and stats["succeeded"] == 1 and stats["retries"] == 2 and stats["tokens"] == 11
    assert "secret-key" not in str(stats)


def test_chat_does_not_retry_client_errors():
    client = FakeClient([response(400)])
    with pytest.raises(httpx.HTTPStatusError):
        gateway.chat(client, "sys", [{"role": "user", "content": "q"}])
    assert client.calls == 1


def test_post_json_gives_up_after_bounded_attempts():
    client = FakeClient([response(502)])
    messages = []
    with pytest.raises(httpx.HTTPStatusError):
        gateway.post_json(client, "u", headers={}, payload={}, progress=lambda m, level: messages.append(level))
    assert client.calls == 3 and messages == ["WARN", "WARN", "WARN"]


def test_requests_in_flight_never_exceed_the_process_limit():
    client = FakeClient([response()], delay=0.05)
    threads = [threading.Thread(target=gateway.chat, args=(client, "s", [{"role": "user", "content": "q"}])) for _ in range(gateway.MAX_CONCURRENCY * 3)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert client.calls == gateway.MAX_CONCURRENCY * 3
    assert client.peak <= gateway.MAX_CONCURRENCY
    assert gateway.stats()["in_flight"] == 0


def test_health_endpoint_reports_counters_without_credentials(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    from app.main import app
    monkeypatch.setenv("AUTOCAB_GRAPH_ENABLED", "false")
    with TestClient(app) as client:
        body = client.get("/api/health/llm").json()
    assert body["configured"] is True and body["model"] == "model-x" and "secret-key" not in str(body)


def sse(*events, usage=None):
    lines = [f"data: {json.dumps({'choices': [{'delta': {'content': text}, 'finish_reason': None}]})}" for text in events]
    if usage:
        lines.append(f"data: {json.dumps({'choices': [], 'usage': usage})}")
    return ("\n\n".join(lines + ["data: [DONE]"]) + "\n\n").encode()


def streaming_client(*replies):
    seen = []

    def handler(request):
        seen.append(json.loads(request.content))
        status, body, kind = replies[min(len(seen), len(replies)) - 1]
        return httpx.Response(status, content=body, headers={"content-type": kind})
    return httpx.Client(transport=httpx.MockTransport(handler)), seen


def test_real_client_streams_and_rebuilds_the_completion():
    client, seen = streaming_client((200, sse('```json\n{"a":', ' 1}\n```', usage={"total_tokens": 42}), "text/event-stream"))
    text, tokens = gateway.chat(client, "sys", [{"role": "user", "content": "q"}])
    assert (text, tokens) == ('{"a": 1}', 42)
    assert seen[0]["stream"] is True and seen[0]["stream_options"] == {"include_usage": True}
    assert gateway.stats()["streamed"] == 1 and gateway.stats()["tokens"] == 42


def test_stream_errors_and_overlong_answers_are_retried(monkeypatch):
    error = f"data: {json.dumps({'error': {'message': 'overloaded'}})}\n\n".encode()
    client, seen = streaming_client((503, b'{"error": "busy"}', "application/json"), (200, error, "text/event-stream"),
                                    (200, sse('{"ok": true}'), "text/event-stream"))
    assert gateway.chat(client, "sys", [{"role": "user", "content": "q"}])[0] == '{"ok": true}'
    assert len(seen) == 3 and gateway.stats()["retries"] == 2
    monkeypatch.setattr(gateway, "MAX_SECONDS", -1)
    client, _ = streaming_client((200, sse("x"), "text/event-stream"))
    with pytest.raises(httpx.ReadTimeout):
        gateway.post_json(client, "https://gw.test/v1/chat/completions", headers={}, payload={})


def test_gateway_that_ignores_stream_still_works():
    plain = json.dumps({"choices": [{"message": {"content": '{"b": 2}'}}], "usage": {"total_tokens": 5}}).encode()
    client, _ = streaming_client((200, plain, "application/json"))
    response = gateway.post_json(client, "https://gw.test/v1/chat/completions", headers={}, payload={"model": "m"})
    assert response.json()["choices"][0]["message"]["content"] == '{"b": 2}' and gateway.stats()["streamed"] == 0


def test_patched_client_post_is_respected(monkeypatch):
    calls = []
    monkeypatch.setattr(httpx.Client, "post", lambda self, url, **kw: calls.append(url) or response())
    with httpx.Client() as client:
        assert gateway.chat(client, "sys", [{"role": "user", "content": "q"}])[0] == '{"ok": true}'
    assert calls and gateway.stats()["streamed"] == 0


def test_interactive_requests_do_not_wait_for_the_shared_pool():
    """Chat holds a reserved slot: it gets through while every shared slot is busy."""
    from app.llm import gateway as gw
    taken = [gw._slots.acquire(blocking=False) for _ in range(gw.MAX_CONCURRENCY)]
    try:
        assert all(taken) and not gw._slots.acquire(blocking=False)
        with gw._slot(interactive=True):
            pass
    finally:
        for _ in taken:
            gw._slots.release()
