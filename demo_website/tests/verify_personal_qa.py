"""Read-only QA database/export checks; saves new private baselines, never edits exports."""
import csv, hashlib, json, sqlite3, sys
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import uuid4
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DB = ROOT / 'study.sqlite'

def require(ok, message):
    if not ok:
        raise ValueError(message)

def read_csv(path):
    with path.open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream))

def hashes(folder):
    return {str(p.relative_to(folder)).replace('\\', '/'): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(folder.rglob('*')) if p.is_file()}

def baseline(name, data):
    path = ROOT / (name + '.json')
    if path.exists():
        require(json.loads(path.read_text(encoding='utf-8')) == data,
                f'{name} already exists and differs; preserve it and investigate')
        print('PASS existing private baseline matches', name)
    else:
        with path.open('x', encoding='utf-8') as stream:
            json.dump(data, stream, indent=2, sort_keys=True)
        print('PASS saved new private baseline', name)

def load_baseline(name):
    path = ROOT / (name + '.json')
    require(path.is_file(), f'Missing baseline {name}; complete earlier stage first')
    return json.loads(path.read_text(encoding='utf-8'))

def export(name):
    folder = ROOT / name
    require(folder.is_dir(), f'Missing export directory {name}')
    report = json.loads((folder / 'validation_report.json').read_text(encoding='utf-8'))
    verification = json.loads((folder / 'saved_csv_verification.json').read_text(encoding='utf-8'))
    require(report['integrity_passed'] is True and report['human_labeled_training_rows'] == 0,
            f'{name}: export integrity or training separation failed')
    require(verification['status'] == 'passed', f'{name}: saved-CSV validation did not pass')
    result = {t: read_csv(folder / 'human' / (t + '.csv'))
              for t in ('attempts', 'events', 'ratings', 'task_features', 'labeled_training')}
    require(not result['labeled_training'], f'{name}: unexpected human-labeled training rows')
    for t, key in (('attempts', 'task_attempt_id'), ('events', 'event_id'), ('ratings', 'task_attempt_id')):
        require(len({r[key] for r in result[t]}) == len(result[t]), f'{name}: duplicate {t} identifiers')
    require(all(x['study_phase'] == 'qa' for t in ('attempts','events','ratings') for x in result[t]),
            f'{name}: non-QA record found')
    return result

def ids(rows, key):
    return {x[key] for x in rows}

def session_a_check(db, a, data):
    rows = [x for x in data['attempts'] if x['participant_id'] == a['participant_id']]
    require(len(rows) == 2 and all(x['terminal_status'] == 'completed' for x in rows),
            'Session A needs two completed attempts')
    require(a['withdrawn_at'] is None and a['study_phase'] == 'qa', 'Session A is withdrawn or not QA')
    aids = ids(rows, 'task_attempt_id')
    features = [x for x in data['task_features'] if x['task_attempt_id'] in aids]
    ratings = [x for x in data['ratings'] if x['task_attempt_id'] in aids]
    require(len(features) == 2 and len(ratings) == 2, 'Session A feature/rating linkage is incomplete')
    require(all(x['capture_valid'] == 'True' for x in features), 'Session A has an invalid capture')
    require(all(x['instrument_version'] == 'eyenalyzer-style-1-7-v1' and
                x['difficulty_rating_1_5'] == '' and x['difficulty_binary'] == '' for x in ratings),
            'Session A rating instrument or scale separation is incorrect')
    values = [x['difficulty_rating_1_7'] for x in ratings]
    require(sum(v == '' for v in values) == 1 and sum(v in ('1','2','3','4','5','6','7') for v in values) == 1,
            'Session A requires exactly one numeric rating and one explicitly saved null skip')
    saved = {r['task_attempt_id']: r for r in db.execute(
        'select task_attempt_id,difficulty_rating_1_7,recorded_at from ratings_1_7')}
    for rating in ratings:
        row = saved.get(rating['task_attempt_id'])
        require(row is not None and row['recorded_at'] is not None and
                ('' if row['difficulty_rating_1_7'] is None else str(row['difficulty_rating_1_7'])) == rating['difficulty_rating_1_7'],
                'Session A rating does not match its database attempt')
    for f in features:
        es = sorted((x for x in data['events'] if x['task_attempt_id'] == f['task_attempt_id']),
                    key=lambda x: int(x['sequence_no']))
        require(es and es[0]['event_type'] == 'task_start' and es[-1]['event_type'] == 'task_end',
                'Session A is missing a task boundary')
        require([int(x['sequence_no']) for x in es] == list(range(1,len(es)+1)), 'Event sequence has gaps')
        require(all(int(x['timestamp']) <= int(y['timestamp']) for x,y in zip(es,es[1:])), 'Timestamps regress')
        require(int(f['duration_ms']) == int(es[-1]['timestamp']) and int(es[0]['timestamp']) == 0 and
                int(f['click_count']) == sum(x['event_type']=='click' for x in es) and
                int(f['keypress_count']) == sum(x['event_type']=='keydown' for x in es), 'Predictor arithmetic failed')
        require(int(f['duration_ms']) > 0 and int(f['click_count']) >= 0 and int(f['keypress_count']) >= 0,
                'Predictors outside the approved inference input domain')
        print('PASS completed attempt',f['task_attempt_id'],'features',
              {k:f[k] for k in ('duration_ms','click_count','keypress_count')})
    print('PASS Session A: two valid completed captures, one numeric rating, one null skip')
    return aids

def all_ids(db):
    return {t: sorted(row[0] for row in db.execute('select '+key+' from '+t)) for t,key in
            [('participants','participant_id'),('attempts','task_attempt_id'),('events','event_id'),('ratings_1_7','task_attempt_id')]}

def main():
    stage = sys.argv[1] if len(sys.argv) == 2 else ''
    require(stage in ('a','b','before','final','replay'), 'Use a, b, before, final, or replay')
    db = sqlite3.connect(DB.resolve().as_uri() + '?mode=ro', uri=True)
    db.row_factory = sqlite3.Row
    sessions = [dict(x) for x in db.execute('''select p.participant_id,p.session_id,c.study_phase,c.withdrawn_at
                     from participants p join study_context c using(participant_id) order by p.rowid''')]
    require(len(sessions) == (1 if stage == 'a' else 2), f'Expected {1 if stage == "a" else 2} sessions, found {len(sessions)}')
    a = sessions[0]
    require(all(s['study_phase']=='qa' for s in sessions), 'Non-QA session found')
    if stage != 'replay':
        print('SESSION A participant',a['participant_id'],'session',a['session_id'],'withdrawn',bool(a['withdrawn_at']))
    if stage == 'a':
        data=export('export_a'); session_a_check(db,a,data)
        require(len(data['attempts']) == 2 and len(data['ratings']) == 2, 'Unexpected export A rows')
        baseline('baseline_a', {'hashes':hashes(ROOT/'export_a'),'session_id':a['session_id'],
                 'a_event_ids':sorted(e['event_id'] for e in data['events'] if e['participant_id']==a['participant_id']),
                 'a_ratings':{r['task_attempt_id']:r['difficulty_rating_1_7'] for r in data['ratings']}})
    else:
        b=sessions[1]
        require(a['session_id'] != b['session_id'] and a['participant_id'] != b['participant_id'], 'Sessions are not distinct')
        attempts=[dict(x) for x in db.execute('select * from attempts where participant_id=? order by task_order',(b['participant_id'],))]
        require(len(attempts)==2, 'Session B does not have two attempts')
        if stage != 'replay':
            print('SESSION B participant',b['participant_id'],'session',b['session_id'],'withdrawn',bool(b['withdrawn_at']))
            print('SESSION B attempts',[(x['task_attempt_id'],x['terminal_status']) for x in attempts])
        require(attempts[0]['task_attempt_id'] != attempts[1]['task_attempt_id'], 'Repeated attempt IDs')
        count=db.execute('select count(*) from events where task_attempt_id=?',(attempts[0]['task_attempt_id'],)).fetchone()[0]
        require(count>0, 'Session B has no saved task events yet; wait and interact with a field')
        interaction=db.execute("select payload from events where task_attempt_id=? and event_type not in ('task_start','task_end') order by sequence_no limit 1",(attempts[0]['task_attempt_id'],)).fetchone()
        require(interaction is not None, 'Session B has no saved non-lifecycle interaction yet; wait and interact with a field')
        if stage == 'b':
            old=load_baseline('baseline_a')
            require(old['hashes']==hashes(ROOT/'export_a') and old['session_id']==a['session_id'], 'Session A baseline or export changed')
            require(not a['withdrawn_at'] and not b['withdrawn_at'], 'A or B already withdrawn')
            require(attempts[0]['terminal_status']=='running' and attempts[1]['terminal_status']=='not_started', 'Session B is not in the expected running state')
            print('PASS sessions are distinct, A and B are unwithdrawn, B has',count,'events')
        elif stage == 'replay':
            require(b['withdrawn_at'] is not None, 'Session B is not withdrawn')
            before=load_baseline('baseline_before')
            require(before['session_a']==a['session_id'] and before['session_b']==b['session_id'], 'Session identities do not match baseline')
            expected=(ROOT/'run_id.txt').read_text(encoding='utf-8').strip()
            with urlopen('http://127.0.0.1:8000/api/health',timeout=5) as response:
                health=json.load(response)
            require(health.get('test_run_id')==expected and health.get('study_phase')=='qa' and not health.get('research_enrollment_enabled'), 'Backend is not the intended isolated QA run')
            payload=json.dumps({'events':[json.loads(interaction['payload'])]}).encode()
            request=Request('http://127.0.0.1:8000/api/attempts/'+attempts[0]['task_attempt_id']+'/events',data=payload,method='POST',headers={'Content-Type':'application/json','X-FrictionMap-Owner':str(uuid4())})
            try:
                with urlopen(request,timeout=5) as response:
                    raise ValueError('Post-withdrawal event was unexpectedly accepted: '+str(response.status))
            except HTTPError as exc:
                detail=json.loads(exc.read()).get('detail')
                require(exc.code==409 and detail=='Session withdrawn',f'Expected withdrawn HTTP 409; got {exc.code} {detail}')
            after=db.execute('select count(*) from events where task_attempt_id=?',(attempts[0]['task_attempt_id'],)).fetchone()[0]
            require(after==count,'Event count changed after rejected request')
            print('PASS valid recorded event rejected with HTTP 409 Session withdrawn; event count unchanged')
        elif stage == 'before':
            require(not a['withdrawn_at'] and not b['withdrawn_at'] and attempts[0]['terminal_status']=='running' and attempts[1]['terminal_status']=='not_started', 'Unexpected pre-withdrawal session state')
            old=load_baseline('baseline_a');require(old['hashes']==hashes(ROOT/'export_a') and old['session_id']==a['session_id'], 'Export A changed')
            data=export('export_before'); session_a_check(db,a,data)
            require(sorted(e['event_id'] for e in data['events'] if e['participant_id']==a['participant_id'])==old['a_event_ids'], 'Session A events differ from its completed export')
            require({r['task_attempt_id']:r['difficulty_rating_1_7'] for r in data['ratings'] if r['participant_id']==a['participant_id']}==old['a_ratings'], 'Session A ratings differ from its completed export')
            require(len(data['attempts'])==4 and ids(data['attempts'],'participant_id')=={a['participant_id'],b['participant_id']}, 'Pre-withdrawal export missing a session')
            require(any(e['participant_id']==b['participant_id'] for e in data['events']), 'Pre-withdrawal export lacks B events')
            baseline('baseline_before',{'hashes':hashes(ROOT/'export_before'),'db_ids':all_ids(db),
                 'a_event_ids':sorted(e['event_id'] for e in data['events'] if e['participant_id']==a['participant_id']),
                 'session_a':a['session_id'],'session_b':b['session_id']})
            print('PASS pre-withdrawal snapshot contains both separate QA sessions')
        elif stage == 'final':
            require(a['withdrawn_at'] is None and b['withdrawn_at'] is not None, 'Wrong session withdrawn; stop and review')
            ba=load_baseline('baseline_a');before=load_baseline('baseline_before')
            require(ba['hashes']==hashes(ROOT/'export_a') and before['hashes']==hashes(ROOT/'export_before'), 'An earlier export changed')
            require(before['session_a']==a['session_id'] and before['session_b']==b['session_id'], 'Session identity changed')
            current=all_ids(db)
            require(all(set(before['db_ids'][t])<=set(current[t]) for t in current), 'Database records were deleted after the pre-withdrawal baseline')
            data=export('export_after'); aids=session_a_check(db,a,data)
            require(len(data['attempts'])==2 and ids(data['attempts'],'task_attempt_id')==aids and
                    all(x['participant_id']==a['participant_id'] for t in ('attempts','events','ratings') for x in data[t]),
                    'After export contains B records or omits A attempts')
            require(sorted(e['event_id'] for e in data['events'])==before['a_event_ids']==ba['a_event_ids'], 'Session A event IDs changed')
            require({r['task_attempt_id']:r['difficulty_rating_1_7'] for r in data['ratings']}==ba['a_ratings'], 'Session A ratings changed')
            print('PASS B withdrawn; A retained; all A event IDs and ratings match; earlier exports unchanged; no baseline database IDs deleted')
    db.close()
    if stage != 'replay':print('RESULT PASS',stage)

if __name__=='__main__':
    try:main()
    except (ValueError, OSError, sqlite3.Error, KeyError, json.JSONDecodeError, URLError) as exc:
        print('RESULT FAIL:',exc,file=sys.stderr);sys.exit(1)
