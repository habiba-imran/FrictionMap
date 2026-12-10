"""Software fixtures check null semantics and compatible historical calculations."""
from scripts.struggle_examples import make_example,Example
from demo_website.backend.features import extract_features,PREDICTORS
from product_backend.product_features import extract_product_features


def generalized(events):
    output=[]
    for e in events:
        item={'event_id':e['event_id'],'sequence_no':e['sequence_no'],
              'elapsed_ms':e['timestamp'],'event_type':e['event_type']}
        if e['element_key']: item['element_id']=e['element_key']
        if e['event_type']=='task_start': item['visibility']=e['metadata']['visibility']
        if e['event_type']=='task_end': item['outcome']=e['metadata']['status']
        output.append(item)
    return output


def test_repeated_clicks_match_historical_fixture():
    attempt,old=make_example('repeated-click')
    observed=extract_features(attempt,old)
    product=extract_product_features(generalized(old),{'click','keydown'})
    assert product['capture_valid']
    for key in ('duration_ms','click_count','keypress_count','repeat_target_click_count','rapid_click_burst_count'):
        assert product['features'][key]==observed[key]
    assert product['features']['click_count']==3
    assert product['features']['keypress_count']==0


def test_normal_typing_matches_every_applicable_historical_feature():
    attempt,old=make_example('normal')
    caps={'click','keydown','focusin','input_change','scroll','page_step_change','visibility_change',
          'validation_error','submit_attempt','submit_result'}
    product=extract_product_features(generalized(old),caps,{'profile.name'},[])
    historical=extract_features(attempt,old)
    for key in PREDICTORS: assert product['features'][key]==historical[key],key


def test_unsupported_and_invalid_do_not_become_zero():
    _,old=make_example('normal'); events=generalized(old)
    product=extract_product_features(events,{'click'})
    assert product['features']['click_count']==0
    assert product['features']['keypress_count'] is None
    assert product['features']['hidden_duration_ms'] is None
    invalid=extract_product_features(events[:-1],{'click','keydown'})
    assert invalid['capture_valid'] is False
    assert all(x is None for x in invalid['features'].values())


def test_all_nineteen_features_match_compatible_appointment_fixture():
    e=Example('all-product-features','appointment')
    for t in (100,500,1100): e.add('click',t,'appointment.help',{'button':'primary'})
    e.add('focusin',1200,'appointment.service').add('focusin',1300,'appointment.date').add('focusin',1400,'appointment.service')
    e.add('input_change',1500,'appointment.service').add('scroll',1700,None,{'scroll_top':10})
    e.add('scroll',1950,None,{'scroll_top':15}).add('scroll',2201,None,{'scroll_top':5})
    e.add('visibility_change',2300,None,{'state':'hidden'}).add('keydown',2400,'appointment.service',{'repeat':False})
    e.add('visibility_change',3000,None,{'state':'visible'}).add('keydown',3100,'appointment.service',{'repeat':False})
    e.add('click',8101,'appointment.help',{'button':'primary'}).error_submission(8200,'appointment.service')
    e.add('page_step_change',8300,None,{'from_step':1,'to_step':2,'direction':'next'})
    e.add('page_step_change',8400,None,{'from_step':2,'to_step':1,'direction':'back'})
    attempt,old=e.finish(9000)
    converted=[];cycles={};submissions={}
    for event in old:
        kind=event['event_type'];meta=event['metadata']
        item={'event_id':event['event_id'],'sequence_no':event['sequence_no'],'elapsed_ms':event['timestamp'],'event_type':kind}
        if kind in ('click','keydown','focusin','input_change','validation_error'): item['element_id']=event['element_key']
        if kind=='task_start': item['visibility']=meta['visibility']
        if kind=='task_end': item['outcome']=meta['status']
        if kind=='visibility_change': item['state']=meta['state']
        if kind=='scroll': item['scroll_top']=meta['scroll_top']
        if kind=='page_step_change': item.update(from_step=meta['from_step']-1,to_step=meta['to_step']-1)
        if kind in ('submit_attempt','submit_result'):
            item['submission_id']=submissions.setdefault(meta['submit_attempt_id'],len(submissions)+1)
        if kind in ('submit_attempt','validation_error'):
            item['validation_cycle_id']=cycles.setdefault(meta['validation_cycle_id'],len(cycles)+1)
        if kind=='validation_error': item['rule']=meta['rule']
        if kind=='submit_result': item['result']=meta['result']
        converted.append(item)
    caps={'click','keydown','focusin','input_change','scroll','page_step_change','visibility_change',
          'validation_error','submit_attempt','submit_result'}
    actual=extract_product_features(converted,caps,{'appointment.service','appointment.date'},['first','second'])
    historical=extract_features(attempt,old)
    assert actual['capture_valid'] and historical['capture_valid']
    assert set(actual['features'])==set(PREDICTORS) and len(PREDICTORS)==19
    for key in PREDICTORS: assert actual['features'][key]==historical[key],key


def test_idle_and_scroll_boundaries_and_missing_gap():
    from uuid import uuid4
    events=[{'event_type':'task_start','visibility':'visible','elapsed_ms':0},
            {'event_type':'click','element_id':'cart.go','elapsed_ms':100},
            {'event_type':'keydown','element_id':'cart.go','elapsed_ms':5100},
            {'event_type':'click','element_id':'cart.go','elapsed_ms':10101},
            {'event_type':'scroll','scroll_top':10,'elapsed_ms':10200},
            {'event_type':'scroll','scroll_top':20,'elapsed_ms':10450},
            {'event_type':'scroll','scroll_top':10,'elapsed_ms':10701},
            {'event_type':'task_end','outcome':'completed','elapsed_ms':11000}]
    for i,event in enumerate(events,1): event.update(event_id=str(uuid4()),sequence_no=i)
    caps={'click','keydown','focusin','input_change','scroll','visibility_change','page_step_change'}
    result=extract_product_features(events,caps,[],['one','two'])
    assert result['features']['idle_gap_proxy_count']==1 and result['features']['idle_gap_proxy_total_ms']==5001
    assert result['features']['scroll_bout_count']==2 and result['features']['scroll_direction_change_count']==1
    assert result['availability']['keypress_count']=='available'
    sparse=extract_product_features([events[0],{**events[-1],'sequence_no':2}],caps,[],['one','two'])
    assert sparse['features']['click_count']==0 and sparse['features']['interaction_gap_p95_ms'] is None
    assert sparse['availability']['interaction_gap_p95_ms']=='insufficient_visible_interactions'
