"""Isolated software QA fixtures: no genuine participants or research labels."""
import hashlib
import io
import json
import sqlite3
import subprocess
import sys
from uuid import uuid4

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend.main import create_app
from backend.store import Store
from backend.exporting import build_exports,write_exports
from backend.study_policy import load_policy, missing_policy_items
from tests.test_backend import Flow


@pytest.fixture
def qa(tmp_path):
    with TestClient(create_app(tmp_path/'qa.sqlite',phase='qa')) as client:
        client.headers['X-FrictionMap-Owner']=str(uuid4())
        yield client


@pytest.mark.parametrize('phase', ['disabled','pilot','main'])
def test_genuine_enrollment_is_blocked_server_side_even_when_consent_claimed(tmp_path,phase):
    with TestClient(create_app(tmp_path/(phase+'.sqlite'),phase=phase)) as client:
        for requested in ('qa','pilot','main',None):
            response=client.post('/api/sessions',json={'consent':True,'study_mode':'human',
                     'study_phase':requested,'scenario_id':None,'registration_id':str(uuid4())})
            assert response.status_code==403
        assert client.app.state.store.snapshot()[0]==[]
        assert client.get('/api/health').json()['research_enrollment_enabled'] is False


def test_development_policy_config_never_enables_pilot(tmp_path):
    policy={'version':'test-only-v1','approved':True,'contact':'test contact',
            'retention':'test retention','withdrawal_deadline':'test deadline',
            'institutional_permission':'test placeholder'}
    path=tmp_path/'policy.json'; path.write_text(json.dumps(policy),encoding='utf8')
    assert load_policy(path)==policy
    with TestClient(create_app(tmp_path/'study.sqlite',phase='pilot',consent_policy=path)) as client:
        response=client.post('/api/sessions',json={'consent':True,'study_mode':'human','study_phase':'pilot',
                             'scenario_id':None,'registration_id':str(uuid4())})
        assert response.status_code==403
        assert client.get('/api/health').json()['research_enrollment_enabled'] is False


def test_pending_policy_is_explicit():
    policy=load_policy()
    assert not policy['approved']
    assert {'contact','retention','withdrawal_deadline','institutional_permission','policy_approval'} <= set(missing_policy_items(policy))


def test_unconsented_or_unmarked_enrollment_creates_no_attempts(qa):
    base={'study_mode':'human','study_phase':'qa','scenario_id':None,'registration_id':str(uuid4())}
    assert qa.post('/api/sessions',json={**base,'consent':False}).status_code==422
    assert qa.post('/api/sessions',json={**base,'consent':True,'study_phase':None}).status_code==403
    assert qa.app.state.store.snapshot()[:2]==([],[])


@pytest.mark.parametrize('rating',range(1,8))
def test_qa_seven_rating_is_versioned_independent_and_not_training_data(qa,rating):
    flow=Flow(qa,'human'); flow.start(); flow.end()
    assert flow.post('rating',{'difficulty_rating_1_7':rating}).status_code==200
    assert flow.post('rating',{'difficulty_rating_1_7':rating}).json()=={'saved':False}
    files,report=build_exports(qa.app.state.store)
    row=pd.read_csv(io.StringIO(files['human/task_features.csv'])).iloc[0]
    assert row['difficulty_rating_1_7']==rating
    assert pd.isna(row['difficulty_rating_1_5']) and pd.isna(row['difficulty_binary'])
    assert row['study_phase']=='qa' and row['instrument_version']=='eyenalyzer-style-1-7-v1'
    assert report['human_labeled_training_rows']==0


@pytest.mark.parametrize('payload',[
    {'difficulty_rating_1_7':0},{'difficulty_rating_1_7':8},{'difficulty_rating_1_7':True},
    {'difficulty_rating_1_7':4.5},{'difficulty_rating_1_7':'4'}, {},
    {'difficulty_rating_1_7':4,'difficulty_rating_1_5':4},
])
def test_invalid_or_ambiguous_rating_rejected(qa,payload):
    flow=Flow(qa,'human'); flow.start(); flow.end()
    assert flow.post('rating',payload).status_code==422


def test_qa_rejects_legacy_scale_and_synthetic_rejects_all_numeric_ratings(qa):
    human=Flow(qa,'human');human.start();human.end()
    assert human.post('rating',{'difficulty_rating_1_5':4}).status_code==409
    synthetic=Flow(qa);synthetic.start();synthetic.end()
    assert synthetic.post('rating',{'difficulty_rating_1_7':4}).status_code==409
    assert synthetic.post('rating',{'difficulty_rating_1_5':4}).status_code==409


def test_first_seven_point_rating_unlocks_second_assigned_task(qa):
    flow=Flow(qa,'human');flow.start();flow.end()
    assert flow.post('rating',{'difficulty_rating_1_7':4}).status_code==200
    flow.attempt=flow.session['assignments'][1];flow.events=[]
    flow.start()
    assert flow.post('interrupt',{'reason':'reload'}).status_code==200


@pytest.mark.parametrize(('method','path'),[('GET','/api/export.zip'),('POST','/api/export'),
    ('GET','/api/export/human/ratings.csv'),('GET','/api/export/synthetic/events.csv')])
def test_exports_not_accessible_over_http(qa,method,path):
    assert qa.request(method,path).status_code==404


def test_qa_withdrawal_stops_capture_excludes_all_rows_and_does_not_affect_other_session(qa):
    first=Flow(qa,'human');first.start();second=Flow(qa,'human');second.start()
    assert qa.post('/api/sessions/'+first.session['session_id']+'/withdraw').json()['withdrawn']
    e=first.event('click',2,first.attempt['task_family']+'.help',{'button':'primary'})
    assert first.post('events',{'events':[e]}).status_code==409
    e2=second.event('click',2,second.attempt['task_family']+'.help',{'button':'primary'})
    assert second.post('events',{'events':[e2]}).status_code==200
    files,_=build_exports(qa.app.state.store)
    assert first.session['participant_id'] not in files['human/attempts.csv']
    assert second.session['participant_id'] in files['human/attempts.csv']


def test_historical_database_never_auto_migrated_and_legacy_rating_exported(tmp_path):
    path=tmp_path/'historical.sqlite'
    with sqlite3.connect(path) as db:
        db.executescript('''CREATE TABLE participants(participant_id TEXT PRIMARY KEY,session_id TEXT,registration_id TEXT,consent INTEGER,study_mode TEXT,scenario_id TEXT,assignment_block INTEGER,created_at TEXT);
        CREATE TABLE attempts(task_attempt_id TEXT PRIMARY KEY,participant_id TEXT,task_id TEXT,task_family TEXT,variant_id TEXT,task_order INTEGER,terminal_status TEXT,started_at TEXT,ended_at TEXT,duration_ms INTEGER,current_step INTEGER,interruption_reason TEXT);
        CREATE TABLE events(event_id TEXT,task_attempt_id TEXT,sequence_no INTEGER,event_type TEXT,timestamp INTEGER,payload TEXT);
        CREATE TABLE ratings(task_attempt_id TEXT,difficulty_rating_1_5 INTEGER,difficulty_binary INTEGER,recorded_at TEXT);''')
        db.execute("INSERT INTO participants VALUES ('qa-person','qa-session','qa-registration',1,'human',NULL,0,'test')")
        db.execute("INSERT INTO attempts VALUES ('qa-attempt','qa-person','profile-1','profile','A',1,'incomplete',NULL,NULL,NULL,1,'reload')")
        db.execute("INSERT INTO ratings VALUES ('qa-attempt',4,1,'test')")
    before=hashlib.sha256(path.read_bytes()).hexdigest()
    with pytest.raises(ValueError,match='read-only'):
        Store(path)
    files,report=build_exports(Store(path,read_only=True))
    row=pd.read_csv(io.StringIO(files['human/task_features.csv'])).iloc[0]
    assert row.difficulty_rating_1_5==4 and pd.isna(row.difficulty_rating_1_7)
    assert row.study_phase=='legacy_unverified' and row.instrument_version=='legacy-1-5'
    assert report['human_labeled_training_rows']==0
    assert hashlib.sha256(path.read_bytes()).hexdigest()==before


def test_local_export_command_requires_new_directory_and_preserves_existing_files(qa,tmp_path):
    target=tmp_path/'isolated-export'
    command=[sys.executable,'-B','-m','backend.exporting','--db',str(qa.app.state.store.path),'--output',str(target)]
    first=subprocess.run(command,capture_output=True,text=True)
    assert first.returncode==0,first.stderr
    contents=(target/'feature_manifest.json').read_bytes()
    again=subprocess.run(command,capture_output=True,text=True)
    assert again.returncode!=0 and 'already exists' in again.stderr
    assert (target/'feature_manifest.json').read_bytes()==contents


def test_local_export_refuses_tracked_repository_directory(qa):
    from pathlib import Path
    root=Path(__file__).resolve().parents[2]
    command=[sys.executable,'-B','-m','backend.exporting','--db',str(qa.app.state.store.path),'--output',str(root/'docs')]
    result=subprocess.run(command,capture_output=True,text=True)
    assert result.returncode!=0 and 'ignored private' in result.stderr


def test_saved_export_replays_event_boundaries_and_separate_rating_versions(qa,tmp_path):
    from tests.validate_exports import validate
    human=Flow(qa,'human');human.start();human.end()
    assert human.post('rating',{'difficulty_rating_1_7':7}).status_code==200
    synthetic=Flow(qa);synthetic.start();synthetic.end()
    assert synthetic.post('rating',{'difficulty_rating_1_5':None}).status_code==200
    target=tmp_path/'export';write_exports(qa.app.state.store,target)
    result=validate(target)
    assert result['status']=='passed' and result['rows']['human']['attempts']==2
    assert result['rows']['synthetic']['attempts']==2
