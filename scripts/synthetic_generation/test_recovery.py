"""Exercise recovery against a copy of real failed-run browser records, never invented events."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
from uuid import uuid4

WORKSPACE=Path(__file__).resolve().parents[2]
ROOT=WORKSPACE/'datasets/simulation_runs'
def fingerprint(p):
    with p.open('rb') as s:return hashlib.file_digest(s,'sha256').hexdigest()
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--run',type=Path,required=True);args=parser.parse_args()
    source=args.run.resolve()/'study.sqlite';original_hash=fingerprint(source)
    target=ROOT/'test_runs'/('recovery-'+str(uuid4()));target.mkdir(parents=True)
    copied=target/'study.sqlite'
    with sqlite3.connect('file:'+str(source)+'?mode=ro',uri=True) as src,sqlite3.connect(copied) as dest:src.backup(dest)
    os.environ['FRICTIONMAP_DB']=str(target/'import-only.sqlite')
    sys.path.insert(0,str(WORKSPACE/'demo_website'))
    from fastapi.testclient import TestClient
    from backend.main import create_app
    from backend.features import extract_features,PREDICTORS
    db=sqlite3.connect(copied);db.row_factory=sqlite3.Row
    def attempt(aid):return dict(db.execute('select * from attempts where task_attempt_id=?',(aid,)).fetchone())
    def events(aid):return [json.loads(r[0]) for r in db.execute('select payload from events where task_attempt_id=? order by sequence_no',(aid,))]
    completed=db.execute("select a.task_attempt_id,p.session_id from attempts a join participants p using(participant_id) where a.terminal_status='completed' and not exists(select 1 from attempts b where b.participant_id=a.participant_id and b.terminal_status='running') order by a.rowid limit 1").fetchone()
    assert completed,'A real completed attempt is required'
    before_events=events(completed['task_attempt_id']);before=extract_features(attempt(completed['task_attempt_id']),before_events)
    assert before['capture_valid']
    with TestClient(create_app(copied,target/'exports',timeout_ms=120000)) as client:
        response=client.post('/api/sessions/'+completed['session_id']+'/recover',json={})
        assert response.status_code==200
        after_events=events(completed['task_attempt_id']);after=extract_features(attempt(completed['task_attempt_id']),after_events)
        assert after_events==before_events and all(before[k]==after[k] for k in PREDICTORS)
        assert attempt(completed['task_attempt_id'])['terminal_status']=='completed'
        running=db.execute("select a.task_attempt_id,p.session_id from attempts a join participants p using(participant_id) where a.terminal_status='running' limit 1").fetchone()
        assert running,'A real interrupted running stream is required'
        raw=events(running['task_attempt_id'])
        response=client.post('/api/sessions/'+running['session_id']+'/recover',json={})
        assert response.status_code==200
        row=attempt(running['task_attempt_id']);recovered=extract_features(row,events(running['task_attempt_id']))
        assert row['terminal_status']=='incomplete' and not recovered['capture_valid']
        assert all(recovered[k] is None for k in PREDICTORS) and events(running['task_attempt_id'])==raw
    db.close();assert fingerprint(source)==original_hash
    result={'passed':True,'tests':2,'source_run':args.run.name,'source_database_unchanged':True,'test_copy':str(target.relative_to(ROOT)),
            'checks':['durable terminal recovery preserves all events and 19 features','running-stream recovery marks incomplete and preserves null predictors without a fabricated task_end']}
    (ROOT/'reports/recovery_tests.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))
if __name__=='__main__':main()
