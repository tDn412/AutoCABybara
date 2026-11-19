"""Live changes on top of the DCIM/NIMS inventory: device status from NMS (DOWN/UP) and devices added by DCIM.

The real connector will feed this from webhooks or periodic sync. In the demo the changes come from
POST /api/impact-map/simulate. Every change bumps the version; readers (impact map, blast radius, the SSE
stream) compare versions instead of holding references.
"""
from __future__ import annotations

import threading
from datetime import datetime, timezone

from app.text import msg

_lock = threading.Lock()
_state = {"version": 0, "down": {}, "added": [], "events": []}
MAX_EVENTS = 200


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def version() -> int:
    return _state["version"]


def snapshot() -> dict:
    with _lock:
        return {"version": _state["version"], "down": dict(_state["down"]), "added": list(_state["added"])}


def events_since(after: int) -> list[dict]:
    with _lock:
        return [e for e in _state["events"] if e["version"] > after]


def _emit(kind: str, message: str, **data) -> dict:
    _state["version"] += 1
    event = {"version": _state["version"], "kind": kind, "message": message, "at": _now(), **data}
    _state["events"] = (_state["events"] + [event])[-MAX_EVENTS:]
    return event


def set_down(device_id: str, reason: str) -> dict:
    with _lock:
        _state["down"][device_id] = {"reason": reason, "since": _now()}
        return _emit("DEVICE_DOWN", f"NMS: {device_id} DOWN ({reason})", device=device_id)


def set_up(device_id: str) -> dict:
    with _lock:
        _state["down"].pop(device_id, None)
        return _emit("DEVICE_UP", f"NMS: {device_id} UP", device=device_id)


def add_device(device: dict, links: list[dict]) -> dict:
    with _lock:
        _state["added"].append({"device": device, "links": links})
        return _emit("DEVICE_ADDED", msg("connectors.dcim_live.event_device_added", name=device["name"], site=device.get("site", "")), device=device["id"])


def reset() -> dict:
    with _lock:
        _state["down"].clear()
        _state["added"].clear()
        return _emit("RESET", msg("connectors.dcim_live.event_reset"))


def apply(doc: dict) -> dict:
    """The inventory document with the live changes applied (a new dict; the base is not modified)."""
    state = snapshot()
    if not state["version"]:
        return doc
    devices = [dict(d, status="DOWN", status_reason=state["down"][d["id"]]["reason"]) if d["id"] in state["down"] else d
               for d in doc.get("devices", [])]
    links = list(doc.get("links", []))
    for item in state["added"]:
        devices.append({**item["device"], "status": "DOWN" if item["device"]["id"] in state["down"] else "UP"})
        links += item["links"]
    return {**doc, "devices": devices, "links": links, "version": f"{doc.get('version', '')}+live{state['version']}"}
