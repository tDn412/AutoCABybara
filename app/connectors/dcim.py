"""DCIM/NIMS inventory: devices, services, dependencies, redundancy groups and per-region counts.

Until the real connector exists the inventory comes from a demo file (fixtures/dcim_mock.json, built by
scripts/build_demo_topology.py). `AUTOCAB_DCIM_SOURCE=off` disables it; impact analysis then needs a
topology entered by the BO, as before.
"""
from __future__ import annotations

import json
import os
from functools import lru_cache
from ipaddress import ip_address
from pathlib import Path

from app.advisor.topology import Asset, Dependency, OfflineTopology

MOCK_FILE = Path(__file__).parent / 'fixtures' / 'dcim_mock.json'


def enabled() -> bool:
    return os.getenv('AUTOCAB_DCIM_SOURCE', 'mock').strip().lower() != 'off'


def document() -> dict | None:
    """The raw inventory document (what an advisory request carries), or None when disabled."""
    if not enabled() or not MOCK_FILE.is_file():
        return None
    from app.connectors import dcim_live
    return dcim_live.apply(_load(str(MOCK_FILE), MOCK_FILE.stat().st_mtime_ns))


@lru_cache(maxsize=4)
def _load(path: str, _mtime: int) -> dict:
    return json.loads(Path(path).read_text(encoding='utf-8'))


def _norm_ip(value: str) -> str:
    try:
        return str(ip_address(str(value).strip()))
    except ValueError:
        return ''


class Inventory:
    """Read-only view over an inventory document."""

    def __init__(self, doc: dict):
        self.doc = doc
        self.source = doc.get('source', 'DCIM')
        self.version = doc.get('version', '')
        self.devices = {d['id']: d for d in doc.get('devices', [])}
        self.services = {s['id']: s for s in doc.get('services', [])}
        self.links = doc.get('links', [])
        self.ha_groups = {g['id']: g for g in doc.get('ha_groups', [])}
        self.group_of = {member: g['id'] for g in doc.get('ha_groups', []) for member in g['members']}
        self.region_counts = doc.get('region_counts', {})
        self.down = {d['id'] for d in self.devices.values() if d.get('status') == 'DOWN'}
        self._by_name = {d['name'].casefold(): d['id'] for d in self.devices.values()}
        self._by_ip: dict[str, list[str]] = {}
        for d in self.devices.values():
            if _norm_ip(d.get('ip', '')):
                self._by_ip.setdefault(_norm_ip(d['ip']), []).append(d['id'])

    def asset(self, asset_id: str) -> dict:
        return self.devices.get(asset_id) or self.services.get(asset_id) or {'id': asset_id, 'name': asset_id}

    def kind(self, asset_id: str) -> str:
        return 'SERVICE' if asset_id in self.services else 'DEVICE'

    def resolve(self, name: str, ip: str = '') -> dict:
        """MATCHED by name; MATCHED_BY_IP when the MOP name differs from the inventory; else NOT_FOUND / AMBIGUOUS."""
        found = self._by_name.get(str(name).strip().casefold())
        if found:
            return {'status': 'MATCHED', 'id': found}
        by_ip = self._by_ip.get(_norm_ip(ip), []) if ip else []
        if len(by_ip) == 1:
            return {'status': 'MATCHED_BY_IP', 'id': by_ip[0]}
        if len(by_ip) > 1:
            return {'status': 'AMBIGUOUS', 'id': None, 'candidates': by_ip}
        return {'status': 'NOT_FOUND', 'id': None}

    def offline_topology(self) -> OfflineTopology:
        """The same inventory in the engine's evidence-bound topology model."""
        assets = [Asset(id=d['id'], name=d['name'], ip=_norm_ip(d.get('ip', '')) or None, site=d.get('site'),
                        kind='DEVICE', confirmed=bool(d.get('confirmed')), evidence_refs=[f'DCIM:{d["id"]}'])
                  for d in self.devices.values()]
        assets += [Asset(id=s['id'], name=s['name'], kind='SERVICE', confirmed=True, evidence_refs=[f'DCIM:{s["id"]}'])
                   for s in self.services.values()]
        deps = [Dependency(provider=l['provider'], consumer=l['consumer'], confirmed=bool(l.get('confirmed')),
                           evidence_refs=[f'DCIM:link:{l["provider"]}->{l["consumer"]}'] if l.get('confirmed') else [])
                for l in self.links]
        return OfflineTopology(version=self.version or 'unknown', source=self.source, scope=self.doc.get('scope', ''),
                               coverage_complete=bool(self.doc.get('coverage_complete')), assets=assets, dependencies=deps)


def inventory() -> Inventory | None:
    doc = document()
    return Inventory(doc) if doc else None
