"""Deterministic synthetic fixtures; no observations are human annotations."""
import copy
import json

import pytest

from demo_website.backend.features import extract_features
from scripts.struggle_detection import RuleConfig, analyze_attempt, config_id, rule_registry
from scripts.struggle_examples import Example, make_example


def result(example, state='active'):
    a,e=example if isinstance(example,tuple) else example.finish()
    return analyze_attempt(a,e,withdrawal_state=state)


def by_rule(r, rule):
    return [f for f in r['findings'] if f['rule_id']==rule]


def clicks(n, step=100, family='profile'):
    e=Example(f'click-{n}-{step}-{family}',family)
    for i in range(n): e.add('click',100+i*step,f'{family}.help',{'button':'primary'})
    return e.finish(max(10000,n*step+1000))


@pytest.mark.parametrize('scenario',['normal','repeated-click','validation-error','submission-friction','incomplete'])
def test_examples_are_deterministic(scenario):
    a,e=make_example(scenario)
    assert analyze_attempt(a,e,withdrawal_state='active')==analyze_attempt(a,e,withdrawal_state='active')


def test_normal_long_typing_not_a_finding():
    r=result(make_example('normal'))
    assert r['status']=='no_findings' and r['capture_valid']
    assert 'R06' in r['unsupported_rules'] and 'R07' in r['unsupported_rules']


@pytest.mark.parametrize('n,level',[(2,None),(3,'Low'),(4,'Moderate'),(5,'Moderate'),(6,'High'),(7,'High')])
def test_click_counts_and_severity(n,level):
    r=result(clicks(n))
    for rule in ('R01','R02'):
        found=by_rule(r,rule)
        assert bool(found)==bool(level)
        if level: assert found[0]['severity']==level and found[0]['evidence']['clicks']==n


@pytest.mark.parametrize('times,rule,expected',[
    ([100,101,2099],'R01',True),([100,101,2100],'R01',True),([100,101,2101],'R01',False),
    ([100,101,1099],'R02',True),([100,101,1100],'R02',True),([100,101,1101],'R02',False)])
def test_click_time_window_inclusive(times,rule,expected):
    e=Example(str(times)+rule)
    for t in times: e.add('click',t,'profile.help',{'button':'primary'})
    assert bool(by_rule(result(e.finish()),rule)) is expected


def test_clicks_on_different_elements_do_not_create_same_target_finding():
    e=Example('different')
    for i,key in enumerate(('profile.help','profile.submit','profile.help')):
        e.add('click',100+i*100,key,{'button':'primary'})
    assert not by_rule(result(e.finish()),'R01')


def test_hidden_interval_does_not_join_or_count_clicks():
    e=Example('hidden')
    e.add('click',100,'profile.help',{'button':'primary'})
    e.add('visibility_change',200,None,{'state':'hidden'})
    e.add('click',300,'profile.help',{'button':'primary'})
    e.add('visibility_change',400,None,{'state':'visible'})
    e.add('click',500,'profile.help',{'button':'primary'})
    assert not by_rule(result(e.finish()),'R01')


@pytest.mark.parametrize('n,level',[(1,None),(2,'Low'),(3,'Moderate'),(4,'High'),(5,'High')])
def test_validation_and_submissions_thresholds(n,level):
    e=Example('validation-'+str(n))
    for i in range(n): e.error_submission(100+i*100)
    r=result(e.finish())
    for rule in ('R03','R04'):
        found=by_rule(r,rule)
        assert bool(found)==bool(level)
        if level: assert found[0]['severity']==level
    if level:
        assert by_rule(r,'R03')[0]['element_key']=='profile.email'
        assert by_rule(r,'R04')[0]['element_key'] is None


def test_two_errors_same_cycle_are_not_two_cycles():
    e=Example('same-cycle');e.error_submission(100)
    duplicate=copy.deepcopy(e.events[-2]); duplicate['metadata']['rule']='email_format'
    e.events.insert(-1,duplicate)
    # Use fresh unique event identity and contiguous sequence numbers.
    from uuid import uuid4
    duplicate['event_id']=str(uuid4())
    for i,event in enumerate(e.events,1): event['sequence_no']=i
    r=result(e.finish())
    assert r['capture_valid'] and not by_rule(r,'R03')


@pytest.mark.parametrize('n,level',[(1,None),(2,'Low'),(3,'Moderate'),(4,'High'),(5,'High')])
def test_field_returns_thresholds(n,level):
    e=Example('revisit-'+str(n));e.add('focusin',10,'profile.name')
    for i in range(n):
        e.add('focusin',100+i*100,'profile.email');e.add('focusin',101+i*100,'profile.name')
    found=[x for x in by_rule(result(e.finish()),'R05') if x['element_key']=='profile.name']
    assert bool(found)==bool(level)
    if level: assert found[0]['severity']==level and found[0]['evidence']['field_returns']==n


@pytest.mark.parametrize('n,level',[(1,None),(2,'Low'),(3,'Moderate'),(4,'High'),(5,'High')])
def test_backtracks_thresholds_and_profile_unavailable(n,level):
    e=Example('back-'+str(n),'appointment')
    for i in range(n):
        e.add('page_step_change',100+i*100,None,{'from_step':1,'to_step':2,'direction':'next'})
        e.add('page_step_change',101+i*100,None,{'from_step':2,'to_step':1,'direction':'back'})
    found=by_rule(result(e.finish()),'R08')
    assert bool(found)==bool(level)
    if level: assert found[0]['severity']==level and found[0]['element_key'] is None
    assert 'R08' in result(make_example('normal'))['unavailable_rules']


def test_overlap_is_linked_without_severity_addition():
    a,e=clicks(3);r=result((a,e))
    assert len(r['findings'])==2 and len(r['overlap_groups'])==1
    assert r['overlap_groups'][0]['evidence_cluster_count']==1
    assert all(x['severity']=='Low' for x in r['findings'])
    assert all(x['task_attempt_id']==a['task_attempt_id'] for x in r['findings'])
    assert set(r['findings'][0]['event_ids']).issubset({event['event_id'] for event in e})


def test_non_overlapping_bursts_remain_separate():
    e=Example('separate')
    for t in (100,200,300,5000,5100,5200): e.add('click',t,'profile.help',{'button':'primary'})
    r=result(e.finish())
    assert len(by_rule(r,'R01'))==2 and len(r['overlap_groups'])==2


def test_validation_and_failed_submissions_share_cycle_evidence():
    r=result(make_example('validation-error'))
    assert by_rule(r,'R03') and by_rule(r,'R04')
    assert len(r['overlap_groups'])==1
    assert set(by_rule(r,'R03')[0]['event_ids']) & set(by_rule(r,'R04')[0]['event_ids'])


@pytest.mark.parametrize('status',['abandoned','failed','timeout'])
def test_valid_noncompleted_terminal_is_partial(status):
    e=Example('terminal-'+status)
    for t in (100,200,300): e.add('click',t,'profile.help',{'button':'primary'})
    r=result(e.finish(status=status))
    assert r['capture_valid'] and r['evidence_scope']=='partial_terminal_outcome'
    assert all(f['partial_evidence'] for f in r['findings'])
    assert 'R10' in r['unsupported_rules']


@pytest.mark.parametrize('status',['incomplete','not_started','running'])
def test_invalid_capture_never_uses_partial_aggregate(status):
    a,e=make_example('incomplete');a['terminal_status']=status
    r=result((a,e))
    assert r['status']=='insufficient_evidence' and not r['capture_valid'] and r['findings']==[]


def test_empty_withdrawn_unknown_and_missing_duration():
    a,e=make_example('normal')
    assert analyze_attempt(a,[],withdrawal_state='active')['status']=='insufficient_evidence'
    assert result((a,e),'withdrawn')['status']=='excluded'
    assert result((a,e),'unknown')['status']=='insufficient_evidence'
    a['duration_ms']=None
    assert result((a,e))['status']=='insufficient_evidence'


@pytest.mark.parametrize('mutation',['duplicate_id','timestamp','timestamp_regression','sequence','missing_field','extra_secret','owner_token','wrong_attempt','invalid_element'])
def test_invalid_or_private_input_fails_closed_without_echo(mutation):
    a,e=clicks(3); e=copy.deepcopy(e)
    if mutation=='duplicate_id': e[2]['event_id']=e[1]['event_id']
    elif mutation=='timestamp': e[2]['timestamp']=-1
    elif mutation=='timestamp_regression': e[2]['timestamp']=e[1]['timestamp']-1
    elif mutation=='sequence': e[2]['sequence_no']=9
    elif mutation=='missing_field': del e[1]['event_id']
    elif mutation=='extra_secret': e[1]['typed_value']='SECRET_TYPED_VALUE'
    elif mutation=='owner_token': e[1]['owner_token']='SECRET_TYPED_VALUE'
    elif mutation=='wrong_attempt': e[1]['task_attempt_id']=e[1]['event_id']
    else: e[1]['element_key']='private@example.com'
    r=result((a,e));assert r['status']=='invalid_input' and not r['findings']
    assert 'SECRET_TYPED_VALUE' not in json.dumps(r) and 'private@example.com' not in json.dumps(r)


def test_existing_feature_extractor_remains_authoritative():
    a,e=make_example('normal'); f=extract_features(a,e)
    assert f['capture_valid'] and f['keypress_count']==30
    assert result((a,e))['status']=='no_findings'


def test_config_validation_and_versioned_identity():
    with pytest.raises(ValueError): RuleConfig(click_low=2)
    with pytest.raises(ValueError): RuleConfig(count_high=2)
    c=RuleConfig(repeated_click_window_ms=1500)
    assert config_id(c)!=config_id(RuleConfig())
    a,e=clicks(3)
    assert analyze_attempt(a,e,withdrawal_state='active',config=c)['config_sha256']==config_id(c)
    assert rule_registry(c)['rules']['R01']['window_ms']==1500
