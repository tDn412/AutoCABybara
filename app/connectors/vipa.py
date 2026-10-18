"""VIPA (network automation platform) as MCP-style tools. Demo implementation: read-only, outputs are simulated
from the DCIM inventory and marked MÔ PHỎNG. A real VIPA MCP server can replace it behind the same tool names.

Only read commands are accepted (show/display/get/ping/traceroute); anything that could change a device is refused
here, before any connector is involved.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path

from app.connectors.dcim import Inventory

READ_ONLY = re.compile(r"^(show|display|get|ping|traceroute|tracert)\b", re.I)
MARK = "[MÔ PHỎNG – VIPA demo, không phải dữ liệu thiết bị thật]"

TOOLS = [
    {"name": "vipa_get_node_info", "description": "Thông tin node trên VIPA/DCIM: hãng, vai trò, IP quản lý, site, cặp dự phòng, trạng thái kết nối VIPA.",
     "inputSchema": {"type": "object", "properties": {"node": {"type": "string", "description": "Tên node, ví dụ PDL9103DCS01"}}, "required": ["node"]}},
    {"name": "vipa_run_show", "description": "Chạy MỘT lệnh đọc (show/display/get/ping) trên node qua VIPA và trả kết quả. Lệnh thay đổi cấu hình bị từ chối.",
     "inputSchema": {"type": "object", "properties": {"node": {"type": "string"}, "command": {"type": "string", "description": "Lệnh đọc, ví dụ 'show ip route summary'"}},
                     "required": ["node", "command"]}},
    {"name": "vipa_get_running_config", "description": "Cấu hình đang chạy của node (có thể lọc theo từ khoá, ví dụ 'route' hoặc 'vlan').",
     "inputSchema": {"type": "object", "properties": {"node": {"type": "string"}, "section": {"type": "string"}}, "required": ["node"]}},
    {"name": "vipa_get_last_backup", "description": "Thời điểm và kích thước bản backup cấu hình gần nhất của node trên VIPA.",
     "inputSchema": {"type": "object", "properties": {"node": {"type": "string"}}, "required": ["node"]}},
]


def enabled() -> bool:
    return os.getenv("AUTOCAB_VIPA_SOURCE", "mock").strip().lower() != "off"


def _seed(*parts: str) -> int:
    return int(hashlib.sha256("|".join(parts).encode()).hexdigest()[:8], 16)


MOCK_FILE = Path(__file__).parent / "fixtures" / "vipa_mock.json"


@lru_cache(maxsize=2)
def _existing(path: str, _mtime: int) -> dict[str, list[str]]:
    return json.loads(Path(path).read_text(encoding="utf-8")).get("existing_config", {})


def existing_config() -> dict[str, list[str]]:
    """Config lines that the demo MOPs remove, i.e. lines present on the device before the change."""
    return _existing(str(MOCK_FILE), MOCK_FILE.stat().st_mtime_ns) if MOCK_FILE.is_file() else {}


class VipaMock:
    def __init__(self, inventory: Inventory | None):
        self.inv = inventory

    def _device(self, node: str) -> dict | None:
        if not self.inv:
            return None
        resolved = self.inv.resolve(node)
        return self.inv.asset(resolved["id"]) if resolved.get("id") else None

    def call(self, name: str, args: dict) -> dict:
        handler = {"vipa_get_node_info": self.node_info, "vipa_run_show": self.run_show,
                   "vipa_get_running_config": self.running_config, "vipa_get_last_backup": self.last_backup}.get(name)
        if handler is None:
            return {"error": f"Công cụ {name} không tồn tại."}
        node = str(args.get("node", "")).strip()
        device = self._device(node)
        if device is None:
            return {"error": f"VIPA không quản lý node \"{node}\" (không có trên DCIM/NIMS)."}
        return handler(device, args)

    def node_info(self, device: dict, _args: dict) -> dict:
        group = self.inv.group_of.get(device["id"])
        peers = [m for m in self.inv.ha_groups[group]["members"] if m != device["id"]] if group else []
        return {"note": MARK, "node": device["name"], "vendor": device.get("vendor"), "role": device.get("role"), "mgmt_ip": device.get("ip"),
                "site": device.get("site"), "region": device.get("region"), "ha_group": self.inv.ha_groups[group]["name"] if group else None,
                "ha_peers": peers, "vipa_reachable": True, "tacacs_profile": "VIPA-RO", "last_seen": "2026-10-15 08:00:00"}

    def last_backup(self, device: dict, _args: dict) -> dict:
        seed = _seed(device["id"], "backup")
        when = datetime(2026, 10, 15, 2, 0) - timedelta(hours=seed % 30, minutes=seed % 60)
        return {"note": MARK, "node": device["name"], "last_backup": when.strftime("%d/%m/%Y %H:%M"), "size_kb": 40 + seed % 400,
                "storage": f"vipa-backup://{device['site']}/{device['name']}/{when:%Y%m%d%H%M}.cfg"}

    def running_config(self, device: dict, args: dict) -> dict:
        lines = _config(device, self.inv)
        section = str(args.get("section", "")).strip().lower()
        if section:
            lines = [line for line in lines if section in line.lower()] or [f"! không có dòng nào chứa '{section}'"]
        return {"note": MARK, "node": device["name"], "config": "\n".join(lines[:200])}

    def run_show(self, device: dict, args: dict) -> dict:
        command = str(args.get("command", "")).strip()
        if not command or "\n" in command or ";" in command or not READ_ONLY.match(command):
            return {"error": "VIPA demo chỉ cho phép một lệnh đọc (show/display/get/ping/traceroute); lệnh thay đổi cấu hình bị từ chối."}
        return {"note": MARK, "node": device["name"], "command": command, "output": _show(device, command, self.inv)}


def _interfaces(device: dict) -> list[tuple[str, str, str]]:
    vendor, seed = device.get("vendor"), _seed(device["id"])
    names = {"Juniper": ["xe-0/0/0", "xe-0/0/1", "ae0", "lo0"], "Huawei": ["XGigabitEthernet0/0/1", "XGigabitEthernet0/0/2", "Eth-Trunk1", "LoopBack0"],
             "Fortinet": ["port1", "port2", "x1", "mgmt"]}.get(vendor, ["Ethernet1/1", "Ethernet1/2", "port-channel10", "loopback0"])
    return [(n, "up", f"10.{seed % 200}.{i}.1") for i, n in enumerate(names, 1)]


def _config(device: dict, inv: Inventory | None) -> list[str]:
    return _base_config(device) + existing_config().get(device["id"], [])


def _base_config(device: dict) -> list[str]:
    vendor, name, ip = device.get("vendor"), device["name"], device.get("ip")
    seed = _seed(name)
    routes = [f"10.{(seed + i) % 250}.0.0" for i in range(3)]
    if vendor == "Juniper":
        return [f"set system host-name {name}", f"set interfaces fxp0 unit 0 family inet address {ip}/24"] + \
               [f"set interfaces {n} unit 0 family inet address {a}/30" for n, _, a in _interfaces(device)] + \
               [f"set routing-options static route {r}/16 next-hop 10.254.0.{i + 1}" for i, r in enumerate(routes)] + \
               ["set protocols bgp group TRANSIT type external", "set protocols bgp group TRANSIT peer-as 65001"]
    if vendor == "Huawei":
        return [f"sysname {name}", "vlan batch 10 20 242 702"] + \
               [f"interface {n}\n ip address {a} 255.255.255.252" for n, _, a in _interfaces(device)] + \
               [f"ip route-static {r} 255.255.0.0 10.254.0.{i + 1}" for i, r in enumerate(routes)]
    if vendor == "Fortinet":
        return [f"config system global\n    set hostname \"{name}\"\nend", "config router static"] + \
               [f"    edit {i + 1}\n        set dst {r} 255.255.0.0\n        set gateway 10.254.0.{i + 1}\n    next" for i, r in enumerate(routes)] + ["end"]
    return [f"hostname {name}", f"interface mgmt0\n  ip address {ip}/24"] + \
           [f"interface {n}\n  ip address {a}/30" for n, _, a in _interfaces(device)] + \
           [f"ip route {r}/16 10.254.0.{i + 1}" for i, r in enumerate(routes)] + ["vlan 10,20,242", "router bgp 7552"]


def _show(device: dict, command: str, inv: Inventory | None) -> str:
    c, vendor, name, seed = command.lower(), device.get("vendor"), device["name"], _seed(device["id"])
    uptime = f"{120 + seed % 300} days"
    if "version" in c or "system status" in c:
        return {"Juniper": f"Hostname: {name}\nModel: mx480\nJunos: 21.2R3-S4.8\nUptime: {uptime}",
                "Huawei": f"Huawei Versatile Routing Platform Software\nVRP (R) software, Version 8.180\n{name} uptime is {uptime}",
                "Fortinet": f"Version: FortiGate-1500D v6.4.12\nHostname: {name}\nUptime: {uptime}"}.get(
            vendor, f"Cisco Nexus Operating System (NX-OS) Software\n  NXOS: version 9.3(8)\n  {name} uptime is {uptime}")
    if "route" in c and ("summary" in c or "statistics" in c):
        total = 800 + seed % 5000
        return f"Route table summary ({name})\n  static: {12 + seed % 20}\n  connected: {30 + seed % 40}\n  bgp: {total}\n  total: {total + 60}"
    if "bgp" in c:
        return "Neighbor        AS     State/PfxRcd\n" + "\n".join(f"10.254.{i}.{seed % 200}   6500{i}   {1000 + (seed >> i) % 9000}" for i in range(1, 4))
    if "interface" in c or "terse" in c:
        return "Interface              Status   Address\n" + "\n".join(f"{n:<22} {s:<8} {a}" for n, s, a in _interfaces(device))
    if "vlan" in c:
        return "VLAN  Name                Status\n10    MGMT                active\n20    SERVER              active\n242   INTRANET_OLD        active"
    if "running" in c or "current-configuration" in c or "configuration" in c:
        return "\n".join(_config(device, inv)[:60])
    if c.startswith(("ping", "traceroute", "tracert")):
        return "Success rate is 100 percent (5/5), round-trip min/avg/max = 1/1/2 ms"
    return f"% Lệnh đọc hợp lệ nhưng VIPA demo chưa có dữ liệu mô phỏng cho \"{command}\"."
