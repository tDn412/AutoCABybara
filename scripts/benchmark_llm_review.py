#!/usr/bin/env python3
"""Benchmark three ways of letting the LLM read a CR folder against a reference opinion.

strategies: global (whole text once), blocks (per block, then one global read), agent (iterative reading with lookups).
Usage: .venv/bin/python scripts/benchmark_llm_review.py [--runs 2] [--strategies global,blocks,agent] CR_FOLDER_NAME...
Raw results go to data/benchmarks/<timestamp>.json. Costs real LLM calls.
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
from app.advisor import opinion_experiments as experiments  # noqa: E402


def run(strategy, folder):
    started = time.time()
    if strategy == "global":
        result = d.ask(d.render_sources(folder)); result.update(strategy="global", calls=1)
    elif strategy == "blocks":
        result = experiments.ask_blocks_then_global(folder)
    elif strategy in ("structured", "thorough", "fast"):
        result = d.ask_preset(folder, strategy)
    else:
        result = experiments.ask_agent(folder)
    result["seconds"] = round(time.time() - started, 1)
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("crs", nargs="+"); ap.add_argument("--runs", type=int, default=2)
    ap.add_argument("--strategies", default="global,blocks,agent,structured"); ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    jobs = [(cr, st, i) for cr in args.crs for st in args.strategies.split(",") for i in range(args.runs)]
    def work(job):
        cr, st, i = job
        return {"cr": cr, "strategy": st, "run": i, **run(st, ROOT.parent / "cab-assistant" / cr)}
    with ThreadPoolExecutor(args.workers) as pool:
        results = list(pool.map(work, jobs))
    out = ROOT / "data" / "benchmarks"; out.mkdir(parents=True, exist_ok=True)
    path = out / (datetime.now().strftime("%Y%m%d-%H%M%S") + ".json")
    path.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    print("raw:", path)
    for cr in args.crs:
        ref = json.loads((ROOT / "tests" / "fixtures" / "reference_opinions" / f"{cr}.json").read_text(encoding="utf-8"))
        print(f"\n== {cr}  (tham chiếu: {ref['decision']}, {len(ref['issues'])} vấn đề)")
        print(f"{'strategy':8} {'run':3} {'dec':8} {'cover':6} {'FP':3} {'extra':5} {'drop':4} {'calls':5} {'tok':7} {'sec':5}")
        for r in [x for x in results if x["cr"] == cr]:
            c = d.compare(ref, r)
            if not c["comparable"]:
                print(f"{r['strategy']:8} {r['run']:3} FAILED   {c['reason']}"); continue
            print(f"{r['strategy']:8} {r['run']:3} {r['opinion']['decision']:8} {c['coverage']:6} {len(c['false_positives']):3} {len(c['llm_extra_issues']):5} "
                  f"{r['opinion']['dropped_unverified_issues']:4} {r.get('calls',1):5} {r.get('tokens',0):7} {r['seconds']:5}  missed={c['issues_missed']}")


if __name__ == "__main__":
    main()
