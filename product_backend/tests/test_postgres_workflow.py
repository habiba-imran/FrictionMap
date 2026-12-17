"""Actual PostgreSQL API execution; fictional interactions, never model training."""
import hashlib
from fastapi.testclient import TestClient
import pytest
from product_backend.tests.postgres_support import pg_case,initialize_schema
from product_backend.tests.test_ingestion_api import session,attempt,evt,batch,ORIGIN,PASSWORD
from product_backend.config import Settings
from product_backend.main import create_app
from product_backend.storage import DatabaseUnavailable


def test_postgres_complete_workflow_and_withdrawal(pg_case):
    initialize_schema(pg_case.owner,runtime_role=pg_case.role)
    settings=Settings(environment='test',database_engine='postgresql',database_url=pg_case.runtime,auth_attempts=1000)
    app=create_app(settings)
    with TestClient(app) as c:
        creds={'email':'owner@example.test','password':PASSWORD}
        assert c.post('/api/v1/auth/register',json=creds).status_code==201
        assert c.post('/api/v1/auth/register',json=creds).status_code==409
        login=c.post('/api/v1/auth/login',json=creds);assert login.status_code==200
        h={'X-CSRF-Token':login.json()['csrf_token']}
        project=c.post('/api/v1/projects',headers=h,json={'name':'Postgres QA','website_url':ORIGIN}).json();pid=project['id']
        assert c.put(f'/api/v1/projects/{pid}/origins',headers=h,json={'origins':[ORIGIN]}).status_code==200
        config={'tasks':[{'task_id':'checkout','elements':['checkout.submit','checkout.address'],
            'fields':['checkout.address'],'event_types':['click','keydown','focusin','visibility_change']}]}
        assert c.put(f'/api/v1/projects/{pid}/instrumentation',headers=h,json=config).json()['version']==2
        assert c.get(f'/api/v1/sdk/{project["public_id"]}/config',headers={'Origin':ORIGIN}).status_code==200
        visitor,headers,session_payload=session(c,project);aid,_=attempt(c,headers)
        assert c.post('/api/v1/ingest/sessions',headers={'Origin':ORIGIN},json=session_payload).status_code==409
        events=[evt('task_start',1,0,visibility='visible')]+[evt('click',i+2,t,element_id='checkout.submit') for i,t in enumerate((100,200,300))]+[evt('task_end',5,10000,outcome='completed')]
        assert c.post('/api/v1/ingest/events',headers=headers,json=batch(aid,events[:1])).json()=={'accepted':1,'replayed':0}
        conflict={**events[0],'visibility':'hidden'}
        assert c.post('/api/v1/ingest/events',headers=headers,json=batch(aid,[events[1],conflict])).status_code==409
        with app.state.db.connect() as db: assert db.execute('SELECT COUNT(*) FROM interaction_events').fetchone()[0]==1
        assert c.post('/api/v1/ingest/events',headers=headers,json=batch(aid,events)).json()=={'accepted':4,'replayed':1}
        assert c.post('/api/v1/ingest/events',headers=headers,json=batch(aid,events)).json()=={'accepted':0,'replayed':5}
        with app.state.db.connect() as db:
            rows=db.execute('SELECT event_json,payload_hash FROM interaction_events ORDER BY sequence_no').fetchall()
            assert all(hashlib.sha256(r['event_json'].encode()).hexdigest()==r['payload_hash'] for r in rows)
        final=c.post(f'/api/v1/ingest/attempts/{aid}/finalize',headers=headers)
        assert final.status_code==200 and final.json()['processing_status']=='partial'
        result=c.get(f'/api/v1/projects/{pid}/attempts/{aid}/analytics').json()['analytics']
        assert result['capture']['features']['duration_ms']==10000
        assert result['capture']['features']['click_count']==3 and result['capture']['features']['keypress_count']==0
        assert result['prediction']['available']
        assert {f['rule_id'] for f in result['detection']['findings']}=={'R01','R02'}
        assert [r['template_id'] for r in result['recommendations']['recommendations']]==['REC01']
        for path in ('analytics/overview','analytics/difficulty','analytics/trends','analytics/tasks','analytics/elements','attempts','findings','recommendations','integration-status'):
            assert c.get(f'/api/v1/projects/{pid}/'+path).status_code==200,path
        assert c.post(f'/api/v1/ingest/attempts/{aid}/finalize',headers=headers).json()['replayed']
        public=project['public_id']
    # New app/pool, same database: no schema creation and stable identifiers.
    with TestClient(create_app(settings)) as c:
        login=c.post('/api/v1/auth/login',json=creds)
        assert c.get('/api/v1/projects/'+pid).json()['public_id']==public
        assert c.get(f'/api/v1/projects/{pid}/attempts/{aid}/analytics').json()['analytics']==result
        assert c.post(f'/api/v1/ingest/sessions/{visitor["session_id"]}/withdraw',headers=headers).json()['withdrawn']
        assert c.post(f'/api/v1/ingest/sessions/{visitor["session_id"]}/withdraw',headers=headers).json()['replayed']
        assert c.post('/api/v1/ingest/events',headers=headers,json=batch(aid,events)).status_code==401
        assert c.get(f'/api/v1/projects/{pid}/analytics/difficulty').json()['data']['available']==0
        with c.app.state.db.connect() as db:
            for table in ('task_attempts','interaction_events','attempt_analytics'):
                assert db.execute('SELECT COUNT(*) FROM '+table).fetchone()[0]==0
        assert c.post('/api/v1/auth/logout',headers={'X-CSRF-Token':login.json()['csrf_token']}).status_code==200
        assert c.get('/api/v1/auth/me').status_code==401
        other={'email':'other@example.test','password':PASSWORD}
        assert c.post('/api/v1/auth/register',json=other).status_code==201
        assert c.post('/api/v1/auth/login',json=other).status_code==200
        assert c.get('/api/v1/projects/'+pid).status_code==404


def test_api_database_failure_is_sanitized(pg_case,monkeypatch):
    initialize_schema(pg_case.owner,runtime_role=pg_case.role)
    settings=Settings(environment='test',database_engine='postgresql',database_url=pg_case.runtime)
    app=create_app(settings)
    with TestClient(app) as c:
        def fail(): raise DatabaseUnavailable()
        monkeypatch.setattr(app.state.db,'connect',fail)
        response=c.get('/health')
        assert response.status_code==503 and pg_case.runtime not in response.text
        response=c.get('/api/v1/sdk/not-real/config',headers={'Origin':ORIGIN})
        assert response.status_code==503 and response.json()=={'detail':'Product database unavailable'}


def test_actual_tls_hosted_startup_readiness_and_recovery(pg_case,monkeypatch):
    from urllib.parse import urlsplit,parse_qs
    from product_backend import hosted
    from product_backend.tests.postgres_support import psycopg
    if parse_qs(urlsplit(pg_case.runtime).query).get('sslmode')!=['verify-full']:
        pytest.skip('Supply the opt-in certificate-verified local TLS fixture URI')
    initialize_schema(pg_case.owner,runtime_role=pg_case.role)
    canonical='https://frictionmap-fixture.onrender.com'
    settings=Settings(environment='production',database_engine='postgresql',database_url=pg_case.runtime,
        frontend_origins=(canonical,),render_free=True,canonical_origin=canonical)
    monkeypatch.setattr(hosted.Settings,'from_env',lambda:settings)
    for name in ('FRICTIONMAP_DB_MODE','FRICTIONMAP_PERSISTENT_MOUNT'): monkeypatch.delenv(name,raising=False)
    for name,value in {'RENDER':'true','RENDER_SERVICE_TYPE':'web','RENDER_EXTERNAL_URL':canonical,'FRICTIONMAP_HOSTED_INFERENCE':'1'}.items():
        monkeypatch.setenv(name,value)
    app=hosted.create_hosted_app()
    with TestClient(app,base_url=canonical) as c:
        assert c.get('/readyz').status_code==200
        assert c.get('/sdk/frictionmap-sdk-1.0.0.js').status_code==200
        assert c.get('/api').status_code==404
        with app.state.db.connect() as db:
            assert db.execute('SELECT ssl FROM pg_catalog.pg_stat_ssl WHERE pid=pg_catalog.pg_backend_pid()').fetchone()[0] is True
        with pytest.raises(psycopg.OperationalError):
            # The same reachable fixture must fail for a mismatched certificate name.
            psycopg.connect(pg_case.runtime,host='wrong-host.example.test',hostaddr='127.0.0.1',connect_timeout=2)
        with psycopg.connect(pg_case.owner,autocommit=True) as owner:
            owner.execute('SELECT pg_catalog.pg_terminate_backend(pid) FROM pg_catalog.pg_stat_activity WHERE usename=%s AND datname=current_database()',(pg_case.role,))
        response=c.get('/readyz')
        assert response.status_code==503 and response.json()=={'status':'unavailable'}
        assert c.get('/readyz').status_code==200
