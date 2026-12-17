"""D14.4 opt-in concurrency/fault acceptance on disposable, actual PostgreSQL.

The lost-ack case explicitly injects a client error after a real server commit;
it does not claim to simulate a network packet loss. No automatic write retry.
"""
from concurrent.futures import ThreadPoolExecutor
import threading
import time
from uuid import uuid4
import pytest
from fastapi.testclient import TestClient
from product_backend.tests.postgres_support import pg_case, initialized, psycopg
from product_backend.tests.test_ingestion_api import session,attempt,evt,batch,ORIGIN,PASSWORD
from product_backend.config import Settings
from product_backend.main import create_app
from product_backend.postgres_store import WRITER_LOCK
from product_backend.storage import DatabaseUnavailable,StorageCompatibilityError
from product_backend import analytics,ingestion


def race(*jobs):
    barrier=threading.Barrier(len(jobs))
    def run(job): barrier.wait(timeout=10);return job()
    with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
        futures=[pool.submit(run,job) for job in jobs]
        return [f.result(timeout=40) for f in futures]


@pytest.fixture
def api(pg_case):
    store=initialized(pg_case);store.close()
    app=create_app(Settings(environment='test',database_engine='postgresql',database_url=pg_case.runtime,
                            auth_attempts=1000,max_projects=2))
    with TestClient(app) as c:
        credentials={'email':'acceptance@example.test','password':PASSWORD}
        assert c.post('/api/v1/auth/register',json=credentials).status_code==201
        login=c.post('/api/v1/auth/login',json=credentials)
        h={'X-CSRF-Token':login.json()['csrf_token']}
        p=c.post('/api/v1/projects',headers=h,json={'name':'Acceptance','website_url':ORIGIN}).json()
        config={'tasks':[{'task_id':'checkout','elements':['checkout.submit'],
                         'fields':[],'event_types':['click','keydown','visibility_change']}]}
        assert c.put('/api/v1/projects/'+p['id']+'/instrumentation',headers=h,json=config).status_code==200
        yield app,c,h,p,credentials,config


def ready_attempt(c,p):
    v,h,_=session(c,p);aid,_=attempt(c,h)
    events=[evt('task_start',1,0,visibility='visible'),evt('click',2,100,element_id='checkout.submit'),
            evt('task_end',3,1000,outcome='completed')]
    assert c.post('/api/v1/ingest/events',headers=h,json=batch(aid,events)).status_code==200
    return v,h,aid,events


def test_concurrent_identical_conflicting_batches_atomicity(api):
    app,c,_,p,_,_=api
    _,h,_=session(c,p);aid,_=attempt(c,h)
    first=evt('task_start',1,0,visibility='visible')
    responses=race(*[lambda:c.post('/api/v1/ingest/events',headers=h,json=batch(aid,[first])) for _ in range(4)])
    assert [r.status_code for r in responses]==[200]*4
    assert sorted((r.json()['accepted'],r.json()['replayed']) for r in responses)==[(0,1)]*3+[(1,0)]
    candidates=[evt('click',2,100,element_id='checkout.submit') for _ in range(2)]
    responses=race(*[lambda e=e:c.post('/api/v1/ingest/events',headers=h,json=batch(aid,[e])) for e in candidates])
    assert sorted(r.status_code for r in responses)==[200,409]
    conflict={**first,'visibility':'hidden'}
    responses=race(lambda:c.post('/api/v1/ingest/events',headers=h,json=batch(aid,[evt('click',3,200,element_id='checkout.submit'),conflict])),
                   lambda:c.post('/api/v1/ingest/events',headers=h,json=batch(aid,[first])))
    assert sorted(r.status_code for r in responses)==[200,409]
    with app.state.db.connect() as db:
        rows=db.execute('SELECT sequence_no FROM interaction_events WHERE attempt_id=? ORDER BY sequence_no',(aid,)).fetchall()
        assert [r[0] for r in rows]==[1,2] # New sequence 3 rolled back with conflicting replay.


def test_simultaneous_finalize_processing_retry_and_withdrawal(api):
    app,c,owner,p,_,_=api
    # Match create_hosted_app(): verify/load frozen inference before serving.
    # A bare development factory otherwise imports sklearn while holding the
    # writer lock; waiting writers correctly reach the five-second timeout.
    from product_backend.product_prediction import _verified_pipeline
    _verified_pipeline()
    v,h,aid,_=ready_attempt(c,p)
    finals=race(*[lambda:c.post('/api/v1/ingest/attempts/'+aid+'/finalize',headers=h) for _ in range(3)])
    assert all(r.status_code==200 and r.json()['status']=='completed' for r in finals), [(r.status_code,r.json()) for r in finals]
    assert sum(not r.json()['replayed'] for r in finals)==1
    with app.state.db.connect() as db:
        assert db.execute('SELECT COUNT(*) FROM attempt_analytics WHERE attempt_id=?',(aid,)).fetchone()[0]==1
        frozen=db.execute('SELECT result_json FROM attempt_analytics WHERE attempt_id=?',(aid,)).fetchone()[0]
    # A failed/pending job can be recovered concurrently, without duplicate rows.
    with app.state.db.transaction() as db:
        db.execute("UPDATE task_attempts SET processing_status='failed' WHERE id=?",(aid,))
    outcomes=race(lambda:analytics.process_attempt(app.state.db,aid),
                  lambda:c.post(f'/api/v1/projects/{p["id"]}/attempts/{aid}/analytics/retry',headers=owner))
    assert outcomes[0] in ('partial','completed') and outcomes[1].status_code in (200,409)
    with app.state.db.connect() as db:
        assert db.execute('SELECT result_json FROM attempt_analytics WHERE attempt_id=?',(aid,)).fetchone()[0]==frozen
    outcomes=race(lambda:analytics.process_attempt(app.state.db,aid),
                  lambda:c.post('/api/v1/ingest/sessions/'+v['session_id']+'/withdraw',headers=h))
    assert outcomes[1].status_code==200
    assert analytics.process_attempt(app.state.db,aid)=='excluded'
    with app.state.db.connect() as db:
        for table in ('task_attempts','interaction_events','attempt_analytics'):
            assert db.execute('SELECT COUNT(*) FROM '+table).fetchone()[0]==0


def test_account_project_and_developer_session_races(api):
    app,c,h,p,credentials,_=api
    duplicate={'email':'racing@example.test','password':PASSWORD}
    responses=race(*[lambda:c.post('/api/v1/auth/register',json=duplicate) for _ in range(2)])
    assert sorted(r.status_code for r in responses)==[201,409]
    responses=race(*[lambda:c.post('/api/v1/projects',headers=h,json={'name':'Last slot','website_url':ORIGIN}) for _ in range(2)])
    assert sorted(r.status_code for r in responses)==[201,429]
    # 1 current session + 8 sequential sessions leaves exactly one of 10 slots.
    for _ in range(8): assert c.post('/api/v1/auth/login',json=credentials).status_code==200
    responses=race(*[lambda:c.post('/api/v1/auth/login',json=credentials) for _ in range(2)])
    assert sorted(r.status_code for r in responses)==[200,429]
    with app.state.db.connect() as db:
        assert db.execute('SELECT COUNT(*) FROM sessions').fetchone()[0]==10


def test_visitor_attempt_event_quota_races(api,monkeypatch):
    app,c,_,p,_,_=api
    monkeypatch.setattr(ingestion,'ACTIVE_SESSIONS_MAX',1)
    def create():
        return c.post('/api/v1/ingest/sessions',headers={'Origin':ORIGIN},json={
            'integration_id':p['public_id'],'request_id':str(uuid4()),'instrumentation_version':2,
            'consent':True,'consent_policy_version':ingestion.POLICY})
    responses=race(create,create);assert sorted(r.status_code for r in responses)==[201,429]
    visitor=next(r.json() for r in responses if r.status_code==201)
    h={'Origin':ORIGIN,'Authorization':'Bearer '+visitor['credential']}
    monkeypatch.setattr(ingestion,'ATTEMPTS_MAX',1)
    def new_attempt(): return c.post('/api/v1/ingest/attempts',headers=h,json={'request_id':str(uuid4()),'task_id':'checkout','instrumentation_version':2})
    responses=race(new_attempt,new_attempt);assert sorted(r.status_code for r in responses)==[201,429]
    aid=next(r.json()['attempt_id'] for r in responses if r.status_code==201)
    monkeypatch.setattr(ingestion,'ATTEMPT_MAX',1);monkeypatch.setattr(ingestion,'SESSION_MAX',1)
    first=evt('task_start',1,0,visibility='visible')
    assert c.post('/api/v1/ingest/events',headers=h,json=batch(aid,[first])).status_code==200
    responses=race(*[lambda:c.post('/api/v1/ingest/events',headers=h,json=batch(aid,[evt('click',2,100,element_id='checkout.submit')])) for _ in range(2)])
    assert [r.status_code for r in responses]==[429,429]
    with app.state.db.connect() as db: assert db.execute('SELECT COUNT(*) FROM interaction_events').fetchone()[0]==1


def test_instrumentation_versions_serialize_and_existing_sessions_keep_version(api):
    app,c,h,p,_,config=api
    _,visitor,_=session(c,p)
    responses=race(*[lambda:c.put('/api/v1/projects/'+p['id']+'/instrumentation',headers=h,json=config) for _ in range(2)])
    assert sorted(r.json()['version'] for r in responses)==[3,4]
    aid,_=attempt(c,visitor)
    with app.state.db.connect() as db:
        assert db.execute('SELECT instrumentation_version FROM task_attempts WHERE id=?',(aid,)).fetchone()[0]==2
        assert [r[0] for r in db.execute('SELECT version FROM instrumentation ORDER BY version')]==[1,2,3,4]
    stale={'integration_id':p['public_id'],'request_id':str(uuid4()),'instrumentation_version':2,'consent':True,'consent_policy_version':ingestion.POLICY}
    assert c.post('/api/v1/ingest/sessions',headers={'Origin':ORIGIN},json=stale).status_code==409


def test_writer_lock_timeout_release_and_aborted_transactions(pg_case):
    store=initialized(pg_case)
    try:
        with psycopg.connect(pg_case.owner,autocommit=True) as admin:
            admin.execute('SELECT pg_catalog.pg_advisory_lock(%s)',(WRITER_LOCK,))
            start=time.monotonic()
            with pytest.raises(DatabaseUnavailable,match='Product database unavailable'):
                with store.transaction(): pytest.fail('Writer entered while lock held')
            assert 4.5<time.monotonic()-start<8
            admin.execute('SELECT pg_catalog.pg_advisory_unlock(%s)',(WRITER_LOCK,))
        with pytest.raises(StorageCompatibilityError):
            with store.transaction() as db: db.execute('SELECT nonexistent_private_column FROM developers')
        # Failed SQL aborts its transaction, but the next transaction gets both lock and usable connection.
        with store.transaction() as db: assert db.execute('SELECT 1').fetchone()[0]==1
        with pytest.raises(DatabaseUnavailable):
            with store.connect() as db: db.execute('SELECT pg_catalog.pg_sleep(11)')
        with store.transaction() as db: assert db.execute('SELECT 1').fetchone()[0]==1
        with psycopg.connect(pg_case.owner,autocommit=True) as admin:
            assert admin.execute('SELECT pg_catalog.pg_try_advisory_lock(%s)',(WRITER_LOCK,)).fetchone()[0]
            admin.execute('SELECT pg_catalog.pg_advisory_unlock(%s)',(WRITER_LOCK,))
    finally: store.close()


def test_pool_exhaustion_is_bounded_and_recovers(pg_case):
    store=initialized(pg_case);release=threading.Event();entered=threading.Barrier(3)
    def hold():
        with store.connect(): entered.wait(timeout=10);release.wait(timeout=20)
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures=[pool.submit(hold) for _ in range(2)];entered.wait(timeout=10)
            before=time.monotonic()
            with pytest.raises(DatabaseUnavailable,match='Product database unavailable'):
                with store.connect(): pytest.fail('Pool exceeded its two connections')
            assert 9<time.monotonic()-before<13
            stats=store.pool.get_stats();assert stats['pool_size']==2 and stats['requests_errors']>=1
            release.set();[f.result(timeout=5) for f in futures]
        with store.connect() as db: assert db.execute('SELECT 1').fetchone()[0]==1
    finally: release.set();store.close()


def test_lost_commit_ack_fault_requires_authoritative_reconciliation(pg_case,monkeypatch):
    store=initialized(pg_case)
    from psycopg.transaction import Transaction
    original=Transaction.__exit__
    def lost_ack(self,*args):
        result=original(self,*args) # Real commit on server, before injected acknowledgement failure.
        if self._conn.info.user==pg_case.role and args[0] is None:
            raise psycopg.OperationalError('fictional acknowledgement lost')
        return result
    try:
        with monkeypatch.context() as m:
            m.setattr(Transaction,'__exit__',lost_ack)
            with pytest.raises(DatabaseUnavailable,match='Product database unavailable'):
                with store.transaction() as db:
                    db.execute('INSERT INTO developers VALUES (?,?,?,?,?)',('uncertain','uncertain@example.test','hash',0,'active'))
        # Client error alone did not prove rollback. Fresh authoritative read proves this case committed once.
        with psycopg.connect(pg_case.owner,autocommit=True) as admin:
            assert admin.execute("SELECT COUNT(*) FROM frictionmap_product.developers WHERE id='uncertain'").fetchone()[0]==1
        with store.connect() as db: assert db.execute('SELECT COUNT(*) FROM developers').fetchone()[0]==1
    finally: store.close()


def test_dashboard_snapshot_while_withdrawal_commits(api,monkeypatch):
    from product_backend.postgres_store import Connection
    app,c,_,p,_,_=api
    v,h,aid,_=ready_attempt(c,p)
    assert c.post('/api/v1/ingest/attempts/'+aid+'/finalize',headers=h).status_code==200
    original=Connection.execute;trigger=threading.Event();done=threading.Event()
    def intercept(db,statement,values=()):
        cursor=original(db,statement,values)
        if 'SELECT a.id,a.visitor_session_id' in statement and not trigger.is_set():
            # Cohort query has established the repeatable-read snapshot.
            trigger.set();assert done.wait(timeout=10)
        return cursor
    with ThreadPoolExecutor(max_workers=1) as pool:
        def withdraw():
            assert trigger.wait(timeout=10)
            r=c.post('/api/v1/ingest/sessions/'+v['session_id']+'/withdraw',headers=h)
            done.set();return r
        f=pool.submit(withdraw)
        with monkeypatch.context() as m:
            m.setattr(Connection,'execute',intercept)
            response=c.get('/api/v1/projects/'+p['id']+'/analytics/overview')
        assert f.result(timeout=10).status_code==200
    assert response.status_code==200
    data=response.json()['data'];assert data['attempts']==1 and data['sessions_created_in_range']==1
    later=c.get('/api/v1/projects/'+p['id']+'/analytics/overview').json()['data']
    assert later['attempts']==0 and later['sessions_created_in_range']==0
