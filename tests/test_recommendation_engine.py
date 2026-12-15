"""Recommendation behavior uses synthetic Step 14 outputs, never human labels."""
import copy
import json

import pytest

from scripts.difficulty_interpretation import interpret_score
from scripts.recommendation_cli import _context, _envelope, _repeated, demo
from scripts.recommendation_engine import (PriorityPolicy, aggregate_attempts, priority_for,
    recommend_attempt, template_registry)
from scripts.struggle_detection import analyze_attempt
from scripts.struggle_examples import Example, make_example


def attempt(name='repeated-click',state='active'):
    a,e=make_example(name);d=analyze_attempt(a,e,withdrawal_state='active')
    return d,_context(a),state


def recommendation(name='repeated-click'):
    d,c,s=attempt(name);return recommend_attempt(d,context=c,withdrawal_state=s)


@pytest.mark.parametrize('name,templates',[
 ('normal',[]),('repeated-click',['REC01']),('validation-error',['REC02','REC03']),
 ('submission-friction',['REC03']),('revisits',['REC04']),('navigation',['REC05']),('unrelated',['REC01','REC01'])])
def test_every_mapping_with_actual_detector(name,templates):
    r=demo(name)
    assert [x['template_id'] for x in r['recommendations']]==templates
    assert r['status']==('recommendations' if templates else 'no_recommendations')
    json.dumps(r,allow_nan=False)


def test_control_overlap_consolidated_and_unique_evidence():
    r=recommendation(); assert len(r['recommendations'])==1
    x=r['recommendations'][0]
    assert x['supporting_rule_ids']==['R01','R02'] and len(x['source_finding_ids'])==2
    assert x['unique_event_count']==3==len(set(x['event_ids']))
    assert x['element_key']=='profile.help'
    assert not any('payment' in s.lower() for s in x['potential_improvements'])


def test_shared_submission_cycle_does_not_merge_categories():
    r=recommendation('validation-error'); field,task=r['recommendations']
    assert field['template_id']=='REC02' and field['element_key']=='profile.email'
    assert task['template_id']=='REC03' and task['element_key'] is None
    assert set(field['event_ids']) & set(task['event_ids'])


def test_separate_controls_stay_distinct():
    r=demo('unrelated'); assert {x['element_key'] for x in r['recommendations']}=={'profile.help','profile.submit'}
    assert len({x['recommendation_id'] for x in r['recommendations']})==2


@pytest.mark.parametrize('mutation',[
 'missing','schema','version','severity','event','event_duplicate','duplicate','attempt','overlap',
 'context','element','extra_field','bad_config','invalid_range','invalid_partial','bad_metric','bad_source',
 'availability','unsupported_metadata'])
def test_malformed_results_fail_safely(mutation):
    d,c,s=attempt();d=copy.deepcopy(d);f=d['findings'][0]
    if mutation=='missing': del f['severity']
    elif mutation=='schema': d['schema_version']='unknown'
    elif mutation=='version': d['rule_version']='unknown'
    elif mutation=='severity': f['severity']='Extreme'
    elif mutation=='event': f['event_ids'][0]='not-an-id'
    elif mutation=='event_duplicate': f['event_ids'].append(f['event_ids'][0])
    elif mutation=='duplicate': d['findings'].append(copy.deepcopy(f))
    elif mutation=='attempt': f['task_attempt_id']='not-an-id'
    elif mutation=='overlap': d['overlap_groups'][0]['finding_ids'][0]='unknown'
    elif mutation=='context': f['task_context']='appointment'
    elif mutation=='element': f['element_key']='person@example.com'
    elif mutation=='extra_field': f['ownership_token']='SECRET_PRIVATE_VALUE'
    elif mutation=='bad_config': d['config_sha256']='0'*64
    elif mutation=='invalid_range': f['time_range_ms']=[20,10]
    elif mutation=='invalid_partial': f['partial_evidence']=True
    elif mutation=='bad_metric': f['evidence']['clicks']=99
    elif mutation=='availability': d['unavailable_rules']={}
    elif mutation=='unsupported_metadata': d['unsupported_rules']={}
    else: f['source_type']='invented'
    r=recommend_attempt(d,withdrawal_state=s,context=c)
    assert r['status'] in ('invalid_input','unsupported_detector_schema','unsupported_rule_version')
    assert not r['recommendations'] and 'SECRET_PRIVATE_VALUE' not in json.dumps(r)


def test_unknown_rule_is_not_reinterpreted():
    d,c,s=attempt();d['findings'][0]['rule_id']='R07'
    assert recommend_attempt(d,withdrawal_state=s,context=c)['status']=='unknown_recommendation_mapping'


@pytest.mark.parametrize('key',['project_id','element_namespace','task_context','variant_id','session_id'])
def test_missing_scope_fails_closed(key):
    d,c,s=attempt();del c[key]
    assert recommend_attempt(d,withdrawal_state=s,context=c)['status']=='invalid_input'


def test_scope_and_context_do_not_echo_untrusted_values():
    d,c,s=attempt();c['element_namespace']='secret@example.com'
    r=recommend_attempt(d,withdrawal_state=s,context=c)
    assert r['status']=='invalid_input' and 'secret@example.com' not in json.dumps(r)


@pytest.mark.parametrize('state,status',[('withdrawn','excluded'),('unknown','insufficient_evidence'),('bad','invalid_input')])
def test_withdrawal_states(state,status):
    d,c,_=attempt();assert recommend_attempt(d,withdrawal_state=state,context=c)['status']==status


def test_incomplete_produces_no_recommendations():
    assert demo('incomplete')['status']=='insufficient_evidence'
    assert demo('withdrawn')['status']=='excluded'


def test_difficulty_is_optional_context_and_never_causes_recommendation():
    d,c,s=attempt('normal')
    r=recommend_attempt(d,withdrawal_state=s,context=c,difficulty_context=interpret_score(6.5))
    assert r['status']=='no_recommendations' and not r['recommendations']
    assert r['difficulty_context']['difficulty_level']=='High'
    assert recommend_attempt(d,withdrawal_state=s,context=c,difficulty_context={'raw_prediction':float('nan')})['status']=='invalid_input'


def test_detector_order_independence_and_identifiers():
    d,c,s=attempt();first=recommend_attempt(d,withdrawal_state=s,context=c)
    shuffled=copy.deepcopy(d);shuffled['findings'].reverse()
    assert recommend_attempt(shuffled,withdrawal_state=s,context=c)==first
    assert recommend_attempt(d,withdrawal_state=s,context=c)==first


def records():
    pairs=[_repeated('aggregate-first'),_repeated('aggregate-second'),make_example('normal')]
    return [_envelope(a,e) for a,e in pairs]


def test_aggregation_denominator_includes_no_findings():
    r=aggregate_attempts(records()); assert r['status']=='ok' and r['eligible_attempts']==3
    a=r['aggregates'][0]
    assert (a['affected_attempts'],a['eligible_attempts'],a['affected_sessions'],a['eligible_sessions'])==(2,3,2,3)
    assert a['recurrence']==pytest.approx(2/3) and a['underlying_findings']==4 and a['attempt_recommendations']==2
    assert a['element_exposure_denominator'] is None


def test_same_session_counted_once_not_as_independent_people():
    items=records();items[1]['context']['session_id']=items[0]['context']['session_id']
    a=aggregate_attempts(items)['aggregates'][0]
    assert a['affected_sessions']==1 and a['eligible_sessions']==2


def test_missing_session_and_exposure_denominators_are_unknown():
    items=records();items[0]['context']['session_id']=None
    a=aggregate_attempts(items)['aggregates'][0]
    assert a['affected_sessions'] is None and a['eligible_sessions'] is None and a['element_exposure_denominator'] is None


def test_project_namespace_and_variant_are_isolated():
    items=records();items[1]['context']['project_id']='different';items[2]['context']['variant_id']='B'
    aggregates=aggregate_attempts(items)['aggregates']
    assert len(aggregates)==2 and all(a['eligible_attempts']==1 for a in aggregates)
    items=records();items[1]['context']['element_namespace']='other'
    assert len(aggregate_attempts(items)['aggregates'])==2


def test_task_context_has_its_own_denominator():
    items=records();ex=Example('appointment-denominator','appointment')
    a,e=ex.finish();items.append(_envelope(a,e))
    r=aggregate_attempts(items)
    assert r['eligible_attempts']==4 and r['aggregates'][0]['eligible_attempts']==3


def test_duplicate_attempt_and_conflicting_record_rejected():
    items=records();items.append(copy.deepcopy(items[0]))
    assert aggregate_attempts(items)['reason']=='duplicate_attempt'
    items[-1]['context']['project_id']='different'
    assert aggregate_attempts(items)['reason']=='duplicate_attempt'


def test_empty_withdrawn_unknown_and_incomplete_not_in_denominator():
    assert aggregate_attempts([])['status']=='no_eligible_attempts'
    items=records();items[0]['withdrawal_state']='withdrawn';items[1]['withdrawal_state']='unknown'
    r=aggregate_attempts(items);assert r['eligible_attempts']==1 and not r['aggregates']
    assert r['unavailable']=={'excluded':1,'insufficient_evidence':1}


def test_partial_capture_is_preserved_and_reported():
    a,e=_repeated('partial');e[-1]['metadata']['status']='abandoned';a['terminal_status']='abandoned'
    item=_envelope(a,e);r=recommend_attempt(item['detector'],withdrawal_state='active',context=item['context'])
    assert r['partial_evidence'] and all(x['partial_evidence'] for x in r['recommendations'])
    ag=aggregate_attempts([item])['aggregates'][0]
    assert ag['partial_attempts']==1 and ag['priority']['partial_evidence_note']
    combined=aggregate_attempts([item,records()[0]])['aggregates'][0]
    assert combined['eligible_attempts']==2 and combined['partial_attempts']==1


@pytest.mark.parametrize('severity,affected,eligible,level,limited',[
 ('Low',2,3,'Low',False),('Moderate',1,1,'Low',True),('High',1,1,'Moderate',True),
 ('Moderate',1,4,'Low',True),('Moderate',2,8,'Moderate',False),('Moderate',2,9,'Low',False),
 ('High',2,4,'High',False),('High',2,5,'Moderate',False),('High',1,3,'Moderate',True)])
def test_priority_boundaries(severity,affected,eligible,level,limited):
    p=priority_for(severity,affected,eligible)
    assert p['level']==level and p['limited_support'] is limited


def test_priority_configuration_and_bad_support():
    assert priority_for('Moderate',2,8,PriorityPolicy(moderate_recurrence=.3))['level']=='Low'
    with pytest.raises(ValueError):PriorityPolicy(minimum_affected=1)
    with pytest.raises(ValueError):priority_for('High',2,1)


def test_aggregation_order_is_deterministic_and_references_bounded():
    items=records();a=aggregate_attempts(items,reference_limit=1);b=aggregate_attempts(list(reversed(items)),reference_limit=1)
    assert a==b and a['aggregates'][0]['references_truncated']
    assert len(a['aggregates'][0]['supporting_finding_ids'])==1


def test_registry_and_recommendations_have_static_safe_text():
    registry=template_registry();assert set(registry['templates'])=={'REC01','REC02','REC03','REC04','REC05'}
    assert 'accessibility' in registry['templates']['REC02']['limitations']
    d,c,s=attempt();d['findings'][0]['explanation']='SECRET_TYPED_VALUE'
    r=recommend_attempt(d,withdrawal_state=s,context=c)
    assert 'SECRET_TYPED_VALUE' not in json.dumps(r)
