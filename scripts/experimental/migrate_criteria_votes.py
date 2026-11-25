"""Chép phiếu cũ (criteria_votes) sang kb_applicability. Chạy: PYTHONPATH=. .venv/bin/python scripts/migrate_criteria_votes.py [đường dẫn autocab.db]"""
import sys
from pathlib import Path

from app.kb.feedback import KBStore

path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[2] / "data" / "autocab.db"
print(f"đã chép {KBStore(path).migrate_old_votes()} phiếu từ {path}")
