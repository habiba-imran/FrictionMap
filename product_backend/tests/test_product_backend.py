"""Isolated product API security and persistence tests, using real HTTP auth."""
from dataclasses import replace
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import time

import pytest
from fastapi.testclient import TestClient

from product_backend.config import Settings,origin,website_url
from product_backend.database import APP_ID,Database
from product_backend.main import create_app
from product_backend.security import COOKIE


PASSWORD='Only disposable test credentials 123!'
ORIGIN='http://127.0.0.1:5174'


@pytest.fixture
def settings(tmp_path):
    return Settings(environment='test',database=tmp_path/'product.sqlite',auth_attempts=1000)


@pytest.fixture
def app(settings): return create_app(settings)


@pytest.fixture
def client(app):
    with TestClient(app) as c: yield c


def login(client,email='a@example.test'):
    payload={'email':email,'password':PASSWORD}
    assert client.post('/api/v1/auth/register',json=payload).status_code==201
    r=client.post('/api/v1/auth/login',json=payload);assert r.status_code==200
    assert client.cookies.get(COOKIE) not in r.text and PASSWORD not in r.text and 'password_hash' not in r.text
    return {'X-CSRF-Token':r.json()['csrf_token']}


def project(client,headers,name='Demo',url='https://Example.test/path'):
    r=client.post('/api/v1/projects',headers=headers,json={'name':name,'website_url':url})
    assert r.status_code==201,r.text
    return r.json()


def test_health_openapi_and_isolated_schema(client,app):
    assert client.get('/health').json()=={'status':'ok','service':'product-backend','schema_version':1}
    spec=client.get('/openapi.json').json()
    assert spec['paths']['/api/v1/projects']['post']['responses']['201']['content']['application/json']['schema']
    with app.state.db.connect() as db:
        assert db.execute('PRAGMA application_id').fetchone()[0]==APP_ID
        assert db.execute('PRAGMA user_version').fetchone()[0]==1
        assert db.execute('PRAGMA foreign_keys').fetchone()[0]==1
        names={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert names=={'developers','sessions','projects','origins','instrumentation'}
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("INSERT INTO origins VALUES ('missing','https://example.test',1)")


def test_reinitialization_and_restart_preserve_data(settings):
    with TestClient(create_app(settings)) as c:
        h=login(c);p=project(c,h)
    Database(settings.database).initialize()
    with TestClient(create_app(settings)) as c:
        r=c.post('/api/v1/auth/login',json={'email':'a@example.test','password':PASSWORD})
        assert r.status_code==200
        assert c.get('/api/v1/projects/'+p['id']).status_code==200


def test_explicit_schema_init_command_is_repeatable(tmp_path):
    env=os.environ.copy()
    env.update(FRICTIONMAP_PRODUCT_ENV='test',FRICTIONMAP_PRODUCT_DB=str(tmp_path/'managed.sqlite'),
               FRICTIONMAP_PRODUCT_HOST='127.0.0.1',FRICTIONMAP_PRODUCT_FRONTEND_ORIGINS=ORIGIN)
    for _ in range(2):
        r=subprocess.run([sys.executable,'-B','-m','product_backend.manage','init'],env=env,capture_output=True,text=True,timeout=30)
        assert r.returncode==0 and 'schema 1' in r.stdout


def test_foreign_database_rejected_without_modification(tmp_path):
    path=tmp_path/'other.sqlite'
    with sqlite3.connect(path) as db: db.execute('CREATE TABLE preserved(value TEXT)');db.execute("INSERT INTO preserved VALUES ('keep')")
    before=hashlib.sha256(path.read_bytes()).hexdigest()
    with pytest.raises(ValueError,match='not a FrictionMap'): create_app(Settings(environment='test',database=path))
    assert hashlib.sha256(path.read_bytes()).hexdigest()==before


def test_future_schema_version_fails_without_reset(settings):
    db=Database(settings.database);db.initialize()
    with db.connect() as c: c.execute('PRAGMA user_version=2')
    with pytest.raises(ValueError,match='Unsupported'): db.initialize()
    with db.connect() as c: assert c.execute('PRAGMA user_version').fetchone()[0]==2


def test_reject_study_database_path():
    with pytest.raises(ValueError,match='protected'): Settings(database='demo_website/data/study.sqlite')


def test_registration_normalization_hash_and_no_credential_leak(client,app,caplog):
    body={'email':'  Person@Example.Test  ','password':PASSWORD}
    r=client.post('/api/v1/auth/register',json=body)
    assert r.status_code==201 and r.json()['email']=='person@example.test' and r.json()['email_verified'] is False
    assert PASSWORD not in r.text and 'password_hash' not in r.text
    assert client.post('/api/v1/auth/register',json={'email':'PERSON@example.test','password':PASSWORD}).status_code==409
    with app.state.db.connect() as db:
        row=db.execute('SELECT * FROM developers').fetchone()
        assert row['password_hash'].startswith('scrypt$') and PASSWORD not in row['password_hash']
        with pytest.raises(sqlite3.IntegrityError):
            db.execute('INSERT INTO developers VALUES (?,?,?,?,?)',('duplicate',row['email'],row['password_hash'],0,'active'))
    assert PASSWORD not in caplog.text


@pytest.mark.parametrize('body',[
 {'email':'not-email','password':PASSWORD}, {'email':'a@example.test','password':'short'},
 {'email':'a@example.test','password':'x'*257}, {'email':'a@example.test','password':' '*12},
 {'email':'a@example.test','password':PASSWORD,'role':'admin'}])
def test_invalid_registration_is_sanitized(client,body):
    r=client.post('/api/v1/auth/register',json=body)
    assert r.status_code==422 and r.json()=={'detail':'Invalid request'} and PASSWORD not in r.text


def test_login_cookie_digest_csrf_expiry_and_logout(client,app,caplog):
    headers=login(client)
    token=client.cookies.get(COOKIE); assert token
    assert token not in caplog.text and headers['X-CSRF-Token'] not in caplog.text
    me=client.get('/api/v1/auth/me');assert me.status_code==200 and token not in me.text and headers['X-CSRF-Token'] not in me.text
    with app.state.db.connect() as db:
        session=db.execute('SELECT * FROM sessions').fetchone()
        assert session['token_hash']==hashlib.sha256(token.encode()).hexdigest()
        assert session['token_hash']!=token and session['csrf_hash']!=headers['X-CSRF-Token']
    assert client.post('/api/v1/auth/logout').status_code==403
    assert client.post('/api/v1/auth/logout',headers={'X-CSRF-Token':'wrong'}).status_code==403
    assert client.post('/api/v1/auth/logout',headers=headers).status_code==200
    client.cookies.set(COOKIE,token,domain='testserver.local',path='/')
    assert client.get('/api/v1/auth/me').status_code==401
    r=client.post('/api/v1/auth/login',json={'email':'a@example.test','password':PASSWORD});assert r.status_code==200
    with app.state.db.connect() as db: db.execute('UPDATE sessions SET expires_at=?',(int(time.time())-1,))
    assert client.get('/api/v1/auth/me').status_code==401


def test_invalid_credentials_unknown_and_protected_routes(client):
    assert client.get('/api/v1/auth/me').status_code==401
    assert client.get('/api/v1/projects').status_code==401
    login(client)
    for email in ('a@example.test','unknown@example.test'):
        r=client.post('/api/v1/auth/login',json={'email':email,'password':'incorrect password value'})
        assert r.status_code==401 and r.json()=={'detail':'Invalid credentials'}
    client.cookies.set(COOKIE,'bad-token',domain='testserver.local',path='/')
    assert client.get('/api/v1/auth/me').status_code==401


def test_cookie_flags_and_production_fail_closed(settings):
    with pytest.raises(ValueError,match='requires TLS'): replace(settings,environment='production')
    prod=replace(settings,environment='production',frontend_origins=('https://front.example.test',),tls_cert='cert.pem',tls_key='key.pem')
    app=create_app(prod)
    with TestClient(app,base_url='https://testserver') as c:
        assert c.post('/api/v1/auth/register',json={'email':'x@example.test','password':PASSWORD}).status_code==201
        r=c.post('/api/v1/auth/login',json={'email':'x@example.test','password':PASSWORD})
        cookie=r.headers['set-cookie']
        assert r.status_code==200 and 'HttpOnly' in cookie and 'Secure' in cookie and 'SameSite=strict' in cookie
    with TestClient(app,base_url='http://testserver') as c: assert c.get('/health').status_code==403


def test_production_environment_requires_explicit_settings(monkeypatch):
    monkeypatch.setenv('FRICTIONMAP_PRODUCT_ENV','production')
    for key in ('DB','FRONTEND_ORIGINS','TLS_CERT','TLS_KEY'):
        monkeypatch.delenv('FRICTIONMAP_PRODUCT_'+key,raising=False)
    with pytest.raises(ValueError,match='explicit'): Settings.from_env()


def test_auth_throttle_counts_bad_request_bodies(settings):
    app=create_app(replace(settings,auth_attempts=2))
    with TestClient(app) as c:
        assert c.post('/api/v1/auth/login',content='bad').status_code==422
        assert c.post('/api/v1/auth/login',json={'email':'x@example.test','password':PASSWORD}).status_code==401
        assert c.post('/api/v1/auth/login',json={'email':'x@example.test','password':PASSWORD}).status_code==429


def test_cors_and_origin_checks(client):
    r=client.options('/api/v1/projects',headers={'Origin':ORIGIN,'Access-Control-Request-Method':'POST','Access-Control-Request-Headers':'content-type,x-csrf-token'})
    assert r.status_code==200 and r.headers['access-control-allow-origin']==ORIGIN
    assert r.headers['access-control-allow-credentials']=='true'
    r=client.options('/api/v1/projects',headers={'Origin':'https://evil.example','Access-Control-Request-Method':'POST'})
    assert 'access-control-allow-origin' not in r.headers
    h=login(client);r=client.post('/api/v1/projects',headers={**h,'Origin':'https://evil.example'},json={'name':'x','website_url':'https://x.test'})
    assert r.status_code==403


def test_body_limit_including_chunked(settings):
    with TestClient(create_app(replace(settings,max_body_bytes=1024))) as c:
        assert c.post('/api/v1/auth/login',content=b'x'*1025).status_code==413
        assert c.post('/api/v1/auth/login',content=iter([b'x'*600,b'y'*600])).status_code==413


@pytest.mark.parametrize('value',[
 'javascript:alert(1)','ftp://example.test','https://user:pass@example.test','https://*.example.test',
 'https://example.test/path','https://example.test?secret=1','https://example.test:99999','https://example.test:',
 'https://bad_host.test','https://example.test\\evil','https://example.test?','https://example.test#'])
def test_invalid_origins(value):
    with pytest.raises(ValueError): origin(value)


def test_origin_and_url_normalization():
    assert origin('HTTPS://Example.Test:443/')=='https://example.test'
    assert origin('http://127.0.0.1:8080')=='http://127.0.0.1:8080'
    assert origin('http://[::1]:8080')=='http://[::1]:8080'
    assert website_url('https://Example.test/path')==('https://example.test/path','https://example.test')
    with pytest.raises(ValueError): website_url('https://example.test/path?token=secret')


def test_project_lifecycle_origins_and_config_history(client):
    h=login(client);p=project(client,h);pid=p['id']
    assert p['website_url']=='https://example.test/path' and p['public_id']!=pid
    assert client.get('/api/v1/projects').json()['projects'][0]['id']==pid
    assert client.get(f'/api/v1/projects/{pid}/origins').json()['origins']==['https://example.test']
    assert client.patch(f'/api/v1/projects/{pid}',headers=h,json={'name':'Updated'}).json()['name']=='Updated'
    r=client.put(f'/api/v1/projects/{pid}/origins',headers=h,json={'origins':['http://localhost:3000','https://Example.test:443']})
    assert r.status_code==200 and r.json()['origins']==['http://localhost:3000','https://example.test']
    payload={'tasks':[{'task_id':'checkout','elements':['checkout.submit','checkout.help'],'event_types':['click','keydown']}]}
    r=client.put(f'/api/v1/projects/{pid}/instrumentation',headers=h,json=payload)
    assert r.status_code==200 and r.json()['version']==2
    assert client.get(f'/api/v1/projects/{pid}/instrumentation?version=1').json()=={'version':1,'tasks':[]}
    assert client.get(f'/api/v1/projects/{pid}/instrumentation?version=2').json()['tasks']==payload['tasks']
    sdk=client.get(f'/api/v1/projects/{pid}/sdk-config').json()
    assert sdk['public_project_id']==p['public_id'] and sdk['ingestion_endpoint'] is None and sdk['ingestion_status']=='pending'
    assert client.post(f'/api/v1/projects/{pid}/archive',headers=h).json()['status']=='archived'
    assert client.put(f'/api/v1/projects/{pid}/instrumentation',headers=h,json=payload).status_code==409
    assert client.put(f'/api/v1/projects/{pid}/origins',headers=h,json={'origins':['https://example.test']}).status_code==409
    assert client.patch(f'/api/v1/projects/{pid}',headers=h,json={'status':'active'}).json()['status']=='active'


@pytest.mark.parametrize('payload',[
 {'name':' ','website_url':'https://example.test'}, {'name':'x','website_url':'file:///tmp/x'},
 {'name':'x','website_url':'https://example.test/?secret=value'}, {'name':'x','website_url':'https://*.example.test'},
 {'name':'x','website_url':'https://example.test','developer_id':'other'}])
def test_invalid_project_payload(client,payload):
    h=login(client);assert client.post('/api/v1/projects',headers=h,json=payload).status_code==422


def test_instrumentation_rejects_duplicates_and_content(client):
    h=login(client);pid=project(client,h)['id'];route=f'/api/v1/projects/{pid}/instrumentation'
    task={'task_id':'checkout','elements':['field.one'],'event_types':['click']}
    for payload in [ {'tasks':[task,task]}, {'tasks':[{**task,'elements':['x','x']}]},
                     {'tasks':[{**task,'event_types':['click','click']}]},
                     {'tasks':[{**task,'elements':['person@example.test']}]},
                     {'tasks':[{**task,'label':'real visitor content'}]},
                     {'tasks':[{**task,'event_types':['typed_value']}]} ]:
        assert client.put(route,headers=h,json=payload).status_code==422
    assert client.put(f'/api/v1/projects/{pid}/origins',headers=h,json={'origins':['https://x.test','https://x.test:443']}).status_code==422


def test_two_developer_ownership_all_routes(app):
    with TestClient(app) as a,TestClient(app) as b:
        ha=login(a,'a@example.test');hb=login(b,'b@example.test')
        pa=project(a,ha,'A');pb=project(b,hb,'B')
        assert [p['id'] for p in a.get('/api/v1/projects').json()['projects']]==[pa['id']]
        assert [p['id'] for p in b.get('/api/v1/projects').json()['projects']]==[pb['id']]
        for actor,headers,other in ((a,ha,pb),(b,hb,pa)):
            base='/api/v1/projects/'+other['id']
            checks=[actor.get(base),actor.patch(base,headers=headers,json={'name':'stolen'}),
                    actor.post(base+'/archive',headers=headers),actor.get(base+'/origins'),
                    actor.put(base+'/origins',headers=headers,json={'origins':['https://attacker.test']}),
                    actor.get(base+'/instrumentation'),actor.put(base+'/instrumentation',headers=headers,json={'tasks':[]}),
                    actor.get(base+'/sdk-config')]
            assert all(x.status_code==404 for x in checks)
            assert actor.get('/api/v1/projects/'+other['public_id']).status_code==404
        with TestClient(app) as anonymous:
            assert anonymous.get('/api/v1/projects/'+pa['id'],headers={'Authorization':'Bearer '+pa['public_id']}).status_code==401


def test_project_limit_and_csrf_enforced(settings):
    with TestClient(create_app(replace(settings,max_projects=1))) as c:
        h=login(c);project(c,h)
        assert c.post('/api/v1/projects',headers=h,json={'name':'second','website_url':'https://x.test'}).status_code==429
        assert c.post('/api/v1/projects',json={'name':'second','website_url':'https://x.test'}).status_code==403
