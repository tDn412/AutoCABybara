#!/usr/bin/env python3
"""Inject known defects into the parsed steps of every real CR and check that the deterministic rules notice them.

No LLM, no files written: mutations are applied to copies of the parsed steps. Each mutation is only attempted where the CR has the
structure it needs (e.g. a route change with a rollback). Reports recall per defect type; the unmutated CR is the baseline, so a finding
that already exists before the injection never counts as a detection.
Usage: .venv/bin/python scripts/experimental/mutate_real.py [--root cab-assistant]
"""
import argparse
import collections
import copy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from app.compat.bo_bundles import load_bundle  # noqa: E402
from app.mop import crosscheck  # noqa: E402
from app.mop.command_risk import assess_steps  # noqa: E402


def signature(steps, bundle):
    mop = bundle["mop"]
    out = collections.Counter(f.code for f in crosscheck.analyze(steps, mop["declared_nodes"], bundle["tests"], bundle["guides"]))
    out.update(r.code for r in assess_steps(steps))
    return out


def by_node(steps):
    table = collections.defaultdict(list)
    for i, s in enumerate(steps):
        table[s["node"]].append(i)
    return table


def mutations(steps):
    """Yield (name, mutated_steps, expected_code) for each applicable injection (first applicable node only, to keep runs small)."""
    nodes = by_node(steps)
    # 1. rollback removed for a node whose change contains a route
    for node, idx in nodes.items():
        if any(crosscheck._route(steps[i]["command"]) for i in idx if steps[i]["phase"] == "change") and any(steps[i]["phase"] == "rollback" for i in idx):
            yield "rollback_removed", [s for i, s in enumerate(steps) if not (i in idx and s["phase"] == "rollback" and crosscheck._route(s["command"]))], "XCHK-ROLLBACK-ASYM"
            break
    # 2. expected next-hop copied from a different node
    for node, idx in nodes.items():
        adds = [h for i in idx if steps[i]["phase"] == "change" for r in [crosscheck._route(steps[i]["command"])] if r and not r["remove"] for h in r["next_hops"]]
        targets = [i for i in idx if steps[i]["phase"] == "after" and "next-hop" in steps[i]["expected"].lower()]
        if adds and targets:
            m = copy.deepcopy(steps)
            m[targets[0]]["expected"] = "Có route về next-hop 9.9.9.9"
            yield "expected_nexthop_wrong", m, "XCHK-EXPECTED-NEXTHOP"
            break
    # 3. after-check inspects another VRF than the one changed
    for node, idx in nodes.items():
        vrf_routes = [crosscheck._route(steps[i]["command"]) for i in idx if steps[i]["phase"] == "change"]
        ctx = [r for r in crosscheck._effective_changes([steps[i] for i in idx if steps[i]["phase"] == "change"]) if r["route"] and r["route"]["vrf"] != "default"]
        targets = [i for i in idx if steps[i]["phase"] == "after" and ("vrf " in steps[i]["command"].lower() or "vpn-instance" in steps[i]["command"].lower())]
        if ctx and targets:
            m = copy.deepcopy(steps)
            for i in targets:
                import re
                m[i]["command"] = re.sub(r"(vrf|vpn-instance)\s+\S+", r"\1 OTHER_VRF", m[i]["command"], flags=re.I)
            yield "after_check_wrong_vrf", m, "XCHK-AFTER-VRF"
            break
    # 4. placeholder left in a route command
    for i, s in enumerate(steps):
        if s["phase"] == "change" and crosscheck._route(s["command"]):
            m = copy.deepcopy(steps)
            m[i]["command"] = m[i]["command"].replace(crosscheck.re.findall(crosscheck.IPV4, s["command"])[-1], "<NEXT-HOP>", 1) if crosscheck.re.findall(crosscheck.IPV4, s["command"]) else m[i]["command"] + " <X>"
            yield "placeholder", m, "XCHK-PLACEHOLDER"
            break
    # 5. reload with no isolation in the change
    for node, idx in nodes.items():
        if any(steps[i]["phase"] == "change" for i in idx):
            m = copy.deepcopy(steps)
            last = max(i for i in idx if steps[i]["phase"] == "change")
            m.insert(last + 1, {**steps[last], "command": "reload", "uid": "mut-reload", "expected": "", "source": "Execute!E999"})
            yield "reload_no_isolation", m, "RISK-NO-ISOLATION"
            break
    # 6. a node's health-check removed from the Check sheets
    for node, idx in nodes.items():
        sheet = [i for i in idx if str(steps[i].get("source", "")).startswith("Check Before")]
        if sheet and any(steps[i]["phase"] == "change" for i in idx):
            yield "health_check_removed", [s for i, s in enumerate(steps) if i not in sheet], "XCHK-NO-CHECKS"
            break
    # 7. old route removed before the new one is added (swap the two commands)
    for node, idx in nodes.items():
        ch = [i for i in idx if steps[i]["phase"] == "change" and crosscheck._route(steps[i]["command"])]
        add = next((i for i in ch if not crosscheck._route(steps[i]["command"])["remove"]), None)
        rem = next((i for i in ch if crosscheck._route(steps[i]["command"])["remove"]), None)
        if add is not None and rem is not None and add < rem:
            m = copy.deepcopy(steps)
            m[add], m[rem] = m[rem], m[add]
            yield "remove_before_add", m, "XCHK-REMOVE-BEFORE-ADD"
            break


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(ROOT / "cab-assistant"))
    args = ap.parse_args()
    tried, hit, miss = collections.Counter(), collections.Counter(), collections.defaultdict(list)
    for folder in sorted(Path(args.root).glob("CR_NORMAL_IP_*")):
        bundle = load_bundle(folder)
        steps = bundle["mop"]["steps"]
        base = signature(steps, bundle)
        for name, mutated, code in mutations(steps):
            tried[name] += 1
            if signature(mutated, bundle)[code] > base[code]:
                hit[name] += 1
            else:
                miss[name].append(folder.name[-11:])
    print(f"{'defect':26} {'applicable':>10} {'detected':>9}")
    for name in tried:
        print(f"{name:26} {tried[name]:>10} {hit[name]:>9}   missed on: {miss[name]}")
    total, found = sum(tried.values()), sum(hit.values())
    print(f"\nTổng: {found}/{total} lỗi chèn vào CR thật được luật code phát hiện ({100 * found // max(total, 1)}%)")


if __name__ == "__main__":
    main()
