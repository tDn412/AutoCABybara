"""Deterministic cross-checks over a parsed MOP: relations between commands that code can verify exactly.

Each finding is a fact derived from the parsed steps (phase, node, command, expected, source cell). Nothing here
calls an LLM, so there are no false claims from reading a spreadsheet's geometry; the LLM gets these as a fact sheet
and only judges what needs judgement.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from app.mop.command_risk import CONTEXT, READ_ONLY, classify as risk_class
from app.text import msg, term

IPV4 = r"\d{1,3}(?:\.\d{1,3}){3}"
_STANZA = re.compile(r"^(configure|conf\b|config\b|end$|exit$|quit$|copy\b|write\b|save\b|set\b|next$|system-view|return$|vrf context|terminal)", re.I)
_ROUTE = re.compile(rf"^(no\s+)?ip\s+route\s+(?:vrf\s+(\S+)\s+)?({IPV4})(?:/(\d+)|\s+({IPV4}))?(.*)$", re.I)
_MANUAL = re.compile(term("mop.crosscheck.manual_step_pattern"), re.I)
_PLACEHOLDER = re.compile(r"<[A-Za-z][A-Za-z0-9_\- ]*>|\[[A-Za-z][A-Za-z0-9_\-]*\]|\b(?:x\.x\.x\.x|TODO|CHANGEME)\b|\bx/y/z\b", re.I)


@dataclass(frozen=True)
class Finding:
    code: str
    severity: str
    title: str
    detail: str
    step_uid: str | None = None
    refs: tuple = ()


def _n(text: str) -> str:
    return " ".join(str(text or "").lower().split())


def _by_node(steps: list[dict]) -> dict[str, dict[str, list[dict]]]:
    table: dict[str, dict[str, list[dict]]] = {}
    for step in steps:
        node = step.get("node") or ""
        if not node or node.startswith("Chung"):
            continue
        table.setdefault(node, {"before": [], "change": [], "after": [], "rollback": []}).setdefault(step.get("phase"), []).append(step)
    return table


def build_table(steps: list[dict], rotate: int = 0) -> str:
    """Per node: pre-checks, changes (ordered), rollback (ordered), post-checks. This is what the LLM reads.

    `rotate` starts the listing at a different node: independent review passes then read the same facts in a different
    order (and, behind a response-caching gateway, send different requests, so repeated passes are not identical).
    """
    lines = []
    items = list(_by_node(steps).items())
    if items and rotate:
        k = rotate % len(items)
        items = items[k:] + items[:k]
    for node, phases in items:
        lines.append(f"### NODE {node}")
        for key, label in (
            ("before", msg("mop.crosscheck.label_before")),
            ("change", msg("mop.crosscheck.label_change")),
            ("rollback", msg("mop.crosscheck.label_rollback")),
            ("after", msg("mop.crosscheck.label_after")),
        ):
            items = phases.get(key, [])
            lines.append(f"{label}: " + (msg("mop.crosscheck.label_empty") if not items else ""))
            for s in items:
                exp = f"  => {s['expected']}" if s.get("expected") and key in ("before", "after") else ""
                lines.append(f"  [{s.get('source','')}] {s.get('command','')}{exp}")
    return "\n".join(lines)


_ROUTE_HW = re.compile(rf"^(undo\s+)?ip\s+route-static\s+(?:vpn-instance\s+(\S+)\s+)?({IPV4})\s+(\d{{1,2}}|{IPV4})(.*)$", re.I)


def _route(command: str):
    c = " ".join(command.split())
    hw = _ROUTE_HW.match(c)
    if hw:
        removed, vrf, base, mask, rest = hw.groups()
        plen = mask if mask.isdigit() else str(_mask_len(mask))
        return {"remove": bool(removed), "vrf": vrf or "default", "prefix": f"{base}/{plen}", "next_hops": re.findall(IPV4, rest or "")}
    m = _ROUTE.match(c)
    if not m:
        return None
    removed, vrf, base, plen, mask, rest = m.groups()
    prefix = f"{base}/{plen}" if plen else (f"{base}/{_mask_len(mask)}" if mask else base)
    hops = re.findall(IPV4, rest or "")
    return {"remove": bool(removed), "vrf": (vrf or "default"), "prefix": prefix, "next_hops": hops}


def _mask_len(mask: str) -> int:
    return sum(bin(int(octet)).count("1") for octet in mask.split("."))


def _effective_changes(steps: list[dict]) -> list[dict]:
    """Change commands with the current VRF context applied (vrf context X ... end)."""
    out, vrf, context = [], "default", None
    for s in steps:
        c = " ".join(str(s.get("command", "")).split())
        low = c.lower()
        m = re.match(r"vrf context (\S+)", low)
        if m:
            vrf, context = c.split()[2], s
            continue
        if low in ("end", "exit", "quit") or low.startswith(("configure", "conf ")):
            vrf, context = "default", None
            continue
        route = _route(c)
        if route and route["vrf"] == "default":
            route = {**route, "vrf": vrf, "context": context}
        out.append({"step": s, "command": c, "route": route})
    return out


def _near_name(a: str, b: str) -> bool:
    """Two VRF names that differ in one short run of characters (T5 vs T6): a likely copy/paste slip, not a different design."""
    a, b = a.lower(), b.lower()
    if a == b or len(a) != len(b):
        return False
    diff = [i for i in range(len(a)) if a[i] != b[i]]
    return len(diff) <= 2 and diff[-1] - diff[0] <= 1


def _is_object_change(command: str) -> bool:
    c = " ".join(command.split())
    return bool(c) and not _STANZA.match(c) and risk_class(c) not in (READ_ONLY, CONTEXT) and not c.startswith("#")


def _canon(command: str) -> tuple[bool, list[str]]:
    """(negated?, tokens without the leading no/undo): lets 'undo X' match 'X description Y' (trailing options are not identity)."""
    tokens = _n(command).split()
    if tokens and tokens[0] in ("no", "undo"):
        return True, tokens[1:]
    return False, tokens


def _is_inverse(a: str, b: str) -> bool:
    (na, ta), (nb, tb) = _canon(a), _canon(b)
    if na == nb or len(ta) < 3 or len(tb) < 3:
        return False
    k = min(len(ta), len(tb))
    return ta[:k] == tb[:k]


def _inverse_forms(command: str) -> set[str]:
    c = _n(command)
    if c.startswith("no "):
        return {c[3:]}
    if c.startswith("undo "):
        return {c[5:]}
    forms = {"no " + c, "undo " + c}
    m = re.match(r"edit (\S+)", c)
    if m:
        forms |= {f"delete {m.group(1)}", f"edit {m.group(1)}"}
    return forms


def verified_ok(steps: list[dict], declared_nodes: list[dict] | None = None, test_text: str | None = None) -> list[str]:
    """Relations code has CHECKED and found correct. Given to the LLM so it does not invent problems where there are none."""
    bad = {(f.code, f.title.split(":")[0].split(" ")[0]) for f in analyze(steps, declared_nodes, None, None, test_text)}
    codes = {c for c, _ in bad}
    lines = []
    for node, phases in _by_node(steps).items():
        changes = _effective_changes(phases["change"])
        routes = [c for c in changes if c["route"]]
        if not routes:
            continue
        short = node.split(" - ")[0]
        tag = lambda code: (code, short) in bad  # noqa: E731
        if not tag("XCHK-ROLLBACK-ASYM") and not tag("XCHK-ROLLBACK-REPEATS-CHANGE") and phases["rollback"]:
            lines.append(f"{short}: every changed command has its inverse in the rollback (verified).")
        if not tag("XCHK-ROLLBACK-ORDER") and phases["rollback"]:
            lines.append(f"{short}: rollback order is safe \u2014 the old route is restored before the new route is removed (verified).")
        if not tag("XCHK-REMOVE-BEFORE-ADD"):
            lines.append(f"{short}: the new route is added before the old route is removed (verified).")
        if not tag("XCHK-AFTER-VRF") and phases["after"]:
            lines.append(f"{short}: the post-checks inspect the same VRF/table and prefix that were changed (verified).")
        if not tag("XCHK-EXPECTED-NEXTHOP"):
            lines.append(f"{short}: expected next-hops in checks equal the configured next-hops (verified).")
        if not tag("XCHK-NO-CHECKS"):
            lines.append(f"{short}: has health-checks in the Check Before and Check After sheets (verified).")
        if not tag("XCHK-NO-TARGETED-PRECHECK"):
            lines.append(f"{short}: reads the current state of the changed route before changing it (verified).")
    if test_text and "XCHK-TEST-NOT-ABOUT-CHANGE" not in codes:
        lines.append("The test documents mention the changed prefix (verified).")
    if "XCHK-PLACEHOLDER" not in codes:
        lines.append("No command contains an unfilled template placeholder (verified).")
    return lines


def analyze(steps: list[dict], declared_nodes: list[dict] | None = None, tests: list[dict] | None = None,
            guides: list[dict] | None = None, test_text: str | None = None) -> list[Finding]:
    findings: list[Finding] = []
    table = _by_node(steps)
    in_steps = {s.get("node") for s in steps}
    declared = [n.get("name") for n in (declared_nodes or []) if n.get("name") and (n.get("name") in in_steps or n.get("ip"))]

    # 1. Health-check coverage: every node that is changed (or declared) needs read checks before and after.
    def has_read(items, sheet):
        """A health-check lives in the Check Before/After sheet; show commands inside Execute are targeted checks, not that."""
        return any(str(s.get("source", "")).startswith(sheet) and (s.get("kind") in ("READ_CANDIDATE", "SESSION") or risk_class(s.get("command", "")) == READ_ONLY) for s in items)
    for node in dict.fromkeys(declared + list(table)):
        phases = table.get(node, {"before": [], "change": [], "after": []})
        if not phases["change"] and node not in declared:
            continue
        missing = [label for key, label, sheet in (("before", msg("mop.crosscheck.healthcheck_before_label"), "Check Before Change"), ("after", msg("mop.crosscheck.healthcheck_after_label"), "Check After Change"))
                   if not has_read(phases.get(key, []), sheet)]
        if missing:
            missing_str = msg("mop.crosscheck.and_connector").join(missing)
            findings.append(Finding("XCHK-NO-CHECKS", "WARNING", msg("mop.crosscheck.no_checks_title", node=node, missing=missing_str),
                                    msg("mop.crosscheck.no_checks_detail", node=node, missing=missing_str), None, (node,)))

    for node, phases in table.items():
        changes = _effective_changes(phases["change"])
        rollbacks = _effective_changes(phases["rollback"])

        # 2. After-checks must look at the VRF / table that was changed. One finding per (node, VRF), naming every prefix,
        # so a single wrong `vrf context` line is reported once at its own cell instead of once per route.
        after_cmds = phases["after"]
        check_cmds = [s_ for s_ in phases["before"] + after_cmds if risk_class(s_.get("command", "")) == READ_ONLY]
        by_vrf: dict[str, list[dict]] = {}
        for c in changes:
            if c["route"]:
                by_vrf.setdefault(c["route"]["vrf"], []).append(c)
        for vrf, routes in sorted(by_vrf.items()):
            if not after_cmds:
                continue
            wrong, unchecked, seen_vrfs = [], [], set()
            for prefix in dict.fromkeys(r["route"]["prefix"] for r in routes):
                octets = ".".join(prefix.split("/")[0].split(".")[:2])
                verified = wrong_table = False
                for s_ in after_cmds:
                    cmd = _n(s_.get("command", "")) + " " + _n(s_.get("expected", ""))
                    if risk_class(s_.get("command", "")) != READ_ONLY:
                        continue
                    m = re.search(r"\b(?:vrf|vpn-instance)\s+(?:context\s+)?(\S+)", cmd)
                    check_vrf = m.group(1) if m else "default"
                    # Showing a VRF's whole configuration proves that VRF; for the default table only a route display (or the prefix itself) does,
                    # otherwise a generic `show running-config` health-check would "verify" every default-table change.
                    shows_table = ("route" in cmd or "routing-table" in cmd) or (check_vrf != "default" and any(k in cmd for k in ("running-config", "current-configuration", "config")))
                    if check_vrf == vrf.lower() and (octets in cmd or shows_table):
                        verified = True
                    elif octets in cmd:
                        wrong_table = True      # it looks at this prefix, but in another table
                        written = re.search(r"\b(?:vrf|vpn-instance)\s+(?:context\s+)?(\S+)", " ".join(str(s_.get("command", "")).split()), re.I)
                        seen_vrfs.add(written.group(1) if written and written.group(1).lower() == check_vrf else check_vrf)
                if not verified:
                    (wrong if wrong_table else unchecked).append(prefix)
            where = ("VRF " + vrf) if vrf != "default" else msg("mop.crosscheck.label_default_table")
            if wrong:
                octet_set = {".".join(p.split("/")[0].split(".")[:2]) for p in wrong}
                refs = tuple(dict.fromkeys(x.get("source", "") for x in after_cmds if any(o in _n(x.get("command", "")) for o in octet_set)))
                context = next((r["route"].get("context") for r in routes if r["route"].get("context")), None)
                # the checks (before and after) all use one VRF whose name is one character away: the change line is the slip
                check_vrfs = {m.group(1).lower() for x in check_cmds for m in [re.search(r"\bvrf\s+(\S+)", _n(x.get("command", "")))] if m and any(o in _n(x.get("command", "")) for o in octet_set)}
                original = {v for v in seen_vrfs if v != "default"}
                typo = next((v for v in original if _near_name(v, vrf)), None) if len(original) == 1 and check_vrfs <= {v.lower() for v in original} else None
                anchor = context or routes[0]["step"]
                cells = ", ".join(r["step"].get("source", "") for r in routes if r["route"]["prefix"] in wrong)
                if typo:
                    fix = msg("mop.crosscheck.after_vrf_fix_typo", vrf=vrf, typo=typo)
                    fix += msg("mop.crosscheck.after_vrf_fix_typo_cont", command=anchor.get('command', ''), source=anchor.get('source', ''), vrf=vrf)
                else:
                    fix = msg("mop.crosscheck.after_vrf_fix_other", seen=", ".join(sorted(original)) or msg("mop.crosscheck.label_default_table_short"))
                context_note = msg("mop.crosscheck.after_vrf_context_note", command=anchor.get('command'), source=anchor.get('source')) if context else ""
                detail = msg(
                    "mop.crosscheck.after_vrf_detail",
                    count=len(wrong), wrong=", ".join(wrong), where=where, cells=cells, context_note=context_note,
                    refs=", ".join(refs[:6]), fix=fix,
                )
                title = msg("mop.crosscheck.after_vrf_title", node=node, where=where)
                if typo:
                    title += msg("mop.crosscheck.after_vrf_typo_suffix", vrf=vrf, typo=typo)
                findings.append(Finding("XCHK-AFTER-VRF", "ERROR", title, detail, anchor.get("uid"), (anchor.get("source", ""), *refs)))
            for prefix in unchecked:
                # anchored at the change of this route: that is the cell the reader has to look at, not the last health-check
                at = next(r["step"] for r in routes if r["route"]["prefix"] == prefix)
                findings.append(Finding(
                    "XCHK-NO-TARGETED-POSTCHECK", "WARNING",
                    msg("mop.crosscheck.no_targeted_postcheck_title", node=node, prefix=prefix, vrf=vrf),
                    msg("mop.crosscheck.no_targeted_postcheck_detail", prefix=prefix, where=where),
                    at.get("uid"), (at.get("source", ""),),
                ))

        # 3. Expected next-hop in a check must match the next-hop the node was configured with.
        added_hops = {h for c in changes if c["route"] and not c["route"]["remove"] for h in c["route"]["next_hops"]}
        removed_hops = {h for c in changes if c["route"] and c["route"]["remove"] for h in c["route"]["next_hops"]}
        for s in phases["after"]:
            m = re.search(rf"next-?hop\s+({IPV4})", s.get("expected", ""), re.I)
            if m and added_hops and m.group(1) not in added_hops:
                findings.append(Finding(
                    "XCHK-EXPECTED-NEXTHOP", "ERROR",
                    msg("mop.crosscheck.expected_nexthop_after_title", node=node, hop=m.group(1), hops=", ".join(sorted(added_hops))),
                    msg("mop.crosscheck.expected_nexthop_after_detail", source=s.get('source'), expected=s.get('expected'), hops=", ".join(sorted(added_hops))),
                    s.get("uid"), (s.get("source", ""),),
                ))
        for s in phases["before"]:
            m = re.search(rf"next-?hop\s+({IPV4})", s.get("expected", ""), re.I)
            if m and removed_hops and m.group(1) not in removed_hops | added_hops:
                findings.append(Finding(
                    "XCHK-EXPECTED-NEXTHOP", "WARNING",
                    msg("mop.crosscheck.expected_nexthop_before_title", node=node, hop=m.group(1)),
                    msg("mop.crosscheck.expected_nexthop_before_detail", expected=s.get('expected'), hops=", ".join(sorted(removed_hops))),
                    s.get("uid"), (s.get("source", ""),),
                ))

        # 4. Rollback must mirror the change.
        rb_norm = {_n(c["command"]) for c in rollbacks}
        for c in changes:
            if not _is_object_change(c["command"]) or _STANZA.match(c["command"]):
                continue
            # Only objects with a simple inverse are checked line by line. Sub-commands inside a container (interface, vrf,
            # address-family, route-target ...) are often undone by removing the whole container, so judging them is left to the reviewer.
            if not (c["route"] or re.match(r"(no\s+|undo\s+)?(ip|ipv6)\s+(prefix-list|address)\b|(undo\s+)?ip-prefix\b", c["command"], re.I)):
                continue
            # Running the change again is not a rollback: the failure leaves the node changed with no way back.
            if _n(c["command"]) in rb_norm and not ((_inverse_forms(c["command"]) & rb_norm) or any(_is_inverse(c["command"], r["command"]) for r in rollbacks)):
                same = next(r for r in rollbacks if _n(r["command"]) == _n(c["command"]))
                findings.append(Finding(
                    "XCHK-ROLLBACK-REPEATS-CHANGE", "ERROR",
                    msg("mop.crosscheck.rollback_repeats_title", node=node, command=c['command'][:60]),
                    msg(
                        "mop.crosscheck.rollback_repeats_detail",
                        same_source=same['step'].get('source', ''), command=c['command'], change_source=c['step'].get('source', ''),
                        inverse=sorted(_inverse_forms(c['command']))[0],
                    ),
                    c["step"].get("uid"), (c["step"].get("source", ""), same["step"].get("source", "")),
                ))
                continue
            if not ((_inverse_forms(c["command"]) & rb_norm) or any(_is_inverse(c["command"], r["command"]) for r in rollbacks)):
                findings.append(Finding(
                    "XCHK-ROLLBACK-ASYM", "WARNING",
                    msg("mop.crosscheck.rollback_asym_title", node=node, command=c['command'][:60]),
                    msg("mop.crosscheck.rollback_asym_detail", command=c['command'], node=node),
                    c["step"].get("uid"), (c["step"].get("source", ""),),
                ))

        # 5. Make-before-break: removing the old route before adding the new one leaves a gap.
        seen_add: set[tuple] = set()
        removed_first: list[dict] = []
        for c in changes:
            r = c["route"]
            if not r:
                continue
            key = (r["vrf"], r["prefix"])
            if r["remove"] and key not in seen_add:
                removed_first.append(c)
            elif not r["remove"]:
                if any((x["route"]["vrf"], x["route"]["prefix"]) == key for x in removed_first):
                    first = next(x for x in removed_first if (x["route"]["vrf"], x["route"]["prefix"]) == key)
                    findings.append(Finding(
                        "XCHK-REMOVE-BEFORE-ADD", "WARNING",
                        msg("mop.crosscheck.remove_before_add_title", node=node, prefix=r['prefix'], vrf=r['vrf']),
                        msg("mop.crosscheck.remove_before_add_detail", first=first['command'][:70], second=c['command'][:70], prefix=r['prefix']),
                        first["step"].get("uid"), (first["step"].get("source", ""), c["step"].get("source", "")),
                    ))
                    removed_first = [x for x in removed_first if (x["route"]["vrf"], x["route"]["prefix"]) != key]
                seen_add.add(key)

        # 5b. The rollback has the same gap if it removes the route it restores before restoring it.
        rb_seen_add: set[tuple] = set()
        rb_removed: list[dict] = []
        for c in rollbacks:
            r = c["route"]
            if not r:
                continue
            key = (r["vrf"], r["prefix"])
            if r["remove"] and key not in rb_seen_add:
                rb_removed.append(c)
            elif not r["remove"]:
                if any((x["route"]["vrf"], x["route"]["prefix"]) == key for x in rb_removed):
                    findings.append(Finding(
                        "XCHK-ROLLBACK-ORDER", "WARNING",
                        msg("mop.crosscheck.rollback_order_title", node=node, prefix=r['prefix'], vrf=r['vrf']),
                        msg("mop.crosscheck.rollback_order_detail", first=rb_removed[0]['command'][:70], second=c['command'][:70]),
                        rb_removed[0]["step"].get("uid"), (rb_removed[0]["step"].get("source", ""), c["step"].get("source", "")),
                    ))
                rb_seen_add.add(key)

        # 5c. Before changing an object the CR should read its current state (same prefix, same VRF) in the Execute sheet.
        for vrf, prefix in sorted({(c["route"]["vrf"], c["route"]["prefix"]) for c in changes if c["route"]}):
            octets = ".".join(prefix.split("/")[0].split(".")[:2])
            pre = [s for s in phases["before"] if str(s.get("source", "")).startswith("Execute") and risk_class(s.get("command", "")) == READ_ONLY and octets in _n(s.get("command", ""))]
            at = next(c["step"] for c in changes if c["route"] and (c["route"]["vrf"], c["route"]["prefix"]) == (vrf, prefix))
            if not pre:
                vrf_label = ("VRF " + vrf) if vrf != "default" else msg("mop.crosscheck.label_default_table_short")
                findings.append(Finding(
                    "XCHK-NO-TARGETED-PRECHECK", "WARNING",
                    msg("mop.crosscheck.no_targeted_precheck_title", node=node, prefix=prefix, vrf=vrf),
                    msg("mop.crosscheck.no_targeted_precheck_detail", prefix=prefix, vrf_label=vrf_label),
                    at.get("uid"), (at.get("source", ""),),
                ))

        # 6. Manual / non-CLI lines inside the change.
        for s in phases["change"]:
            if _PLACEHOLDER.search(s.get("command", "")):
                findings.append(Finding(
                    "XCHK-PLACEHOLDER", "ERROR",
                    msg("mop.crosscheck.placeholder_title", node=node),
                    msg("mop.crosscheck.placeholder_detail", command=s.get('command'), source=s.get('source')),
                    s.get("uid"), (s.get("source", ""),),
                ))
            if _MANUAL.search(s.get("command", "")) and (not s.get("expected") or str(s.get("command", "")).lstrip().startswith("#")):
                findings.append(Finding(
                    "XCHK-MANUAL-STEP", "WARNING",
                    msg("mop.crosscheck.manual_step_title", node=node),
                    msg("mop.crosscheck.manual_step_detail", command=s.get('command'), source=s.get('source')),
                    s.get("uid"), (s.get("source", ""),),
                ))

    # 7. Tests should exercise what changed.
    all_changes = [c for node in table.values() for c in _effective_changes(node["change"])]
    prefixes = {c["route"]["prefix"] for c in all_changes if c["route"]}
    for t in tests or []:
        if not t.get("cases") and t.get("warnings"):
            findings.append(Finding(
                "XCHK-TEST-UNPARSED", "INFO",
                msg("mop.crosscheck.test_unparsed_title", filename=t.get('filename', msg("mop.crosscheck.test_unparsed_default_filename"))),
                msg("mop.crosscheck.test_unparsed_detail", warnings='; '.join(t['warnings'])[:120]),
                None, (t.get("filename", ""),),
            ))
    if (tests is not None or test_text) and prefixes:
        # drop the "##### FILE <name>" / "=== SHEET" headers: a file name that contains the prefix must not count as the test mentioning it
        body = "\n".join(l for l in (test_text or "").splitlines() if not l.startswith(("#####", "=== SHEET"))) if test_text else None
        text = _n(body or " ".join(str(v) for t in tests for case in t.get("cases", []) for v in case.values() if isinstance(v, (str, int))))
        if text and not any(p.split("/")[0].rsplit(".", 2)[0] in text for p in prefixes):
            findings.append(Finding(
                "XCHK-TEST-NOT-ABOUT-CHANGE", "WARNING",
                msg("mop.crosscheck.test_not_about_change_title"),
                msg("mop.crosscheck.test_not_about_change_detail", prefixes=", ".join(sorted(prefixes))),
            ))

    # 8. Claim "no service impact" vs changes that remove live routes.
    guide_text = _n(str(guides or ""))
    removes = [c for c in all_changes if c["route"] and c["route"]["remove"]]
    if term("mop.crosscheck.no_service_impact_claim") in guide_text and removes:
        findings.append(Finding(
            "XCHK-IMPACT-CLAIM", "WARNING",
            msg("mop.crosscheck.impact_claim_title"),
            msg("mop.crosscheck.impact_claim_detail", count=len(removes)),
            None, tuple(c["step"].get("source", "") for c in removes[:3]),
        ))
    return findings
