import pytest
from pydantic import ValidationError
from app.advisor.topology import OfflineTopology, analyze_target, resolve_target


def graph():
    return OfflineTopology.model_validate({'version': 'v1', 'source': 'Reviewed LLD', 'assets': [
        {'id': 'a', 'name': 'PE', 'ip': '10.0.0.1', 'site': 'HN', 'confirmed': True, 'evidence_refs': ['LLD:1']},
        {'id': 'b', 'name': 'PE', 'ip': '10.0.0.1', 'site': 'HCM', 'confirmed': True, 'evidence_refs': ['LLD:2']},
        {'id': 's', 'name': 'Service', 'confirmed': True, 'evidence_refs': ['LLD:3']},
    ], 'dependencies': [
        {'provider': 'a', 'consumer': 's', 'confirmed': True, 'evidence_refs': ['LLD:4']},
        {'provider': 's', 'consumer': 'a', 'confirmed': True, 'evidence_refs': ['LLD:5']},
    ]})


def test_duplicate_ip_requires_site_and_conflicting_identity_never_matches():
    assert resolve_target({'ip': '10.0.0.1'}, graph())['status'] == 'AMBIGUOUS'
    assert resolve_target({'ip': '10.0.0.1', 'site': 'HN'}, graph())['candidates'] == ['a']
    assert resolve_target({'ip': '10.0.0.1', 'name': 'other'}, graph())['status'] == 'NOT_FOUND'


def test_cycle_terminates_and_paths_carry_evidence():
    result = analyze_target({'name': 'PE', 'site': 'HN'}, 'NODE_UNAVAILABLE', graph())
    assert result['paths'] == [{'assets': ['a', 's'], 'evidence_refs': ['LLD:4'], 'impact': 'POTENTIAL_SERVICE_DEGRADATION'}]


def test_netflow_does_not_become_reboot_and_unknown_action_abstains():
    target = {'name': 'PE', 'site': 'HN'}
    assert analyze_target(target, 'OBSERVABILITY_ONLY', graph())['paths'] == []
    assert analyze_target(target, 'UNKNOWN', graph())['status'] == 'UNKNOWN'


def test_unverified_dependency_not_traversed():
    topo = graph()
    topo.dependencies[0].confirmed = False
    result = analyze_target({'name': 'PE', 'site': 'HN'}, 'NODE_UNAVAILABLE', topo)
    assert result['status'] == 'PARTIAL'
    assert not result['paths']


def test_confirmed_asset_requires_provenance():
    with pytest.raises(ValidationError):
        OfflineTopology.model_validate({'version': 'v1', 'source': 'LLD', 'assets': [
            {'id': 'a', 'name': 'PE', 'confirmed': True}]})


@pytest.mark.parametrize('section', ['assets', 'dependencies'])
@pytest.mark.parametrize('change', [{'confirmed': 'true'}, {'evidence_refs': [' ']}])
def test_confirmation_cannot_be_coerced_or_have_blank_evidence(section, change):
    raw = graph().model_dump()
    raw[section][0].update(change)
    with pytest.raises(ValidationError):
        OfflineTopology.model_validate(raw)
