#!/usr/bin/env python3
"""Where do the tokens of the per-task AI review go, and which savings keep recall?

Runs the task review (capabilities/scenario_review) on the mutation cases of data/benchmarks/cases with several
variants and reports, per variant: prompt / completion / cached tokens per call, seconds per call, and recall of
the injected defects (same scoring as benchmark_layers.py). Variants:
  base     the request as sent today
  compact  repeated "expected" texts written once (legend) instead of on every step, guide text without blank lines
  low      base request with reasoning_effort=low (reasoning models, e.g. gpt-oss)
  both     compact + low
Usage: .venv/bin/python scripts/measure_tokens.py [--variants base,compact,low,both] [--repeats 1]
Raw results go to data/benchmarks/tokens-<timestamp>.json. Costs real LLM calls.
"""
import argparse
import json
import re
import sys
import tempfile
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
import benchmark_layers as b  # noqa: E402
from app.capabilities import scenario_review as sr  # noqa: E402
from app.llm import gateway  # noqa: E402

LEGEND_MIN = 3  # an expected text seen on this many steps goes to the legend


def compact(request: dict) -> dict:
    """Same facts, fewer tokens: the step format keeps ref, phase, node and command; a repeated expected text is
    replaced by a short key (E1, E2...) defined once in EXPECTED."""
    rows = [line.split(" | ", 4) for line in request["steps"]]
    counts = Counter(r[4] for r in rows if len(r) == 5 and r[4])
    keys = {text: f"E{i}" for i, (text, n) in enumerate(counts.most_common(), 1) if n >= LEGEND_MIN}
    steps = [" | ".join(r[:4] + [keys.get(r[4], r[4])]) if len(r) == 5 else " | ".join(r) for r in rows]
    cr = {**request["cr"], "guide_steps": re.sub(r"\n\s*\n+", "\n", request["cr"]["guide_steps"]).strip()}
    if cr["scenario"] == cr["title"]:
        cr.pop("scenario")
    return {**request, "cr": cr, "steps": steps, "EXPECTED": {k: t for t, k in keys.items()}}


SYSTEM_COMPACT_NOTE = " Trong steps, cột cuối có thể là mã E<n>: nội dung expected tương ứng nằm trong EXPECTED; quote phải chép từ nội dung đó."


def call(request: dict, effort: str | None, system: str) -> tuple[str, dict, float]:
    s = gateway.settings()
    payload = {"model": s.model, "temperature": 0.0, "max_tokens": gateway._output_tokens(2500),
               "response_format": {"type": "json_object"},
               "messages": [{"role": "system", "content": system}, {"role": "user", "content": json.dumps(request, ensure_ascii=False)}]}
    if effort:
        payload["reasoning_effort"] = effort
    started = time.time()
    with httpx.Client(timeout=httpx.Timeout(120, connect=10)) as client:
        body = gateway.post_json(client, s.chat_url, headers=s.headers, payload=payload).json()
    return gateway.message_text(body), body.get("usage") or {}, time.time() - started


def run(variant: str, cases: list[str], inv, work: Path) -> list[dict]:
    jobs = []
    for case in cases:
        ctx, _ = b.context(case, work / variant)
        for unit in [u for u in ctx["units"] if u["kind"] in ("TASK", "NODE_GROUP")]:
            findings = sr.code_findings(unit, ctx["units"], inv, ctx["mop_findings"])
            jobs.append((case, unit, sr.llm_request(ctx, unit, inv, findings)))

    def one(job):
        case, unit, request = job
        system = sr.SYSTEM
        if variant in ("compact", "both"):
            request, system = compact(request), sr.SYSTEM + SYSTEM_COMPACT_NOTE
        out = {"case": case, "variant": variant, "request_chars": len(json.dumps(request, ensure_ascii=False)) + len(system)}
        try:
            content, usage, secs = call(request, "low" if variant in ("low", "both") else None, system)
            result, dropped = sr.validate(sr.parse_json(content), unit)
            out.update(usage=usage, sec=round(secs, 1), dropped=dropped, parse_ok=True,
                       issues=[{"text": " ".join(str(i.get(k) or "") for k in ("node", "problem", "suggestion", "quote", "command")) + " " + unit["name"],
                                "severity": i["severity"]} for i in result["issues"]])
        except ValueError:
            out.update(parse_ok=False, issues=[])
        except Exception as error:  # noqa: BLE001
            out.update(error=type(error).__name__, issues=[])
        return out

    (work / variant).mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=4) as pool:
        return list(pool.map(one, jobs))


def report(rows: list[dict], truth: dict) -> None:
    print(f"\n{'variant':8} {'calls':>5} {'prompt':>7} {'compl':>7} {'cached':>7} {'total':>7} {'s/call':>7} {'parse':>6} {'recall':>8} {'FA':>3}")
    for variant in dict.fromkeys(r["variant"] for r in rows):
        rs = [r for r in rows if r["variant"] == variant]
        ok = [r for r in rs if r.get("usage")]
        avg = lambda f: sum(f(r) for r in ok) / max(1, len(ok))  # noqa: E731
        prompt = avg(lambda r: r["usage"].get("prompt_tokens") or 0)
        compl = avg(lambda r: r["usage"].get("completion_tokens") or 0)
        cached = avg(lambda r: ((r["usage"].get("prompt_tokens_details") or {}).get("cached_tokens") or 0))
        base = [i for r in rs if r["case"] == "CR_BM_BASE" for i in r["issues"]]
        mut = [r for r in rs if r["case"] != "CR_BM_BASE"]
        hits = sum(b.found([b.d._norm(i["text"]) for i in b.novel(r["issues"], base)], truth[r["case"]]["anchors"]) for r in mut)
        fa = sum(i["severity"] in b.MAJOR for i in base)
        print(f"{variant:8} {len(ok):>5} {prompt:>7.0f} {compl:>7.0f} {cached:>7.0f} {prompt + compl:>7.0f} {avg(lambda r: r['sec']):>7.1f} "
              f"{sum(r.get('parse_ok', False) for r in rs)}/{len(rs):<3} {hits:>3}/{len(mut):<4} {fa:>3}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--variants", default="base,compact,low,both")
    ap.add_argument("--repeats", type=int, default=1)
    args = ap.parse_args()
    truth = json.loads((b.CASES / "truth.json").read_text(encoding="utf-8"))
    inv = b.dcim.inventory()
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        for rep in range(args.repeats):
            for variant in args.variants.split(","):
                rows += [{**r, "repeat": rep} for r in run(variant, sorted(truth), inv, Path(tmp) / f"r{rep}")]
                print(variant, "done", flush=True)
    path = ROOT / "data" / "benchmarks" / f"tokens-{datetime.now():%Y%m%d-%H%M%S}.json"
    path.write_text(json.dumps({"model": gateway.settings().model, "rows": rows}, ensure_ascii=False, indent=1), encoding="utf-8")
    print("model:", gateway.settings().model, "raw:", path)
    report(rows, truth)


if __name__ == "__main__":
    main()
