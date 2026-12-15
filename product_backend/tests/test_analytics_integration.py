"""End-to-end product processing using isolated HTTP and SQLite fixtures."""
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from uuid import uuid4
from fastapi.testclient import TestClient
from product_backend.tests.test_ingestion_api import setup,session,attempt,evt,batch,ORIGIN,POLICY,PASSWORD
from product_backend import analytics,product_prediction


def endpoint(p,aid): return '/api/v1/projects/'+p['id']+'/attempts/'+aid+'/analytics'


def submit_click_task(c,headers,aid):
    events=[evt('task_start',1,0,visibility='visible')]
    events += [evt('click',i+2,t,element_id='checkout.submit') for i,t in enumerate((100,200,300))]
    events.append(evt('task_end',5,10000,outcome='completed'))
    assert c.post('/api/v1/ingest/events',headers=headers,json=batch(aid,events)).status_code==200
    return events


def test_automatic_results_persist_and_are_owner_only(setup):
    app,c,h,p=setup;visitor,headers,_=session(c,p);aid,_=attempt(c,headers);events=submit_click_task(c,headers,aid)
    final=c.post(f'/api/v1/ingest/attempts/{aid}/finalize',headers=headers)
    assert final.status_code==200 and final.json()['processing_status']=='partial'
    r=c.get(endpoint(p,aid));assert r.status_code==200
    result=r.json()['analytics'];assert result['capture']['capture_valid']
    assert result['capture']['features']['click_count']==3 and result['capture']['features']['keypress_count']==0
    assert result['prediction']['available'] and result['prediction']['interpretation']['raw_prediction'] is not None
    assert {f['rule_id'] for f in result['detection']['findings']}=={'R01','R02'}
    assert [x['template_id'] for x in result['recommendations']['recommendations']]==['REC01']
    assert visitor['credential'] not in r.text and 'event_json' not in r.text
    assert c.post(f'/api/v1/ingest/attempts/{aid}/finalize',headers=headers).json()['replayed']
    with app.state.db.connect() as db:
        assert db.execute('SELECT COUNT(*) FROM attempt_analytics WHERE attempt_id=?',(aid,)).fetchone()[0]==1
        assert db.execute('SELECT COUNT(*) FROM interaction_events WHERE attempt_id=?',(aid,)).fetchone()[0]==len(events)
    with TestClient(app) as b:
        creds={'email':'another@example.test','password':PASSWORD}
        assert b.post('/api/v1/auth/register',json=creds).status_code==201
        assert b.post('/api/v1/auth/login',json=creds).status_code==200
        assert b.get(endpoint(p,aid)).status_code==404
    with TestClient(app) as anonymous: assert anonymous.get(endpoint(p,aid),headers=headers).status_code==401
    with TestClient(analytics_restart(app)) as restarted:
        assert restarted.post('/api/v1/auth/login',json={'email':'owner@example.test','password':PASSWORD}).status_code==200
        assert restarted.get(endpoint(p,aid)).json()['analytics']==result


def analytics_restart(app):
    from product_backend.main import create_app
    return create_app(app.state.settings)


def test_missing_predictor_keeps_independent_behavioral_results(setup):
    app,c,h,p=setup;pid=p['id']
    task={'tasks':[{'task_id':'checkout','elements':['checkout.submit'],'event_types':['click','visibility_change']}]}
    assert c.put(f'/api/v1/projects/{pid}/instrumentation',headers=h,json=task).json()['version']==3
    data={'integration_id':p['public_id'],'request_id':str(uuid4()),'instrumentation_version':3,'consent':True,'consent_policy_version':POLICY}
    v=c.post('/api/v1/ingest/sessions',headers={'Origin':ORIGIN},json=data).json()
    headers={'Origin':ORIGIN,'Authorization':'Bearer '+v['credential']}
    aid=c.post('/api/v1/ingest/attempts',headers=headers,json={'request_id':str(uuid4()),'task_id':'checkout','instrumentation_version':3}).json()['attempt_id']
    events=[evt('task_start',1,0,visibility='visible')]+[evt('click',i+2,t,element_id='checkout.submit') for i,t in enumerate((100,200,300))]+[evt('task_end',5,1000,outcome='completed')]
    assert c.post('/api/v1/ingest/events',headers=headers,json=batch(aid,events,3)).status_code==200
    assert c.post(f'/api/v1/ingest/attempts/{aid}/finalize',headers=headers).json()['processing_status']=='partial'
    result=c.get(endpoint(p,aid)).json()['analytics']
    assert result['capture']['features']['keypress_count'] is None and not result['prediction']['available']
    assert {f['rule_id'] for f in result['detection']['findings']}=={'R01','R02'}
    assert [r['template_id'] for r in result['recommendations']['recommendations']]==['REC01']


def test_processing_failure_and_authorized_retry(setup,monkeypatch):
    app,c,h,p=setup;_,headers,_=session(c,p);aid,_=attempt(c,headers);submit_click_task(c,headers,aid)
    real=analytics.extract_product_features
    def fail(*args,**kwargs): raise RuntimeError('private fixture detail')
    monkeypatch.setattr(analytics,'extract_product_features',fail)
    assert c.post(f'/api/v1/ingest/attempts/{aid}/finalize',headers=headers).json()['processing_status']=='failed'
    failed=c.get(endpoint(p,aid)).json()['analytics']
    assert failed['reason']=='analytics_processing_failed' and 'private fixture detail' not in str(failed)
    monkeypatch.setattr(analytics,'extract_product_features',real)
    assert c.post(endpoint(p,aid)+'/retry').status_code==403
    assert c.post(endpoint(p,aid)+'/retry',headers=h).json()['processing_status']=='partial'
    assert c.get(endpoint(p,aid)).json()['analytics']['prediction']['available']


def test_model_failure_does_not_disable_findings(setup,monkeypatch):
    app,c,h,p=setup;_,headers,_=session(c,p);aid,_=attempt(c,headers);submit_click_task(c,headers,aid)
    def fail(): raise ValueError('unavailable')
    monkeypatch.setattr(product_prediction,'_verified_pipeline',fail)
    assert c.post(f'/api/v1/ingest/attempts/{aid}/finalize',headers=headers).json()['processing_status']=='partial'
    result=c.get(endpoint(p,aid)).json()['analytics']
    assert not result['prediction']['available'] and len(result['detection']['findings'])==2
    assert result['recommendations']['recommendations'][0]['template_id']=='REC01'
    monkeypatch.undo()
    assert c.post(endpoint(p,aid)+'/retry',headers=h).status_code==200
    assert c.get(endpoint(p,aid)).json()['analytics']['prediction']['available']


def test_concurrent_withdrawal_cannot_resurrect_analytics(setup,monkeypatch):
    app,c,h,p=setup;v,headers,_=session(c,p);aid,_=attempt(c,headers);submit_click_task(c,headers,aid)
    started=Event();resume=Event();real=analytics.extract_product_features
    def delay(*args,**kwargs):
        started.set();assert resume.wait(5)
        return real(*args,**kwargs)
    monkeypatch.setattr(analytics,'extract_product_features',delay)
    def finish():
        with TestClient(app) as client: return client.post(f'/api/v1/ingest/attempts/{aid}/finalize',headers=headers).status_code
    def withdraw():
        with TestClient(app) as client: return client.post(f"/api/v1/ingest/sessions/{v['session_id']}/withdraw",headers=headers).status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        f=pool.submit(finish);assert started.wait(5);w=pool.submit(withdraw);resume.set();assert f.result()==200 and w.result()==200
    assert c.get(endpoint(p,aid)).status_code==404
    with app.state.db.connect() as db:
        assert db.execute('SELECT COUNT(*) FROM attempt_analytics WHERE attempt_id=?',(aid,)).fetchone()[0]==0
        assert db.execute('SELECT COUNT(*) FROM interaction_events WHERE attempt_id=?',(aid,)).fetchone()[0]==0
    with TestClient(analytics_restart(app)) as restarted:
        assert restarted.post('/api/v1/auth/login',json={'email':'owner@example.test','password':PASSWORD}).status_code==200
        assert restarted.get(endpoint(p,aid)).status_code==404


def test_interrupted_pending_recovers_after_restart(setup,monkeypatch):
    app,c,h,p=setup;_,headers,_=session(c,p);aid,_=attempt(c,headers);submit_click_task(c,headers,aid)
    real=analytics.process_attempt
    monkeypatch.setattr(analytics,'process_attempt',lambda *args,**kw:'pending')
    assert c.post(f'/api/v1/ingest/attempts/{aid}/finalize',headers=headers).json()['processing_status']=='pending'
    monkeypatch.setattr(analytics,'process_attempt',real)
    with TestClient(analytics_restart(app)) as restarted:
        login=restarted.post('/api/v1/auth/login',json={'email':'owner@example.test','password':PASSWORD})
        new_h={'X-CSRF-Token':login.json()['csrf_token']}
        assert restarted.get(endpoint(p,aid)).json()['processing_status']=='pending'
        assert restarted.post(endpoint(p,aid)+'/retry',headers=new_h).json()['processing_status']=='partial'
        assert restarted.get(endpoint(p,aid)).json()['analytics']['prediction']['available']


def test_withdraw_before_pending_processing_deletes_work(setup,monkeypatch):
    app,c,h,p=setup;v,headers,_=session(c,p);aid,_=attempt(c,headers);submit_click_task(c,headers,aid)
    monkeypatch.setattr(analytics,'process_attempt',lambda *args,**kw:'pending')
    assert c.post(f'/api/v1/ingest/attempts/{aid}/finalize',headers=headers).json()['processing_status']=='pending'
    assert c.post(f"/api/v1/ingest/sessions/{v['session_id']}/withdraw",headers=headers).status_code==200
    with app.state.db.connect() as db:
        assert db.execute('SELECT COUNT(*) FROM task_attempts WHERE id=?',(aid,)).fetchone()[0]==0
    assert c.get(endpoint(p,aid)).status_code==404


def test_concurrent_finalization_runs_prediction_once(setup,monkeypatch):
    app,c,h,p=setup;_,headers,_=session(c,p);aid,_=attempt(c,headers);submit_click_task(c,headers,aid)
    calls=[];real=analytics.predict_product
    def count(*args,**kw): calls.append(1);return real(*args,**kw)
    monkeypatch.setattr(analytics,'predict_product',count)
    def finish():
        with TestClient(app) as client: return client.post(f'/api/v1/ingest/attempts/{aid}/finalize',headers=headers)
    with ThreadPoolExecutor(max_workers=2) as pool: responses=list(pool.map(lambda _:finish(),range(2)))
    assert all(r.status_code==200 for r in responses) and sorted(r.json()['replayed'] for r in responses)==[False,True]
    assert len(calls)==1
    with app.state.db.connect() as db: assert db.execute('SELECT COUNT(*) FROM attempt_analytics WHERE attempt_id=?',(aid,)).fetchone()[0]==1
