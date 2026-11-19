"""Vectors of CR passages, persisted in SQLite, keyed by (content hash, model).

Only prose is embedded (QD 1703, GNOC description, Guide). MOP passages are many CLI lines and node names: their mean vector
is blurry and dominates by count, pushing QD clauses out of the top (measured 2026-10-18), so BM25 handles the MOP part.
"""
from __future__ import annotations

import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from app.connectors import embedding
from app.knowledge.index import passage_hash
from app.storage.sqlite import sqlite_transaction

EMBED_KINDS = {"POLICY", "GNOC", "GUIDE"}
MAX_CHARS = 1200
SCHEMA = """CREATE TABLE IF NOT EXISTS kb_vectors (
    passage_hash TEXT NOT NULL, model TEXT NOT NULL, dim INTEGER NOT NULL, vector BLOB NOT NULL, created_at TEXT NOT NULL,
    PRIMARY KEY (passage_hash, model))"""
_LOCK = threading.Lock()   # a single embedding thread per process: low-RAM machine


def embed_text(p: dict) -> str:
    return (p["title"] + "\n" + p["text"])[:MAX_CHARS]


class VectorStore:
    def __init__(self, path: Path, model: str | None = None):
        self.path, self.model = Path(path), model or embedding.model()
        with sqlite_transaction(self.path) as db:
            db.execute(SCHEMA)

    def get_many(self, hashes: list[str]) -> dict[str, np.ndarray]:
        out: dict[str, np.ndarray] = {}
        with sqlite_transaction(self.path) as db:
            for start in range(0, len(hashes), 500):
                part = hashes[start:start + 500]
                rows = db.execute(f"SELECT passage_hash, vector FROM kb_vectors WHERE model=? AND passage_hash IN ({','.join('?' * len(part))})",
                                  (self.model, *part)).fetchall()
                out.update({r["passage_hash"]: np.frombuffer(r["vector"], dtype="<f4") for r in rows})
        return out

    def put_many(self, items: dict[str, list[float]]) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with sqlite_transaction(self.path) as db:
            for h, vec in items.items():
                arr = np.asarray(vec, dtype="<f4")
                db.execute("INSERT OR REPLACE INTO kb_vectors (passage_hash,model,dim,vector,created_at) VALUES (?,?,?,?,?)",
                           (h, self.model, int(arr.size), arr.tobytes(), now))

    def count(self, hashes: list[str]) -> int:
        return len(self.get_many(hashes))

    def ensure(self, passages: list[dict], *, budget_seconds: float | None = None, batch: int = 16) -> dict:
        """Embed the passages that have no vector yet; stops when time runs out, a re-run resumes where it stopped."""
        wanted = {passage_hash(p): p for p in passages if p["kind"] in EMBED_KINDS}
        if not embedding.enabled():
            return {"ready": 0, "total": len(wanted), "done": False}
        with _LOCK:
            have = set(self.get_many(list(wanted)))
            todo = [h for h in wanted if h not in have]
            started = time.monotonic()
            for start in range(0, len(todo), batch):
                if budget_seconds is not None and time.monotonic() - started >= budget_seconds:
                    break
                chunk = todo[start:start + batch]
                vectors = embedding.embed([embed_text(wanted[h]) for h in chunk])
                if vectors is None:
                    break
                self.put_many(dict(zip(chunk, vectors)))
        ready = self.count(list(wanted))
        return {"ready": ready, "total": len(wanted), "done": ready == len(wanted)}
