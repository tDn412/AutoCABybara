"""Lexical (BM25) retrieval over the files of one CR and the QĐ 1703 text, every passage with an exact source ref.

No embedding endpoint is available on the LLM gateway, so retrieval is lexical with Vietnamese accents folded;
the interface (search -> passages with ref) stays the same if embeddings are added later.
"""
from __future__ import annotations

import hashlib
import math
import re
import unicodedata
from collections import Counter, OrderedDict
from pathlib import Path

from app.advisor.policy import POLICY_PATH, tokens
from app.cr.brief import LABELS, parse_sections

STEP_CHUNK = 12
_IPV4 = re.compile(r"(?<![\d.])\d{1,3}(?:\.\d{1,3}){3}(?:/\d{1,2})?(?!\d|\.\d)")
_COMPOUND = re.compile(r"[a-z0-9]+(?:[_.\-][a-z0-9]+)+")


def index_tokens(text: str) -> list[str]:
    """Tách từ cho chỉ mục tìm kiếm, nhận biết định danh kỹ thuật.

    Địa chỉ IPv4 (kèm /độ dài) là một từ, và dạng không có /độ dài cũng là một từ để khớp kiểu `10.60.170.0 24`; không chẻ thành số rời.
    Tên ghép (vrf_app_bss_t5_pri, hni-acc-ring01, hlc9106.it.c3172.csw01) vừa giữ nguyên cả tên vừa chẻ từng mảnh.
    Phần còn lại giống `app.advisor.policy.tokens` (bỏ dấu tiếng Việt, chữ-số từ 2 ký tự).
    """
    text = unicodedata.normalize("NFD", str(text).lower()).replace("đ", "d")
    text = "".join(c for c in text if unicodedata.category(c) != "Mn")
    out: list[str] = []
    for ip in _IPV4.findall(text):
        out.append(ip)
        if "/" in ip:
            out.append(ip.split("/")[0])
    text = _IPV4.sub(" ", text)
    out += [m for m in _COMPOUND.findall(text)]
    out += re.findall(r"[a-z0-9]{2,}", text)
    return out

_CACHE: "OrderedDict[tuple, Index]" = OrderedDict()


class Index:
    def __init__(self, passages: list[dict]):
        self.passages = passages
        self.counts = [Counter(index_tokens(p["title"] + " " + p["text"])) for p in passages]
        self.df = Counter(t for c in self.counts for t in c)
        self.avg = sum(sum(c.values()) for c in self.counts) / max(1, len(self.counts))

    def search(self, query: str, k: int = 6, kinds: set[str] | None = None) -> list[dict]:
        terms = set(index_tokens(query))
        n = len(self.passages)
        ranked = []
        for passage, count in zip(self.passages, self.counts):
            if kinds and passage["kind"] not in kinds:
                continue
            length = sum(count.values()) or 1
            score = sum(math.log(1 + (n - self.df[t] + .5) / (self.df[t] + .5)) * count[t] * 2.2 / (count[t] + 1.2 * (.25 + .75 * length / self.avg))
                        for t in terms if count[t])
            if score:
                ranked.append((score, passage))
        ranked.sort(key=lambda item: item[0], reverse=True)
        return [{**p, "score": round(s, 2)} for s, p in ranked[:k]]


def policy_passages(path: Path = POLICY_PATH) -> list[dict]:
    if not path.is_file():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()
    out, heading, start, buffer = [], "", 1, []
    for number, line in enumerate(lines, 1):
        if (line.startswith("#") or len("\n".join(buffer)) > 1200) and any(s.strip() for s in buffer):
            out.append({"kind": "POLICY", "ref": f"QĐ1703:L{start}-{number - 1}", "title": heading or "QĐ 1703", "text": "\n".join(buffer)})
            buffer, start = [], number
        if line.startswith("#"):
            heading = line.lstrip("# ").strip()
        buffer.append(line)
    if buffer:
        out.append({"kind": "POLICY", "ref": f"QĐ1703:L{start}-{len(lines)}", "title": heading, "text": "\n".join(buffer)})
    return out


def cr_passages(ctx: dict) -> list[dict]:
    out = []
    gnoc = ctx["gnoc"]
    facts = {"Tên CR": gnoc.get("title"), "Trạng thái": gnoc.get("status"), "Bắt đầu": gnoc.get("start_at"), "Kết thúc": gnoc.get("end_at"),
             "Mức ảnh hưởng": gnoc.get("impact"), "Ảnh hưởng dịch vụ": gnoc.get("service_impact"), "Người tạo": gnoc.get("creator"),
             "Người thực hiện": gnoc.get("executor"), "Người CAB": gnoc.get("cab_user"), "Quy trình": gnoc.get("process"),
             "Đầu việc": gnoc.get("task"), "CR liên quan": gnoc.get("related_cr")}
    out.append({"kind": "GNOC", "ref": "GNOC:thông tin CR", "title": "Thông tin CR trên GNOC",
                "text": "\n".join(f"{k}: {v}" for k, v in facts.items() if v)})
    for key, lines in parse_sections(gnoc.get("description", "")).items():
        if lines:
            out.append({"kind": "GNOC", "ref": f"GNOC:mô tả/{key}", "title": "Mô tả CR · " + LABELS[key], "text": "\n".join(lines)})
    if gnoc.get("nodes"):
        out.append({"kind": "GNOC", "ref": "GNOC:node tác động", "title": "Node tác động trên GNOC",
                    "text": "\n".join(f"{n['name']} {n.get('ip', '')}" for n in gnoc["nodes"][:200])})
    for unit in ctx["units"]:
        steps = [s for s in unit["steps"] if s.get("command") or s.get("expected")]
        for i in range(0, len(steps), STEP_CHUNK):
            part = steps[i:i + STEP_CHUNK]
            out.append({"kind": "MOP", "ref": f"MOP:{part[0].get('source')}", "title": f"MOP · {unit['scenario_name']} · {unit['name']}",
                        "text": "\n".join(f"[{s.get('source')}] {s.get('phase')} | {s.get('node') or '-'} | {s.get('command') or ''}"
                                          + (f" => {str(s.get('expected'))[:200]}" if s.get("expected") else "") for s in part)})
    for guide in ctx["guides"]:
        for label, value in guide["fields"].items():
            out.append({"kind": "GUIDE", "ref": f"GUIDE:{label}", "title": f"Guide · {label}", "text": value[:3000]})
    return out


def for_cr(ctx: dict) -> Index:
    key = (ctx["cr_id"], ctx["source_revision"], POLICY_PATH.stat().st_mtime_ns if POLICY_PATH.is_file() else 0)
    if key not in _CACHE:
        _CACHE[key] = Index(cr_passages(ctx) + policy_passages())
        while len(_CACHE) > 8:
            _CACHE.popitem(last=False)
    _CACHE.move_to_end(key)
    return _CACHE[key]


def passage_hash(p: dict) -> str:
    """Khoá nội dung của một đoạn; đổi chữ hoặc ref thì vector cũ không còn dùng được."""
    return hashlib.sha256(f"{p['kind']}|{p['ref']}|{p['title']}|{p['text']}".encode()).hexdigest()


class HybridIndex(Index):
    """BM25 + tìm theo nghĩa. mode="fast" giống hệt Index; mode="deep" gộp BM25 và cosine bằng RRF;
    mode="rerank" lấy RERANK_POOL đoạn đầu của "deep" (hoặc BM25 nếu thiếu vector) rồi xếp lại bằng cross-encoder.

    Đoạn chưa có vector (vd đoạn MOP) vẫn vào qua nhánh BM25. Thiếu store, embedding tắt hoặc lỗi thì lùi về fast.
    """
    RRF_K = 60
    POOL = 50
    RERANK_POOL = 30

    def __init__(self, passages: list[dict], store=None):
        super().__init__(passages)
        self.store = store
        self._matrix = None   # (hash -> hàng) nạp lười, chỉ gồm đoạn đã có vector

    def _vectors(self):
        import numpy as np
        if self._matrix is None:
            hashes = [passage_hash(p) for p in self.passages]
            got = self.store.get_many(hashes)
            rows = [i for i, h in enumerate(hashes) if h in got]
            mat = np.vstack([got[hashes[i]] for i in rows]) if rows else np.zeros((0, 1), dtype="<f4")
            norms = np.linalg.norm(mat, axis=1, keepdims=True)
            self._matrix = (rows, mat / np.where(norms == 0, 1, norms))
        return self._matrix

    def _vector_rank(self, query: str, kinds) -> list[int] | None:
        import numpy as np
        from app.connectors import embedding
        vec = embedding.embed([query]) if self.store is not None else None
        if not vec:
            return None
        rows, mat = self._vectors()
        if not rows or mat.shape[1] != len(vec[0]):
            return None
        q = np.asarray(vec[0], dtype="float32")
        q = q / (np.linalg.norm(q) or 1.0)
        scores = mat @ q
        order = [rows[i] for i in np.argsort(-scores)]
        return [i for i in order if not kinds or self.passages[i]["kind"] in kinds][:self.POOL]

    def search(self, query: str, k: int = 6, kinds: set[str] | None = None, mode: str = "fast") -> list[dict]:
        if mode == "rerank" and query.strip():
            return self._rerank(query, k, kinds)
        if mode != "deep" or not query.strip():
            return super().search(query, k=k, kinds=kinds)
        vector = self._vector_rank(query, kinds)
        if vector is None:
            return super().search(query, k=k, kinds=kinds)
        bm25 = super().search(query, k=self.POOL, kinds=kinds)
        position = {(p["ref"], p["title"]): i for i, p in enumerate(self.passages)}
        fused: dict[int, float] = {}
        seen: dict[int, set[str]] = {}
        for rank, hit in enumerate(bm25, 1):
            i = position[(hit["ref"], hit["title"])]
            fused[i] = fused.get(i, 0.0) + 1 / (self.RRF_K + rank)
            seen.setdefault(i, set()).add("bm25")
        for rank, i in enumerate(vector, 1):
            fused[i] = fused.get(i, 0.0) + 1 / (self.RRF_K + rank)
            seen.setdefault(i, set()).add("vector")
        top = sorted(fused, key=lambda i: fused[i], reverse=True)[:k]
        return [{**self.passages[i], "score": round(fused[i], 4), "method": "both" if len(seen[i]) == 2 else next(iter(seen[i]))} for i in top]

    def _rerank(self, query: str, k: int, kinds) -> list[dict]:
        from app.connectors import rerank
        pool = self.search(query, k=self.RERANK_POOL, kinds=kinds, mode="deep")
        got = rerank.scores(query, [f"{p['title']}\n{p['text']}" for p in pool]) if rerank.enabled() else None
        if not got:
            return pool[:k]
        order = sorted(range(len(pool)), key=lambda i: got[i], reverse=True)[:k]
        return [{**pool[i], "score": round(got[i], 4), "method": "rerank"} for i in order]

    def vector_only(self, query: str, k: int = 6) -> list[dict]:
        """Chỉ nhánh vector (để đo riêng); không có vector thì trả rỗng."""
        rank = self._vector_rank(query, None) or []
        return [{**self.passages[i], "method": "vector"} for i in rank[:k]]
