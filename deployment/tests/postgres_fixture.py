"""D14.4 isolated Windows Docker fixture. Never selects an existing database.

Run from the repository: python -B -m deployment.tests.postgres_fixture prepare
Then run the opt-in acceptance tests and node deployment/tests/postgres_container.mjs.
Finally use the cleanup command; evidence in ignored scratch remains available.
The local CA is fictional. Actual hosting uses the unmodified system CA bundle.
"""
import argparse
import json
from pathlib import Path
import secrets
import socket
import subprocess
import time
from urllib.parse import quote,urlsplit,urlunsplit
from uuid import uuid4
import psycopg
from psycopg import sql
from product_backend.postgres_store import initialize_schema

ROOT=Path(__file__).resolve().parents[2]
CONTEXT=ROOT/'scratch/d144_context.json'
BASE='python:3.11.0-slim@sha256:b5ee5360b357dcd0ab2e1cc5e22fa589b6734bbd55776df6b1700994febf1527'


def docker(*args):
    return subprocess.check_output(['docker',*args],text=True,stderr=subprocess.PIPE).strip()


def prepare():
    if CONTEXT.exists():
        old=json.loads(CONTEXT.read_text())
        if not old.get('resources_removed'): raise ValueError('Existing fixture context: inspect/clean up its owned resources first')
        archived=Path(old['folder'])/'context.json'
        if archived.exists(): raise ValueError('Existing context archive must not be overwritten')
        CONTEXT.rename(archived)
    name='fm-d144-'+uuid4().hex[:10]
    folder=ROOT/'scratch'/name;folder.mkdir(parents=True)
    net=name+'-net';volume=name+'-data';pg=name+'-pg'
    subprocess.run(['C:/Program Files/Git/usr/bin/openssl.exe','req','-x509','-newkey','rsa:2048','-nodes',
        '-keyout',str(folder/'server.key'),'-out',str(folder/'server.crt'),'-days','2','-subj','/CN=pg',
        '-addext','subjectAltName=DNS:pg,DNS:localhost,IP:127.0.0.1'],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    with socket.socket() as s:
        s.bind(('127.0.0.1',0));port=s.getsockname()[1]
    url=f'postgresql://postgres@127.0.0.1:{port}/postgres?sslmode=verify-full&sslrootcert='+quote(str(folder/'server.crt'),safe='')
    context=dict(name=name,folder=str(folder),network=net,volume=volume,pg=pg,port=port,url=url)
    # Save ownership identifiers before operations so interrupted preparation is recoverable.
    CONTEXT.write_text(json.dumps(context,indent=2))
    docker('network','create','--label','frictionmap.qa=d144',net)
    docker('volume','create','--label','frictionmap.qa=d144',volume)
    docker('run','-d','--name',pg,'--label','frictionmap.qa=d144','--network',net,'--network-alias','pg',
        '-p',f'127.0.0.1:{port}:5432','-v',volume+':/var/lib/postgresql','-e','POSTGRES_HOST_AUTH_METHOD=trust','postgres:18-bookworm')
    for _ in range(90):
        try: docker('exec',pg,'pg_isready','-U','postgres');break
        except subprocess.CalledProcessError: time.sleep(1)
    else: raise TimeoutError('Disposable PostgreSQL startup')
    for file in ('server.crt','server.key'): docker('cp',str(folder/file),pg+':/tmp/'+file)
    docker('exec',pg,'chown','postgres:postgres','/tmp/server.key');docker('exec',pg,'chmod','600','/tmp/server.key')
    for key,value in [('ssl','on'),('ssl_cert_file','/tmp/server.crt'),('ssl_key_file','/tmp/server.key')]:
        docker('exec',pg,'psql','-U','postgres','-c',f"ALTER SYSTEM SET {key}='{value}'")
    docker('restart',pg)
    # docker restart returns before PostgreSQL has necessarily accepted TLS.
    # Retry only this read-only readiness probe, never a schema/data write.
    for _ in range(60):
        try:
            with psycopg.connect(url,autocommit=True,connect_timeout=2) as ready:
                ready.execute('SELECT 1')
            break
        except psycopg.OperationalError: time.sleep(1)
    else: raise TimeoutError('Disposable PostgreSQL TLS readiness')
    # Browser role uses SCRAM; per-test database roles use fixture-local trust.
    password=secrets.token_urlsafe(24)
    with psycopg.connect(url,autocommit=True) as db:
        db.execute(sql.SQL('CREATE ROLE fm_browser_runtime LOGIN PASSWORD {}').format(sql.Literal(password)))
        db.execute('CREATE DATABASE fm_browser')
    initialize_schema(urlunsplit(urlsplit(url)._replace(path='/fm_browser')),runtime_role='fm_browser_runtime')
    docker('exec',pg,'sh','-c',"sed -i '1ihostssl fm_browser fm_browser_runtime 0.0.0.0/0 scram-sha-256' \"$PGDATA/pg_hba.conf\"")
    with psycopg.connect(url,autocommit=True) as db: db.execute('SELECT pg_reload_conf()')
    bundle=subprocess.check_output(['docker','run','--rm',BASE,'cat','/etc/ssl/certs/ca-certificates.crt'])
    (folder/'ca-bundle.pem').write_bytes(bundle+b'\n'+(folder/'server.crt').read_bytes())
    runtime='postgresql://fm_browser_runtime:'+quote(password,safe='')+'@pg:5432/fm_browser?sslmode=verify-full&sslrootcert=system&channel_binding=require'
    (folder/'app.env').write_text('FRICTIONMAP_PRODUCT_DATABASE_URL='+runtime+'\nSSL_CERT_FILE=/qa-ca.pem\n')
    context.update(browser_db='fm_browser',app_env=str(folder/'app.env'))
    CONTEXT.write_text(json.dumps(context,indent=2))
    print('Prepared disposable TLS/SCRAM PostgreSQL fixture:',name,'port',port)


def cleanup():
    c=json.loads(CONTEXT.read_text());name=c['name']
    if not name.startswith('fm-d144-') or len(name)!=18: raise ValueError('Invalid ownership prefix')
    for key,suffix in [('pg','-pg'),('network','-net'),('volume','-data')]:
        if c[key]!=name+suffix: raise ValueError('Invalid owned resource')
    existing=set(docker('ps','-a','--format','{{.Names}}').splitlines())
    for container in (name+'-app1',name+'-app2',c['pg']):
        if container not in existing: continue
        if docker('inspect','-f','{{index .Config.Labels "frictionmap.qa"}}',container)!='d144':
            raise ValueError('Container label mismatch')
        docker('rm','-f',container)
    for kind,identifier in [('volume',c['volume']),('network',c['network'])]:
        names=set(docker(kind,'ls','--format','{{.Name}}').splitlines())
        if identifier not in names: continue
        if docker(kind,'inspect','-f','{{index .Labels "frictionmap.qa"}}',identifier)!='d144':
            raise ValueError('Resource label mismatch')
        docker(kind,'rm',identifier)
    # Preserve the context and all evidence; mark removal explicitly.
    c['resources_removed']=True;CONTEXT.write_text(json.dumps(c,indent=2))
    print('Removed only this fixture\'s labelled containers, network and database volume; evidence retained.')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('command',choices=('prepare','cleanup'))
    args=parser.parse_args();prepare() if args.command=='prepare' else cleanup()
