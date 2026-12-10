"""Real HTTP integrated analytics smoke; all records are disposable fixtures."""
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
    root=Path(__file__).resolve().parents[1];origin='https://checkout.example.test';proc=None
    with tempfile.TemporaryDirectory(prefix='frictionmap-analytics-smoke-') as temp:
        path=Path(temp)/'product.sqlite';db=Database(path);db.initialize();db.migrate_ingestion_v2()
        env=os.environ.copy();env.update(FRICTIONMAP_PRODUCT_ENV='test',FRICTIONMAP_PRODUCT_DB=str(path),
            FRICTIONMAP_PRODUCT_HOST='127.0.0.1',FRICTIONMAP_PRODUCT_FRONTEND_ORIGINS='http://127.0.0.1:5174',
            FRICTIONMAP_PRODUCT_AUTH_ATTEMPTS='100',PYTHONDONTWRITEBYTECODE='1')
        env['PYTHONPATH']=os.pathsep.join([str(root),*site.getsitepackages()])
        executable=getattr(sys,'_base_executable',sys.executable) if os.name=='nt' else sys.executable
        def stop():
            nonlocal proc
            if proc is not None:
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
                           for row in (line.split() for line in lines)):
                    raise RuntimeError('Unexpected listener')
            return base
        try:
            base=start()
            with httpx.Client(base_url=base,timeout=30,trust_env=False) as owner, \
                 httpx.Client(base_url=base,timeout=30,trust_env=False) as visitor, \
                 httpx.Client(base_url=base,timeout=30,trust_env=False) as other:
                credentials={'email':f'owner-{uuid4().hex}@example.test','password':'Disposable smoke passphrase 123!'}
                assert owner.post('/api/v1/auth/register',json=credentials).status_code==201
                login=owner.post('/api/v1/auth/login',json=credentials);assert login.status_code==200
                auth={'X-CSRF-Token':login.json()['csrf_token']}
                project=owner.post('/api/v1/projects',headers=auth,json={'name':'Smoke','website_url':origin}).json()
                pid=project['id'];public=project['public_id']
                tasks={'tasks':[{'task_id':'normal','elements':['cart.go'],'event_types':['click','keydown','visibility_change']},
                                {'task_id':'friction','elements':['cart.go'],'event_types':['click','keydown','visibility_change']},
                                {'task_id':'missing','elements':['cart.go'],'event_types':['click','visibility_change']}]}
                assert owner.put(f'/api/v1/projects/{pid}/instrumentation',headers=auth,json=tasks).status_code==200
                assert visitor.get(f'/api/v1/sdk/{public}/config',headers={'Origin':origin}).status_code==200
                def create(task):
                    data={'integration_id':public,'request_id':str(uuid4()),'instrumentation_version':2,
                          'consent':True,'consent_policy_version':POLICY}
                    response=visitor.post('/api/v1/ingest/sessions',headers={'Origin':origin},json=data)
                    assert response.status_code==201;v=response.json()
                    h={'Origin':origin,'Authorization':'Bearer '+v['credential']}
                    response=visitor.post('/api/v1/ingest/attempts',headers=h,
                        json={'request_id':str(uuid4()),'task_id':task,'instrumentation_version':2})
                    assert response.status_code==201
                    return v,h,response.json()['attempt_id']
                def event(kind,seq,ms,**kw): return {'event_id':str(uuid4()),'sequence_no':seq,'elapsed_ms':ms,'event_type':kind,**kw}
                def record(aid,h,times):
                    events=[event('task_start',1,0,visibility='visible')]
                    events.extend(event('click',i+2,t,element_id='cart.go') for i,t in enumerate(times))
                    events.append(event('task_end',len(events)+1,10000,outcome='completed'))
                    body={'attempt_id':aid,'instrumentation_version':2,'events':events}
                    r=visitor.post('/api/v1/ingest/events',headers=h,json=body);assert r.status_code==200 and r.json()['accepted']==len(events)
                    r=visitor.post('/api/v1/ingest/events',headers=h,json=body);assert r.status_code==200 and r.json()['replayed']==len(events)
                    return body
                def finalize(aid,h):
                    r=visitor.post(f'/api/v1/ingest/attempts/{aid}/finalize',headers=h);assert r.status_code==200
                    return r.json()
                def read(aid):
                    r=owner.get(f'/api/v1/projects/{pid}/attempts/{aid}/analytics');assert r.status_code==200
                    return r.json()['analytics']
                _,h,a= create('normal');record(a,h,[100]);finalize(a,h);normal=read(a)
                assert normal['capture']['features']['click_count']==1 and normal['prediction']['available']
                assert not normal['detection']['findings'] and not normal['recommendations']['recommendations']
                print('PASS normal:',json.dumps({'events':3,'features':{k:normal['capture']['features'][k] for k in ('duration_ms','click_count','keypress_count')},
                      'raw_score':normal['prediction']['interpretation']['raw_prediction'],'display_score':normal['prediction']['interpretation']['display_score'],
                      'level':normal['prediction']['interpretation']['difficulty_level'],
                      'out_of_training_range':normal['prediction']['outside_training_range'],'findings':0,'recommendations':0}))
                v_b,h_b,b=create('friction');body_b=record(b,h_b,[100,200,300]);finalize(b,h_b);friction=read(b)
                assert friction['prediction']['available'] and {f['rule_id'] for f in friction['detection']['findings']}=={'R01','R02'}
                recommendations=friction['recommendations']['recommendations'];assert len(recommendations)==1 and recommendations[0]['template_id']=='REC01'
                print('PASS friction:',json.dumps({'events':5,'features':{k:friction['capture']['features'][k] for k in ('duration_ms','click_count','keypress_count')},
                      'raw_score':friction['prediction']['interpretation']['raw_prediction'],'display_score':friction['prediction']['interpretation']['display_score'],
                      'level':friction['prediction']['interpretation']['difficulty_level'],
                      'out_of_training_range':friction['prediction']['outside_training_range'],
                      'findings':[{'rule':f['rule_id'],'finding_id':f['finding_id'],'event_ids':f['event_ids']} for f in friction['detection']['findings']],
                      'recommendations':[{'template':r['template_id'],'recommendation_id':r['recommendation_id']} for r in recommendations]}))
                assert visitor.post(f'/api/v1/ingest/attempts/{b}/finalize',headers=h_b).json()['replayed']
                _,h_c,c=create('missing');record(c,h_c,[100,200,300]);finalize(c,h_c);missing=read(c)
                assert missing['capture']['features']['keypress_count'] is None and not missing['prediction']['available']
                assert missing['recommendations']['recommendations'][0]['template_id']=='REC01'
                print('PASS missing predictor:',json.dumps({'keypress_count':None,'prediction_available':False,
                      'reason':missing['prediction']['reason'],'findings':[f['rule_id'] for f in missing['detection']['findings']],
                      'recommendations':[r['template_id'] for r in missing['recommendations']['recommendations']]}))
                _,h_d,d=create('normal');record(d,h_d,[100])
                with closing(sqlite3.connect(path,isolation_level=None)) as connection:
                    connection.execute("CREATE TRIGGER smoke_fail BEFORE INSERT ON attempt_analytics WHEN NEW.result_json NOT LIKE '%analytics_processing_failed%' BEGIN SELECT RAISE(ABORT,'controlled smoke failure'); END")
                assert finalize(d,h_d)['processing_status']=='failed'
                with closing(sqlite3.connect(path,isolation_level=None)) as connection: connection.execute('DROP TRIGGER smoke_fail')
                retry=owner.post(f'/api/v1/projects/{pid}/attempts/{d}/analytics/retry',headers=auth)
                assert retry.status_code==200 and read(d)['prediction']['available']
                with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as connection:
                    assert connection.execute('SELECT COUNT(*) FROM attempt_analytics WHERE attempt_id=?',(d,)).fetchone()[0]==1
                print('PASS reliability: duplicate batches/finalization, controlled failure and owner retry; one result')
                before=read(b);stop();base=start()
                owner.base_url=base;visitor.base_url=base;other.base_url=base
                assert read(b)==before
                second={'email':f'other-{uuid4().hex}@example.test','password':'Disposable other passphrase 123!'}
                assert other.post('/api/v1/auth/register',json=second).status_code==201
                login=other.post('/api/v1/auth/login',json=second);assert login.status_code==200
                other_auth={'X-CSRF-Token':login.json()['csrf_token']}
                other_project=other.post('/api/v1/projects',headers=other_auth,json={'name':'Other','website_url':origin}).json()
                assert other.get(f'/api/v1/projects/{pid}/attempts/{b}/analytics').status_code==404
                assert owner.get(f"/api/v1/projects/{other_project['id']}/attempts/{b}/analytics").status_code==404
                assert other.post('/api/v1/ingest/events',headers={'Origin':origin},json=body_b).status_code==401
                assert visitor.post(f"/api/v1/ingest/sessions/{v_b['session_id']}/withdraw",headers=h_b).status_code==200
                assert visitor.post('/api/v1/ingest/events',headers=h_b,json=body_b).status_code==401
                assert owner.get(f'/api/v1/projects/{pid}/attempts/{b}/analytics').status_code==404
                with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as connection:
                    assert connection.execute('SELECT COUNT(*) FROM interaction_events WHERE attempt_id=?',(b,)).fetchone()[0]==0
                    assert connection.execute('SELECT COUNT(*) FROM attempt_analytics WHERE attempt_id=?',(b,)).fetchone()[0]==0
                print('PASS restart persistence, two-developer isolation, unauthorized ingestion and withdrawal deletion')
                print('PASS software-only fixtures; predictions are experimental and no model was trained')
        finally: stop()
    print('PASS owned server stopped and isolated temporary data removed')


if __name__=='__main__':
    try: run()
    except (AssertionError,RuntimeError,httpx.HTTPError,OSError,sqlite3.Error):
        print('FAIL isolated analytics smoke; no credentials printed',file=sys.stderr)
        sys.exit(1)
