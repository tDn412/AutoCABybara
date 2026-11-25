"""The one place that talks to the OpenAI-compatible LLM gateway.

Every LLM feature (step annotation, summary, AI review, criteria grading, checklist evaluation) goes through
here, so they share:
- configuration: LLM_BASE_URL / LLM_MODEL_NAME / LLM_API_KEY, with the project .env read once per process;
- a process-wide concurrency limit: the internal gateway stalls when flooded, and per-call thread pools
  multiplied by worker threads used to send up to ~18 requests at once;
- retry policies and counters (calls, failures, retries, tokens, latency) shown on /api/health/llm;
- streaming with an idle timeout: the gateway's speed swings 5-10x with load (measured 7-100 tokens/s), so a
  fixed total timeout aborted long answers that were still being written. A request now fails only when no
  token arrives for AUTOCAB_LLM_IDLE_TIMEOUT seconds or it exceeds AUTOCAB_LLM_MAX_SECONDS in total.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

import httpx

DEFAULT_BASE_URL = "https://inference.us-west.modal.direct/v1"
RETRYABLE = {429, 500, 502, 503, 504}
ENV_FILE = Path(__file__).resolve().parents[2] / ".env"

_env_lock = threading.Lock()
_env_loaded = False


def load_project_env() -> None:
    """Fill unset variables from the project .env once. Variables already in the environment always win."""
    global _env_loaded
    if _env_loaded:
        return
    with _env_lock:
        if _env_loaded:
            return
        if ENV_FILE.is_file():
            for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    key, value = line.split("=", 1)
                    os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))
        _env_loaded = True


@dataclass(frozen=True)
class Settings:
    base_url: str
    model: str
    api_key: str

    @property
    def configured(self) -> bool:
        return bool(self.model and self.api_key)

    @property
    def chat_url(self) -> str:
        return self.url("chat/completions")

    def url(self, path: str) -> str:
        """OpenAI-style endpoint of the gateway (chat/completions, embeddings, rerank)."""
        clean = self.base_url.rstrip("/")
        return f"{clean}/{path}" if urlparse(clean).path.rstrip("/").endswith("/v1") else f"{clean}/v1/{path}"

    @property
    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.api_key}"}


def settings() -> Settings:
    """Current settings (environment read on each call so tests and operators can change them)."""
    load_project_env()
    return Settings(base_url=os.getenv("LLM_BASE_URL", DEFAULT_BASE_URL).strip().rstrip("/"),
                    model=os.getenv("LLM_MODEL_NAME", "").strip(),
                    api_key=os.getenv("LLM_API_KEY", "").strip())


def _max_concurrency() -> int:
    load_project_env()
    return max(1, int(os.getenv("AUTOCAB_LLM_MAX_CONCURRENCY") or os.getenv("AUTOCAB_LLM_PARALLEL") or "4"))


MAX_CONCURRENCY = _max_concurrency()
IDLE_TIMEOUT = float(os.getenv("AUTOCAB_LLM_IDLE_TIMEOUT") or 60)
MAX_SECONDS = float(os.getenv("AUTOCAB_LLM_MAX_SECONDS") or 600)
_slots = threading.BoundedSemaphore(MAX_CONCURRENCY)
# Requests a person is waiting for (chat) get their own slots, so background reviews and jobs never queue them.
INTERACTIVE_SLOTS = max(1, int(os.getenv("AUTOCAB_LLM_INTERACTIVE_SLOTS") or "1"))
_interactive = threading.BoundedSemaphore(INTERACTIVE_SLOTS)


class _Stats:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.reset()

    def reset(self) -> None:
        self.values = {"requests": 0, "succeeded": 0, "failed": 0, "retries": 0, "tokens": 0, "streamed": 0,
                       "seconds_total": 0.0, "seconds_max": 0.0, "in_flight": 0, "waiting": 0, "last_error": None}

    def add(self, **changes) -> None:
        with self._lock:
            for key, value in changes.items():
                if key == "seconds":
                    self.values["seconds_total"] += value
                    self.values["seconds_max"] = max(self.values["seconds_max"], value)
                elif key == "last_error":
                    self.values["last_error"] = value
                else:
                    self.values[key] += value

    def snapshot(self) -> dict:
        with self._lock:
            out = dict(self.values)
        done = out["succeeded"] + out["failed"]
        out["seconds_avg"] = round(out["seconds_total"] / done, 2) if done else None
        out["seconds_total"] = round(out["seconds_total"], 2)
        out["seconds_max"] = round(out["seconds_max"], 2)
        return out


STATS = _Stats()


def stats() -> dict:
    s = settings()
    return {"configured": s.configured, "model": s.model or None, "max_concurrency": MAX_CONCURRENCY,
            "interactive_slots": INTERACTIVE_SLOTS, **STATS.snapshot()}


@contextmanager
def _slot(interactive: bool = False):
    """Hold one of the process-wide request slots for the duration of a single HTTP attempt.

    Interactive requests use the reserved interactive slots instead of the shared pool."""
    pool = _interactive if interactive else _slots
    STATS.add(waiting=1)
    pool.acquire()
    STATS.add(waiting=-1, in_flight=1, requests=1)
    started = time.monotonic()
    try:
        yield
    finally:
        STATS.add(in_flight=-1, seconds=time.monotonic() - started)
        pool.release()


def _record(response: httpx.Response | None, error: Exception | None) -> None:
    if error is not None:
        STATS.add(failed=1, last_error=type(error).__name__)
        return
    STATS.add(succeeded=1)
    try:
        STATS.add(tokens=int(((response.json() or {}).get("usage") or {}).get("total_tokens") or 0))
    except (ValueError, TypeError, AttributeError):
        pass


_HTTPX_POST = httpx.Client.post  # captured at import, so a later monkeypatch of Client.post is detectable


def _streams(client) -> bool:
    """Stream only through a genuine httpx client; test doubles and patched clients keep the plain POST."""
    return isinstance(client, httpx.Client) and type(client).post is _HTTPX_POST


def _stream_post(client: httpx.Client, url: str, headers: dict, payload: dict) -> httpx.Response:
    """POST with stream=true and rebuild a normal chat-completion response from the server-sent events.

    httpx's read timeout applies to each read, so IDLE_TIMEOUT is the longest silence allowed between tokens."""
    body = {**payload, "stream": True, "stream_options": {"include_usage": True}}
    deadline = time.monotonic() + MAX_SECONDS
    with client.stream("POST", url, headers=headers, json=body,
                       timeout=httpx.Timeout(IDLE_TIMEOUT, connect=10)) as response:
        if response.status_code >= 400 or "text/event-stream" not in response.headers.get("content-type", ""):
            response.read()  # an error, or a gateway that ignored stream=true: hand back the plain response
            return response
        parts, usage, finish, calls = [], {}, None, {}
        for line in response.iter_lines():
            if time.monotonic() > deadline:
                raise httpx.ReadTimeout(f"LLM answer exceeded {MAX_SECONDS:.0f} s", request=response.request)
            if not line.startswith("data:") or line[5:].strip() == "[DONE]":
                continue
            try:
                event = json.loads(line[5:])
            except ValueError:
                continue
            if event.get("error"):
                raise httpx.RemoteProtocolError(f"LLM stream error: {str(event['error'])[:200]}", request=response.request)
            usage = event.get("usage") or usage
            for choice in event.get("choices") or []:
                delta = choice.get("delta") or {}
                parts.append(delta.get("content") or "")
                for call in delta.get("tool_calls") or []:  # streamed tool calls arrive in fragments, keyed by index
                    slot = calls.setdefault(call.get("index", 0), {"id": "", "type": "function", "function": {"name": "", "arguments": ""}})
                    slot["id"] = call.get("id") or slot["id"]
                    function = call.get("function") or {}
                    slot["function"]["name"] += function.get("name") or ""
                    slot["function"]["arguments"] += function.get("arguments") or ""
                finish = choice.get("finish_reason") or finish
    STATS.add(streamed=1)
    message = {"role": "assistant", "content": "".join(parts)}
    if calls:
        message["tool_calls"] = [calls[i] for i in sorted(calls)]
    return httpx.Response(200, request=response.request,
                          json={"choices": [{"message": message, "finish_reason": finish}], "usage": usage})


def _output_tokens(requested: int) -> int:
    """Reasoning models spend thousands of tokens thinking before the answer; a budget sized for GLM-5.2 returns
    an empty message. AUTOCAB_LLM_MIN_OUTPUT_TOKENS raises every request to at least that (default 0: unchanged)."""
    try:
        floor = int(os.getenv("AUTOCAB_LLM_MIN_OUTPUT_TOKENS", "0"))
    except ValueError:
        floor = 0
    return max(requested, floor)


def post_json(client: httpx.Client, url: str, *, headers: dict, payload: dict, progress=None, attempts: int = 3,
              interactive: bool = False) -> httpx.Response:
    """POST with bounded retries for transient errors (429/5xx, timeouts), backing off 5 s, 10 s."""
    for attempt in range(1, attempts + 1):
        response, failure = None, None
        try:
            with _slot(interactive):
                try:
                    response = _stream_post(client, url, headers, payload) if _streams(client) else client.post(url, headers=headers, json=payload)
                    response.raise_for_status()
                except (httpx.HTTPStatusError, httpx.TransportError) as error:
                    failure = error
                    raise
                finally:
                    _record(response, failure)
            return response
        except (httpx.HTTPStatusError, httpx.TransportError) as error:
            code = error.response.status_code if isinstance(error, httpx.HTTPStatusError) else "TIMEOUT_OR_CONNECTION"
            retry = (code in RETRYABLE or isinstance(error, httpx.TransportError)) and attempt < attempts
            if progress:
                progress(f"LLM trả {code}; " + (f"thử lại sau {attempt * 5} giây (lần {attempt + 1}/{attempts})." if retry else "không tiếp tục thử yêu cầu này."), "WARN")
            if not retry:
                raise
            STATS.add(retries=1)
            time.sleep(attempt * 5)
    raise RuntimeError("unreachable")


def message_text(body: dict) -> str:
    """Assistant text of a chat completion, without a surrounding ```json fence."""
    content = body["choices"][0]["message"]["content"]
    if isinstance(content, list):
        content = "".join(str(item.get("text", "")) for item in content if isinstance(item, dict))
    return re.sub(r"^```(?:json)?\s*|\s*```$", "", str(content).strip(), flags=re.I)


def complete(client: httpx.Client, messages: list[dict], tools: list[dict] | None = None, max_tokens: int = 2000,
             temperature: float = 0.2, interactive: bool = True) -> tuple[dict, int]:
    """One chat completion that may call tools (OpenAI function-calling format); returns (assistant message, tokens).

    Free text, no JSON mode. Retries like post_json; callers execute tool_calls and send the results back."""
    s = settings()
    payload = {"model": s.model, "temperature": temperature, "max_tokens": _output_tokens(max_tokens), "messages": messages}
    if tools:
        payload.update(tools=tools, tool_choice="auto")
    response = post_json(client, s.chat_url, headers=s.headers, payload=payload, interactive=interactive)
    body = response.json()
    message = dict(body["choices"][0]["message"])
    message.setdefault("role", "assistant")
    message["content"] = message.get("content") or ""
    return message, int((body.get("usage") or {}).get("total_tokens") or 0)


def chat(client: httpx.Client, system: str, messages: list[dict], max_tokens: int = 4000, temperature: float = 0.0,
         attempt_timeout: float = 100.0, attempts: int = 4) -> tuple[str, int]:
    """One JSON chat completion with a hard per-attempt timeout; returns (text, total tokens).

    Tuned on the internal gateway: most calls answer in 20-40 s but a minority stall for minutes or return 5xx.
    A short timeout plus a retry whose request differs slightly (the gateway caches by content and would
    otherwise return the same stuck entry) bounds the tail.
    """
    s = settings()
    last: Exception | None = None
    for attempt in range(attempts):
        user_messages = list(messages)
        if attempt:
            user_messages[-1] = {**user_messages[-1], "content": user_messages[-1]["content"] + f"\n(attempt {attempt + 1})"}
        payload = {"model": s.model, "temperature": temperature, "max_tokens": _output_tokens(max_tokens), "response_format": {"type": "json_object"},
                   "messages": [{"role": "system", "content": system}, *user_messages]}
        response, failure = None, None
        try:
            with _slot():
                try:
                    # attempt_timeout bounds the plain (non-streaming) path only; streams use the idle timeout
                    response = (_stream_post(client, s.chat_url, s.headers, payload) if _streams(client)
                                else client.post(s.chat_url, headers=s.headers, json=payload, timeout=httpx.Timeout(attempt_timeout, connect=10)))
                    if response.status_code in RETRYABLE:
                        raise httpx.HTTPStatusError("retryable", request=response.request, response=response)
                    response.raise_for_status()
                except (httpx.TimeoutException, httpx.TransportError, httpx.HTTPStatusError) as error:
                    failure = error
                    raise
                finally:
                    _record(response, failure)
            body = response.json()
            return message_text(body), int((body.get("usage") or {}).get("total_tokens") or 0)
        except (httpx.TimeoutException, httpx.TransportError, httpx.HTTPStatusError) as error:
            last = error
            if isinstance(error, httpx.HTTPStatusError) and error.response.status_code not in RETRYABLE:
                raise
            if attempt + 1 < attempts:
                STATS.add(retries=1)
            time.sleep(min(2 * (attempt + 1), 6))
    raise last if last else httpx.TransportError("no response")
