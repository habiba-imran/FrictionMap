"""Ownership regression tests use software-only isolated QA records."""
import time
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4
import pytest
from fastapi.testclient import TestClient
from backend.main import create_app
from backend.features import extract_features
from tests.test_backend import Flow


@pytest.fixture
def qa(tmp_path):
    with TestClient(create_app(tmp_path/'recovery.sqlite', phase='qa')) as client:
        client.headers['X-FrictionMap-Owner']=str(uuid4())
        yield client


def test_other_tab_recovery_and_conflicting_events_do_not_interrupt_owner(qa):
    flow=Flow(qa,'human'); flow.start()
    aid=flow.attempt['task_attempt_id']; sid=flow.session['session_id']
    assert qa.post(f'/api/sessions/{sid}/recover').json()['recovery_state']=='active_elsewhere'
    foreign={'X-FrictionMap-Owner':str(uuid4())}
    event=flow.event('click',1,'profile.help',{'button':'primary'})
    assert qa.post(f'/api/attempts/{aid}/events',json={'events':[event]},headers=foreign).status_code==409
    fake_end={**event,'event_id':str(uuid4()),'sequence_no':3,'event_type':'task_end','element_key':None,'metadata':{'status':'abandoned'}}
    assert qa.post(f'/api/attempts/{aid}/end',json=fake_end,headers=foreign).status_code==409
    assert qa.post(f'/api/attempts/{aid}/interrupt',json={'reason':'reload'},headers=foreign).status_code==409
    assert qa.post(f'/api/sessions/{sid}/withdraw',headers=foreign).status_code==409
    flow.batch(event); flow.submission(time=20); flow.end('completed',30)
    _,attempts,events,_=qa.app.state.store.snapshot()
    row=extract_features(next(a for a in attempts if a['task_attempt_id']==aid),events)
    assert row['capture_valid'] and all(row[k] is not None for k in ('duration_ms','click_count','keypress_count'))
    assert len({e['event_id'] for e in events})==len(events)


def test_expired_owner_cannot_mutate_and_recovery_marks_incomplete(qa):
    flow=Flow(qa,'human'); flow.start();aid=flow.attempt['task_attempt_id'];sid=flow.session['session_id']
    with qa.app.state.store.transaction() as db:
        db.execute('UPDATE attempt_leases SET expires_at=? WHERE task_attempt_id=?',(time.time()-1,aid))
    event=flow.event('click',1,'profile.help',{'button':'primary'})
    assert flow.post('events',{'events':[event]}).status_code==409
    assert qa.post(f'/api/attempts/{aid}/heartbeat').status_code==409
    s=qa.post(f'/api/sessions/{sid}/recover').json()
    assert s['recovery_state']=='ready'
    assert s['assignments'][0]['terminal_status']=='incomplete'
    assert s['assignments'][0]['interruption_reason']=='owner_expired'
    assert flow.post('events',{'events':[event]}).status_code==409
    assert flow.post('end',flow.event('task_end',3,metadata={'status':'abandoned'})).status_code==409


def test_owner_heartbeat_extends_live_lease_and_terminal_retry_remains_idempotent(qa):
    flow=Flow(qa); flow.start();aid=flow.attempt['task_attempt_id']
    assert qa.post(f'/api/attempts/{aid}/heartbeat').status_code==200
    end=flow.end()
    assert flow.post('end',end).json()=={'accepted':False}
    assert qa.post(f'/api/attempts/{aid}/heartbeat').status_code==409


def test_ownership_token_is_not_stored_in_event_payload(qa):
    flow=Flow(qa); flow.start()
    assert qa.headers['X-FrictionMap-Owner'] not in str(qa.app.state.store.snapshot())


def test_simultaneous_start_acquisition_has_one_owner(qa):
    flow=Flow(qa); aid=flow.attempt['task_attempt_id']
    first=flow.event('task_start',0,metadata={'visibility':'visible'})
    other={**first,'event_id':str(uuid4())}
    def start(pair):
        event,token=pair
        return qa.post(f'/api/attempts/{aid}/start',json=event,headers={'X-FrictionMap-Owner':token}).status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses=list(pool.map(start,[(first,str(uuid4())),(other,str(uuid4()))]))
    assert sorted(statuses)==[200,409]
    with qa.app.state.store.transaction() as db:
        assert db.execute('SELECT count(*) FROM events WHERE task_attempt_id=?',(aid,)).fetchone()[0]==1
        assert db.execute('SELECT count(*) FROM attempt_leases WHERE task_attempt_id=?',(aid,)).fetchone()[0]==1
