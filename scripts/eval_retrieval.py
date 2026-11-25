"""Đo chất lượng tìm kiếm trên bộ câu hỏi có đáp án (tests/fixtures/retrieval_gold.jsonl).

    PYTHONPATH=. .venv/bin/python scripts/eval_retrieval.py [--method bm25] [--json]

Chạy offline: không gọi LLM, DB và artifact đặt trong thư mục tạm nên không ghi vào dữ liệu thật.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.knowledge.index import HybridIndex  # noqa: E402

GOLD = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "retrieval_gold.jsonl"
GROUPS = ("lexical", "paraphrase", "code")
METHODS = ("bm25", "bm25-rerank", "vector", "hybrid", "hybrid-rerank")


class GoldError(ValueError):
    pass


def load_gold(path: Path = GOLD) -> list[dict]:
    rows = []
    for number, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        row = json.loads(line)
        if not (row.get("query") and row.get("relevant_refs") and row.get("group") in GROUPS):
            raise GoldError(f"dòng {number}: thiếu query/relevant_refs hoặc group không hợp lệ")
        rows.append(row)
    return rows


def check_refs(rows: list[dict], known_refs: set[str]) -> None:
    """Ref đáp án không có trong chỉ mục là lỗi dữ liệu, không được tính thành trượt."""
    missing = sorted({(r["id"], ref) for r in rows for ref in r["relevant_refs"] if ref not in known_refs})
    if missing:
        raise GoldError("ref đáp án không có trong chỉ mục: " + "; ".join(f"{i}→{ref}" for i, ref in missing[:10]))


def recall_at_k(ranked: list[str], relevant: list[str], k: int) -> float:
    return len(set(ranked[:k]) & set(relevant)) / len(set(relevant))


def reciprocal_rank(ranked: list[str], relevant: list[str]) -> float:
    for position, ref in enumerate(ranked, 1):
        if ref in relevant:
            return 1.0 / position
    return 0.0


def evaluate(rows: list[dict], search) -> dict:
    """search(query, cr_id, k) -> list[ref]. Trả về số đo theo nhóm và tổng."""
    per_group: dict[str, list[tuple[float, float, float]]] = {g: [] for g in GROUPS}
    for row in rows:
        ranked = search(row["query"], row.get("cr_id"), 10)
        per_group[row["group"]].append((recall_at_k(ranked, row["relevant_refs"], 5), recall_at_k(ranked, row["relevant_refs"], 10),
                                        reciprocal_rank(ranked, row["relevant_refs"])))
    out = {}
    for name, items in {**per_group, "all": [x for v in per_group.values() for x in v]}.items():
        n = len(items)
        out[name] = {"n": n, "recall@5": round(sum(x[0] for x in items) / n, 3) if n else None,
                     "recall@10": round(sum(x[1] for x in items) / n, 3) if n else None, "mrr": round(sum(x[2] for x in items) / n, 3) if n else None}
    return out


def build_index():
    """Chỉ mục chung mọi CR + QĐ 1703, giống chat Tổng quan, trên DB tạm."""
    tmp = tempfile.mkdtemp(prefix="eval_retrieval_")
    for name, rel in {"AUTOCAB_CR_DB": "autocab.db", "AUTOCAB_ADVISOR_DB": "advisor.db", "AUTOCAB_TEST_EVALUATIONS_DB": "test_evaluations.db",
                      "AUTOCAB_ARTIFACT_DIR": "artifacts", "AUTOCAB_CAB_DATA_DIR": "cab"}.items():
        os.environ[name] = str(Path(tmp) / rel)
    from fastapi.testclient import TestClient

    from app.api import cab_common as common
    from app.chat import workspace
    from app.main import app
    client = TestClient(app)
    client.__enter__()
    client.post("/api/sync", headers={"Origin": "http://testserver", "X-CAB-Demo": "1"})   # nạp 13 CR + CR mẫu vào DB tạm
    ws = workspace.Workspace(app.state.cr_repository, common._locator())
    return ws, ws.index()


def make_search(method: str, ws, index):
    if method.endswith("rerank"):
        from app.connectors import rerank
        if not rerank.enabled():
            raise NotImplementedError("AUTOCAB_RERANK_SOURCE đang tắt")
    if method == "bm25-rerank":
        index = HybridIndex(index.passages, None)   # không có vector: tập ứng viên là BM25
    elif method != "bm25" and not isinstance(index, HybridIndex):
        raise NotImplementedError(f"phương pháp {method} cần HybridIndex và embedding bật")
    mode = {"bm25": "fast", "bm25-rerank": "rerank", "vector": "vector", "hybrid": "deep", "hybrid-rerank": "rerank"}[method]

    def search(query: str, cr_id: str | None, k: int) -> list[str]:
        record = ws.resolve(cr_id) if cr_id else None
        n = 40 if record else k
        hits = index.vector_only(query, n) if mode == "vector" else (index.search(query, k=n) if mode == "fast" else index.search(query, k=n, mode=mode))
        if record:
            hits = [h for h in hits if h.get("cr_id") in (None, record["id"])]
        return [h["ref"] for h in hits[:k]]
    return search


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--method", default="bm25", choices=METHODS)
    parser.add_argument("--gold", default=str(GOLD))
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--vector-db", default=str(Path(tempfile.gettempdir()) / "eval_retrieval_vectors.db"),
                        help="DB lưu vector; giữ lại giữa các lần chạy để khỏi nhúng lại")
    args = parser.parse_args()
    rows = load_gold(Path(args.gold))
    if not rows:
        print("Bộ câu hỏi rỗng.")
        return 0
    ws, index = build_index()
    check_refs(rows, {p["ref"] for p in index.passages})
    build_seconds = 0.0
    if args.method not in ("bm25", "bm25-rerank"):
        from app.connectors import embedding
        from app.knowledge.vector_store import VectorStore
        db = Path(args.vector_db)
        t0 = time.monotonic()
        VectorStore(db).ensure(index.passages)
        build_seconds = time.monotonic() - t0
        index = HybridIndex(index.passages, VectorStore(db))
        if not embedding.enabled():
            print("AUTOCAB_EMBEDDING_SOURCE đang tắt")
            return 2
    try:
        search = make_search(args.method, ws, index)
        t1 = time.monotonic()
        result = evaluate(rows, search)
        per_query_ms = (time.monotonic() - t1) / len(rows) * 1000
    except NotImplementedError as error:
        print(error)
        return 2
    if args.json:
        print(json.dumps({"method": args.method, "result": result, "index_seconds": round(build_seconds, 1), "ms_per_query": round(per_query_ms)}, ensure_ascii=False))
    else:
        print(f"phương pháp: {args.method}\n{'nhóm':<12}{'n':>4}{'recall@5':>10}{'recall@10':>11}{'MRR':>8}")
        for name in (*GROUPS, "all"):
            r = result[name]
            print(f"{name:<12}{r['n']:>4}{r['recall@5']!s:>10}{r['recall@10']!s:>11}{r['mrr']!s:>8}")
        print(f"dựng vector: {build_seconds:.1f}s · trung bình {per_query_ms:.0f} ms/câu")
    return 0


if __name__ == "__main__":
    sys.exit(main())
