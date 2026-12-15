"""Generalized rule arithmetic with fictional software-only fixtures."""
from uuid import uuid4
import pytest
from product_backend.product_detection import detect_product


def build(items):
    events=[{'event_type':'task_start','visibility':'visible','elapsed_ms':0}]
    events.extend(items)
    events.append({'event_type':'task_end','outcome':'completed','elapsed_ms':10000})
    for i,e in enumerate(events,1): e.update(sequence_no=i,event_id=str(uuid4()))
    return events


def test_repeated_click_overlap_and_missing_capability():
    events=build([{'event_type':'click','element_id':'cart.submit','elapsed_ms':t} for t in (100,400,800)])
    result=detect_product('example',events,{'click','visibility_change'},set(),[],'completed',True)
    assert [f['rule_id'] for f in result['findings']]==['R01','R02']
    assert len(result['overlap_groups'])==1
    assert all(f['element_key']=='cart.submit' for f in result['findings'])
    assert not result['available_rules']['R03']
    assert detect_product('example',events,{'click'},set(),[],'completed',True)['findings']==[]
    assert detect_product('example',events,{'click','visibility_change'},set(),[],'completed',False)['findings']==[]


def test_validation_submission_revisits_and_navigation():
    items=[]
    for i in (1,2):
        items.extend([{'event_type':'submit_attempt','elapsed_ms':i*100,'submission_id':i,'validation_cycle_id':i},
                      {'event_type':'validation_error','elapsed_ms':i*100+1,'element_id':'cart.address','validation_cycle_id':i,'rule':'required'},
                      {'event_type':'submit_result','elapsed_ms':i*100+2,'submission_id':i,'result':'validation_blocked'}])
    for j,element in enumerate(('cart.address','cart.postcode','cart.address','cart.postcode','cart.address')):
        items.append({'event_type':'focusin','elapsed_ms':300+j,'element_id':element})
    for j,(a,b) in enumerate(((0,1),(1,0),(0,1),(1,0))):
        items.append({'event_type':'page_step_change','elapsed_ms':400+j,'from_step':a,'to_step':b})
    caps={'validation_error','submit_attempt','submit_result','focusin','page_step_change'}
    result=detect_product('example',build(items),caps,{'cart.address','cart.postcode'},['first','second'],'completed',True)
    assert {f['rule_id'] for f in result['findings']}=={'R03','R04','R05','R08'}
    assert next(f for f in result['findings'] if f['rule_id']=='R05')['element_key']=='cart.address'
    assert not detect_product('example',build(items),caps,set(),[],'completed',True)['available_rules']['R08']


@pytest.mark.parametrize('count,level',[(2,None),(3,'Low'),(4,'Moderate'),(5,'Moderate'),(6,'High')])
def test_click_severity_boundaries(count,level):
    events=build([{'event_type':'click','element_id':'cart.submit','elapsed_ms':100+i*10} for i in range(count)])
    result=detect_product('example',events,{'click','visibility_change'},set(),[],'completed',True)
    for rid in ('R01','R02'):
        found=[f for f in result['findings'] if f['rule_id']==rid]
        assert bool(found)==bool(level)
        if level: assert found[0]['severity']==level


@pytest.mark.parametrize('end,rule,expected',[(1100,'R02',True),(1101,'R02',False),(2100,'R01',True),(2101,'R01',False)])
def test_click_window_inclusive_boundaries(end,rule,expected):
    events=build([{'event_type':'click','element_id':'cart.submit','elapsed_ms':t} for t in (100,101,end)])
    result=detect_product('example',events,{'click','visibility_change'},set(),[],'completed',True)
    assert bool([f for f in result['findings'] if f['rule_id']==rule]) is expected


def test_hidden_clicks_break_windows_and_partial_evidence_is_marked():
    items=[{'event_type':'click','element_id':'cart.submit','elapsed_ms':100},
           {'event_type':'visibility_change','state':'hidden','elapsed_ms':200},
           {'event_type':'click','element_id':'cart.submit','elapsed_ms':300},
           {'event_type':'visibility_change','state':'visible','elapsed_ms':400},
           {'event_type':'click','element_id':'cart.submit','elapsed_ms':500}]
    result=detect_product('example',build(items),{'click','visibility_change'},set(),[],'completed',True)
    assert result['status']=='no_findings'
    events=build([{'event_type':'click','element_id':'cart.submit','elapsed_ms':100+i*10} for i in range(3)])
    result=detect_product('example',events,{'click','visibility_change'},set(),[],'abandoned',True)
    assert all(f['partial_evidence'] for f in result['findings']) and result['evidence_scope']=='partial_terminal_outcome'


@pytest.mark.parametrize('count,level',[(1,None),(2,'Low'),(3,'Moderate'),(4,'High')])
@pytest.mark.parametrize('rule',['R03','R04','R05','R08'])
def test_nonclick_rule_count_and_severity_boundaries(rule,count,level):
    items=[];caps={'validation_error','submit_attempt','submit_result','focusin','page_step_change'}
    if rule in ('R03','R04'):
        for i in range(count):
            t=100+i*10
            items.extend([{'event_type':'submit_attempt','elapsed_ms':t,'submission_id':i+1,'validation_cycle_id':i+1},
                          {'event_type':'validation_error','elapsed_ms':t+1,'element_id':'cart.address','validation_cycle_id':i+1,'rule':'required'},
                          {'event_type':'submit_result','elapsed_ms':t+2,'submission_id':i+1,'result':'validation_blocked'}])
    elif rule=='R05':
        items.append({'event_type':'focusin','elapsed_ms':100,'element_id':'cart.address'})
        for i in range(count):
            items.extend([{'event_type':'focusin','elapsed_ms':110+i*10,'element_id':'cart.postcode'},
                          {'event_type':'focusin','elapsed_ms':111+i*10,'element_id':'cart.address'}])
    else:
        for i in range(count):
            items.extend([{'event_type':'page_step_change','elapsed_ms':100+i*10,'from_step':0,'to_step':1},
                          {'event_type':'page_step_change','elapsed_ms':101+i*10,'from_step':1,'to_step':0}])
    result=detect_product('example',build(items),caps,{'cart.address','cart.postcode'},['one','two'],'completed',True)
    found=[f for f in result['findings'] if f['rule_id']==rule and (rule!='R05' or f['element_key']=='cart.address')]
    assert bool(found)==bool(level)
    if level: assert found[0]['severity']==level
