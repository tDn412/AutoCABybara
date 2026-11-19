"""Evidence-bound comparison of an explicitly scoped offline schedule."""
from __future__ import annotations

from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field, StrictBool, model_validator

from app.text import msg


class ScheduledCR(BaseModel):
    model_config = ConfigDict(extra='forbid')
    cr_id: str = Field(min_length=1)
    start_at: datetime
    end_at: datetime
    targets: list[str] = Field(min_length=1, max_length=1000)
    services: list[str] = Field(default_factory=list, max_length=1000)
    evidence_refs: list[str] = Field(min_length=1)

    @model_validator(mode='after')
    def valid_interval(self):
        if self.start_at.utcoffset() is None or self.end_at.utcoffset() is None or self.end_at<=self.start_at:
            raise ValueError('Schedule requires timezone-aware, increasing interval')
        if any(not x.strip() for x in self.targets+self.services+self.evidence_refs):
            raise ValueError('Blank target, service or evidence')
        return self


class OfflineCoordination(BaseModel):
    model_config = ConfigDict(extra='forbid')
    source: str = Field(min_length=1)
    version: str = Field(min_length=1)
    scope: str = Field(min_length=1)
    coverage_complete: StrictBool = False
    records: list[ScheduledCR] = Field(max_length=2000)

    @model_validator(mode='after')
    def unique_crs(self):
        if any(not value.strip() for value in (self.source, self.version, self.scope)):
            raise ValueError('Schedule metadata must not be blank')
        if len({r.cr_id for r in self.records}) != len(self.records):
            raise ValueError('Duplicate CR in schedule')
        return self


def evaluate_coordination(cr_id, schedule, topology=None):
    if schedule is None:
        return {'status':'NOT_EVALUABLE','conflicts':[], 'reasons':[msg('advisor.coordination.no_schedule_reason')]}
    own=next((r for r in schedule.records if r.cr_id==cr_id),None)
    if own is None:
        return {'status':'NOT_EVALUABLE','conflicts':[],'reasons':[msg('advisor.coordination.cr_not_in_schedule_reason')]}
    def downstream(record):
        if topology is None:return {}, []
        from app.advisor.topology import analyze_target
        paths={};refs=[]
        for name in record.targets:
            matches=[a for a in topology.assets if a.confirmed and (a.name.casefold()==name.casefold() or a.id==name)]
            if len(matches)!=1:continue
            paths[matches[0].id]=[matches[0].id]
            refs.extend(matches[0].evidence_refs)
            result=analyze_target({'name':matches[0].name,'site':matches[0].site,'vrf':matches[0].vrf},'NODE_UNAVAILABLE',topology)
            for path in result['paths']:
                paths[path['assets'][-1]]=path['assets']
                refs.extend(path['evidence_refs']+matches[0].evidence_refs)
        return paths,list(dict.fromkeys(refs))
    own_paths,own_refs=downstream(own)
    conflicts=[]
    for other in schedule.records:
        if other.cr_id==cr_id or other.end_at<=own.start_at or own.end_at<=other.start_at:
            continue
        targets=sorted(set(own.targets)&set(other.targets));services=sorted(set(own.services)&set(other.services))
        other_paths,other_refs=downstream(other)
        shared_dependencies=sorted(set(own_paths)&set(other_paths))
        if targets or services or shared_dependencies:
            conflicts.append({'cr_id':other.cr_id,'targets':targets,'services':services,
                              'evidence_refs':list(dict.fromkeys(own.evidence_refs+other.evidence_refs+own_refs+other_refs)),
                              'shared_dependencies':shared_dependencies,
                              'start_at':max(own.start_at,other.start_at).isoformat(),
                              'end_at':min(own.end_at,other.end_at).isoformat()})
    return {'status':'COMPLETE' if schedule.coverage_complete else 'PARTIAL',
            'source':schedule.source,'version':schedule.version,'scope':schedule.scope,
            'evaluated_records':len(schedule.records),'conflicts':conflicts,
            'reasons':[] if schedule.coverage_complete else [msg('advisor.coordination.coverage_incomplete_reason')],
            'limitations':([msg('advisor.coordination.limitation_evidence_bound')] if topology else [msg('advisor.coordination.limitation_no_topology')]) + ([] if topology and topology.coverage_complete else [msg('advisor.coordination.limitation_topology_coverage_incomplete')])}
