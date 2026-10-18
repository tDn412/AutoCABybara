#!/usr/bin/env python3
"""Compare the machine recommendation with BO decisions already recorded, and summarise AI-finding feedback.
Usage: .venv/bin/python scripts/shadow_report.py [--cr-db data/autocab.db] [--advisor-db data/advisor.db]
"""
import argparse
import json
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
    ap.add_argument("--json", action="store_true", help="print the full report as JSON")
    a = ap.parse_args()
    r = report(CRRepository(Path(a.cr_db)), AdvisorStore(Path(a.advisor_db)))
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
        return
    print(f"Quyết định BO (mới nhất mỗi CR): {r['decisions']}   có kết quả máy để so: {r['compared']}"
          + (f" (độ phủ {100 * r['coverage']:.0f}%)" if r["coverage"] is not None else ""))
    if r["compared"]:
        print(f"Đồng thuận (máy chặn ⇔ BO không duyệt): {100 * r['agreement']:.0f}%   kết quả máy đã cũ lúc quyết định: {r['stale_at_decision']}")
        print(f"Máy chặn nhưng BO duyệt (cảnh báo giả?): {r['machine_reject_bo_approve']}   Máy không chặn nhưng BO không duyệt (bỏ sót?): {r['machine_clear_bo_reject']}")
        for row in r["rows"]:
            print(f"  {row['cr_id']:36} máy={row['machine']:10} BO={row['bo']:8} {'✓' if row['agree'] else '✕'}{' (cũ)' if row['stale_machine_result'] else ''} {','.join(row['bo_reasons'])}")
    if r["not_compared_cr_ids"]:
        print("Quyết định chưa có kết quả máy:", ", ".join(r["not_compared_cr_ids"]))
    print("Nhãn Đúng/Sai trên nhận định AI:", r["ai_feedback"] or "chưa có")
    for code, counts in r["ai_feedback_by_category"].items():
        print(f"  {code:28} đúng={counts.get('TRUE', 0)} sai={counts.get('FALSE', 0)} precision={counts['precision']}")
    v = r["criteria_votes"]
    print(f"Phiếu tiêu chí: {v['votes']} phiếu trên {v['crs']} CR, {v['criteria']} tiêu chí")

if __name__ == "__main__":
    main()
