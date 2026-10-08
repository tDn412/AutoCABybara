"""Offline inventory resolution and evidence-bound dependency traversal."""
from ipaddress import ip_address

from pydantic import BaseModel, ConfigDict, Field, StrictBool, model_validator


class Asset(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    ip: str | None = None
    site: str | None = None
    vrf: str | None = None
    kind: str = 'DEVICE'
    confirmed: bool = False
    evidence_refs: list[str] = Field(default_factory=list)

    @model_validator(mode='after')
    def valid_ip(self):
        if not self.id.strip() or not self.name.strip():
            raise ValueError('Asset ID/name must not be blank')
        if self.ip:
            self.ip = str(ip_address(self.ip))
        if self.confirmed and (not self.evidence_refs or any(not ref.strip() for ref in self.evidence_refs)):
            raise ValueError('Confirmed asset requires evidence')
        return self


class Dependency(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    provider: str
    consumer: str
    confirmed: bool = False
    evidence_refs: list[str] = Field(default_factory=list)
    # A dependency describes consumer relying on provider, not mere connectivity.
    relation: str = 'DEPENDS_ON'


class OfflineTopology(BaseModel):
    model_config = ConfigDict(extra='forbid')
    version: str = Field(min_length=1)
    source: str = Field(min_length=1)
    scope: str = ''
    coverage_complete: StrictBool = False
    assets: list[Asset] = Field(default_factory=list, max_length=10000)
    dependencies: list[Dependency] = Field(default_factory=list, max_length=30000)

    @model_validator(mode='after')
    def validate_graph(self):
        if not self.source.strip() or not self.version.strip():
            raise ValueError("Source and version must not be blank")
        if self.coverage_complete and not self.scope.strip():
            raise ValueError("Complete coverage requires an explicit scope")
        ids = {asset.id for asset in self.assets}
        if len(ids) != len(self.assets):
            raise ValueError('Duplicate asset id')
        for edge in self.dependencies:
            if edge.provider not in ids or edge.consumer not in ids:
                raise ValueError('Dependency references unknown asset')
            if edge.relation != 'DEPENDS_ON':
                raise ValueError('Only explicit dependency relations are supported')
            if edge.confirmed and (not edge.evidence_refs or any(not ref.strip() for ref in edge.evidence_refs)):
                raise ValueError('Confirmed dependency requires evidence')
        return self


def resolve_target(target, topology):
    candidates = topology.assets
    constraints = {key: target.get(key) for key in ('name', 'ip', 'site', 'vrf') if target.get(key)}
    if not constraints:
        return {'status': 'NOT_FOUND', 'candidates': []}
    if 'ip' in constraints:
        try:
            constraints['ip'] = str(ip_address(constraints['ip']))
        except ValueError:
            return {'status': 'INVALID_IP', 'candidates': []}
    for key, value in constraints.items():
        candidates = [a for a in candidates if (getattr(a, key) or '').casefold() == str(value).casefold()]
    status = ('NOT_FOUND' if not candidates else 'AMBIGUOUS' if len(candidates) > 1
              else 'MATCHED' if candidates[0].confirmed else 'UNVERIFIED_SOURCE')
    return {'status': status, 'candidates': [a.id for a in candidates]}


def analyze_target(target, effect, topology):
    resolution = resolve_target(target, topology)
    result = {'resolution': resolution, 'effect': effect, 'paths': [], 'unknown_dependencies': [],
              'topology_version': topology.version, 'source': topology.source, 'status': 'UNKNOWN'}
    if resolution['status'] != 'MATCHED' or effect not in ('NODE_UNAVAILABLE', 'OBSERVABILITY_ONLY'):
        return result
    if effect == 'OBSERVABILITY_ONLY':
        result['status'] = 'NO_AVAILABILITY_PROPAGATION'
        return result
    start = resolution['candidates'][0]
    assets = {asset.id: asset for asset in topology.assets}
    outgoing = {}
    for edge in topology.dependencies:
        outgoing.setdefault(edge.provider, []).append(edge)
    queue, seen = [([start], [])], {start}
    for path, evidence in queue:
        for edge in outgoing.get(path[-1], []):
            if not edge.confirmed or not assets[edge.consumer].confirmed:
                result['unknown_dependencies'].append({'provider': edge.provider, 'consumer': edge.consumer})
                continue
            if edge.consumer in seen:
                continue
            seen.add(edge.consumer)
            next_path = path + [edge.consumer]
            next_evidence = evidence + edge.evidence_refs
            result['paths'].append({'assets': next_path, 'evidence_refs': next_evidence,
                                    'impact': 'POTENTIAL_SERVICE_DEGRADATION'})
            queue.append((next_path, next_evidence))
    result['status'] = 'PARTIAL' if result['unknown_dependencies'] else 'ASSESSED_OFFLINE'
    return result
