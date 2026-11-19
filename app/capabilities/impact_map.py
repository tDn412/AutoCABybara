"""Impact map: every scheduled CR on the network inventory, grouped by night, with its blast radius.

Node effects are cached per (CR, source revision): only the cheap propagation is recomputed when the inventory
changes (DCIM sync, NMS status), so the map can follow live updates without re-reading Office files.
"""
from __future__ import annotations

import threading
from collections import Counter, OrderedDict, defaultdict
from datetime import datetime

from app.advisor.coordination import evaluate_coordination
from app.capabilities import blast_radius
from app.connectors import dcim, dcim_live, schedule
from app.context import cr_context
from app.text import msg

_effects: "OrderedDict[tuple, dict]" = OrderedDict()
_lock = threading.Lock()
MAX_CACHE = 64


def _time(text: str) -> datetime | None:
    try:
        return datetime.strptime(str(text).strip(), "%d/%m/%Y %H:%M:%S")
    except ValueError:
        return None


def _node_effects(cr: dict, revision: str, locator) -> dict:
    key = (cr["id"], revision)
    with _lock:
        if key in _effects:
            _effects.move_to_end(key)
            return _effects[key]
    ctx = cr_context.build(cr, locator)
    effects = blast_radius.node_effects(ctx["mops"])
    with _lock:
        _effects[key] = effects
        while len(_effects) > MAX_CACHE:
            _effects.popitem(last=False)
    return effects


def _service_sites(inv: dcim.Inventory) -> dict[str, str]:
    votes: dict[str, Counter] = defaultdict(Counter)
    for link in inv.links:
        if link["consumer"] in inv.services and link["provider"] in inv.devices:
            votes[link["consumer"]][inv.devices[link["provider"]].get("site", msg("capabilities.impact_map.site_unknown"))] += 1
    sites = {sid: v.most_common(1)[0][0] for sid, v in votes.items()}
    for link in inv.links:  # service fed by another service
        if link["consumer"] in inv.services and link["consumer"] not in sites and link["provider"] in sites:
            sites[link["consumer"]] = sites[link["provider"]]
    return sites


def build(repo, locator) -> dict:
    inv = dcim.inventory()
    if inv is None:
        return {"available": False}
    topology = inv.offline_topology()
    plan = schedule.offline_coordination(inv)
    crs = []
    for record in repo.list_studio_crs():
        if record.get("origin") != "LOCAL_FOLDER":
            continue
        start, end = _time(record.get("start_at", "")), _time(record.get("end_at", ""))
        if not start or not end:
            continue
        raw = repo.get_cr(record["id"]) or {}
        try:
            effects = _node_effects(record, raw.get("source_revision") or "", locator)
        except (ValueError, KeyError, OSError):
            continue
        coordination = evaluate_coordination(record["id"], plan, topology) if plan else None
        b = blast_radius.analyze(record["id"], None, inv, coordination, effects=effects)
        touched = sorted({n["asset_id"] for n in b["nodes"] if n["asset_id"] and n["effect"] != "OBSERVABILITY_ONLY"})
        crs.append({
            "cr_id": record["id"], "title": record.get("title", ""), "status": record.get("status", ""),
            "start_at": start.strftime("%Y-%m-%dT%H:%M"), "end_at": end.strftime("%Y-%m-%dT%H:%M"),
            "night": start.date().isoformat(),
            "touched": touched, "touched_effects": {n["asset_id"]: n["effect"] for n in b["nodes"] if n["asset_id"]},
            "affected": [d["id"] for d in b["downstream"]], "affected_effects": {d["id"]: d["effect"] for d in b["downstream"]},
            "protected": [p["id"] for p in b["protected"]], "via": {d["id"]: d["via"] for d in b["downstream"]},
            "not_found": [n["node"] for n in b["nodes"] if not n["asset_id"]],
            "peers_down": sorted({p for n in b["nodes"] for p in n.get("peers_down", [])}),
            "summary": b["summary"], "warnings": [{k: w[k] for k in ("code", "severity", "message")} for w in b["warnings"]],
            "conflicts": [c["cr_id"] for c in (coordination or {}).get("conflicts", [])],
        })
    crs.sort(key=lambda c: c["start_at"])
    nights = OrderedDict()
    for c in crs:
        nights.setdefault(c["night"], []).append(c["cr_id"])
    sites = _service_sites(inv)
    return {
        "available": True, "source": inv.source, "version": inv.version, "live_version": dcim_live.version(),
        "devices": [{"id": d["id"], "name": d["name"], "site": d.get("site", msg("capabilities.impact_map.site_unknown")), "role": d.get("role"), "vendor": d.get("vendor"),
                     "ha_group": inv.group_of.get(d["id"]), "status": d.get("status", "UP"), "status_reason": d.get("status_reason", "")}
                    for d in inv.devices.values()],
        "services": [{"id": s["id"], "name": s["name"], "site": sites.get(s["id"], msg("capabilities.impact_map.site_unknown")), "customers": s.get("customers"),
                      "criticality": s.get("criticality")} for s in inv.services.values()],
        "links": [{"from": l["provider"], "to": l["consumer"], "confirmed": bool(l.get("confirmed"))} for l in inv.links],
        "ha_groups": [{"id": g["id"], "name": g["name"], "mode": g["mode"], "members": g["members"]} for g in inv.ha_groups.values()],
        "crs": crs, "nights": [{"date": d, "crs": ids} for d, ids in nights.items()],
        "events": dcim_live.events_since(max(0, dcim_live.version() - 20)),
    }


DEMO_DEVICE = {"id": "PVN9103PEC03", "name": "PVN9103PEC03", "ip": "10.254.31.3", "role": "PE", "vendor": "Juniper",
               "site": msg("capabilities.impact_map.demo_device_site"), "region": msg("capabilities.impact_map.demo_device_region"), "confirmed": True}


def simulate(action: str, device: str = "") -> dict:
    """Demo stand-in for DCIM/NMS updates."""
    inv = dcim.inventory()
    if inv is None:
        raise ValueError(msg("capabilities.impact_map.error_no_dcim"))
    if action == "reset":
        return dcim_live.reset()
    if action == "add_device":
        if DEMO_DEVICE["id"] in inv.devices:
            raise ValueError(msg("capabilities.impact_map.error_device_exists", device=DEMO_DEVICE["id"]))
        return dcim_live.add_device(DEMO_DEVICE, [{"provider": DEMO_DEVICE["id"], "consumer": "svc_bgp_transit", "confirmed": True}])
    if device not in inv.devices:
        raise ValueError(msg("capabilities.impact_map.error_device_missing", device=device))
    if action == "device_down":
        return dcim_live.set_down(device, msg("capabilities.impact_map.reason_uplink_down"))
    if action == "device_up":
        return dcim_live.set_up(device)
    raise ValueError(msg("capabilities.impact_map.error_action_unsupported", action=action))
