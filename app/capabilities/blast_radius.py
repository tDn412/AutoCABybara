"""Blast radius of a CR on the DCIM inventory, with redundancy and the hard cases a CAB reviewer must see.

Deterministic: the effect of each node comes from its change commands (app/mop/command_risk), never from an LLM,
and is labelled INFERRED so it is not mistaken for a BO confirmation.

Propagation: a consumer depends on "slots" of providers. Members of one redundancy group form one slot (any of
them is enough); every other provider is a slot of its own (all are needed). A consumer is EXPOSED when a whole
slot is affected and inherits the weakest effect of that slot; when only part of a slot is affected it is
PROTECTED and the impact stops there.
"""
from __future__ import annotations

from collections import defaultdict

from app.connectors.dcim import Inventory
from app.mop.command_risk import classify
from app.text import msg, term, terms

NODE_UNAVAILABLE, SERVICE_DEGRADATION, CONFIG_CHANGE, OBSERVABILITY_ONLY = (
    'NODE_UNAVAILABLE', 'SERVICE_DEGRADATION', 'CONFIG_CHANGE', 'OBSERVABILITY_ONLY')
RANK = {OBSERVABILITY_ONLY: 0, CONFIG_CHANGE: 1, SERVICE_DEGRADATION: 2, NODE_UNAVAILABLE: 3}
EFFECT_OF_CLASS = {'REBOOT': NODE_UNAVAILABLE, 'DESTRUCTIVE': NODE_UNAVAILABLE, 'SERVICE_IMPACT': SERVICE_DEGRADATION,
                   'CONFIG': CONFIG_CHANGE, 'UNCLASSIFIED': CONFIG_CHANGE}
EFFECT_LABEL = {NODE_UNAVAILABLE: msg('capabilities.blast_radius.effect_label_node_unavailable'),
                SERVICE_DEGRADATION: msg('capabilities.blast_radius.effect_label_service_degradation'),
                CONFIG_CHANGE: msg('capabilities.blast_radius.effect_label_config_change'),
                OBSERVABILITY_ONLY: msg('capabilities.blast_radius.effect_label_observability_only')}
IMPACT_LABEL = {NODE_UNAVAILABLE: msg('capabilities.blast_radius.impact_label_node_unavailable'),
                SERVICE_DEGRADATION: msg('capabilities.blast_radius.impact_label_service_degradation'),
                CONFIG_CHANGE: msg('capabilities.blast_radius.impact_label_config_change')}
DISRUPTIVE = {NODE_UNAVAILABLE, SERVICE_DEGRADATION}
LARGE_SCOPE = 50


def node_effects(scripts: list[dict]) -> dict[str, dict]:
    """Per MOP node: worst inferred effect over its change steps, with the commands behind it."""
    out: dict[str, dict] = {}
    listed_ip = {str(n.get('name', '')).strip(): n.get('ip') or '' for script in scripts for n in script.get('nodes', [])}
    for script in scripts:
        for step in script.get('steps', []):
            node = str(step.get('node') or '').strip()
            if not node or node == term('compat.bo_parser.unknown_node'):
                continue
            entry = out.setdefault(node, {'node': node, 'ip': step.get('ip') or listed_ip.get(node, ''), 'effect': OBSERVABILITY_ONLY,
                                          'change_steps': 0, 'basis': [], 'step_uids': []})
            entry['ip'] = entry['ip'] or step.get('ip') or ''
            if step.get('phase') != 'change' or not step.get('command'):
                continue
            entry['change_steps'] += 1
            entry['step_uids'].append(step.get('uid'))
            effect = EFFECT_OF_CLASS.get(classify(step['command']), OBSERVABILITY_ONLY)
            if RANK[effect] > RANK[entry['effect']]:
                entry['effect'], entry['basis'] = effect, []
            if effect == entry['effect'] and len(entry['basis']) < 3:
                entry['basis'].append({'command': str(step['command'])[:160], 'source': step.get('source', '')})
    return out


def analyze(cr_id: str, scripts: list[dict] | None, inv: Inventory, coordination: dict | None = None,
            effects: dict[str, dict] | None = None) -> dict:
    """effects: precomputed node_effects(scripts), so a caller can keep them across inventory versions."""
    nodes = effects if effects is not None else node_effects(scripts or [])
    touched: dict[str, str] = {}               # inventory id -> effect
    node_rows = []
    for item in nodes.values():
        resolved = inv.resolve(item['node'], item['ip'])
        row = {**item, 'resolution': resolved['status'], 'asset_id': resolved.get('id'),
               'candidates': resolved.get('candidates', []), 'effect_basis': 'INFERRED_FROM_COMMANDS'}
        if resolved.get('id'):
            device = inv.asset(resolved['id'])
            row.update(role=device.get('role'), vendor=device.get('vendor'), site=device.get('site'))
            current = touched.get(resolved['id'], OBSERVABILITY_ONLY)
            touched[resolved['id']] = max(current, item['effect'], key=RANK.get)
        node_rows.append(row)

    providers: dict[str, list[dict]] = defaultdict(list)
    consumers: dict[str, list[dict]] = defaultdict(list)
    for link in inv.links:
        providers[link['consumer']].append(link)
        consumers[link['provider']].append(link)

    affected = {asset: {'effect': effect, 'depth': 0, 'via': []} for asset, effect in touched.items() if effect != OBSERVABILITY_ONLY}
    protected: dict[str, dict] = {}
    unverified = []
    changed = True
    while changed:
        changed = False
        frontier = {c['consumer'] for a in affected for c in consumers.get(a, [])}
        for consumer in sorted(frontier):
            slots: dict[str, list[str]] = defaultdict(list)
            for link in providers[consumer]:
                if not link.get('confirmed'):
                    continue
                slots[inv.group_of.get(link['provider'], link['provider'])].append(link['provider'])
            # a member already DOWN (NMS) counts as unavailable, but only the CR's own changes make a slot exposed
            unavailable = lambda m: m in affected or m in inv.down
            exposed = [members for members in slots.values() if all(unavailable(m) for m in members) and any(m in affected for m in members)]
            if exposed:
                level = lambda m: affected[m]['effect'] if m in affected else NODE_UNAVAILABLE
                effect = max((min((level(m) for m in members), key=RANK.get) for members in exposed), key=RANK.get)
                via = sorted({m for members in exposed for m in members})
                depth = 1 + min(affected[m]['depth'] for m in via if m in affected)
                if consumer not in affected or RANK[effect] > RANK[affected[consumer]['effect']]:
                    affected[consumer] = {'effect': effect, 'depth': depth, 'via': via}
                    protected.pop(consumer, None)
                    changed = True
            elif consumer not in affected and any(m in affected for members in slots.values() for m in members):
                hit = sorted(m for members in slots.values() for m in members if m in affected)
                protected[consumer] = {'via': hit, 'effect': max((affected[m]['effect'] for m in hit), key=RANK.get)}
    for asset in affected:
        for link in consumers.get(asset, []):
            if not link.get('confirmed'):
                unverified.append({'provider': link['provider'], 'consumer': link['consumer']})

    def described(asset_id: str, info: dict) -> dict:
        asset = inv.asset(asset_id)
        return {'id': asset_id, 'name': asset.get('name', asset_id), 'kind': inv.kind(asset_id), 'role': asset.get('role'),
                'customers': asset.get('customers'), 'criticality': asset.get('criticality'), **info,
                'impact': IMPACT_LABEL.get(info['effect'], '')}

    downstream = [described(a, i) for a, i in affected.items() if a not in touched]
    services = [d for d in downstream if d['kind'] == 'SERVICE']
    protected_rows = [described(a, i) for a, i in protected.items()]

    redundancy = []
    for group_id, group in inv.ha_groups.items():
        hit = [m for m in group['members'] if m in touched]
        if hit:
            efx = [touched[m] for m in hit]
            redundancy.append({'group': group_id, 'name': group['name'], 'mode': group['mode'], 'members': group['members'],
                               'touched': hit, 'all_touched': len(hit) == len(group['members']),
                               'disruptive_all': len(hit) == len(group['members']) and all(e in DISRUPTIVE for e in efx)})
    for row in node_rows:
        group = inv.group_of.get(row.get('asset_id') or '')
        peers = [m for m in inv.ha_groups[group]['members'] if m != row.get('asset_id')] if group else []
        row['peers_down'] = [m for m in peers if m in inv.down]
        row['redundancy'] = ('SPOF' if not group else
                             'PEER_DOWN' if row['peers_down'] and all(m in touched or m in inv.down for m in peers) else
                             'PEER_ALSO_TOUCHED' if all(m in touched for m in inv.ha_groups[group]['members']) else 'PEER_AVAILABLE')
        row['ha_group'] = group

    warnings = _warnings(node_rows, redundancy, services, unverified, coordination, inv, affected)
    resolved_rows = [r for r in node_rows if r.get('asset_id')]
    return {
        'cr_id': cr_id, 'source': inv.source, 'version': inv.version, 'coverage_complete': bool(inv.doc.get('coverage_complete')),
        'nodes': sorted(node_rows, key=lambda r: (-RANK[r['effect']], r['node'])),
        'downstream': sorted(downstream, key=lambda d: (d['kind'] != 'SERVICE', -RANK[d['effect']], d['depth'], d['name'])),
        'protected': protected_rows, 'redundancy': redundancy, 'unverified_links': unverified,
        'coordination': coordination or {}, 'warnings': warnings,
        'rule_fields': _rule_fields(resolved_rows, node_rows, redundancy, inv,
                                    sum(d.get('customers') or 0 for d in downstream if d['kind'] == 'SERVICE' and d['effect'] in DISRUPTIVE)),
        'summary': {
            'nodes': len(node_rows), 'resolved': len(resolved_rows),
            'not_found': sum(r['resolution'] in ('NOT_FOUND', 'AMBIGUOUS') for r in node_rows),
            'name_mismatch': sum(r['resolution'] == 'MATCHED_BY_IP' for r in node_rows),
            'disruptive_nodes': sum(r['effect'] in DISRUPTIVE for r in node_rows),
            'services': len(services), 'services_disrupted': sum(s['effect'] in DISRUPTIVE for s in services),
            'customers': sum(s.get('customers') or 0 for s in services if s['effect'] in DISRUPTIVE),
            'protected': len(protected_rows), 'max_depth': max((d['depth'] for d in downstream), default=0),
            'conflicts': len((coordination or {}).get('conflicts', [])),
        },
        'graph': _graph(inv, touched, affected, protected),
    }


def _warnings(node_rows, redundancy, services, unverified, coordination, inv, affected) -> list[dict]:
    out = []

    def add(code, severity, message, refs):
        out.append({'code': code, 'severity': severity, 'message': message, 'refs': refs})

    for row in node_rows:
        downstream = [c['consumer'] for c in inv.links if c['provider'] == row.get('asset_id')]
        if row['redundancy'] == 'SPOF' and row['effect'] in DISRUPTIVE and row.get('asset_id') and downstream:
            add('SPOF_DISRUPTIVE', 'HIGH', msg('capabilities.blast_radius.warning_spof_disruptive',
                node=row['node'], effect_label=EFFECT_LABEL[row['effect']]), [row['node']])
    for row in node_rows:
        if row.get('redundancy') == 'PEER_DOWN' and row['effect'] != OBSERVABILITY_ONLY:
            add('PEER_DOWN', 'HIGH', msg('capabilities.blast_radius.warning_peer_down',
                peers=', '.join(row['peers_down']), asset_id=row['asset_id'], effect_label=EFFECT_LABEL[row['effect']], node=row['node']),
                [row['node'], *row['peers_down']])
    for group in redundancy:
        if group['disruptive_all']:
            add('HA_BOTH_DISRUPTED', 'HIGH', msg('capabilities.blast_radius.warning_ha_both_disrupted',
                count=len(group['members']), name=group['name']), group['members'])
    configured = [g for g in redundancy if g['all_touched'] and not g['disruptive_all']]
    if configured:
        names = ', '.join(g['name'] for g in configured[:4]) + (msg('capabilities.blast_radius.warning_ha_both_configured_more_suffix', count=len(configured) - 4) if len(configured) > 4 else '')
        add('HA_BOTH_CONFIGURED', 'MEDIUM', msg('capabilities.blast_radius.warning_ha_both_configured', count=len(configured), names=names),
            [m for g in configured for m in g['members']])
    renamed = [r for r in node_rows if r['resolution'] == 'MATCHED_BY_IP']
    if renamed:
        pairs = '; '.join(msg('capabilities.blast_radius.name_mismatch_pair', node=r['node'], asset_id=r['asset_id']) for r in renamed[:5]) + \
            (msg('capabilities.blast_radius.warning_name_mismatch_more_suffix', count=len(renamed) - 5) if len(renamed) > 5 else '')
        add('NAME_MISMATCH', 'MEDIUM', msg('capabilities.blast_radius.warning_name_mismatch', count=len(renamed), pairs=pairs), [r['node'] for r in renamed])
    for row in node_rows:
        if row['resolution'] in ('NOT_FOUND', 'AMBIGUOUS'):
            add('NODE_NOT_IN_INVENTORY', 'MEDIUM', msg('capabilities.blast_radius.warning_node_not_in_inventory', node=row['node'])
                + (msg('capabilities.blast_radius.warning_node_not_in_inventory_candidates_suffix', candidates=', '.join(row['candidates'])) if row['candidates'] else '')
                + msg('capabilities.blast_radius.warning_node_not_in_inventory_tail'), [row['node']])
    for service in services:
        if service['effect'] in DISRUPTIVE and service.get('criticality') in terms('capabilities.blast_radius.criticality_high'):
            customers = f'{service.get("customers") or 0:,}'.replace(',', '.')
            add('CRITICAL_SERVICE', 'HIGH', msg('capabilities.blast_radius.warning_critical_service',
                name=service['name'], criticality=service['criticality'], customers=customers, impact=service['impact'].lower()), [service['id']])
    if unverified:
        add('UNVERIFIED_DEPENDENCY', 'MEDIUM', msg('capabilities.blast_radius.warning_unverified_dependency', count=len(unverified)),
            [f'{u["provider"]}\u2192{u["consumer"]}' for u in unverified[:10]])
    if len(node_rows) > LARGE_SCOPE:
        add('LARGE_SCOPE', 'MEDIUM', msg('capabilities.blast_radius.warning_large_scope', count=len(node_rows)), [])
    for conflict in (coordination or {}).get('conflicts', []):
        shared = conflict['targets'] + conflict.get('shared_dependencies', [])
        names = ', '.join(inv.asset(x).get('name', x) for x in shared[:6])
        add('SCHEDULE_CONFLICT', 'HIGH', msg('capabilities.blast_radius.warning_schedule_conflict',
            cr_id=conflict['cr_id'], start=conflict['start_at'][11:16], end=conflict['end_at'][11:16], names=names), [conflict['cr_id']])
    order = {'HIGH': 0, 'MEDIUM': 1, 'LOW': 2}
    return sorted(out, key=lambda w: order.get(w['severity'], 3))


def services_of(rows, inv) -> set[str]:
    """Services reachable downstream of the given nodes (any effect), for catalogue facts like billing systems."""
    seen, queue = set(), [r['asset_id'] for r in rows if r.get('asset_id')]
    while queue:
        current = queue.pop()
        for link in inv.links:
            if link['provider'] == current and link['consumer'] not in seen:
                seen.add(link['consumer'])
                queue.append(link['consumer'])
    return {s for s in seen if s in inv.services}


def _rule_fields(resolved_rows, node_rows, redundancy, inv, subscribers: int = 0) -> dict:
    """Inventory facts for the Decision 1703 rules (state EXTRACTED, evidence = DCIM). A 'no' is only claimed
    when every node of the CR was resolved; otherwise the rule keeps asking the BO."""
    fields = {}
    all_resolved = node_rows and len(resolved_rows) == len(node_rows)
    standby = [g for g in redundancy if g['mode'] == 'ACTIVE_STANDBY']
    refs = [f'DCIM:ha:{g["group"]}' for g in standby] or ['DCIM:ha_groups']
    if standby or all_resolved:
        fields['is_active_standby_pair'] = {'state': 'EXTRACTED', 'value': bool(standby), 'evidence_refs': refs}
    if standby:
        both = [g for g in standby if g['disruptive_all']]
        fields['simultaneous_active_standby'] = {'state': 'EXTRACTED', 'value': bool(both),
                                                 'evidence_refs': [f'DCIM:ha:{g["group"]}' for g in (both or standby)]}
    if standby:
        tested = [g for g in standby if inv.ha_groups[g['group']].get('last_switchover_test')]
        if len(tested) == len(standby):
            fields['switchover_tested'] = {'state': 'EXTRACTED', 'value': True,
                                           'evidence_refs': [f'VIPA:switchover:{g["group"]}:{inv.ha_groups[g["group"]]["last_switchover_test"]}' for g in tested]}
    if all_resolved:
        reached = [s for s in services_of(resolved_rows, inv)]
        fields['is_billing_cutover_service'] = {'state': 'EXTRACTED', 'value': any(inv.services[s].get('billing_cutover') for s in reached),
                                                'evidence_refs': ['DCIM:service_catalog']}
        fields['affected_subscribers'] = {'state': 'EXTRACTED', 'value': int(subscribers), 'evidence_refs': ['DCIM:service_catalog:customers']}
    regions = {inv.asset(r['asset_id']).get('region') for r in resolved_rows}
    if len(regions) == 1:
        region = regions.pop()
        counts = inv.region_counts.get(region, {})
        total = sum(counts.get(k, 0) for k in ('AGG', 'CT'))
        if total:
            concurrent = sum(1 for r in resolved_rows if r.get('role') in ('AGG', 'CT'))
            fields['concurrent_nodes_in_region'] = {'state': 'EXTRACTED', 'value': concurrent, 'evidence_refs': [f'DCIM:region:{region}:AGG+CT']}
            fields['total_nodes_in_region'] = {'state': 'EXTRACTED', 'value': total, 'evidence_refs': [f'DCIM:region:{region}:AGG+CT']}
    return fields


def _graph(inv, touched, affected, protected) -> dict:
    """Sub-graph for drawing: touched nodes, everything affected or protected, and the links between them."""
    keep = set(touched) | set(affected) | set(protected) | {m for info in affected.values() for m in info['via'] if m in inv.down}
    if len(keep) > 120:  # very large CRs: keep what reaches a service, drop isolated touched leaves
        keep = {a for a in keep if a in protected or a in affected and affected[a]['depth'] > 0} | \
               {l['provider'] for l in inv.links if l['consumer'] in keep and l['provider'] in touched}
    nodes = []
    for asset_id in sorted(keep):
        asset = inv.asset(asset_id)
        state = ('TOUCHED' if asset_id in touched else 'AFFECTED' if asset_id in affected else
                 'DOWN' if asset_id in inv.down else 'PROTECTED')
        effect = touched.get(asset_id) or (affected.get(asset_id) or protected.get(asset_id) or {}).get('effect') or ('NODE_UNAVAILABLE' if asset_id in inv.down else None)
        nodes.append({'id': asset_id, 'label': asset.get('name', asset_id), 'kind': inv.kind(asset_id), 'role': asset.get('role'),
                      'state': state, 'effect': effect, 'ha_group': inv.group_of.get(asset_id)})
    edges = [{'from': l['provider'], 'to': l['consumer'], 'confirmed': bool(l.get('confirmed'))}
             for l in inv.links if l['provider'] in keep and l['consumer'] in keep]
    return {'nodes': nodes, 'edges': edges}
