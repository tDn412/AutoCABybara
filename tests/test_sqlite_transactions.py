"""Verify connection closure and transaction behavior for both stores."""
import sqlite3

import pytest

from app.advisor.store import AdvisorStore
from app.cr.repository import CRRepository


@pytest.fixture(params=[AdvisorStore, CRRepository])
def store(request, tmp_path):
    return request.param(tmp_path / "business.db")


def test_commits_and_closes_connection(store):
    with store._connect() as db:
        db.execute("CREATE TABLE transaction_probe(value TEXT)")
        db.execute("INSERT INTO transaction_probe VALUES (?)", ("committed",))
    with pytest.raises(sqlite3.ProgrammingError, match="closed"):
        db.execute("SELECT 1")
    with store._connect() as reader:
        assert reader.execute("SELECT value FROM transaction_probe").fetchone()[0] == "committed"
        assert reader.execute("PRAGMA foreign_keys").fetchone()[0] == 1


def test_rolls_back_and_closes_connection(store):
    with store._connect() as db:
        db.execute("CREATE TABLE transaction_probe(value TEXT)")
    with pytest.raises(RuntimeError, match="abort"):
        with store._connect() as db:
            db.execute("INSERT INTO transaction_probe VALUES (?)", ("rolled back",))
            raise RuntimeError("abort")
    with pytest.raises(sqlite3.ProgrammingError, match="closed"):
        db.execute("SELECT 1")
    with store._connect() as reader:
        assert reader.execute("SELECT COUNT(*) FROM transaction_probe").fetchone()[0] == 0
