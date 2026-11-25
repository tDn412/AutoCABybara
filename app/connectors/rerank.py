"""Reranker (cross-encoder BGE-reranker-v2-m3 trên gateway LLM).

`AUTOCAB_RERANK_SOURCE`: `off` (mặc định), `gateway` (endpoint `/v1/rerank` của gateway LLM, cùng khoá) hoặc `mock`
(điểm = số từ chung giữa câu hỏi và đoạn, dùng cho test). Lỗi mạng trả về None để nơi gọi giữ thứ tự cũ.
"""
from __future__ import annotations

import os

import httpx

from app.advisor.policy import tokens

MAX_CHARS = 2000  # mỗi đoạn gửi đi; reranker cắt ở 512-8192 token tuỳ cấu hình


def source() -> str:
    value = os.getenv("AUTOCAB_RERANK_SOURCE", "off").strip().lower()
    return value if value in ("gateway", "mock") else "off"


def enabled() -> bool:
    return source() != "off"


def model() -> str:
    return os.getenv("AUTOCAB_RERANK_MODEL", "BAAI/bge-reranker-v2-m3")


def scores(query: str, documents: list[str], *, client: httpx.Client | None = None) -> list[float] | None:
    """Điểm liên quan của từng đoạn với câu hỏi, cùng thứ tự; None khi tắt hoặc lỗi."""
    if not documents:
        return []
    if source() == "off":
        return None
    if source() == "mock":
        q = set(tokens(query))
        return [float(len(q & set(tokens(d)))) for d in documents]
    from app.llm import gateway
    s = gateway.settings()
    owned = client is None
    client = client or httpx.Client()
    try:
        response = client.post(s.url("rerank"), headers=s.headers, timeout=60,
                               json={"model": model(), "query": query, "documents": [d[:MAX_CHARS] for d in documents]})
        response.raise_for_status()
        out = [0.0] * len(documents)
        for item in response.json()["results"]:
            out[int(item["index"])] = float(item["relevance_score"])
        return out
    except (httpx.TransportError, httpx.HTTPStatusError, KeyError, ValueError, TypeError, IndexError):
        return None
    finally:
        if owned:
            client.close()
