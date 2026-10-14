#!/usr/bin/env python3
"""Run configurations of the structured LLM review on the mutation cases and score them.

Detection: an injected defect is detected when some issue (rule or LLM) contains every term of one of its anchor groups.
Specificity: MAJOR+ issues on the clean base (should be ~0) and novel MAJOR+ issues on mutants (not an anchor hit, not already raised on the base).
Usage: .venv/bin/python scripts/benchmark_mutations.py [--repeats 2] [--configs fast,accurate,verify] [--cases M01,M02,...]
"""
import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.advisor import decision_opinion as d  # noqa: E402

CASES = ROOT / "data" / "benchmarks" / "cases"
CONFIGS = {
    "fast": dict(runs=2),
    "accurate": dict(runs=3, accurate=True),
    "standard": dict(runs=2, accurate=True, verifiers=1),
    "verify": dict(runs=3, accurate=True, verifiers=2),     # = the "thorough" preset
}


def text(issue):
    return d._norm(" ".join([issue["title"], issue["detail"], issue["evidence"]]))


def hit(issue, anchors):
    t = text(issue)
    return any(all(d._norm(k) in t for k in group) for group in anchors)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repeats", type=int, default=2)
    ap.add_argument("--configs", default="fast,accurate,verify")
    ap.add_argument("--cases", default="")
    ap.add_argument("--workers", type=int, default=3)
    args = ap.parse_args()
    truth = json.loads((CASES / "truth.json").read_text(encoding="utf-8"))
    chosen = [c for c in truth if not args.cases or c in {f"CR_BM_{x}" for x in args.cases.split(",")} or c == "CR_BM_BASE"]
    jobs = [(cfg, cr, i) for cfg in args.configs.split(",") for cr in chosen for i in range(args.repeats)]

    def work(job):
        cfg, cr, i = job
        started = time.time()
        res = d.ask_structured(CASES / cr, **CONFIGS[cfg])
        res.update(cfg=cfg, cr=cr, rep=i, seconds=round(time.time() - started, 1))
        return res

    with ThreadPoolExecutor(args.workers) as pool:
        results = list(pool.map(work, jobs))
    path = ROOT / "data" / "benchmarks" / ("mut-" + datetime.now().strftime("%Y%m%d-%H%M%S") + ".json")
    path.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    print("raw:", path)
    report(results, truth)


def report(results, truth):
    print(f"{'config':9} {'detect':>12} {'detect(conf)':>12} {'base MAJOR+':>11} {'novel MAJOR+/mut':>16} {'sec':>5} {'tokens':>8}  missed")
    for cfg in dict.fromkeys(r["cfg"] for r in results):
        rr = [r for r in results if r["cfg"] == cfg and r["status"] == "COMPLETE"]
        base = [i for r in rr if r["cr"] == "CR_BM_BASE" for i in r["opinion"]["issues"]]
        base_major = sum(1 for i in base if i["severity"] in ("BLOCKING", "MAJOR") and (i["source"].startswith("rule") or i.get("confirmed", True)))
        nbase = max(1, sum(1 for r in rr if r["cr"] == "CR_BM_BASE"))
        det_any = det_conf = total = novel = 0
        missed = {}
        for r in rr:
            t = truth[r["cr"]]
            if t["defect"] is None:
                continue
            total += 1
            issues = r["opinion"]["issues"]
            anchored = [i for i in issues if hit(i, t["anchors"])]
            det_any += bool(anchored)
            det_conf += any(i["source"].startswith("rule") or i.get("confirmed", True) for i in anchored)
            if not anchored:
                missed[t["defect"]] = missed.get(t["defect"], 0) + 1
            for i in issues:
                if i in anchored or i["severity"] not in ("BLOCKING", "MAJOR") or not (i["source"].startswith("rule") or i.get("confirmed", True)):
                    continue
                if not any(d._jaccard(i["title"], b["title"]) >= 0.5 for b in base):
                    novel += 1
        sec = sum(r["seconds"] for r in rr) / max(1, len(rr))
        tok = sum(r.get("tokens", 0) for r in rr) / max(1, len(rr))
        print(f"{cfg:9} {det_any:>5}/{total:<5} {det_conf:>6}/{total:<5} {base_major / nbase:>11.1f} {novel / max(1, total):>16.2f} {sec:>5.0f} {tok:>8.0f}  {missed}")


if __name__ == "__main__":
    main()
