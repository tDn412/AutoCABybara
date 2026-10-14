#!/usr/bin/env python3
"""Compare the machine recommendation with BO decisions already recorded, and summarise AI-finding feedback.
Usage: .venv/bin/python scripts/shadow_report.py [--cr-db data/autocab.db] [--advisor-db data/advisor.db]
"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.advisor.shadow import report  # noqa: E402
from app.advisor.store import AdvisorStore  # noqa: E402
from app.cr.repository import CRRepository  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cr-db", default=str(ROOT / "data" / "autocab.db"))
    ap.add_argument("--advisor-db", default=str(ROOT / "data" / "advisor.db"))
    a = ap.parse_args()
    r = report(CRRepository(Path(a.cr_db)), AdvisorStore(Path(a.advisor_db)))
    print(f"CR có cả quyết định BO và kết quả máy: {r['compared']}")
    if r["compared"]:
        print(f"Đồng thuận (máy chặn ⇔ BO không duyệt): {100 * r['agreement']:.0f}%")
        print(f"Máy chặn nhưng BO duyệt (cảnh báo giả?): {r['machine_reject_bo_approve']}   Máy không chặn nhưng BO không duyệt (bỏ sót?): {r['machine_clear_bo_reject']}")
        for row in r["rows"]:
            print(f"  {row['cr_id']:36} máy={row['machine']:10} BO={row['bo']:8} {'✓' if row['agree'] else '✕'} {','.join(row['bo_reasons'])}")
    print("Nhãn Đúng/Sai trên nhận định AI:", r["ai_feedback"] or "chưa có")


if __name__ == "__main__":
    main()
