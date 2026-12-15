"""Isolated API/feature fixtures. No observed human ratings are created or claimed."""
import csv
import io
import json
from uuid import uuid4
import pytest
from fastapi.testclient import TestClient
from backend.main import create_app
from backend.contracts import Event,difficulty_label
from backend.features import extract_features,CORE,PREDICTORS
from backend.exporting import build_exports,write_exports

@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path/'unit.sqlite',tmp_path/'exports',timeout_ms=1000,phase='qa')) as c:
        c.headers['X-FrictionMap-Owner']=str(uuid4())
        yield c

def register(client,mode='synthetic',scenario='smooth',registration_id=None):
    r=client.post('/api/sessions',json={'consent':True,'study_mode':mode,'study_phase':'qa' if mode=='human' else None,'scenario_id':scenario if mode=='synthetic' else None,'registration_id':registration_id or str(uuid4())})
    assert r.status_code==200,r.text
    return r.json()

class Flow:
    def __init__(self,client,mode='synthetic'):
        self.client=client
        self.session=register(client,mode)
        self.attempt=self.session['assignments'][0]
        self.events=[]
    def event(self,typ,time,key=None,metadata=None):
        e=Event(participant_id=self.session['participant_id'],session_id=self.session['session_id'],task_attempt_id=self.attempt['task_attempt_id'],
                event_id=str(uuid4()),sequence_no=len(self.events)+1,event_type=typ,timestamp=time,element_key=key,page_path=self.attempt['task_family'],metadata=metadata or {}).model_dump()
        self.events.append(e)
        return e
    def post(self,route,event):
        return self.client.post(f"/api/attempts/{self.attempt['task_attempt_id']}/{route}",json=event)
    def start(self):
        e=self.event('task_start',0,metadata={'visibility':'visible'})
        assert self.post('start',e).status_code==200
        return e
    def batch(self,*events):
        r=self.post('events',{'events':list(events)})
        assert r.status_code==200,r.text
        return r
    def end(self,status='abandoned',time=10000):
        e=self.event('task_end',time,metadata={'status':status})
        r=self.post('end',e)
        assert r.status_code==200,r.text
        return e
    def submission(self,invalid=False,time=100):
        sid,cycle=str(uuid4()),str(uuid4())
        family=self.attempt['task_family']
        action=family+'.submit' if family=='profile' else family+'.next'
        ev=[self.event('submit_attempt',time,action,{'submit_attempt_id':sid,'validation_cycle_id':cycle})]
        if invalid:ev.append(self.event('validation_error',time,family+('.email' if family=='profile' else '.service'),{'validation_cycle_id':cycle,'rule':'required'}))
        ev.append(self.event('submit_result',time+1,action,{'submit_attempt_id':sid,'result':'validation_blocked' if invalid else 'success'}))
        self.batch(*ev)
        return sid,cycle

def test_counterbalanced_assignments_and_mode_isolation(client):
    synthetic=[register(client) for _ in range(4)]
    assert [s['assignment_block'] for s in synthetic]==[0,1,2,3]
    assert {s['assignments'][0]['task_family']+s['assignments'][0]['variant_id'] for s in synthetic}=={'profileA','profileB','appointmentA','appointmentB'}
    assert all({a['variant_id'] for a in s['assignments']}=={'A','B'} for s in synthetic)
    human=register(client,'human')
    assert human['assignment_block']==0
    assert human['scenario_id'] is None

def test_registration_retry_is_idempotent(client):
    token=str(uuid4())
    a,b=register(client,registration_id=token),register(client,registration_id=token)
    assert a['session_id']==b['session_id']

def test_consent_required_and_origin_restricted(client):
    assert client.post('/api/sessions',json={'consent':False,'registration_id':str(uuid4())}).status_code==422
    assert client.get('/api/export.zip',headers={'Origin':'https://example.com'}).status_code==403
    assert client.get('/api/health',headers={'Host':'evil.example'}).status_code==403
    assert client.get('/api/health',headers={'Origin':'http://127.0.0.1:5173'}).headers['access-control-allow-origin']=='http://127.0.0.1:5173'

def test_start_event_and_network_retry_dedup(client):
    f=Flow(client);start=f.start()
    assert f.post('start',start).json()['accepted'] is False
    e=f.event('click',1,'profile.help',{'button':'primary'})
    assert f.batch(e).json()['accepted']==1
    assert f.batch(e).json()['deduplicated']==1
    changed={**e,'timestamp':2}
    assert f.post('events',{'events':[changed]}).status_code==409
    another=f.event('click',1,'profile.help',{'button':'primary'})
    assert f.batch(another).json()['accepted']==1 # legitimate identical action, unique event ID
    f.end()

def test_batch_atomicity_and_missing_sequence(client):
    f=Flow(client);f.start()
    a=f.event('click',2,'profile.help',{'button':'primary'})
    b={**f.event('click',3,'profile.help',{'button':'primary'}),'sequence_no':20}
    assert f.post('events',{'events':[a,b]}).status_code==409
    with client.app.state.store.transaction() as db:
        assert db.execute('SELECT COUNT(*) FROM events').fetchone()[0]==1
    assert f.batch(a).json()['accepted']==1

@pytest.mark.parametrize('mutation',[{'enteredText':'PRIVATE-CANARY'},{'metadata':{'value':'PRIVATE-CANARY'}},{'element_key':'PRIVATE-CANARY'},{'page_path':'/profile?email=PRIVATE-CANARY'}])
def test_privacy_payloads_rejected_without_echo(client,mutation):
    f=Flow(client);f.start();e=f.event('click',2,'profile.help',{'button':'primary'});e.update(mutation)
    r=f.post('events',{'events':[e]})
    assert r.status_code==422
    assert 'PRIVATE-CANARY' not in r.text
    assert 'PRIVATE-CANARY' not in json.dumps(client.app.state.store.snapshot())

def test_reject_wrong_attempt_and_post_survey_events(client):
    f=Flow(client);f.start();e=f.event('click',2,'profile.help',{'button':'primary'})
    assert f.post('events',{'events':[{**e,'participant_id':str(uuid4())}]}).status_code==409
    f.batch(e);end=f.end()
    assert f.post('end',end).json()['accepted'] is False
    later=f.event('click',10001,'profile.help',{'button':'primary'})
    assert f.post('events',{'events':[later]}).status_code==409

def test_validation_cycles_pair_and_count_once(client):
    f=Flow(client);f.start();f.submission(invalid=True);f.submission(time=200);f.end()
    files,report=build_exports(client.app.state.store)
    row=list(csv.DictReader(io.StringIO(files['synthetic/task_features.csv'])))[0]
    assert row['submit_attempt_count']=='2' and row['failed_submit_count']=='1' and row['validation_error_count']=='1'
    assert report['integrity_passed']

def test_duplicate_error_cycle_and_unpaired_submission_rejected(client):
    f=Flow(client);f.start()
    sid,cycle=str(uuid4()),str(uuid4())
    a=f.event('submit_attempt',10,'profile.submit',{'submit_attempt_id':sid,'validation_cycle_id':cycle})
    b=f.event('validation_error',10,'profile.email',{'validation_cycle_id':cycle,'rule':'required'})
    f.batch(a,b)
    duplicate=f.event('validation_error',11,'profile.email',{'validation_cycle_id':cycle,'rule':'required'})
    assert f.post('events',{'events':[duplicate]}).status_code==409
    end={**f.event('task_end',100,metadata={'status':'abandoned'}),'sequence_no':4}
    assert f.post('end',end).status_code==409

def test_completion_requires_final_success_and_timeout_is_distinct(client):
    f=Flow(client);f.start()
    wrong=f.event('task_end',100,metadata={'status':'completed'})
    assert f.post('end',wrong).status_code==409
    f.events.pop()
    timeout=f.event('task_end',500,metadata={'status':'timeout'})
    assert f.post('end',timeout).status_code==409
    f.events.pop()
    f.end('timeout',1000)

def test_incomplete_capture_nulls_not_fake_zeros(client):
    f=Flow(client);f.start()
    r=f.post('interrupt',{'reason':'page_exit'})
    assert r.status_code==200
    _,attempts,events,_=client.app.state.store.snapshot()
    a=next(a for a in attempts if a['task_attempt_id']==f.attempt['task_attempt_id'])
    row=extract_features(a,events)
    assert not row['capture_valid']
    assert all(row[c] is None for c in PREDICTORS)

def test_missing_rating_and_synthetic_ratings_cannot_be_invented(client):
    f=Flow(client);f.start();f.end()
    assert f.post('rating',{'difficulty_rating_1_5':4}).status_code==409
    assert f.post('rating',{'difficulty_rating_1_5':None}).status_code==200
    files,report=build_exports(client.app.state.store)
    assert report['human_labeled_training_rows']==0
    assert len(list(csv.DictReader(io.StringIO(files['human/events.csv']))))==0
    assert 'synthetic/ratings.csv' not in files

def test_human_skip_is_null_and_never_inferred_from_variant(client):
    f=Flow(client,'human');f.start();f.end()
    assert f.post('rating',{'difficulty_rating_1_7':None}).status_code==200
    assert f.post('rating',{'difficulty_rating_1_7':4}).status_code==409
    files,report=build_exports(client.app.state.store)
    row=list(csv.DictReader(io.StringIO(files['human/task_features.csv'])))[0]
    assert row['difficulty_binary']=='' and row['difficulty_rating_1_5']==''
    assert report['human_labeled_training_rows']==0

@pytest.mark.parametrize('typ,metadata',[('visibility_change',{'state':[]}),('task_end',{'status':{}}),('submit_attempt',{'submit_attempt_id':123,'validation_cycle_id':'invalid'})])
def test_nested_or_wrong_type_metadata_rejected_cleanly(client,typ,metadata):
    f=Flow(client);f.start()
    e=f.event('click',1,'profile.help',{'button':'primary'})
    e.update(event_type=typ,element_key=None,metadata=metadata)
    assert f.post('events',{'events':[e]}).status_code==422

def test_interruption_before_ownership_cannot_claim_unstarted_attempt(client):
    f=Flow(client)
    assert f.post('interrupt',{'reason':'page_exit'}).status_code==409
    with client.app.state.store.transaction() as db:
        a=client.app.state.store.attempt(db,f.attempt['task_attempt_id'])
    assert a['terminal_status']=='not_started' and a['duration_ms'] is None

def test_feature_corruption_is_not_reported_as_zero(client):
    f=Flow(client);f.start();f.batch(f.event('click',10,'profile.help',{'button':'primary'}));f.end()
    with client.app.state.store.transaction() as db:
        a=client.app.state.store.attempt(db,f.attempt['task_attempt_id'])
    for bad in [f.events[:1]+f.events[2:],[f.events[0],{**f.events[1],'timestamp':999999},f.events[2]]]:
        row=extract_features(a,bad)
        assert not row['capture_valid'] and all(row[k] is None for k in PREDICTORS)

@pytest.mark.parametrize('rating,expected',[(None,None),(1,0),(2,0),(3,0),(4,1),(5,1)])
def test_pure_rating_mapping_without_collecting_fictional_human_answers(rating,expected):
    assert difficulty_label(rating)==expected

def test_csv_and_zip_exports_and_one_row_per_attempt(client,tmp_path):
    f=Flow(client);f.start();f.end();f.post('rating',{'difficulty_rating_1_5':None})
    assert client.get('/api/export.zip').status_code==404
    assert client.post('/api/export').status_code==404
    report=write_exports(client.app.state.store,tmp_path/'written')
    assert report['integrity_passed']
    rows=list(csv.DictReader((tmp_path/'written/synthetic/task_features.csv').open()))
    assert len(rows)==2 # assigned second attempt stays explicitly not_started and unavailable
    assert rows[0]['capture_valid']=='True' and rows[1]['capture_valid']=='False'
    assert rows[1]['click_count']==''

def test_feature_boundaries_revisits_visibility_scroll_and_label_independence():
    ident={k:str(uuid4()) for k in ['participant_id','session_id','task_attempt_id']}
    events=[]
    def add(typ,t,key=None,**metadata):
        events.append(Event(**ident,event_id=str(uuid4()),sequence_no=len(events)+1,event_type=typ,timestamp=t,element_key=key,page_path='profile',metadata=metadata).model_dump())
    add('task_start',0,visibility='visible')
    for t in [0,500,1000]:add('click',t,'profile.help',button='primary')
    add('focusin',1000,'profile.name');add('focusin',1001,'profile.email');add('focusin',1002,'profile.name')
    add('scroll',1050,'task.scroll',container_key='task.scroll',scroll_top=20,scroll_left=0)
    add('scroll',1200,'task.scroll',container_key='task.scroll',scroll_top=40,scroll_left=0)
    add('scroll',1500,'task.scroll',container_key='task.scroll',scroll_top=10,scroll_left=0)
    add('visibility_change',1600,state='hidden');add('visibility_change',10000,state='visible')
    add('keydown',10010,'profile.name',repeat=False);add('keydown',15011,'profile.name',repeat=False)
    add('task_end',16000,status='abandoned')
    a={'terminal_status':'abandoned','duration_ms':16000,'task_family':'profile'}
    r=extract_features(a,events)
    assert r['capture_valid'] and r['rapid_click_burst_count']==1 and r['repeat_target_click_count']==2
    assert r['field_revisit_count']==1 and r['scroll_bout_count']==2 and r['scroll_direction_change_count']==1
    assert r['idle_gap_proxy_count']==1 and r['idle_gap_proxy_total_ms']==5001
    assert r['hidden_duration_ms']==8400 and r['visible_duration_ms']==7600
    assert r['page_backtrack_count'] is None
    assert CORE==['duration_ms','click_count','keypress_count','unique_interacted_elements','validation_error_count','submit_attempt_count','failed_submit_count']
    assert r==extract_features({**a,'variant_id':'B','difficulty_binary':1},events)
