"""Deterministic risk classification of network CLI commands (IOS-XR, VRP, JunOS, FortiOS).

No LLM is involved: a command is never judged safe because a model said so. Anything
not recognised is UNCLASSIFIED and goes to an engineer.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from app.text import msg

READ_ONLY = "READ_ONLY"
CONFIG = "CONFIG"
SERVICE_IMPACT = "SERVICE_IMPACT"
DESTRUCTIVE = "DESTRUCTIVE"
REBOOT = "REBOOT"
CONTEXT = "CONTEXT"
UNCLASSIFIED = "UNCLASSIFIED"

_READ = re.compile(r"^(show|display|ping|traceroute|tracert|monitor\s+interface|dir|more|get\s+\S+|diag(nose)?\s+(sys|ip|debug\s+info))\b", re.I)
# Mode switches and config saves change the CLI context; the real change is the command after them.
_CONTEXT = re.compile(r"^(end|exit|quit|return|conf(ig(ure)?)?(\s+(t|terminal))?|config(ure)?\s+(?!replace\b)[a-z][a-z-]*(\s+[a-z][a-z-]*)*|system-view|enable|"
                      r"copy\s+running-config\s+startup-config|write(\s+memory)?|save(\s+force)?|commit)\s*$", re.I)
_REBOOT = re.compile(r"^(reload|reboot|restart\s+(system|device)|request\s+system\s+reboot|execute\s+reboot|poweroff)\b", re.I)
_DESTRUCTIVE = re.compile(
    r"^(write\s+erase|erase\s+(startup|nvram|flash)|format\b|delete\s+/?(force|recursive)?\S*\s*(flash|disk|harddisk|bootflash)|"
    r"request\s+system\s+zeroize|reset\s+saved-configuration|factory-?reset|execute\s+factory-?reset|commit\s+replace|"
    r"no\s+router\s+bgp|undo\s+bgp\b|delete\s+(protocols|routing-instances)\s*$)", re.I)
_SERVICE = re.compile(
    r"^(shutdown|interface\s+\S+.*\bshutdown\b|clear\s+(ip\s+)?bgp|reset\s+bgp|clear\s+ospf|reset\s+ospf|"
    r"no\s+ip\s+route|undo\s+ip\s+route-static|no\s+router\s+(ospf|isis)|undo\s+(ospf|isis)\b|"
    r"no\s+(vrf|ip\s+vrf)|undo\s+ip\s+vpn-instance|deactivate\b|no\s+(neighbor|network)\b|undo\s+(peer|network)\b|"
    r"no\s+interface\b|set\s+status\s+down)", re.I)
_CONFIG = re.compile(
    r"^(set|delete|edit|config(ure)?|interface|router|ip|ipv4|ipv6|vrf|vlan|route-policy|route-map|prefix-list|ip-prefix|"
    r"neighbor|network|description|commit|no\s+\S+|undo\s+\S+|system-view|sysname|bgp|ospf|isis|acl|firewall|policy|"
    r"address|service|end|exit|quit|write|copy)\b", re.I)
_BROAD = re.compile(r"(\*|\ball\b|\bany\b)\s*$|\bclear\b.*\*|\breset\b.*\ball\b", re.I)
_ISOLATE = re.compile(r"\bshutdown\b|\bisolate\b|overload|set-overload|max-metric|ip\s+ospf\s+cost\s+\d{4,}|ospf\s+cost\s+\d{4,}|"
                      r"\bcost\s+65535\b|local-preference\s+0|deactivate\b", re.I)


@dataclass(frozen=True)
class RiskFinding:
    step_uid: str | None
    code: str
    severity: str
    title: str
    detail: str


def classify(command: str) -> str:
    cmd = " ".join((command or "").strip().split())
    if not cmd:
        return UNCLASSIFIED
    if _READ.match(cmd):
        return READ_ONLY
    if _CONTEXT.match(cmd):
        return CONTEXT
    if _REBOOT.match(cmd):
        return REBOOT
    if _DESTRUCTIVE.match(cmd):
        return DESTRUCTIVE
    if _SERVICE.match(cmd):
        return SERVICE_IMPACT
    if _CONFIG.match(cmd):
        return CONFIG
    return UNCLASSIFIED


def _is_isolation(command: str, kind: str) -> bool:
    cmd = " ".join(command.split())
    if re.match(r"^(no\s+shutdown|undo\s+shutdown)\b", cmd, re.I):
        return False
    return kind in (SERVICE_IMPACT, CONFIG) and bool(_ISOLATE.search(cmd))


def assess_steps(steps: list[dict]) -> list[RiskFinding]:
    """Context rules over one MOP's ordered steps (dicts with phase/command/node/uid)."""
    findings: list[RiskFinding] = []
    isolated_nodes: set[str] = set()
    isolated_any = False
    for step in steps:
        command, phase = str(step.get("command") or ""), step.get("phase")
        uid, node = step.get("uid"), str(step.get("node") or "")
        if not command.strip():
            continue
        kind = classify(command)
        where = f"{node}: " if node else ""
        if phase in ("before", "after") and kind in (CONFIG, SERVICE_IMPACT, DESTRUCTIVE, REBOOT):
            findings.append(RiskFinding(uid, "RISK-WRITE-IN-CHECK", "ERROR",
                msg("mop.command_risk.write_in_check_title"),
                msg("mop.command_risk.write_in_check_detail", where=where, command=command, kind=kind)))
            continue
        if phase != "change":
            continue
        if _is_isolation(command, kind):
            isolated_nodes.add(node)
            isolated_any = True
        if kind == REBOOT and not (node in isolated_nodes or (not node and isolated_any)):
            findings.append(RiskFinding(uid, "RISK-NO-ISOLATION", "ERROR",
                msg("mop.command_risk.no_isolation_title"),
                msg("mop.command_risk.no_isolation_detail", where=where, command=command)))
        elif kind == DESTRUCTIVE:
            findings.append(RiskFinding(uid, "RISK-DESTRUCTIVE", "ERROR",
                msg("mop.command_risk.destructive_title"),
                msg("mop.command_risk.destructive_detail", where=where, command=command)))
        elif kind == SERVICE_IMPACT:
            if _BROAD.search(" ".join(command.split())):
                findings.append(RiskFinding(uid, "RISK-BROAD-SCOPE", "WARNING",
                    msg("mop.command_risk.broad_scope_title"),
                    msg("mop.command_risk.broad_scope_detail", where=where, command=command)))
            else:
                findings.append(RiskFinding(uid, "RISK-SERVICE-IMPACT", "WARNING",
                    msg("mop.command_risk.service_impact_title"),
                    msg("mop.command_risk.service_impact_detail", where=where, command=command)))
        elif kind == UNCLASSIFIED:
            findings.append(RiskFinding(uid, "RISK-UNCLASSIFIED", "INFO",
                msg("mop.command_risk.unclassified_title"),
                msg("mop.command_risk.unclassified_detail", where=where, command=command)))
    return findings
