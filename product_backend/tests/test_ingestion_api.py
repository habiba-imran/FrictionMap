"""Isolated HTTP integration tests; all visitors and events are software fixtures."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import time
from uuid import uuid4
import pytest
from fastapi.testclient import TestClient
from product_backend.config import Settings
from product_backend.main import create_app
from product_backend.ingestion import POLICY,load_finalized_evidence
from product_backend.security import RateLimiter
from product_backend import ingestion
from product_backend import sdk_delivery
import product_backend.main as product_main

ORIGIN='https://shop.example.test'
PASSWORD='Disposable test password 123!'


@pytest.fixture
def setup(tmp_path):
    app=create_app(Settings(environment='test',database=tmp_path/'product.sqlite',auth_attempts=1000))
    app.state.db.migrate_ingestion_v2()
    with TestClient(app) as developer:
        creds={'email':'owner@example.test','password':PASSWORD}
        assert developer.post('/api/v1/auth/register',json=creds).status_code==201
        login=developer.post('/api/v1/auth/login',json=creds)
        auth={'X-CSRF-Token':login.json()['csrf_token']}
        p=developer.post('/api/v1/projects',headers=auth,json={'name':'Shop','website_url':ORIGIN})
        assert p.status_code==201
        project=p.json();pid=project['id']
        payload={'tasks':[{'task_id':'checkout','elements':['checkout.submit','checkout.address'],
                           'fields':['checkout.address'],'event_types':['click','keydown','focusin','visibility_change']}]}
        assert developer.put(f'/api/v1/projects/{pid}/instrumentation',headers=auth,json=payload).status_code==200
        yield app,developer,auth,project


def session(client,project,request_id=None):
    data={'integration_id':project['public_id'],'request_id':request_id or str(uuid4()),
          'instrumentation_version':2,'consent':True,'consent_policy_version':POLICY}
    response=client.post('/api/v1/ingest/sessions',headers={'Origin':ORIGIN},json=data)
    assert response.status_code==201,response.text
    result=response.json()
    return result,{'Origin':ORIGIN,'Authorization':'Bearer '+result['credential']},data


def attempt(client,headers,request_id=None,task='checkout'):
    data={'request_id':request_id or str(uuid4()),'task_id':task,'instrumentation_version':2}
    response=client.post('/api/v1/ingest/attempts',headers=headers,json=data)
    assert response.status_code==201,response.text
    return response.json()['attempt_id'],data


def evt(kind,seq,elapsed,**extra):
    return {'event_id':str(uuid4()),'event_type':kind,'sequence_no':seq,'elapsed_ms':elapsed,**extra}


def batch(aid,events,version=2): return {'attempt_id':aid,'instrumentation_version':version,'events':events}


def test_public_config_consent_cors_and_no_tracking(setup,monkeypatch,tmp_path):
    monkeypatch.setattr(sdk_delivery,'SDK_ARTIFACT',tmp_path/'missing.js')
    app,c,h,p=setup
    url=f"/api/v1/sdk/{p['public_id']}/config"
    response=c.get(url,headers={'Origin':ORIGIN})
    assert response.status_code==200 and response.json()['instrumentation']['version']==2
    assert response.json()['ingestion_status']=='available' and response.json()['sdk_status']=='pending'
    assert p['id'] not in response.text and 'credential' not in response.json()
    assert response.headers['access-control-allow-origin']==ORIGIN
    assert 'access-control-allow-credentials' not in response.headers
    owner=c.get('/api/v1/projects/'+p['id']+'/sdk-config').json()
    assert owner['ingestion_status']=='available' and owner['sdk_status']=='pending'
    with app.state.db.connect() as db: assert db.execute('SELECT COUNT(*) FROM visitor_sessions').fetchone()[0]==0
    assert c.get(url,headers={'Origin':'https://evil.example.test'}).status_code==403
    assert c.get(url,headers={'Origin':'https://shop.example.test:444'}).status_code==403
    assert c.get('/api/v1/sdk/unknown/config',headers={'Origin':ORIGIN}).status_code==404
    assert c.options(url,headers={'Origin':ORIGIN,'Access-Control-Request-Method':'GET'}).status_code==204
    assert c.options('/api/v1/sdk/unknown/config',headers={'Origin':ORIGIN,'Access-Control-Request-Method':'GET'}).status_code==403
    preflight=c.options('/api/v1/ingest/events',headers={'Origin':ORIGIN,'Access-Control-Request-Method':'POST',
                       'Access-Control-Request-Headers':'authorization,content-type'})
    assert preflight.status_code==204 and preflight.headers['access-control-allow-origin']==ORIGIN
    assert 'access-control-allow-credentials' not in preflight.headers
    assert c.options('/api/v1/ingest/events',headers={'Origin':'https://evil.example.test','Access-Control-Request-Method':'POST'}).status_code==403
    data={'integration_id':p['public_id'],'request_id':str(uuid4()),'instrumentation_version':2,'consent':False,'consent_policy_version':POLICY}
    assert c.post('/api/v1/ingest/sessions',headers={'Origin':ORIGIN},json=data).status_code==422
    data['consent']=True;data['consent_policy_version']='unapproved'
    assert c.post('/api/v1/ingest/sessions',headers={'Origin':ORIGIN},json=data).status_code==422
    data['consent_policy_version']=POLICY;data['instrumentation_version']=1
    assert c.post('/api/v1/ingest/sessions',headers={'Origin':ORIGIN},json=data).status_code==409
    data['instrumentation_version']=2;data['consent']=1
    assert c.post('/api/v1/ingest/sessions',headers={'Origin':ORIGIN},json=data).status_code==422
    assert c.post('/api/v1/projects/'+p['id']+'/archive',headers=h).status_code==200
    assert c.get(url,headers={'Origin':ORIGIN}).status_code==403


def test_scoped_credentials_replay_and_isolation(setup,caplog):
    app,c,h,p=setup
    first,headers,data=session(c,p)
    assert c.post('/api/v1/ingest/sessions',headers={'Origin':ORIGIN},json=data).status_code==409
    changed={**data,'instrumentation_version':1}
    assert c.post('/api/v1/ingest/sessions',headers={'Origin':ORIGIN},json=changed).status_code==409
    with app.state.db.connect() as db:
        row=db.execute('SELECT * FROM visitor_sessions').fetchone()
        assert row['token_hash']!=first['credential'] and first['credential'] not in str(dict(row))
    aid,attempt_data=attempt(c,headers)
    assert first['credential'] not in caplog.text
    assert c.post('/api/v1/ingest/attempts',headers={'Origin':ORIGIN},json=attempt_data).status_code==401
    again=c.post('/api/v1/ingest/attempts',headers=headers,json=attempt_data)
    assert again.status_code==201 and again.json()['attempt_id']==aid and again.json()['replayed'] is True
    assert c.post('/api/v1/ingest/attempts',headers=headers,json={**attempt_data,'instrumentation_version':1}).status_code==409
    _,other,_=session(c,p)
    event=evt('task_start',1,0,visibility='visible')
    assert c.post('/api/v1/ingest/events',headers=other,json=batch(aid,[event])).status_code==404
    with TestClient(app) as anonymous:
        assert anonymous.get('/api/v1/projects',headers=headers).status_code==401
        assert anonymous.post('/api/v1/ingest/attempts',headers={'Origin':ORIGIN},json=attempt_data).status_code==401
    with app.state.db.connect() as db: db.execute('UPDATE visitor_sessions SET expires_at=? WHERE id=?',(int(time.time())-1,first['session_id']))
    assert c.post('/api/v1/ingest/attempts',headers=headers,json=attempt_data).status_code==401
    assert c.post('/api/v1/ingest/sessions/'+first['session_id']+'/withdraw',headers=headers).status_code==200


def test_atomic_events_replay_finalization_and_restart(setup):
    app,c,h,p=setup;visitor,headers,_=session(c,p);aid,_=attempt(c,headers)
    start=evt('task_start',1,0,visibility='visible');click=evt('click',2,100,element_id='checkout.submit')
    end=evt('task_end',3,500,outcome='completed')
    r=c.post('/api/v1/ingest/events',headers=headers,json=batch(aid,[start,click]))
    assert r.status_code==200 and r.json()=={'accepted':2,'replayed':0}
    r=c.post('/api/v1/ingest/events',headers=headers,json=batch(aid,[start,click,end]))
    assert r.status_code==200 and r.json()=={'accepted':1,'replayed':2}
    conflicting={**click,'elapsed_ms':101}
    assert c.post('/api/v1/ingest/events',headers=headers,json=batch(aid,[conflicting])).status_code==409
    fin=c.post(f'/api/v1/ingest/attempts/{aid}/finalize',headers=headers)
    assert fin.status_code==200 and fin.json()['status']=='completed' and fin.json()['processing_status']=='partial'
    assert c.post(f'/api/v1/ingest/attempts/{aid}/finalize',headers=headers).json()['replayed'] is True
    assert c.post('/api/v1/ingest/events',headers=headers,json=batch(aid,[end])).status_code==409
    with app.state.db.connect() as db:
        stored,events=load_finalized_evidence(db,p['id'],visitor['session_id'],aid)
        assert len(events)==3 and stored['processing_status']=='partial'
        assert db.execute('SELECT COUNT(*) FROM attempt_analytics WHERE attempt_id=?',(aid,)).fetchone()[0]==1
    restarted=create_app(app.state.settings)
    with restarted.state.db.connect() as db:
        assert len(load_finalized_evidence(db,p['id'],visitor['session_id'],aid)[1])==3


def test_reject_invalid_batches_atomically_and_incomplete(setup):
    app,c,h,p=setup;_,headers,_=session(c,p);aid,_=attempt(c,headers)
    start=evt('task_start',1,0,visibility='visible')
    bad=evt('click',2,10,element_id='unknown')
    assert c.post('/api/v1/ingest/events',headers=headers,json=batch(aid,[start,bad])).status_code==422
    with app.state.db.connect() as db: assert db.execute('SELECT COUNT(*) FROM interaction_events').fetchone()[0]==0
    for bad in [evt('click',2,10,element_id='checkout.submit',value='secret'),
                evt('keydown',2,-1,element_id='checkout.address'),
                evt('input_change',2,10,element_id='checkout.address'),
                evt('click',3,10,element_id='checkout.submit')]:
        assert c.post('/api/v1/ingest/events',headers=headers,json=batch(aid,[start,bad])).status_code in (409,422)
        with app.state.db.connect() as db: assert db.execute('SELECT COUNT(*) FROM interaction_events').fetchone()[0]==0
    assert c.post('/api/v1/ingest/events',headers=headers,json=batch(aid,[start],version=1)).status_code==409
    assert c.post('/api/v1/ingest/events',headers=headers,json=batch(aid,[start])).status_code==200
    r=c.post(f'/api/v1/ingest/attempts/{aid}/finalize',headers=headers)
    assert r.json()['status']=='incomplete' and r.json()['processing_status']=='unavailable'
    analytics=c.get(f"/api/v1/projects/{p['id']}/attempts/{aid}/analytics").json()['analytics']
    assert analytics['reason']=='incomplete' and analytics['capture']['capture_valid'] is False
    assert not analytics['prediction']['available'] and not analytics['recommendations']['recommendations']


def test_withdrawal_after_archival_deletes_and_remains_idempotent(setup):
    app,c,h,p=setup;visitor,headers,_=session(c,p);aid,_=attempt(c,headers)
    start=evt('task_start',1,0,visibility='visible');end=evt('task_end',2,100,outcome='completed')
    assert c.post('/api/v1/ingest/events',headers=headers,json=batch(aid,[start,end])).status_code==200
    assert c.post(f'/api/v1/ingest/attempts/{aid}/finalize',headers=headers).status_code==200
    with app.state.db.connect() as db:
        assert db.execute('SELECT COUNT(*) FROM attempt_analytics WHERE attempt_id=?',(aid,)).fetchone()[0]==1
    assert c.post('/api/v1/projects/'+p['id']+'/archive',headers=h).status_code==200
    path='/api/v1/ingest/sessions/'+visitor['session_id']+'/withdraw'
    pre=c.options(path,headers={'Origin':ORIGIN,'Access-Control-Request-Method':'POST','Access-Control-Request-Headers':'authorization'})
    assert pre.status_code==204
    assert c.post(path,headers=headers).json()=={'withdrawn':True,'replayed':False}
    assert c.post(path,headers=headers).json()=={'withdrawn':True,'replayed':True}
    with app.state.db.connect() as db:
        assert db.execute('SELECT COUNT(*) FROM task_attempts').fetchone()[0]==0
        assert db.execute('SELECT COUNT(*) FROM interaction_events').fetchone()[0]==0
        assert db.execute('SELECT COUNT(*) FROM attempt_analytics').fetchone()[0]==0
        with pytest.raises(ValueError): load_finalized_evidence(db,p['id'],visitor['session_id'],aid)
    with create_app(app.state.settings).state.db.connect() as db:
        assert db.execute('SELECT COUNT(*) FROM interaction_events').fetchone()[0]==0


def test_concurrent_duplicate_and_finalization(setup):
    app,c,h,p=setup;_,headers,_=session(c,p);aid,_=attempt(c,headers)
    start=evt('task_start',1,0,visibility='visible');end=evt('task_end',2,100,outcome='completed')
    def send():
        with TestClient(app) as client: return client.post('/api/v1/ingest/events',headers=headers,json=batch(aid,[start,end]))
    with ThreadPoolExecutor(max_workers=2) as pool: responses=list(pool.map(lambda _:send(),range(2)))
    assert all(r.status_code==200 for r in responses)
    assert sum(r.json()['accepted'] for r in responses)==2
    def finish():
        with TestClient(app) as client: return client.post(f'/api/v1/ingest/attempts/{aid}/finalize',headers=headers)
    with ThreadPoolExecutor(max_workers=2) as pool: responses=list(pool.map(lambda _:finish(),range(2)))
    assert all(r.status_code==200 for r in responses)
    assert sorted(r.json()['replayed'] for r in responses)==[False,True]
    with app.state.db.connect() as db: assert db.execute('SELECT COUNT(*) FROM interaction_events').fetchone()[0]==2


def test_conflicting_partial_batch_rolls_back(setup):
    app,c,h,p=setup;_,headers,_=session(c,p);aid,_=attempt(c,headers)
    start=evt('task_start',1,0,visibility='visible')
    assert c.post('/api/v1/ingest/events',headers=headers,json=batch(aid,[start])).status_code==200
    click=evt('click',2,10,element_id='checkout.submit')
    conflict={**start,'visibility':'hidden'}
    assert c.post('/api/v1/ingest/events',headers=headers,json=batch(aid,[click,conflict])).status_code==409
    with app.state.db.connect() as db: assert db.execute('SELECT COUNT(*) FROM interaction_events').fetchone()[0]==1


def test_event_and_attempt_limits(setup,monkeypatch):
    app,c,h,p=setup;_,headers,_=session(c,p);aid,_=attempt(c,headers)
    monkeypatch.setattr(ingestion,'ATTEMPTS_MAX',1)
    r=c.post('/api/v1/ingest/attempts',headers=headers,json={'request_id':str(uuid4()),'task_id':'checkout','instrumentation_version':2})
    assert r.status_code==429
    start=evt('task_start',1,0,visibility='visible');click=evt('click',2,1,element_id='checkout.submit')
    monkeypatch.setattr(ingestion,'ATTEMPT_MAX',1)
    assert c.post('/api/v1/ingest/events',headers=headers,json=batch(aid,[start,click])).status_code==429
    with app.state.db.connect() as db: assert db.execute('SELECT COUNT(*) FROM interaction_events').fetchone()[0]==0
    monkeypatch.setattr(ingestion,'ATTEMPT_MAX',1000);monkeypatch.setattr(ingestion,'SESSION_MAX',1)
    assert c.post('/api/v1/ingest/events',headers=headers,json=batch(aid,[start,click])).status_code==429
    with app.state.db.connect() as db: assert db.execute('SELECT COUNT(*) FROM interaction_events').fetchone()[0]==0
    assert c.post('/api/v1/ingest/events',headers=headers,json=batch(aid,[start]*51)).status_code==422
    assert c.post('/api/v1/ingest/events',headers=headers,content=b'x'*70000).status_code==413


def test_active_project_session_limit(setup,monkeypatch):
    app,c,h,p=setup;session(c,p)
    monkeypatch.setattr(ingestion,'ACTIVE_SESSIONS_MAX',1)
    data={'integration_id':p['public_id'],'request_id':str(uuid4()),'instrumentation_version':2,
          'consent':True,'consent_policy_version':POLICY}
    assert c.post('/api/v1/ingest/sessions',headers={'Origin':ORIGIN},json=data).status_code==429


def test_instrumentation_snapshot_origin_removal_and_timeout(setup):
    app,c,h,p=setup;visitor,headers,_=session(c,p);aid,_=attempt(c,headers)
    pid=p['id'];url=f'/api/v1/projects/{pid}/instrumentation'
    new={'tasks':[{'task_id':'newflow','elements':['newflow.submit'],'event_types':['click']}]}
    assert c.put(url,headers=h,json=new).json()['version']==3
    start=evt('task_start',1,0,visibility='visible')
    assert c.post('/api/v1/ingest/events',headers=headers,json=batch(aid,[start])).status_code==200
    with app.state.db.connect() as db: db.execute('UPDATE task_attempts SET last_activity_at=? WHERE id=?',(int(time.time())-1801,aid))
    click=evt('click',2,10,element_id='checkout.submit')
    assert c.post('/api/v1/ingest/events',headers=headers,json=batch(aid,[click])).status_code==409
    with app.state.db.connect() as db:
        row=db.execute('SELECT status,processing_status,instrumentation_version FROM task_attempts WHERE id=?',(aid,)).fetchone()
        assert tuple(row)==('timed_out','unavailable',2)
    assert c.put(f'/api/v1/projects/{pid}/origins',headers=h,json={'origins':['https://different.example.test']}).status_code==200
    assert c.post('/api/v1/ingest/events',headers=headers,json=batch(aid,[click])).status_code==403
    path=f"/api/v1/ingest/sessions/{visitor['session_id']}/withdraw"
    assert c.post(path,headers=headers).status_code==200


def test_invalid_submission_pairing_does_not_enter_pending(setup):
    app,c,h,p=setup
    pid=p['id']
    payload={'tasks':[{'task_id':'submitflow','elements':['field'], 'fields':['field'],
                       'event_types':['submit_attempt','submit_result']}]}
    assert c.put(f'/api/v1/projects/{pid}/instrumentation',headers=h,json=payload).status_code==200
    data={'integration_id':p['public_id'],'request_id':str(uuid4()),'instrumentation_version':3,'consent':True,'consent_policy_version':POLICY}
    created=c.post('/api/v1/ingest/sessions',headers={'Origin':ORIGIN},json=data).json()
    headers={'Origin':ORIGIN,'Authorization':'Bearer '+created['credential']}
    r=c.post('/api/v1/ingest/attempts',headers=headers,json={'request_id':str(uuid4()),'task_id':'submitflow','instrumentation_version':3})
    aid=r.json()['attempt_id']
    events=[evt('task_start',1,0,visibility='visible'),evt('submit_attempt',2,10,submission_id=1,validation_cycle_id=1),
            evt('task_end',3,20,outcome='completed')]
    assert c.post('/api/v1/ingest/events',headers=headers,json=batch(aid,events,3)).status_code==200
    result=c.post(f'/api/v1/ingest/attempts/{aid}/finalize',headers=headers).json()
    assert result['status']=='invalid' and result['processing_status']=='unavailable'


def test_concurrent_withdrawal_never_leaves_event_or_pending_work(setup):
    app,c,h,p=setup;visitor,headers,_=session(c,p);aid,_=attempt(c,headers)
    start=evt('task_start',1,0,visibility='visible')
    path=f"/api/v1/ingest/sessions/{visitor['session_id']}/withdraw"
    def send():
        with TestClient(app) as client: return client.post('/api/v1/ingest/events',headers=headers,json=batch(aid,[start])).status_code
    def withdraw():
        with TestClient(app) as client: return client.post(path,headers=headers).status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        a=pool.submit(send);b=pool.submit(withdraw);results=(a.result(),b.result())
    assert results[0] in (200,401) and results[1]==200
    with app.state.db.connect() as db:
        assert db.execute('SELECT COUNT(*) FROM interaction_events').fetchone()[0]==0
        assert db.execute('SELECT COUNT(*) FROM task_attempts').fetchone()[0]==0
    assert c.post('/api/v1/ingest/events',headers=headers,json=batch(aid,[start])).status_code==401


def test_cross_project_credentials_and_developer_ownership(setup):
    app,a,ha,pa=setup
    va,headers_a,_=session(a,pa);aid,_=attempt(a,headers_a)
    with TestClient(app) as b:
        creds={'email':'second@example.test','password':PASSWORD}
        assert b.post('/api/v1/auth/register',json=creds).status_code==201
        hb={'X-CSRF-Token':b.post('/api/v1/auth/login',json=creds).json()['csrf_token']}
        pb=b.post('/api/v1/projects',headers=hb,json={'name':'Other','website_url':ORIGIN}).json()
        payload={'tasks':[{'task_id':'checkout','elements':['checkout.submit'],'event_types':['click']}]}
        assert b.put('/api/v1/projects/'+pb['id']+'/instrumentation',headers=hb,json=payload).status_code==200
        _,headers_b,_=session(b,pb)
        start=evt('task_start',1,0,visibility='visible')
        assert b.post('/api/v1/ingest/events',headers=headers_b,json=batch(aid,[start])).status_code==404
        assert b.get('/api/v1/projects/'+pa['id']+'/sdk-config').status_code==404
        assert a.get('/api/v1/projects/'+pb['id']+'/sdk-config').status_code==404
    with app.state.db.connect() as db:
        assert db.execute('SELECT COUNT(*) FROM interaction_events').fetchone()[0]==0


def test_session_request_retries_never_duplicate_or_reissue_token(setup):
    app,c,h,p=setup
    data={'integration_id':p['public_id'],'request_id':str(uuid4()),'instrumentation_version':2,
          'consent':True,'consent_policy_version':POLICY}
    def create():
        with TestClient(app) as client: return client.post('/api/v1/ingest/sessions',headers={'Origin':ORIGIN},json=data)
    with ThreadPoolExecutor(max_workers=2) as pool: responses=list(pool.map(lambda _:create(),range(2)))
    assert sorted(r.status_code for r in responses)==[201,409]
    denied=next(r for r in responses if r.status_code==409)
    issued=next(r.json()['credential'] for r in responses if r.status_code==201)
    assert issued not in denied.text and 'credential' not in denied.json()
    with app.state.db.connect() as db: assert db.execute('SELECT COUNT(*) FROM visitor_sessions').fetchone()[0]==1


def test_withdrawal_credential_has_seven_day_limit(setup):
    app,c,h,p=setup;visitor,headers,_=session(c,p)
    with app.state.db.connect() as db:
        db.execute('UPDATE visitor_sessions SET withdrawal_expires_at=? WHERE id=?',(int(time.time())-1,visitor['session_id']))
    assert c.post(f"/api/v1/ingest/sessions/{visitor['session_id']}/withdraw",headers=headers).status_code==401


def test_invalid_task_and_concurrent_attempt_idempotency(setup):
    app,c,h,p=setup;_,headers,_=session(c,p)
    data={'request_id':str(uuid4()),'task_id':'unregistered','instrumentation_version':2}
    assert c.post('/api/v1/ingest/attempts',headers=headers,json=data).status_code==422
    data['task_id']='checkout'
    def create():
        with TestClient(app) as client: return client.post('/api/v1/ingest/attempts',headers=headers,json=data)
    with ThreadPoolExecutor(max_workers=2) as pool: responses=list(pool.map(lambda _:create(),range(2)))
    assert all(r.status_code==201 for r in responses)
    assert len({r.json()['attempt_id'] for r in responses})==1
    assert sorted(r.json()['replayed'] for r in responses)==[False,True]


def test_public_rate_limit_and_openapi_security(setup):
    app,c,h,p=setup;spec=c.get('/openapi.json').json()
    assert spec['paths']['/api/v1/ingest/events']['post']['security']==[{'VisitorBearer':[]}]
    assert spec['paths']['/api/v1/ingest/events']['post']['responses']['200']['content']['application/json']['schema']
    app.state.public_limiter=RateLimiter(2,60)
    path=f"/api/v1/sdk/{p['public_id']}/config"
    assert c.get(path,headers={'Origin':ORIGIN}).status_code==200
    assert c.get(path,headers={'Origin':ORIGIN}).status_code==200
    assert c.get(path,headers={'Origin':ORIGIN}).status_code==429


def test_ordered_steps_require_configured_contiguous_flow(setup):
    app,c,h,p=setup;pid=p['id']
    task={'tasks':[{'task_id':'flow','elements':['flow.next'],
                    'event_types':['page_step_change'],'ordered_steps':['one','two','three']}]}
    assert c.put(f'/api/v1/projects/{pid}/instrumentation',headers=h,json=task).json()['version']==3
    req={'integration_id':p['public_id'],'request_id':str(uuid4()),'instrumentation_version':3,'consent':True,'consent_policy_version':POLICY}
    session_data=c.post('/api/v1/ingest/sessions',headers={'Origin':ORIGIN},json=req).json()
    headers={'Origin':ORIGIN,'Authorization':'Bearer '+session_data['credential']}
    attempt_data={'request_id':str(uuid4()),'task_id':'flow','instrumentation_version':3}
    aid=c.post('/api/v1/ingest/attempts',headers=headers,json=attempt_data).json()['attempt_id']
    start=evt('task_start',1,0,visibility='visible')
    wrong=evt('page_step_change',2,10,from_step=1,to_step=2)
    assert c.post('/api/v1/ingest/events',headers=headers,json=batch(aid,[start,wrong],3)).status_code==409
    with app.state.db.connect() as db: assert db.execute('SELECT COUNT(*) FROM interaction_events').fetchone()[0]==0
    forward=evt('page_step_change',2,10,from_step=0,to_step=1)
    backward=evt('page_step_change',3,20,from_step=1,to_step=0)
    assert c.post('/api/v1/ingest/events',headers=headers,json=batch(aid,[start,forward,backward],3)).status_code==200


def test_versioned_sdk_delivery_reports_actual_artifact(setup,monkeypatch,tmp_path):
    app,c,h,p=setup
    artifact=tmp_path/'frictionmap-sdk-1.0.0.js'
    monkeypatch.setattr(product_main,'SDK_ARTIFACT',artifact)
    monkeypatch.setattr(sdk_delivery,'SDK_ARTIFACT',artifact)
    url='/sdk/frictionmap-sdk-1.0.0.js'
    assert c.get(url).status_code==404
    assert c.get('/api/v1/projects/'+p['id']+'/sdk-config').json()['sdk_status']=='pending'
    artifact.write_text('window.testSdk=true;',encoding='utf-8')
    response=c.get(url,headers={'Origin':'https://other.example.test'})
    assert response.status_code==200 and response.text=='window.testSdk=true;'
    assert response.headers['content-type'].startswith('application/javascript')
    assert response.headers['access-control-allow-origin']=='*'
    assert 'access-control-allow-credentials' not in response.headers
    assert c.get('/sdk/other.js').status_code==404
    assert c.get('/api/v1/projects/'+p['id']+'/sdk-config').json()['sdk_status']=='available'
    assert c.get(f"/api/v1/sdk/{p['public_id']}/config",headers={'Origin':ORIGIN}).json()['sdk_status']=='available'
