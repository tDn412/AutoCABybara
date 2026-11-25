#!/usr/bin/env python3
"""Run the deterministic review (parser + lint + cross-checks + command risk) over every CR folder and report how often each rule fires.

No LLM and no network. Purpose: find noisy rules by looking at CRs that were actually executed: a rule that blocks most of them
is either catching real documentation defects or crying wolf, and a human has to look at its top examples.
Usage: .venv/bin/python scripts/experimental/rule_stats.py [--root cab-assistant] [--examples 3] [--json out.json]
"""
import argparse
import collections
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from app.compat.bo_bundles import load_bundle  # noqa: E402
from app.mop import crosscheck  # noqa: E402
from app.mop.command_risk import assess_steps  # noqa: E402


def review(folder: Path) -> dict:
    bundle = load_bundle(folder)
    mop = bundle["mop"]
    steps = mop["steps"]
    findings = [("xchk", f.code, f.severity, f.title) for f in crosscheck.analyze(steps, mop["declared_nodes"], bundle["tests"], bundle["guides"])]
    findings += [("risk", r.code, r.severity, r.title) for r in assess_steps(steps)]
    return {"cr": folder.name, "steps": len(steps), "nodes": len({s["node"] for s in steps if not s["node"].startswith("Chung")}),
            "phases": dict(collections.Counter(s["phase"] for s in steps)), "findings": findings}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(ROOT / "cab-assistant"))
    ap.add_argument("--examples", type=int, default=3)
    ap.add_argument("--json")
    args = ap.parse_args()
    reports, failed = [], []
    for folder in sorted(Path(args.root).glob("CR_*")):
        if not folder.is_dir() or folder.name.startswith("CR_CASE_"):
            continue
        try:
            reports.append(review(folder))
        except Exception as error:  # noqa: BLE001 - a CR the parser cannot read is itself a finding
            failed.append((folder.name, f"{type(error).__name__}: {str(error)[:100]}"))
    n = len(reports)
    per_rule = collections.defaultdict(lambda: {"crs": set(), "count": 0, "sev": collections.Counter(), "examples": []})
    for r in reports:
        for kind, code, sev, title in r["findings"]:
            e = per_rule[code]
            e["crs"].add(r["cr"]); e["count"] += 1; e["sev"][sev] += 1
            if len(e["examples"]) < args.examples:
                e["examples"].append(f"{r['cr'][-11:]}: {title[:90]}")
    print(f"{n} CR đọc được, {len(failed)} không đọc được\n")
    print(f"{'rule':30} {'CR bị kích hoạt':>16} {'tổng':>6} {'mức':18}")
    for code, e in sorted(per_rule.items(), key=lambda kv: -len(kv[1]["crs"])):
        print(f"{code:30} {len(e['crs']):>6}/{n:<4} ({100 * len(e['crs']) // max(n, 1):>3}%) {e['count']:>5} {dict(e['sev'])}")
        for ex in e["examples"]:
            print(f"      · {ex}")
    blocking = [r["cr"] for r in reports if any(sev == "ERROR" for _, _, sev, _ in r["findings"])]
    print(f"\nCR có ít nhất một lỗi mức ERROR (sẽ khoá nút Duyệt): {len(blocking)}/{n}")
    print(f"Số phát hiện trung vị mỗi CR: {sorted(len(r['findings']) for r in reports)[n // 2] if n else 0}")
    for name, why in failed:
        print("KHÔNG ĐỌC ĐƯỢC", name, why)
    if args.json:
        Path(args.json).write_text(json.dumps({"reports": reports, "failed": failed}, ensure_ascii=False, indent=1, default=list), encoding="utf-8")


if __name__ == "__main__":
    main()
