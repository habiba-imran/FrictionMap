"""Step 16.3 real HTTP demonstration; temporary software fixtures only."""
from contextlib import closing
import json
import os
from pathlib import Path
import site
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
from uuid import uuid4
import httpx
from .database import Database
from .ingestion import POLICY


def run():
    root=Path(__file__).resolve().parents[1];origin='https://dashboard.example.test';proc=None
    with tempfile.TemporaryDirectory(prefix='frictionmap-dashboard-') as temp:
        path=Path(temp)/'product.sqlite';db=Database(path);db.initialize();db.migrate_ingestion_v2()
        env=os.environ.copy();env.update(FRICTIONMAP_PRODUCT_ENV='test',FRICTIONMAP_PRODUCT_DB=str(path),
            FRICTIONMAP_PRODUCT_HOST='127.0.0.1',FRICTIONMAP_PRODUCT_FRONTEND_ORIGINS='http://127.0.0.1:5174',
            FRICTIONMAP_PRODUCT_AUTH_ATTEMPTS='100',PYTHONDONTWRITEBYTECODE='1')
        env['PYTHONPATH']=os.pathsep.join([str(root),*site.getsitepackages()])
        executable=getattr(sys,'_base_executable',sys.executable) if os.name=='nt' else sys.executable
        def stop():
            nonlocal proc
            if proc:
                proc.terminate()
                try: proc.wait(timeout=10)
                except subprocess.TimeoutExpired: proc.kill();proc.wait(timeout=5)
                proc=None
        def start():
            nonlocal proc
            with socket.socket() as s: s.bind(('127.0.0.1',0));port=s.getsockname()[1]
            env['FRICTIONMAP_PRODUCT_PORT']=str(port)
            proc=subprocess.Popen([executable,'-B','-m','product_backend.run'],cwd=root,env=env,
                stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            base=f'http://127.0.0.1:{port}'
            for _ in range(150):
                if proc.poll() is not None: raise RuntimeError('Server exited before ready')
                try:
                    if httpx.get(base+'/health',timeout=1,trust_env=False).json().get('schema_version')==2: break
                except (httpx.HTTPError,ValueError): pass
                time.sleep(.2)
            else: raise RuntimeError('Server did not become ready')
            if os.name=='nt':
                lines=subprocess.run(['netstat','-ano','-p','tcp'],capture_output=True,text=True,check=True,
                    creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)).stdout.splitlines()
                if not any(len(row)>=5 and row[1]==f'127.0.0.1:{port}' and row[3]=='LISTENING' and row[4]==str(proc.pid)
                           for row in (line.split() for line in lines)): raise RuntimeError('Unexpected listener')
            return base
        try:
            base=start()
            with httpx.Client(base_url=base,timeout=30,trust_env=False) as owner, \
                 httpx.Client(base_url=base,timeout=30,trust_env=False) as visitor, \
                 httpx.Client(base_url=base,timeout=30,trust_env=False) as other:
                def developer(client,name):
                    creds={'email':name+uuid4().hex+'@example.test','password':'Disposable smoke password 123!'}
                    assert client.post('/api/v1/auth/register',json=creds).status_code==201
                    login=client.post('/api/v1/auth/login',json=creds);assert login.status_code==200
                    headers={'X-CSRF-Token':login.json()['csrf_token']}
                    response=client.post('/api/v1/projects',headers=headers,json={'name':name,'website_url':origin})
                    assert response.status_code==201
                    return headers,response.json()
                auth,p=developer(owner,'owner');pid=p['id'];api=f'/api/v1/projects/{pid}'
                assert owner.get(api+'/analytics/overview').json()['data']['attempts']==0
                config={'tasks':[{'task_id':'checkout','elements':['cart.go'],'event_types':['click','keydown','visibility_change']},
                                 {'task_id':'unsupported','elements':['cart.go'],'event_types':['click']}]}
                assert owner.put(api+'/instrumentation',headers=auth,json=config).status_code==200
                assert owner.get(api+'/integration-status').json()['data']['ready_for_integration']
                def create(task,clicks,invalid=False):
                    data={'integration_id':p['public_id'],'request_id':str(uuid4()),'instrumentation_version':2,
                          'consent':True,'consent_policy_version':POLICY}
                    response=visitor.post('/api/v1/ingest/sessions',headers={'Origin':origin},json=data);assert response.status_code==201
                    v=response.json();h={'Origin':origin,'Authorization':'Bearer '+v['credential']}
                    response=visitor.post('/api/v1/ingest/attempts',headers=h,json={'request_id':str(uuid4()),'task_id':task,'instrumentation_version':2})
                    assert response.status_code==201;aid=response.json()['attempt_id']
                    def event(kind,n,ms,**kw):return {'event_id':str(uuid4()),'sequence_no':n,'elapsed_ms':ms,'event_type':kind,**kw}
                    events=[event('task_start',1,0,visibility='visible')]
                    events += [event('click',i+2,100+i*100,element_id='cart.go') for i in range(clicks)]
                    if not invalid: events.append(event('task_end',len(events)+1,10000,outcome='completed'))
                    body={'attempt_id':aid,'instrumentation_version':2,'events':events}
                    assert visitor.post('/api/v1/ingest/events',headers=h,json=body).json()['accepted']==len(events)
                    assert visitor.post('/api/v1/ingest/events',headers=h,json=body).json()['replayed']==len(events)
                    assert visitor.post(f'/api/v1/ingest/attempts/{aid}/finalize',headers=h).status_code==200
                    assert visitor.post(f'/api/v1/ingest/attempts/{aid}/finalize',headers=h).json()['replayed']
                    return v,h,aid
                a=create('checkout',6);b=create('checkout',6);normal=create('checkout',1)
                missing=create('unsupported',3);invalid=create('checkout',0,True)
                over=owner.get(api+'/analytics/overview').json()['data']
                assert over['attempts']==5 and over['completion']=={'numerator':4,'denominator':5,'rate':0.8}
                d=owner.get(api+'/analytics/difficulty').json()['data'];assert d['available']==3 and d['unavailable']==2
                groups=owner.get(api+'/recommendations').json()['items'];assert len(groups)==1
                g=groups[0];assert (g['eligible_attempts'],g['affected_attempts'])==(3,2)
                assert g['priority']['level']=='High' and g['priority']['recurrence']==2/3
                assert owner.get(api+'/recommendations',params={'rule':'R01'}).json()['items'][0]['eligible_attempts']==3
                assert len(owner.get(api+'/analytics/tasks').json()['items'])==2
                assert owner.get(api+'/analytics/elements').json()['items'][0]['element_id']=='cart.go'
                assert len(owner.get(api+'/findings').json()['items'])==2
                assert owner.get(api+'/attempts',params={'limit':2}).json()['total']==5
                assert sum(x['attempts'] for x in owner.get(api+'/analytics/trends').json()['data']['buckets'])==5
                print('PASS baseline:',json.dumps({'overview':over,'prediction_available':d['available'],
                    'prediction_unavailable':d['unavailable'],'mean_raw':d['mean_raw'],'mean_bounded':d['mean_bounded'],
                    'categories':d['categories'],'outside_training_range':d['outside_training_range'],
                    'recommendation':{'template':g['template_id'],
                    'eligible':g['eligible_attempts'],'affected':g['affected_attempts'],'recurrence':g['priority']['recurrence'],
                    'priority':g['priority']['level']}}))
                other_auth,other_project=developer(other,'other')
                other_api=f"/api/v1/projects/{other_project['id']}"
                assert other.put(other_api+'/instrumentation',headers=other_auth,json=config).status_code==200
                other_session=visitor.post('/api/v1/ingest/sessions',headers={'Origin':origin},json={
                    'integration_id':other_project['public_id'],'request_id':str(uuid4()),'instrumentation_version':2,
                    'consent':True,'consent_policy_version':POLICY})
                assert other_session.status_code==201
                assert other.get(other_api+'/analytics/overview').json()['data']['sessions_created_in_range']==1
                assert other.get(api+'/analytics/overview').status_code==404
                assert other.get(api+'/recommendations').status_code==404
                assert visitor.get(api+'/analytics/overview',headers=a[1]).status_code==401
                assert visitor.post(f"/api/v1/ingest/sessions/{normal[0]['session_id']}/withdraw",headers=normal[1]).status_code==200
                after=owner.get(api+'/recommendations').json()['items'][0]
                assert (after['eligible_attempts'],after['affected_attempts'],after['priority']['level'])==(2,2,'Moderate')
                assert owner.get(api+'/analytics/overview').json()['data']['attempts']==4
                print('PASS withdrawal:',json.dumps({'eligible':after['eligible_attempts'],'affected':after['affected_attempts'],
                    'recurrence':after['priority']['recurrence'],'priority':after['priority']['level'],'remaining_attempts':4}))
                stop();base=start();owner.base_url=base
                assert owner.get(api+'/recommendations').json()['items'][0]==after
                with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as connection:
                    assert connection.execute('SELECT COUNT(*) FROM task_attempts WHERE id=?',(normal[2],)).fetchone()[0]==0
                print('PASS restart, two-developer isolation, visitor rejection, idempotency and deleted attempt')
        finally: stop()
    print('PASS owned server stopped and temporary database removed; software fixtures only')


if __name__=='__main__':
    try: run()
    except (AssertionError,RuntimeError,httpx.HTTPError,OSError,sqlite3.Error):
        print('FAIL isolated dashboard smoke; no credentials printed',file=sys.stderr)
        raise
