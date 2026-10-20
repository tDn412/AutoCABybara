#!/usr/bin/env python3
"""Which evaluation layer finds the injected defect of each mutation case (data/benchmarks/cases, truth.json)?

Layers, scored separately on the same case:
  code     parser/cross-check findings of the MOP + code checks of every MOP unit + rule facts of the structured review
  ai_task  LLM review of each MOP unit (capabilities/scenario_review), only issues that pass its quote check
  ai_cr    LLM issues of the CR-wide structured review (advisor/decision_opinion, preset "structured")
A defect counts as found when one issue of the layer contains every term of one anchor group (same rule as
benchmark_mutations.py). False alarms: HIGH/MAJOR+ issues of the layer on the clean base CR_BM_BASE.
Usage: .venv/bin/python scripts/benchmark_layers.py [--repeats 1] [--cases CR_BM_M01,...] [--layers code,ai_task,ai_cr]
Raw results go to data/benchmarks/layers-<timestamp>.json. Costs real LLM calls (ai_task, ai_cr).
"""
import argparse
import re
import json
import shutil
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.advisor import decision_opinion as d  # noqa: E402
from app.advisor.service import PHASE_MAP  # noqa: E402
from app.mop.command_risk import assess_steps  # noqa: E402
from app.mop.crosscheck import analyze as crosscheck  # noqa: E402
from app.mop.linter import MOPLinter  # noqa: E402
from app.mop.models import MOPBundle, MOPStep, MOPStepType  # noqa: E402
from app.capabilities import scenario_review as sr  # noqa: E402
from app.connectors import dcim  # noqa: E402
from app.context import cr_context  # noqa: E402
from app.cr import detail as cr_detail  # noqa: E402
from app.cr.repository import CRRepository  # noqa: E402
from app.cr.sources import upsert_folder_cr  # noqa: E402
from app.llm import gateway  # noqa: E402
from app.storage.artifact_store import ArtifactStore  # noqa: E402

CASES = ROOT / "data" / "benchmarks" / "cases"
MAJOR = {"BLOCKING", "MAJOR", "HIGH", "ERROR", "CRITICAL"}


def found(texts, anchors):
    return any(all(d._norm(k) in t for k in group) for t in texts for group in anchors)


def template(text: str) -> str:
    """Shape of a finding without its particulars (node, address, cell, number, quoted command), to tell a finding
    caused by the injected defect from a generic one that the clean base raises as well."""
    t = d._norm(text)
    t = re.sub(r"`[^`]*`|'[^']*'|\"[^\"]*\"", " ", t)
    t = re.sub(r"\bbm-[a-z0-9]+|\d+(?:[.:/]\d+)*|[a-z]+![a-z]+\d+|<[^>]+>|\S+\.(?:xlsx|docx)", " ", t)
    return " ".join(t.split()[:12])


def novel(items, base_items):
    seen = {template(i["text"]) for i in base_items}
    return [i for i in items if template(i["text"]) not in seen]


def job_lint(source):
    """Same three code passes as the job's LINT stage (advisor/service.py): linter, command risk, cross-check."""
    out = []
    for script in source["mops"]:
        grouped = {kind: [] for kind in MOPStepType}
        for number, raw in enumerate(script.get("steps", []), 1):
            phase = PHASE_MAP.get(raw.get("phase"))
            if phase is not None:
                grouped[phase].append(MOPStep(step_no=number, step_type=phase, title=raw.get("action") or raw.get("task_name") or raw.get("command", ""),
                                              command=raw.get("command"), target=raw.get("node"), expected_output=raw.get("expected")))
        result = MOPLinter().lint_bundle(MOPBundle(mop_id=script["artifact_uid"], title=script.get("mop_code") or "MOP",
                                                   pre_checks=grouped[MOPStepType.PRE_CHECK], execution_steps=grouped[MOPStepType.EXECUTION],
                                                   post_checks=grouped[MOPStepType.POST_CHECK], rollback_steps=grouped[MOPStepType.ROLLBACK]))
        out += [{"text": f"{i.message} {i.suggestion or ''} {i.evidence or ''}", "severity": i.severity.value} for i in result.findings]
        out += [{"text": f"{r.title} {r.detail}", "severity": r.severity} for r in assess_steps(script.get("steps", []))]
        out += [{"text": f"{x.title} {x.detail}", "severity": x.severity}
                for x in crosscheck(script.get("steps", []), script.get("nodes", []), source.get("tests"), source.get("guides"))]
    return out


def context(case: str, work: Path) -> tuple[dict, Path]:
    folder = work / case
    shutil.copytree(CASES / case, folder)
    repo = CRRepository(work / f"{case}.db")
    upsert_folder_cr(case, folder, repo, ArtifactStore(work / f"{case}-artifacts"))
    locator = cr_detail.Locator(lambda _id: folder, lambda: [], lambda: work)
    cr = repo.get_studio_cr(case)
    ctx = cr_context.build(cr, locator)
    ctx["_lint"] = job_lint(cr_detail.parsed_source(cr, locator))
    return ctx, folder


def _issues(structured):
    """Issues of a structured review; they sit under "opinion" in the result of decision_opinion.ask_preset."""
    structured = structured or {}
    return (structured.get("opinion") or structured).get("issues", []) or []


def code_layer(ctx, inv, structured):
    items = [{"text": f"{f.get('node') or ''} {f.get('title', '')} {f.get('detail', '')} {f.get('evidence', '')}", "severity": f.get("severity", "")}
             for f in ctx["mop_findings"]] + ctx["_lint"]
    for unit in ctx["units"]:
        for f in sr.code_findings(unit, ctx["units"], inv, ctx["mop_findings"]):
            items.append({"text": f"{' '.join(unit['nodes'])} {f['message']}", "severity": f["severity"]})
    for i in _issues(structured):
        if str(i.get("source", "")).startswith("rule"):
            items.append({"text": f"{i['title']} {i['detail']} {i.get('evidence', '')}", "severity": i.get("severity", "")})
    return items


def ai_task_layer(ctx, inv):
    items, calls, tokens = [], 0, 0
    units = [u for u in ctx["units"] if u["kind"] in ("TASK", "NODE_GROUP")]

    def one(unit):
        findings = sr.code_findings(unit, ctx["units"], inv, ctx["mop_findings"])
        request = sr.llm_request(ctx, unit, inv, findings)
        with httpx.Client(timeout=httpx.Timeout(120, connect=10)) as client:
            content, used = gateway.chat(client, sr.SYSTEM, [{"role": "user", "content": json.dumps(request, ensure_ascii=False)}], 2500, 0.0, 120.0, 3)
        result, _ = sr.validate(json.loads(content), unit)
        result = sr.filter_contradicted(result, unit, request.get("SHARED_CHECKS"))
        return result, used

    with ThreadPoolExecutor(max_workers=4) as pool:
        for unit, fut in [(u, pool.submit(one, u)) for u in units]:
            try:
                result, used = fut.result()
            except Exception as error:  # noqa: BLE001 - a failed call counts as nothing found
                items.append({"text": "", "severity": "", "error": type(error).__name__})
                continue
            calls += 1; tokens += used or 0
            for i in result["issues"]:
                items.append({"text": " ".join(str(i.get(k) or "") for k in ("node", "problem", "suggestion", "quote", "command")) + " " + unit["name"],
                              "severity": i["severity"]})
    return items, calls, tokens


def ai_cr_layer(structured):
    return [{"text": f"{i['title']} {i['detail']} {i.get('evidence', '')}", "severity": i.get("severity", ""), "confirmed": i.get("confirmed", True)}
            for i in _issues(structured) if not str(i.get("source", "")).startswith("rule")]


def run_case(case, layers, work, inv):
    ctx, folder = context(case, work)
    out = {"case": case}
    structured = None
    if "ai_cr" in layers or "code" in layers:
        started = time.time()
        structured = d.ask_preset(folder, "structured")
        out["ai_cr_sec"], out["ai_cr_calls"] = round(time.time() - started, 1), structured.get("calls")
    if "code" in layers:
        out["code"] = code_layer(ctx, inv, structured)
    if "ai_cr" in layers:
        out["ai_cr"] = ai_cr_layer(structured)
    if "ai_task" in layers:
        started = time.time()
        out["ai_task"], out["ai_task_calls"], out["ai_task_tokens"] = ai_task_layer(ctx, inv)
        out["ai_task_sec"] = round(time.time() - started, 1)
    return out


def report(results, truth, layers):
    print(f"\n{'layer':8} {'found':>8} {'base false alarms (MAJOR+)':>28}  missed")
    bases = {r["repeat"]: r for r in results if r["case"] == "CR_BM_BASE"}
    for layer in layers:
        hits, missed, total, base = 0, [], 0, []
        for r in results:
            items = r.get(layer, [])
            if r["case"] == "CR_BM_BASE":
                base.append(sum(i["severity"] in MAJOR for i in items))
                continue
            total += 1
            items = novel(items, bases.get(r["repeat"], {}).get(layer, []))
            if found([d._norm(i["text"]) for i in items], truth[r["case"]]["anchors"]):
                hits += 1
            else:
                missed.append(r["case"][-3:])
        print(f"{layer:8} {hits:>3}/{total:<4} {(sum(base) / max(1, len(base))):>28.1f}  {' '.join(missed)}")
    for name in ("ai_task", "ai_cr"):
        secs = [r[f"{name}_sec"] for r in results if f"{name}_sec" in r]
        if secs:
            print(f"{name}: {sum(secs) / len(secs):.0f} s/CR, {sum(r.get(f'{name}_calls') or 0 for r in results) / len(secs):.1f} calls/CR")
    union = sum(found([d._norm(i["text"]) for layer in layers for i in novel(r.get(layer, []), bases.get(r["repeat"], {}).get(layer, []))],
                      truth[r["case"]]["anchors"])
                for r in results if r["case"] != "CR_BM_BASE")
    print(f"union of layers: {union}/{sum(r['case'] != 'CR_BM_BASE' for r in results)}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repeats", type=int, default=1)
    ap.add_argument("--cases", default="")
    ap.add_argument("--layers", default="code,ai_task,ai_cr")
    args = ap.parse_args()
    truth = json.loads((CASES / "truth.json").read_text(encoding="utf-8"))
    cases = args.cases.split(",") if args.cases else sorted(truth)
    layers = args.layers.split(",")
    inv = dcim.inventory()
    results = []
    with tempfile.TemporaryDirectory() as tmp:
        for rep in range(args.repeats):
            for case in cases:
                work = Path(tmp) / f"r{rep}"
                work.mkdir(exist_ok=True)
                try:
                    results.append({**run_case(case, layers, work, inv), "repeat": rep})
                except Exception as error:  # noqa: BLE001
                    results.append({"case": case, "repeat": rep, "error": repr(error)})
                print(case, "done", flush=True)
    path = ROOT / "data" / "benchmarks" / f"layers-{datetime.now():%Y%m%d-%H%M%S}.json"
    path.write_text(json.dumps({"model": gateway.settings().model, "layers": layers, "results": results}, ensure_ascii=False, indent=1), encoding="utf-8")
    print("raw:", path)
    report([r for r in results if "error" not in r], truth, layers)


if __name__ == "__main__":
    main()
