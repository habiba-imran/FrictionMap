"""Real ingestion and owner analytics against isolated SQLite fixtures."""
from datetime import datetime, timedelta, timezone
from uuid import uuid4
import pytest
from fastapi.testclient import TestClient
from product_backend.tests.test_ingestion_api import setup,session,attempt,evt,batch,PASSWORD
from product_backend.analytics_aggregation import recommendation_groups, finding_groups, difficulty
from scripts.recommendation_engine import priority_for


def create_capture(client,project,clicks,outcome='completed'):
    visitor,headers,_=session(client,project);aid,_=attempt(client,headers)
    events=[evt('task_start',1,0,visibility='visible')]
    events += [evt('click',i+2,100+i*100,element_id='checkout.submit') for i in range(clicks)]
    events += [evt('task_end',len(events)+1,10000,outcome=outcome)]
    body=batch(aid,events)
    assert client.post('/api/v1/ingest/events',headers=headers,json=body).json()['accepted']==len(events)
    assert client.post('/api/v1/ingest/events',headers=headers,json=body).json()['replayed']==len(events)
    assert client.post(f'/api/v1/ingest/attempts/{aid}/finalize',headers=headers).status_code==200
    return visitor,headers,aid


def test_overview_empty_and_capture_dimensions(setup):
    _,c,_,p=setup;root=f"/api/v1/projects/{p['id']}"
    data=c.get(root+'/analytics/overview').json()['data']
    assert data['attempts']==0 and data['completion']['rate'] is None
    d=c.get(root+'/analytics/difficulty').json()['data']
    assert d['mean_raw'] is None and d['categories']['Low']['proportion'] is None
    visitor,h,_=session(c,p);aid,_=attempt(c,h)
    data=c.get(root+'/analytics/overview').json()['data']
    assert data['sessions_created_in_range']==1 and data['terminal_states']['active']==1
    assert data['processing_states']['not_ready']==1 and data['capture_not_evaluated']==1
    assert data['completion']['denominator']==0
    assert c.post(f'/api/v1/ingest/attempts/{aid}/finalize',headers=h).status_code==200
    data=c.get(root+'/analytics/overview').json()['data']
    assert data['terminal_states']['incomplete']==1 and data['capture_invalid']==1
    assert data['completion']=={'numerator':0,'denominator':1,'rate':0}


def test_recurrence_no_finding_filters_and_withdrawal(setup):
    app,c,_,p=setup;root=f"/api/v1/projects/{p['id']}"
    a=create_capture(c,p,6);b=create_capture(c,p,6);normal=create_capture(c,p,1)
    groups=c.get(root+'/recommendations').json()['items']
    assert len(groups)==1
    group=groups[0]
    assert group['template_id']=='REC01' and group['affected_attempts']==2 and group['eligible_attempts']==3
    assert group['priority']['level']=='High' and group['priority']['recurrence']==pytest.approx(2/3)
    assert group['partial_evidence_affected_attempts']==0 and group['priority']['partial_evidence_note'] is None
    assert group['supporting_rule_ids']==['R01','R02']
    assert len(group['source_attempt_ids'])==2 and len(group['source_finding_ids'])==4
    filtered=c.get(root+'/recommendations',params={'rule':'R01','severity':'High','priority':'High'}).json()['items']
    assert filtered[0]['eligible_attempts']==3 and filtered[0]['aggregate_id']==group['aggregate_id']
    findings=c.get(root+'/findings').json()['items']
    assert {x['rule_id'] for x in findings}=={'R01','R02'}
    assert all(x['affected_attempts']==2 and x['eligible_attempts']==3 and x['overlapping_findings']==2 for x in findings)
    d=c.get(root+'/analytics/difficulty').json()['data']
    assert d['available']==3 and d['outside_training_range']==1
    assert c.get(root+'/attempts',params={'limit':2}).json()['total']==3
    assert len(c.get(root+'/attempts',params={'limit':2,'offset':2}).json()['items'])==1
    element=c.get(root+'/analytics/elements').json()['items'][0]
    assert element['element_id']=='checkout.submit' and element['affected_attempts']==2
    assert element['recommendation_categories']==['REC01'] and 'click' in element['capabilities']
    assert c.post(f"/api/v1/ingest/sessions/{normal[0]['session_id']}/withdraw",headers=normal[1]).status_code==200
    result=c.get(root+'/recommendations').json()['items'][0]
    assert result['eligible_attempts']==2 and result['affected_attempts']==2
    assert result['priority']['level']=='Moderate' and result['priority']['limited_support']
    assert c.post(f"/api/v1/ingest/sessions/{a[0]['session_id']}/withdraw",headers=a[1]).status_code==200
    result=c.get(root+'/recommendations').json()['items'][0]
    assert result['eligible_attempts']==1 and result['affected_attempts']==1
    assert result['priority']['level']=='Moderate' and result['priority']['recurrence']==1.0
    assert c.get(root+'/analytics/overview').json()['data']['attempts']==1
    from product_backend.main import create_app
    with TestClient(create_app(app.state.settings)) as restarted:
        assert restarted.post('/api/v1/auth/login',json={'email':'owner@example.test','password':PASSWORD}).status_code==200
        assert restarted.get(root+'/recommendations').json()['items']==[result]


def test_utc_cohort_trends_and_validation(setup):
    app,c,_,p=setup;root=f"/api/v1/projects/{p['id']}"
    _,_,aid=create_capture(c,p,1)
    now=datetime.now(timezone.utc);start=(now-timedelta(days=1)).isoformat();end=(now+timedelta(days=1)).isoformat()
    response=c.get(root+'/analytics/trends',params={'start':start,'end':end})
    assert response.status_code==200
    buckets=response.json()['data']['buckets'];assert sum(b['attempts'] for b in buckets)==1
    assert all(b['mean_raw'] is None for b in buckets if b['attempts']==0)
    assert c.get(root+'/analytics/trends',params={'start':'2020-01-01T00:00:00','end':end}).status_code==422
    assert c.get(root+'/analytics/trends',params={'start':'2020-01-01T00:00:00Z','end':end}).status_code==422
    assert c.get(root+'/attempts',params={'limit':101}).status_code==422
    assert c.get(root+'/findings',params={'rule':'R99'}).status_code==422
    assert c.get(root+'/analytics/overview',params={'rule':'R01'}).status_code==422
    with app.state.db.connect() as db:
        db.execute('UPDATE task_attempts SET created_at=? WHERE id=?',(1609459200,aid))
    included=c.get(root+'/attempts',params={'start':'2021-01-01T05:00:00+05:00','end':'2021-01-02T00:00:00Z'}).json()
    excluded=c.get(root+'/attempts',params={'start':'2020-12-31T00:00:00Z','end':'2021-01-01T00:00:00Z'}).json()
    assert included['total']==1 and excluded['total']==0
    weekly=c.get(root+'/analytics/trends',params={'start':'2020-12-31T12:00:00Z',
        'end':'2021-01-02T12:00:00Z','bucket':'week'}).json()['data']['buckets']
    assert len(weekly)==1 and weekly[0]['bucket_start']=='2020-12-28T00:00:00+00:00'
    assert weekly[0]['attempts']==1


def test_oversized_cohort_is_rejected_not_truncated(setup):
    import time
    app,c,_,p=setup;visitor,_,_=session(c,p);now=int(time.time())
    rows=[(str(uuid4()),p['id'],visitor['session_id'],str(uuid4()),'checkout',2,'active',now,now,None,'not_ready')
          for _ in range(5001)]
    with app.state.db.transaction() as db:
        db.executemany('INSERT INTO task_attempts VALUES (?,?,?,?,?,?,?,?,?,?,?)',rows)
    response=c.get(f"/api/v1/projects/{p['id']}/analytics/overview")
    assert response.status_code==422 and '5000' in response.json()['detail']


def test_all_routes_require_owner_and_reject_visitor(setup):
    app,c,_,p=setup;v,h,_=session(c,p);root=f"/api/v1/projects/{p['id']}"
    routes=['/analytics/overview','/analytics/difficulty','/analytics/trends','/analytics/tasks',
            '/analytics/elements','/attempts','/findings','/recommendations','/integration-status']
    with TestClient(app) as other:
        for path in routes: assert other.get(root+path,headers=h).status_code==401
        credentials={'email':'other-dashboard@example.test','password':PASSWORD}
        assert other.post('/api/v1/auth/register',json=credentials).status_code==201
        assert other.post('/api/v1/auth/login',json=credentials).status_code==200
        for path in routes: assert other.get(root+path,params={'task_id':'checkout'}).status_code==404


def test_integration_lifecycle_and_prediction_filters(setup):
    _,c,h,p=setup
    other=c.post('/api/v1/projects',headers=h,json={'name':'Empty','website_url':'https://empty.example.test'}).json()
    path=f"/api/v1/projects/{other['id']}"
    initial=c.get(path+'/integration-status').json()['data']
    assert not initial['instrumentation_configured'] and not initial['ready_for_integration']
    assert initial['telemetry_status']=='no_retained_telemetry_observed'
    assert initial['browser_sdk_installed']=='unknown' and not initial['domain_ownership_verified']
    root=f"/api/v1/projects/{p['id']}"
    assert c.get(root+'/integration-status').json()['data']['ready_for_integration']
    create_capture(c,p,4)
    assert c.get(root+'/integration-status').json()['data']['telemetry_status']=='retained_telemetry_available'
    assert c.get(root+'/analytics/difficulty',params={'prediction_available':True}).json()['data']['available']==1
    assert c.get(root+'/analytics/difficulty',params={'difficulty_level':'High'}).json()['data']['available']==0
    assert c.get(root+'/integration-status').json()['data']['retained_analytics_in_cohort']==1
    assert c.post(root+'/archive',headers=h).status_code==200
    assert not c.get(root+'/integration-status').json()['data']['ready_for_integration']


def test_all_recommendation_categories_and_unsupported_exclusion():
    from copy import deepcopy
    from product_backend.tests.test_product_recommendations import fixture, recommend
    aid,events,task,det=fixture();rec=recommend(aid,events,task,det)
    def row(identifier,version=2,valid=True):
        return {'id':identifier,'visitor_session_id':identifier,'task_id':'checkout','instrumentation_version':version,
                'analytics':{'capture':{'capture_valid':valid},'detection':deepcopy(det),'recommendations':deepcopy(rec)}}
    affected=row(aid)
    no_findings=row(str(uuid4()));no_findings['analytics']['detection']['findings']=[]
    no_findings['analytics']['recommendations']['recommendations']=[]
    unsupported=row(str(uuid4()));unsupported['analytics']['detection']['available_rules']['R01']=False
    unsupported['analytics']['detection']['findings']=[]
    unsupported['analytics']['recommendations']['recommendations']=[]
    invalid=row(str(uuid4()),valid=False);invalid['analytics']['recommendations']['recommendations']=[]
    invalid['analytics']['detection']['findings']=[]
    different=row(str(uuid4()),version=3);different['analytics']['recommendations']['recommendations']=[]
    different['analytics']['detection']['findings']=[]
    result=recommendation_groups([affected,no_findings,unsupported,invalid,different],'project')
    assert {x['template_id'] for x in result}=={'REC01','REC02','REC03','REC04','REC05'}
    click=next(x for x in result if x['template_id']=='REC01')
    assert (click['affected_attempts'],click['eligible_attempts'])==(1,2)
    assert click['priority']['recurrence']==0.5
    assert len({x['aggregate_id'] for x in result})==5
    findings=finding_groups([affected,no_findings,unsupported,invalid,different])
    assert {x['rule_id'] for x in findings}=={'R01','R02','R03','R04','R05','R08'}


def test_raw_bounded_difficulty_and_partial_prediction():
    from scripts.difficulty_interpretation import interpret_score
    def row(value,available=True):
        prediction={'available':available}
        if available:
            prediction.update(interpretation=interpret_score(value),outside_training_range={'click_count':{}} if value>7 else {},
                              model_sha256='fixture')
        return {'analytics':{'prediction':prediction},'processing_status':'partial'}
    result=difficulty([row(8),row(2),row(0,False)])
    assert result['available']==2 and result['unavailable']==1
    assert result['mean_raw']==5 and result['mean_bounded']==4.5
    assert result['categories']['High']['count']==1 and result['categories']['Low']['count']==1
    assert result['outside_training_range']==1


def test_reference_limits_do_not_truncate_counts():
    from product_backend.tests.test_product_recommendations import fixture, recommend
    rows=[]
    for _ in range(25):
        aid,events,task,det=fixture();rec=recommend(aid,events,task,det)
        rows.append({'id':aid,'visitor_session_id':aid,'task_id':'checkout','instrumentation_version':2,
                     'analytics':{'capture':{'capture_valid':True},'detection':det,'recommendations':rec}})
    group=next(x for x in recommendation_groups(rows,'project') if x['template_id']=='REC01')
    assert group['affected_attempts']==25 and group['eligible_attempts']==25
    assert group['attempt_recommendations']==25 and group['source_finding_count']==50
    assert group['source_event_count']==75
    assert len(group['source_attempt_ids'])==20 and len(group['source_finding_ids'])==20
    assert len(group['source_event_ids'])==20


def test_recommendation_aggregation_preserves_partial_evidence(setup):
    _,c,_,p=setup;root=f"/api/v1/projects/{p['id']}"
    schema=c.get('/openapi.json').json()['components']['schemas']['RecommendationItem']['properties']
    assert 'partial_evidence_affected_attempts' in schema and 'partial_evidence_eligible_attempts' in schema
    create_capture(c,p,6,'abandoned')
    create_capture(c,p,6)
    create_capture(c,p,1)
    group=c.get(root+'/recommendations').json()['items'][0]
    assert (group['eligible_attempts'],group['affected_attempts'])==(3,2)
    assert group['partial_evidence_affected_attempts']==1
    assert group['partial_evidence_eligible_attempts']==1
    assert group['priority']['partial_evidence_attempts']==1
    assert 'partial' in group['priority']['partial_evidence_note'].lower()
    findings=c.get(root+'/findings').json()['items']
    assert {x['partial_evidence'] for x in findings}=={True,False}


def test_withdrawal_updates_each_aggregate_and_restart(setup):
    app,c,_,p=setup;root=f"/api/v1/projects/{p['id']}"
    affected_a=create_capture(c,p,6);create_capture(c,p,6);normal=create_capture(c,p,1)
    def read():
        return (c.get(root+'/analytics/overview').json()['data'],
                c.get(root+'/analytics/difficulty').json()['data'],
                c.get(root+'/findings').json()['items'],
                c.get(root+'/recommendations').json()['items'][0])
    before,d0,f0,r0=read()
    assert before['sessions_created_in_range']==3 and before['attempts']==3
    assert before['completion']=={'numerator':3,'denominator':3,'rate':1.0}
    assert d0['available']==3 and all(x['affected_attempts']==2 for x in f0)
    assert (r0['affected_attempts'],r0['eligible_attempts'],r0['priority']['level'])==(2,3,'High')
    assert c.post(f"/api/v1/ingest/sessions/{normal[0]['session_id']}/withdraw",headers=normal[1]).status_code==200
    after,d1,f1,r1=read()
    assert after['sessions_created_in_range']==2 and after['attempts']==2
    assert after['completion']=={'numerator':2,'denominator':2,'rate':1.0}
    assert d1['available']==2 and d1['mean_raw']!=d0['mean_raw']
    assert all(x['affected_attempts']==2 and x['eligible_attempts']==2 for x in f1)
    assert (r1['affected_attempts'],r1['eligible_attempts'],r1['priority']['level'])==(2,2,'Moderate')
    assert c.post(f"/api/v1/ingest/sessions/{affected_a[0]['session_id']}/withdraw",headers=affected_a[1]).status_code==200
    final,d2,f2,r2=read()
    assert final['sessions_created_in_range']==1 and final['attempts']==1 and d2['available']==1
    assert all(x['affected_attempts']==1 and x['eligible_attempts']==1 for x in f2)
    assert (r2['affected_attempts'],r2['eligible_attempts'],r2['priority']['level'])==(1,1,'Moderate')
    from product_backend.main import create_app
    with TestClient(create_app(app.state.settings)) as restarted:
        assert restarted.post('/api/v1/auth/login',json={'email':'owner@example.test','password':PASSWORD}).status_code==200
        assert restarted.get(root+'/analytics/overview').json()['data']==final
        assert restarted.get(root+'/analytics/difficulty').json()['data']==d2
        assert restarted.get(root+'/findings').json()['items']==f2
        assert restarted.get(root+'/recommendations').json()['items']==[r2]


@pytest.mark.parametrize('severity,affected,eligible,expected',[
    ('High',2,3,'High'),('High',1,3,'Moderate'),('High',2,2,'Moderate'),
    ('High',2,4,'High'),('High',2,5,'Moderate'),('Moderate',2,8,'Moderate'),
    ('Moderate',2,9,'Low'),('Moderate',1,3,'Low')])
def test_priority_boundaries(severity,affected,eligible,expected):
    assert priority_for(severity,affected,eligible)['level']==expected
