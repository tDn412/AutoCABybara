"""Embedding model connector (BGE-M3 trên server nội bộ hoặc Ollama).

`AUTOCAB_EMBEDDING_SOURCE`: `off` (mặc định, chỉ BM25), `http` (gọi API kiểu OpenAI `/v1/embeddings` tại
`AUTOCAB_EMBEDDING_URL`), `gateway` (cùng gateway và khoá với LLM, model mặc định `BAAI/bge-m3`) hoặc `mock`
(vector tất định, dùng cho test). Mọi lỗi mạng trả về None để nơi gọi lùi về BM25, không ném ra ngoài.
"""
from __future__ import annotations

import hashlib
import math
import os
import time

import httpx

from app.advisor.policy import tokens

MOCK_DIM = 64


def source() -> str:
    value = os.getenv("AUTOCAB_EMBEDDING_SOURCE", "off").strip().lower()
    return value if value in ("http", "gateway", "mock") else "off"


def enabled() -> bool:
    return source() != "off"


def model() -> str:
    if source() == "mock":
        return "mock"
    return os.getenv("AUTOCAB_EMBEDDING_MODEL", "BAAI/bge-m3" if source() == "gateway" else "bge-m3")


def dim() -> int:
    """Số chiều đã biết trước (mock); với http là số chiều thật của model, chỉ biết sau lần gọi đầu."""
    return MOCK_DIM if source() == "mock" else int(os.getenv("AUTOCAB_EMBEDDING_DIM", "0") or 0)


def _batch_size() -> int:
    return max(1, int(os.getenv("AUTOCAB_EMBEDDING_BATCH", "16")))


def _mock_vector(text: str) -> list[float]:
    vec = [0.0] * MOCK_DIM
    for token in tokens(text):
        vec[int(hashlib.sha256(token.encode()).hexdigest()[:8], 16) % MOCK_DIM] += 1.0
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def _endpoint() -> tuple[str, dict[str, str]]:
    if source() == "gateway":
        from app.llm import gateway
        s = gateway.settings()
        return s.url("embeddings"), s.headers
    return os.getenv("AUTOCAB_EMBEDDING_URL", "http://127.0.0.1:11434").rstrip("/") + "/v1/embeddings", {}


def _post_batch(client: httpx.Client, url: str, batch: list[str], headers: dict | None = None) -> list[list[float]]:
    last: Exception | None = None
    for delay in (0, 1, 3):
        if delay:
            time.sleep(delay)
        try:
            response = client.post(url, json={"model": model(), "input": batch}, headers=headers or {}, timeout=120)
            if response.status_code >= 500:
                raise httpx.HTTPStatusError("server error", request=response.request, response=response)
            response.raise_for_status()
            data = sorted(response.json()["data"], key=lambda item: item.get("index", 0))
            if len(data) != len(batch):
                raise ValueError("số vector trả về khác số đoạn gửi đi")
            return [list(map(float, item["embedding"])) for item in data]
        except (httpx.TransportError, httpx.HTTPStatusError) as error:
            last = error
    raise last  # type: ignore[misc]


def embed(texts: list[str], *, client: httpx.Client | None = None) -> list[list[float]] | None:
    """Vector cho từng đoạn, cùng thứ tự; None khi nguồn tắt hoặc server không trả lời sau 3 lần thử."""
    if not texts:
        return []
    if source() == "off":
        return None
    if source() == "mock":
        return [_mock_vector(t) for t in texts]
    url, headers = _endpoint()
    owned = client is None
    client = client or httpx.Client()
    out: list[list[float]] = []
    try:
        for start in range(0, len(texts), _batch_size()):
            out += _post_batch(client, url, texts[start:start + _batch_size()], headers)
    except (httpx.TransportError, httpx.HTTPStatusError, KeyError, ValueError, TypeError):
        return None
    finally:
        if owned:
            client.close()
    if len({len(v) for v in out}) > 1:
        raise ValueError("các vector có số chiều khác nhau")
    return out


def status() -> dict:
    return {"source": source(), "model": model(), "dim": dim()}
