import threading

import numpy as np
import pytest

from app.connectors import embedding
from app.knowledge.index import passage_hash
from app.knowledge.vector_store import EMBED_KINDS, VectorStore, embed_text


def P(kind, ref, text, title="t"):
    return {"kind": kind, "ref": ref, "title": title, "text": text}


@pytest.fixture(autouse=True)
def mock_source(monkeypatch):
    monkeypatch.setenv("AUTOCAB_EMBEDDING_SOURCE", "mock")


def test_passage_hash_is_pure_and_changes_with_text():
    a = P("POLICY", "r", "x")
    assert passage_hash(a) == passage_hash(dict(a)) and passage_hash(a) != passage_hash(P("POLICY", "r", "y"))


def test_roundtrip_vector_is_float32_exact(tmp_path):
    store = VectorStore(tmp_path / "v.db")
    store.put_many({"h1": [0.5, -1.25, 3.0]})
    got = store.get_many(["h1", "missing"])
    assert list(got) == ["h1"] and got["h1"].dtype == np.dtype("<f4") and got["h1"].tolist() == [0.5, -1.25, 3.0]


def test_only_prose_kinds_are_embedded_and_reused(tmp_path, monkeypatch):
    store = VectorStore(tmp_path / "v.db")
    passages = [P("POLICY", "a", "điều khoản"), P("GNOC", "b", "mô tả"), P("GUIDE", "c", "guide"), P("MOP", "d", "show ip route")]
    calls = []
    real = embedding.embed
    monkeypatch.setattr(embedding, "embed", lambda texts, **k: calls.append(len(texts)) or real(texts))
    assert store.ensure(passages) == {"ready": 3, "total": 3, "done": True}
    assert store.ensure(passages)["done"] and sum(calls) == 3   # lần hai không nhúng lại
    assert EMBED_KINDS == {"POLICY", "GNOC", "GUIDE"}


def test_changed_text_is_embedded_again(tmp_path, monkeypatch):
    store = VectorStore(tmp_path / "v.db")
    store.ensure([P("POLICY", "a", "cũ")])
    seen = []
    real = embedding.embed
    monkeypatch.setattr(embedding, "embed", lambda texts, **k: seen.extend(texts) or real(texts))
    store.ensure([P("POLICY", "a", "mới")])
    assert len(seen) == 1 and "mới" in seen[0]


def test_budget_stops_and_next_call_continues(tmp_path):
    store = VectorStore(tmp_path / "v.db")
    passages = [P("POLICY", f"r{i}", f"nội dung {i}") for i in range(5)]
    first = store.ensure(passages, budget_seconds=0, batch=2)
    assert first["done"] is False and first["ready"] == 0
    assert store.ensure(passages, batch=2)["done"]


def test_off_source_does_nothing_and_text_is_capped(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTOCAB_EMBEDDING_SOURCE", "off")
    store = VectorStore(tmp_path / "v.db", model="m")
    assert store.ensure([P("POLICY", "a", "x")]) == {"ready": 0, "total": 1, "done": False}
    assert len(embed_text(P("POLICY", "a", "x" * 5000))) == 1200


def test_two_parallel_ensures_do_not_duplicate_work(tmp_path, monkeypatch):
    store = VectorStore(tmp_path / "v.db")
    passages = [P("POLICY", f"r{i}", f"nội dung {i}") for i in range(6)]
    seen = []
    real = embedding.embed
    monkeypatch.setattr(embedding, "embed", lambda texts, **k: seen.extend(texts) or real(texts))
    threads = [threading.Thread(target=store.ensure, args=(passages,)) for _ in range(2)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert len(seen) == 6
