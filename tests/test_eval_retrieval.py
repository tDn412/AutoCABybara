import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import eval_retrieval as ev  # noqa: E402


def test_recall_and_mrr_on_hand_built_ranking():
    ranked = ["a", "b", "c", "d", "e", "f"]
    assert ev.recall_at_k(ranked, ["b", "f"], 5) == 0.5
    assert ev.recall_at_k(ranked, ["b", "f"], 10) == 1.0
    assert ev.reciprocal_rank(ranked, ["c"]) == pytest.approx(1 / 3)
    assert ev.reciprocal_rank(ranked, ["zzz"]) == 0.0


def test_evaluate_groups_and_overall():
    rows = [{"id": "1", "query": "q1", "relevant_refs": ["a"], "group": "lexical"},
            {"id": "2", "query": "q2", "relevant_refs": ["x"], "group": "code"}]
    result = ev.evaluate(rows, lambda q, cr, k: ["a", "b"] if q == "q1" else ["b", "c"])
    assert result["lexical"] == {"n": 1, "recall@5": 1.0, "recall@10": 1.0, "mrr": 1.0}
    assert result["code"]["recall@5"] == 0.0 and result["paraphrase"]["n"] == 0 and result["paraphrase"]["mrr"] is None
    assert result["all"]["n"] == 2 and result["all"]["recall@5"] == 0.5


def test_unknown_gold_ref_is_an_error_not_a_miss():
    rows = [{"id": "g1", "relevant_refs": ["QĐ1703:L1-2", "missing-ref"]}]
    with pytest.raises(ev.GoldError, match="g1→missing-ref"):
        ev.check_refs(rows, {"QĐ1703:L1-2"})
    ev.check_refs(rows[:0], set())


def test_empty_and_invalid_fixture(tmp_path):
    empty = tmp_path / "empty.jsonl"
    empty.write_text("\n", encoding="utf-8")
    assert ev.load_gold(empty) == []
    bad = tmp_path / "bad.jsonl"
    bad.write_text(json.dumps({"query": "q", "relevant_refs": ["a"], "group": "other"}) + "\n", encoding="utf-8")
    with pytest.raises(ev.GoldError):
        ev.load_gold(bad)


def test_shipped_fixture_is_well_formed():
    rows = ev.load_gold()
    assert 30 <= len(rows) <= 50
    assert {r["group"] for r in rows} == set(ev.GROUPS)
    assert len({r["id"] for r in rows}) == len(rows)


def test_unknown_methods_are_not_available_yet():
    with pytest.raises(NotImplementedError):
        ev.make_search("hybrid-rerank", None, None)
