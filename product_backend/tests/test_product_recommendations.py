"""Product recommendations are regenerated from validated software fixtures."""
from copy import deepcopy
from uuid import uuid4
from product_backend.product_detection import detect_product
from product_backend.product_recommendations import recommend_product


def fixture():
    aid=str(uuid4());events=[{'event_type':'task_start','visibility':'visible','elapsed_ms':0}]
    for t in (100,200,300): events.append({'event_type':'click','element_id':'cart.submit','elapsed_ms':t})
    for i in (1,2):
        t=400+i*100
        events.extend([{'event_type':'submit_attempt','elapsed_ms':t,'submission_id':i,'validation_cycle_id':i},
                       {'event_type':'validation_error','elapsed_ms':t+1,'element_id':'cart.address','validation_cycle_id':i,'rule':'required'},
                       {'event_type':'submit_result','elapsed_ms':t+2,'submission_id':i,'result':'validation_blocked'}])
    for j,field in enumerate(('cart.address','cart.postcode','cart.address','cart.postcode','cart.address')):
        events.append({'event_type':'focusin','elapsed_ms':800+j,'element_id':field})
    for j,(a,b) in enumerate(((0,1),(1,0),(0,1),(1,0))):
        events.append({'event_type':'page_step_change','elapsed_ms':900+j,'from_step':a,'to_step':b})
    events.append({'event_type':'task_end','outcome':'completed','elapsed_ms':2000})
    for i,e in enumerate(events,1): e.update(event_id=str(uuid4()),sequence_no=i)
    task={'task_id':'checkout','elements':['cart.submit','cart.address','cart.postcode'],
          'fields':['cart.address','cart.postcode'],'ordered_steps':['one','two'],
          'event_types':['click','visibility_change','submit_attempt','submit_result','validation_error','focusin','page_step_change']}
    result=detect_product(aid,events,task['event_types'],task['fields'],task['ordered_steps'],'completed',True)
    return aid,events,task,result


def recommend(aid,events,task,result,state='active'):
    return recommend_product(result,attempt_id=aid,task=task,events=events,terminal_status='completed',withdrawal_state=state)


def test_five_categories_deduplicate_and_keep_attribution():
    aid,events,task,result=fixture();answer=recommend(aid,events,task,result)
    assert answer['status']=='recommendations'
    recs={r['template_id']:r for r in answer['recommendations']}
    assert set(recs)=={'REC01','REC02','REC03','REC04','REC05'}
    assert recs['REC01']['supporting_rule_ids']==['R01','R02'] and recs['REC01']['unique_event_count']==3
    assert recs['REC02']['element_key']=='cart.address' and recs['REC03']['element_key'] is None
    assert recs['REC05']['element_key'] is None and 'appointment' not in recs['REC05']['title'].lower()
    assert all(r['source_finding_ids'] and r['event_ids'] for r in recs.values())


def test_rejects_tampered_version_findings_references_and_withdrawal():
    aid,events,task,result=fixture()
    for mutate in ('schema','version','severity','event_id','config','attempt','partial','overlap'):
        altered=deepcopy(result)
        if mutate=='schema': altered['schema_version']='incorrect'
        if mutate=='version': altered['rule_version']='incorrect'
        if mutate=='config': altered['config_sha256']='wrong'
        if mutate=='attempt': altered['task_attempt_id']=str(uuid4())
        if mutate=='severity': altered['findings'][0]['severity']='High'
        if mutate=='event_id': altered['findings'][0]['event_ids']=[str(uuid4())]
        if mutate=='partial': altered['findings'][0]['partial_evidence']=True
        if mutate=='overlap': altered['overlap_groups']=[]
        assert recommend(aid,events,task,altered)['status']=='invalid_input'
    assert recommend(aid,events,task,result,'withdrawn')['status']=='excluded'
    assert recommend(aid,events[:-1],task,result)['status']=='insufficient_evidence'
    altered_task={**task,'elements':['cart.submit'],'fields':[]}
    assert recommend(aid,events,altered_task,result)['status']=='invalid_input'


def test_valid_normal_capture_produces_no_recommendations():
    aid=str(uuid4());task={'task_id':'checkout','elements':['cart.submit'],'event_types':['click','visibility_change']}
    events=[{'event_id':str(uuid4()),'sequence_no':1,'elapsed_ms':0,'event_type':'task_start','visibility':'visible'},
            {'event_id':str(uuid4()),'sequence_no':2,'elapsed_ms':10,'event_type':'click','element_id':'cart.submit'},
            {'event_id':str(uuid4()),'sequence_no':3,'elapsed_ms':20,'event_type':'task_end','outcome':'completed'}]
    result=detect_product(aid,events,task['event_types'],[],[],'completed',True)
    answer=recommend(aid,events,task,result)
    assert answer['status']=='no_recommendations' and answer['recommendations']==[]
