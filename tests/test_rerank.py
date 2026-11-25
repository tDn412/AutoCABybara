import httpx

from app.connectors import embedding, rerank
from app.knowledge.index import HybridIndex
from app.llm import gateway

PASSAGES = [
    {"kind": "mop", "ref": "A", "title": "Kiểm tra", "text": "show ip route trước tác động", "cr_id": None},
    {"kind": "mop", "ref": "B", "title": "Hoàn tác", "text": "rollback xoá route vừa thêm", "cr_id": None},
    {"kind": "mop", "ref": "C", "title": "Ghi cấu hình", "text": "copy running-config startup-config route", "cr_id": None},
]


def test_settings_url_keeps_v1_once(monkeypatch):
    s = gateway.Settings(base_url="https://gw.test/v1", model="m", api_key="k")
    assert s.url("rerank") == "https://gw.test/v1/rerank"
    assert gateway.Settings(base_url="https://gw.test", model="m", api_key="k").url("embeddings") == "https://gw.test/v1/embeddings"
    assert s.chat_url == "https://gw.test/v1/chat/completions"


def test_rerank_off_returns_none(monkeypatch):
    monkeypatch.delenv("AUTOCAB_RERANK_SOURCE", raising=False)
    assert rerank.scores("q", ["a"]) is None
    assert rerank.scores("q", []) == []


def test_rerank_gateway_maps_scores_by_index(monkeypatch):
    monkeypatch.setenv("AUTOCAB_RERANK_SOURCE", "gateway")
    monkeypatch.setattr(gateway, "settings", lambda: gateway.Settings("https://gw.test/v1", "m", "k"))
    seen = {}

    def handler(request):
        seen["url"], seen["auth"] = str(request.url), request.headers.get("authorization")
        return httpx.Response(200, json={"results": [{"index": 1, "relevance_score": 0.9}, {"index": 0, "relevance_score": 0.1}]})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        assert rerank.scores("rollback", ["x", "y"], client=client) == [0.1, 0.9]
    assert seen == {"url": "https://gw.test/v1/rerank", "auth": "Bearer k"}


def test_rerank_gateway_error_returns_none(monkeypatch):
    monkeypatch.setenv("AUTOCAB_RERANK_SOURCE", "gateway")
    monkeypatch.setattr(gateway, "settings", lambda: gateway.Settings("https://gw.test/v1", "m", "k"))
    with httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(500))) as client:
        assert rerank.scores("q", ["a"], client=client) is None


def test_embedding_gateway_source_uses_llm_key(monkeypatch):
    monkeypatch.setenv("AUTOCAB_EMBEDDING_SOURCE", "gateway")
    monkeypatch.delenv("AUTOCAB_EMBEDDING_MODEL", raising=False)
    monkeypatch.setattr(gateway, "settings", lambda: gateway.Settings("https://gw.test/v1", "m", "k"))
    seen = {}

    def handler(request):
        seen["url"], seen["auth"] = str(request.url), request.headers.get("authorization")
        return httpx.Response(200, json={"data": [{"index": 0, "embedding": [1.0, 0.0]}]})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        assert embedding.embed(["a"], client=client) == [[1.0, 0.0]]
    assert seen == {"url": "https://gw.test/v1/embeddings", "auth": "Bearer k"}
    assert embedding.model() == "BAAI/bge-m3"


def test_hybrid_rerank_mode_reorders_bm25_pool(monkeypatch):
    monkeypatch.setenv("AUTOCAB_RERANK_SOURCE", "mock")
    hits = HybridIndex(PASSAGES, None).search("rollback xoá route", k=2, mode="rerank")
    assert hits[0]["ref"] == "B" and hits[0]["method"] == "rerank"


def test_hybrid_rerank_mode_off_keeps_order(monkeypatch):
    monkeypatch.delenv("AUTOCAB_RERANK_SOURCE", raising=False)
    index = HybridIndex(PASSAGES, None)
    assert [h["ref"] for h in index.search("route", k=3, mode="rerank")] == [h["ref"] for h in index.search("route", k=3)]
