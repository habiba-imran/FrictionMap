"""Start an isolated real product server, verify two accounts, then stop it."""
from __future__ import annotations
import os
from pathlib import Path
import site
import socket
import subprocess
import sys
import tempfile
import time
from uuid import uuid4
import httpx


def run():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    root=Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix='frictionmap-product-smoke-') as temp:
        env=os.environ.copy()
        env.update(FRICTIONMAP_PRODUCT_ENV='test',FRICTIONMAP_PRODUCT_DB=str(Path(temp)/'smoke.sqlite'),
                   FRICTIONMAP_PRODUCT_HOST='127.0.0.1',FRICTIONMAP_PRODUCT_PORT=str(port),
                   FRICTIONMAP_PRODUCT_FRONTEND_ORIGINS='http://127.0.0.1:5174',
                   FRICTIONMAP_PRODUCT_AUTH_ATTEMPTS='100',PYTHONDONTWRITEBYTECODE='1')
        # On Windows the venv launcher can spawn a child with a different PID.
        # Run the base interpreter with this venv's installed packages explicitly
        # on its import path, so the listener is the process that we own and stop.
        env['PYTHONPATH']=os.pathsep.join([str(root),*site.getsitepackages()])
        interpreter=getattr(sys,'_base_executable',sys.executable) if os.name=='nt' else sys.executable
        proc=subprocess.Popen([interpreter,'-B','-m','product_backend.run'],cwd=root,env=env,
             stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
             creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        base=f'http://127.0.0.1:{port}'
        try:
            with httpx.Client(base_url=base,timeout=2,trust_env=False) as a,httpx.Client(base_url=base,timeout=2,trust_env=False) as b:
                ready=False
                for _ in range(100):
                    if proc.poll() is not None: raise RuntimeError('Product server could not start')
                    try:
                        response=a.get('/health')
                        if response.status_code==200 and response.json()=={'status':'ok','service':'product-backend','schema_version':1}:
                            ready=True;break
                    except httpx.HTTPError: pass
                    time.sleep(.2)
                if not ready or proc.poll() is not None or not (Path(temp)/'smoke.sqlite').exists():
                    raise RuntimeError('Isolated server health or database verification failed')
                if os.name=='nt':
                    result=subprocess.run(['netstat','-ano','-p','tcp'],capture_output=True,text=True,check=True,
                                          creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
                    listeners=[line.split() for line in result.stdout.splitlines()]
                    if not any(len(row)>=5 and row[1]==f'127.0.0.1:{port}' and row[3]=='LISTENING' and row[4]==str(proc.pid) for row in listeners):
                        raise RuntimeError('Port is not owned by the intended product process')
                print('PASS product server started with isolated database; health 200')
                emails=[f'a-{uuid4().hex}@example.test',f'b-{uuid4().hex}@example.test']
                password='Disposable local smoke passphrase 123!'
                records=[]
                for c,email in zip((a,b),emails):
                    payload={'email':email,'password':password}
                    assert c.post('/api/v1/auth/register',json=payload).status_code==201
                    response=c.post('/api/v1/auth/login',json=payload);assert response.status_code==200
                    headers={'X-CSRF-Token':response.json()['csrf_token']}
                    project=c.post('/api/v1/projects',headers=headers,json={'name':'Smoke project','website_url':'https://example.test'})
                    assert project.status_code==201
                    records.append((headers,project.json()))
                print('PASS developer A and B registered, logged in and created separate projects')
                ha,pa=records[0];hb,pb=records[1]
                assert a.get('/api/v1/projects/'+pa['id']+'/sdk-config').status_code==200
                assert b.get('/api/v1/projects/'+pa['id']).status_code==404
                assert b.patch('/api/v1/projects/'+pa['id'],headers=hb,json={'name':'Unauthorized'}).status_code==404
                assert a.get('/api/v1/projects/'+pb['id']).status_code==404
                print('PASS project configuration available to owner; cross-owner reads and modification rejected')
                token=a.cookies.get('fm_product_session')
                assert a.post('/api/v1/auth/logout',headers=ha).status_code==200
                assert a.get('/api/v1/auth/me',headers={'Cookie':'fm_product_session='+token}).status_code==401
                print('PASS logout revoked the original session; replay returned 401')
        finally:
            proc.terminate()
            try: proc.wait(timeout=10)
            except subprocess.TimeoutExpired: proc.kill();proc.wait(timeout=5)
    print('PASS isolated server stopped and temporary test database removed')


if __name__=='__main__':
    try: run()
    except (AssertionError,RuntimeError,httpx.HTTPError,OSError):
        print('FAIL product smoke test; no credentials or session data printed',file=sys.stderr)
        sys.exit(1)
