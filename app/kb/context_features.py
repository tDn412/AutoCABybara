"""Context features of a CR. No LLM calls; reads only the CRContext (and DCIM when available)."""
from __future__ import annotations

import re

from app.kb.schemas import CRFeatures
from app.mop.command_risk import READ_ONLY, REBOOT, classify
from app.text import terms

SCOPE_DOMAIN = {"IP": "IP"}   # GNOC domain label -> bucket name; unknown labels are kept upper-cased

# Order matters: the earlier pattern wins. A write command matching no pattern -> other_config.
_ACTIONS = [
    ("route_change", re.compile(r"^(no\s+|undo\s+)?ip\s+route(-static)?\b|^(no\s+|undo\s+)?ipv6\s+route\b|^set\s+routing-options\s+static|^set\s+(gateway|dst|device)\b", re.I)),
    ("bgp_change", re.compile(r"^(no\s+|undo\s+)?(router\s+bgp|bgp\b|neighbor\b|peer\b)|^set\s+protocols\s+bgp", re.I)),
    ("routing_protocol_change", re.compile(r"^(no\s+|undo\s+)?(router\s+(ospf|isis|eigrp)\b|address-family\b|ip\s+ospf\b|ip\s+router\s+ospf\b|router-id\b)|^set\s+protocols\s+(ospf|isis|ldp|mpls)", re.I)),
    ("software_upgrade", re.compile(r"^(install\b|boot\s+(system|image)|upgrade\b|request\s+system\s+software|copy\s+\S+\s+(flash|bootflash))", re.I)),
    ("acl_policy_change", re.compile(r"^(no\s+|undo\s+)?((ip\s+|ipv6\s+)?(access-list|prefix-list)|ip\s+access-list|acl\b|route-map|route-policy|ip-prefix|policy\b|firewall\b)"
                                   r"|^(set|delete)\s+(policy-options|firewall)\b|^end-(set|policy)\b|^set\s+(community|local-preference|metric|as-path)\b|^(no\s+)?ip\s+(extcommunity-list|community-list|as-path)\b", re.I)),
    ("vlan_change", re.compile(r"^(no\s+|undo\s+)?(vlan\b|(member\s+)?vni\b)", re.I)),
    ("interface_change", re.compile(r"^(no\s+|undo\s+)?(interface\b|shutdown\b|ip\s+address\b|switchport\b|channel-group\b|description\b|ip(v6)?\s+(redirects|forward)\b)"
                                    r"|^(set|delete)\s+interfaces?\b|^set\s+(ip|allowaccess|vlanid|vlanforward|role|description|interface)\b", re.I)),
    ("vrf_change", re.compile(r"^(no\s+|undo\s+)?(vrf\b|ip\s+vrf\b|ip\s+vpn-instance\b)|^(set|delete)\s+(routing-instances|groups\s+\S+\s+routing-instances)\b", re.I)),
    ("service_config", re.compile(r"^(set|delete)\s+services\b", re.I)),
    ("system_config", re.compile(r"^(set|delete)\s+(system|event-options)\b|^set\s+cli\b|^deactivate\s+(chassis|system|routing-options)\b", re.I)),
]
# Context-switch or save/commit commands: not a change operation
_NO_ACTION = re.compile(r"^(end|exit|quit|return|configure\s+terminal|conf\s+t|system-view|enable|edit\s+\S+|commit(\s+\S+)*|write(\s+mem(ory)?)?|save(\s+force)?|"
                        r"copy\s+run(ning-config)?\s+start(up-config)?)$", re.I)


def _action_of(command: str) -> str | None:
    cmd = " ".join((command or "").split())
    if not cmd or _NO_ACTION.match(cmd):
        return None
    kind = classify(cmd)
    if kind == READ_ONLY:
        return None
    if kind == REBOOT:
        return "reload"
    for name, pattern in _ACTIONS:
        if pattern.match(cmd):
            return name
    return "other_config" if kind not in ("CONTEXT", "UNCLASSIFIED") else None


def features(ctx: dict, inventory=None) -> CRFeatures:
    """ctx: CRContext (app.context.cr_context.build); inventory: connectors.dcim.Inventory or None."""
    gnoc = ctx.get("gnoc") or {}
    scope = str(gnoc.get("scope") or "").strip().upper()
    domain = SCOPE_DOMAIN.get(scope, scope) if scope else "UNKNOWN"

    actions = {a for m in ctx.get("mops", []) for s in m.get("steps", []) if s.get("phase") == "change" and (a := _action_of(s.get("command", "")))}

    roles, vendors, ha = set(), set(), False
    changed_nodes = {(s.get("node"), s.get("ip")) for m in ctx.get("mops", []) for s in m.get("steps", []) if s.get("phase") == "change" and s.get("node")}
    ips = {n["name"]: n.get("ip", "") for n in ctx.get("nodes", [])}
    for name, ip in changed_nodes:
        device = None
        if inventory is not None:
            found = inventory.resolve(name, ip or ips.get(name, ""))
            if found.get("id"):
                device = inventory.asset(found["id"])
                ha = ha or found["id"] in inventory.group_of
        roles.add((device or {}).get("role") or "UNKNOWN")
        if device and device.get("vendor"):
            vendors.add(device["vendor"])
    return CRFeatures(domain=domain, actions=tuple(sorted(actions)), node_roles=tuple(sorted(roles)), vendors=tuple(sorted(vendors)),
                      has_ha_pair=ha, first_time=str(gnoc.get("first_time") or "").strip().lower() in terms("kb.context_features.first_time_true_values"))
