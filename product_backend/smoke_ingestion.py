"""Real HTTP ingestion smoke; disposable data in a temporary product database."""
from __future__ import annotations
from contextlib import closing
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
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    root=Path(__file__).resolve().parents[1];web_origin='https://checkout.example.test'
    with tempfile.TemporaryDirectory(prefix='frictionmap-ingestion-smoke-') as temp:
        path=Path(temp)/'product.sqlite';database=Database(path);database.initialize();database.migrate_ingestion_v2()
        env=os.environ.copy()
        env.update(FRICTIONMAP_PRODUCT_ENV='test',FRICTIONMAP_PRODUCT_DB=str(path),
                   FRICTIONMAP_PRODUCT_HOST='127.0.0.1',FRICTIONMAP_PRODUCT_PORT=str(port),
                   FRICTIONMAP_PRODUCT_FRONTEND_ORIGINS='http://127.0.0.1:5174',
                   FRICTIONMAP_PRODUCT_AUTH_ATTEMPTS='100',PYTHONDONTWRITEBYTECODE='1')
        env['PYTHONPATH']=os.pathsep.join([str(root),*site.getsitepackages()])
        interpreter=getattr(sys,'_base_executable',sys.executable) if os.name=='nt' else sys.executable
        proc=subprocess.Popen([interpreter,'-B','-m','product_backend.run'],cwd=root,env=env,
             stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
             creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        try:
            with httpx.Client(base_url=f'http://127.0.0.1:{port}',timeout=3,trust_env=False) as developer, \
                 httpx.Client(base_url=f'http://127.0.0.1:{port}',timeout=3,trust_env=False) as visitor:
                ready=False
                for _ in range(100):
                    if proc.poll() is not None: raise RuntimeError('Server exited before health check')
                    try:
                        r=developer.get('/health')
                        if r.status_code==200 and r.json()['schema_version']==2: ready=True;break
                    except httpx.HTTPError: pass
                    time.sleep(.2)
                if not ready or proc.poll() is not None: raise RuntimeError('Isolated server did not become ready')
                if os.name=='nt':
                    rows=subprocess.run(['netstat','-ano','-p','tcp'],capture_output=True,text=True,check=True,
                                        creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)).stdout.splitlines()
                    if not any(len(x)>=5 and x[1]==f'127.0.0.1:{port}' and x[3]=='LISTENING' and x[4]==str(proc.pid)
                               for x in (line.split() for line in rows)):
                        raise RuntimeError('Listener is not the owned process')
                print('PASS isolated schema-v2 server started; listener ownership and health verified')
                creds={'email':f'smoke-{uuid4().hex}@example.test','password':'Disposable smoke passphrase 123!'}
                assert developer.post('/api/v1/auth/register',json=creds).status_code==201
                login=developer.post('/api/v1/auth/login',json=creds);assert login.status_code==200
                owner={'X-CSRF-Token':login.json()['csrf_token']}
                project=developer.post('/api/v1/projects',headers=owner,json={'name':'Smoke','website_url':web_origin})
                assert project.status_code==201;p=project.json();pid=p['id']
                task={'tasks':[{'task_id':'checkout','elements':['checkout.submit'],
                                'event_types':['click','keydown','visibility_change']}]}
                assert developer.put(f'/api/v1/projects/{pid}/instrumentation',headers=owner,json=task).status_code==200
                origin_header={'Origin':web_origin}
                public=visitor.get(f"/api/v1/sdk/{p['public_id']}/config",headers=origin_header)
                assert public.status_code==200 and public.json()['instrumentation']['version']==2
                print('PASS developer registration, login, generic task configuration and public config')
                body={'integration_id':p['public_id'],'request_id':str(uuid4()),'instrumentation_version':2,
                      'consent':False,'consent_policy_version':POLICY}
                assert visitor.post('/api/v1/ingest/sessions',headers=origin_header,json=body).status_code==422
                body['consent']=True
                created=visitor.post('/api/v1/ingest/sessions',headers=origin_header,json=body)
                assert created.status_code==201;session=created.json()
                headers={'Origin':web_origin,'Authorization':'Bearer '+session['credential']}
                response=visitor.post('/api/v1/ingest/attempts',headers=headers,
                    json={'request_id':str(uuid4()),'task_id':'checkout','instrumentation_version':2})
                assert response.status_code==201;attempt_id=response.json()['attempt_id']
                def event(kind,seq,t,**kw): return {'event_id':str(uuid4()),'event_type':kind,'sequence_no':seq,'elapsed_ms':t,**kw}
                events=[event('task_start',1,0,visibility='visible'),
                        event('click',2,100,element_id='checkout.submit'),event('task_end',3,500,outcome='completed')]
                batch={'attempt_id':attempt_id,'instrumentation_version':2,'events':events}
                first=visitor.post('/api/v1/ingest/events',headers=headers,json=batch)
                retry=visitor.post('/api/v1/ingest/events',headers=headers,json=batch)
                assert first.status_code==retry.status_code==200 and first.json()['accepted']==3 and retry.json()['replayed']==3
                print('PASS missing consent rejected; scoped session and attempt created; 3 events persisted, retry added 0')
                completed=visitor.post(f'/api/v1/ingest/attempts/{attempt_id}/finalize',headers=headers)
                assert completed.status_code==200 and completed.json()['processing_status']=='partial'
                assert visitor.post(f'/api/v1/ingest/attempts/{attempt_id}/finalize',headers=headers).json()['replayed']
                other=visitor.post('/api/v1/ingest/sessions',headers=origin_header,json={**body,'request_id':str(uuid4())})
                assert other.status_code==201
                other_headers={'Origin':web_origin,'Authorization':'Bearer '+other.json()['credential']}
                assert visitor.post('/api/v1/ingest/events',headers=other_headers,json=batch).status_code==404
                with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as db:
                    assert db.execute('SELECT COUNT(*) FROM interaction_events').fetchone()[0]==3
                    assert db.execute("SELECT COUNT(*) FROM task_attempts WHERE processing_status='partial'").fetchone()[0]==1
                    assert db.execute('SELECT COUNT(*) FROM attempt_analytics').fetchone()[0]==1
                print('PASS finalization persisted one analytics result; repeated finalization and cross-session rejection verified')
                withdrawal=f"/api/v1/ingest/sessions/{session['session_id']}/withdraw"
                assert visitor.post(withdrawal,headers=headers).status_code==200
                assert visitor.post('/api/v1/ingest/events',headers=headers,json=batch).status_code==401
                with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as db:
                    assert db.execute('SELECT COUNT(*) FROM interaction_events').fetchone()[0]==0
                    assert db.execute('SELECT COUNT(*) FROM task_attempts').fetchone()[0]==0
                    assert db.execute('SELECT COUNT(*) FROM attempt_analytics').fetchone()[0]==0
                print('PASS withdrawal revoked ingestion and removed events, attempt and pending work')
                print('PASS software-only fixtures; no model training executed')
        finally:
            proc.terminate()
            try: proc.wait(timeout=10)
            except subprocess.TimeoutExpired: proc.kill();proc.wait(timeout=5)
    print('PASS owned server stopped and temporary database removed')


if __name__=='__main__':
    try: run()
    except (AssertionError,RuntimeError,httpx.HTTPError,OSError,sqlite3.Error):
        print('FAIL isolated ingestion smoke; no credentials printed',file=sys.stderr)
        sys.exit(1)
