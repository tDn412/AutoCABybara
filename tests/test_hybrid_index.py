import pytest

from app.connectors import embedding
from app.knowledge.index import HybridIndex, Index, passage_hash
from app.knowledge.vector_store import VectorStore


def P(kind, ref, text, title="t"):
    return {"kind": kind, "ref": ref, "title": title, "text": text}


PASSAGES = [P("POLICY", "A", "quy tắc một node không làm đồng thời"), P("POLICY", "B", "thời gian rollback tối đa"),
            P("GNOC", "C", "node HLC9106SVI04 cặp dự phòng"), P("MOP", "D", "show ip route vrf ABC")]


@pytest.fixture(autouse=True)
def mock_source(monkeypatch):
    monkeypatch.setenv("AUTOCAB_EMBEDDING_SOURCE", "mock")


def hybrid(tmp_path, passages=PASSAGES):
    store = VectorStore(tmp_path / "v.db")
    store.ensure(passages)
    return HybridIndex(passages, store)


def test_fast_is_identical_to_plain_index(tmp_path):
    h = hybrid(tmp_path)
    for q in ["quy tắc node", "rollback", "vrf ABC", ""]:
        assert h.search(q, k=3) == Index(PASSAGES).search(q, k=3)


def test_deep_fuses_both_branches_and_marks_method(tmp_path):
    h = hybrid(tmp_path)
    hits = h.search("rollback tối đa", k=4, mode="deep")
    assert hits[0]["ref"] == "B" and hits[0]["method"] == "both"
    assert all({"ref", "title", "text", "kind", "score", "method"} <= set(x) for x in hits)


def test_passage_without_vector_still_comes_from_bm25(tmp_path):
    hits = hybrid(tmp_path).search("show ip route vrf ABC", k=4, mode="deep")
    mop = [x for x in hits if x["ref"] == "D"]
    assert mop and mop[0]["method"] == "bm25"


def test_kinds_filter_applies_in_deep(tmp_path):
    hits = hybrid(tmp_path).search("node", k=10, mode="deep", kinds={"GNOC"})
    assert hits and {x["kind"] for x in hits} == {"GNOC"}


def test_empty_store_falls_back_to_fast(tmp_path):
    h = HybridIndex(PASSAGES, VectorStore(tmp_path / "v.db"))
    assert h.search("rollback", k=3, mode="deep") == Index(PASSAGES).search("rollback", k=3)


def test_embedding_off_or_no_store_falls_back(tmp_path, monkeypatch):
    h = hybrid(tmp_path)
    monkeypatch.setenv("AUTOCAB_EMBEDDING_SOURCE", "off")
    assert h.search("rollback", k=3, mode="deep") == Index(PASSAGES).search("rollback", k=3)
    assert HybridIndex(PASSAGES).search("rollback", k=3, mode="deep") == Index(PASSAGES).search("rollback", k=3)


def test_k_larger_than_passages_and_empty_query(tmp_path):
    h = hybrid(tmp_path)
    assert len(h.search("node", k=100, mode="deep")) <= len(PASSAGES)
    assert h.search("   ", k=3, mode="deep") == []
