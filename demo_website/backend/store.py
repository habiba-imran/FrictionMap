"""SQLite transactions, retry-safe event ingestion and explicit task state."""
from contextlib import contextmanager
from datetime import datetime, timezone
import json
import hashlib
import time
from pathlib import Path
import sqlite3
from uuid import uuid4

from fastapi import HTTPException
from .contracts import Event, PROJECT, difficulty_label

def now():
    return datetime.now(timezone.utc).isoformat()

def conflict(message):
    raise HTTPException(409, message)

def canonical(event):
    return json.dumps(event.model_dump(),sort_keys=True,separators=(',',':'))

class Store:
    def __init__(self,path,read_only=False):
        self.path = Path(path)
        self.read_only = read_only
        self.has_context = False
        if read_only and not self.path.is_file():
            raise ValueError('Read-only study database does not exist')
        if not read_only and self.path.resolve() == (Path(__file__).resolve().parents[1]/'data'/'study.sqlite').resolve():
            raise ValueError('Historical study.sqlite is protected; select a separate QA database')
        if self.path.exists() and self.path.stat().st_size:
            with sqlite3.connect(self.path.resolve().as_uri()+'?mode=ro',uri=True) as existing:
                tables = {r[0] for r in existing.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            self.has_context = 'study_context' in tables
            if 'participants' in tables and not self.has_context and not read_only:
                raise ValueError('Historical database is read-only; no automatic migration is permitted')
        if read_only:
            return
        self.path.parent.mkdir(parents=True,exist_ok=True)
        with self.transaction() as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS participants(
                  participant_id TEXT PRIMARY KEY, session_id TEXT UNIQUE NOT NULL,
                  registration_id TEXT UNIQUE NOT NULL, consent INTEGER NOT NULL CHECK(consent=1),
                  study_mode TEXT NOT NULL CHECK(study_mode IN ('human','synthetic')),
                  scenario_id TEXT, assignment_block INTEGER NOT NULL, created_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS attempts(
                  task_attempt_id TEXT PRIMARY KEY, participant_id TEXT NOT NULL REFERENCES participants(participant_id),
                  task_id TEXT NOT NULL, task_family TEXT NOT NULL, variant_id TEXT NOT NULL,
                  task_order INTEGER NOT NULL, terminal_status TEXT NOT NULL DEFAULT 'not_started',
                  started_at TEXT, ended_at TEXT, duration_ms INTEGER, current_step INTEGER NOT NULL DEFAULT 1,
                  interruption_reason TEXT, UNIQUE(participant_id,task_order));
                CREATE TABLE IF NOT EXISTS events(
                  event_id TEXT PRIMARY KEY, task_attempt_id TEXT NOT NULL REFERENCES attempts(task_attempt_id),
                  sequence_no INTEGER NOT NULL, event_type TEXT NOT NULL, timestamp INTEGER NOT NULL,
                  payload TEXT NOT NULL, UNIQUE(task_attempt_id,sequence_no));
                CREATE INDEX IF NOT EXISTS event_attempt ON events(task_attempt_id,sequence_no);
                CREATE TABLE IF NOT EXISTS submissions(
                  submit_attempt_id TEXT PRIMARY KEY, task_attempt_id TEXT NOT NULL REFERENCES attempts(task_attempt_id),
                  validation_cycle_id TEXT NOT NULL UNIQUE, element_key TEXT NOT NULL, result TEXT);
                CREATE TABLE IF NOT EXISTS validation_occurrences(
                  task_attempt_id TEXT NOT NULL, validation_cycle_id TEXT NOT NULL REFERENCES submissions(validation_cycle_id),
                  element_key TEXT NOT NULL, rule TEXT NOT NULL,
                  UNIQUE(task_attempt_id,validation_cycle_id,element_key,rule));
                CREATE TABLE IF NOT EXISTS ratings(
                  task_attempt_id TEXT PRIMARY KEY REFERENCES attempts(task_attempt_id),
                  difficulty_rating_1_5 INTEGER CHECK(difficulty_rating_1_5 BETWEEN 1 AND 5),
                  difficulty_binary INTEGER CHECK(difficulty_binary IN (0,1)), recorded_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS study_context(
                  participant_id TEXT PRIMARY KEY REFERENCES participants(participant_id),
                  study_phase TEXT NOT NULL CHECK(study_phase IN ('qa','synthetic','pilot','main')),
                  protocol_version TEXT NOT NULL, consent_policy_version TEXT NOT NULL,
                  instrument_version TEXT NOT NULL, withdrawn_at TEXT);
                CREATE TABLE IF NOT EXISTS ratings_1_7(
                  task_attempt_id TEXT PRIMARY KEY REFERENCES attempts(task_attempt_id),
                  difficulty_rating_1_7 INTEGER CHECK(difficulty_rating_1_7 BETWEEN 1 AND 7),
                  instrument_version TEXT NOT NULL, recorded_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS attempt_leases(
                  task_attempt_id TEXT PRIMARY KEY REFERENCES attempts(task_attempt_id),
                  owner_hash TEXT NOT NULL, expires_at REAL NOT NULL);
            ''')
        self.has_context = True

    @contextmanager
    def transaction(self):
        db = sqlite3.connect(self.path.resolve().as_uri()+'?mode=ro',uri=True,timeout=15) if self.read_only else sqlite3.connect(self.path,timeout=15)
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        try:
            db.execute('BEGIN' if self.read_only else 'BEGIN IMMEDIATE')
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def attempt(self,db,attempt_id):
        row = db.execute('''SELECT a.*,p.session_id,p.study_mode,p.scenario_id,p.consent FROM attempts a
                            JOIN participants p USING(participant_id) WHERE task_attempt_id=?''',(attempt_id,)).fetchone()
        if row is None:
            raise HTTPException(404,'Unknown task attempt')
        data = dict(row)
        context = db.execute('SELECT * FROM study_context WHERE participant_id=?',(data['participant_id'],)).fetchone() if self.has_context else None
        data.update(dict(context) if context else {'study_phase':'legacy_unverified','protocol_version':'legacy-1.0',
                    'consent_policy_version':'legacy-unverified','instrument_version':'legacy-1-5', 'withdrawn_at':None})
        return data

    def session(self,db,session_id):
        row = db.execute('SELECT * FROM participants WHERE session_id=?',(session_id,)).fetchone()
        if row is None:
            raise HTTPException(404,'Unknown session')
        data = dict(row)
        data.pop('registration_id')
        context = db.execute('SELECT * FROM study_context WHERE participant_id=?',(row['participant_id'],)).fetchone() if self.has_context else None
        data.update(dict(context) if context else {'study_phase':'legacy_unverified','withdrawn_at':None})
        rating_time = 'COALESCE(v.recorded_at,r.recorded_at)' if self.has_context else 'r.recorded_at'
        join = 'LEFT JOIN ratings_1_7 v USING(task_attempt_id)' if self.has_context else ''
        data['assignments'] = [dict(r) for r in db.execute(f'''SELECT a.*,{rating_time} AS rating_recorded_at FROM attempts a
            LEFT JOIN ratings r USING(task_attempt_id) {join} WHERE a.participant_id=? ORDER BY task_order''',(row['participant_id'],))]
        return data

    def register(self,registration,policy_version='development-unapproved-1'):
        with self.transaction() as db:
            previous = db.execute('SELECT * FROM participants WHERE registration_id=?',(registration.registration_id,)).fetchone()
            if previous:
                if previous['study_mode'] != registration.study_mode or previous['scenario_id'] != registration.scenario_id:
                    conflict('Registration retry differs from accepted registration')
                return self.session(db,previous['session_id'])
            block = db.execute('SELECT COUNT(*) FROM participants WHERE study_mode=?',(registration.study_mode,)).fetchone()[0] % 4
            participant_id,session_id = str(uuid4()),str(uuid4())
            db.execute('INSERT INTO participants VALUES (?,?,?,?,?,?,?,?)',
                       (participant_id,session_id,registration.registration_id,1,registration.study_mode,registration.scenario_id,block,now()))
            phase = 'synthetic' if registration.study_mode=='synthetic' else 'qa'
            db.execute('INSERT INTO study_context VALUES (?,?,?,?,?,NULL)',(participant_id,phase,'step13a-qa-1',
                       policy_version,'synthetic-none' if phase=='synthetic' else 'eyenalyzer-style-1-7-v1'))
            # Four-block Latin counterbalance; human and synthetic enrollment have separate counters.
            plans = [ [('profile','A'),('appointment','B')], [('appointment','A'),('profile','B')],
                      [('profile','B'),('appointment','A')], [('appointment','B'),('profile','A')] ]
            for order,(family,variant) in enumerate(plans[block],1):
                db.execute('''INSERT INTO attempts(task_attempt_id,participant_id,task_id,task_family,variant_id,task_order)
                              VALUES (?,?,?,?,?,?)''',(str(uuid4()),participant_id,family+'-1',family,variant,order))
            return self.session(db,session_id)

    def add_event(self,db,a,event,route='batch'):
        payload = canonical(event)
        previous = db.execute('SELECT payload FROM events WHERE event_id=?',(event.event_id,)).fetchone()
        if previous:
            if previous['payload'] != payload:
                conflict('event_id reused with changed payload')
            return False
        if event.task_attempt_id != a['task_attempt_id'] or event.participant_id != a['participant_id'] or event.session_id != a['session_id'] or event.page_path != a['task_family']:
            conflict('Event identifiers do not match assigned attempt')
        if route == 'batch' and event.event_type in {'task_start','task_end'}:
            conflict('Lifecycle event requires its dedicated endpoint')
        if a['terminal_status'] != 'running' and route != 'start':
            conflict('Attempt is not running; post-task events are rejected')
        last = db.execute('SELECT sequence_no,timestamp FROM events WHERE task_attempt_id=? ORDER BY sequence_no DESC LIMIT 1',(a['task_attempt_id'],)).fetchone()
        if event.sequence_no != (last['sequence_no']+1 if last else 1) or event.timestamp < (last['timestamp'] if last else 0):
            conflict('Event sequence must be contiguous with nondecreasing elapsed timestamps')
        typ,m = event.event_type,event.metadata
        if typ == 'submit_attempt':
            allowed = {'profile.submit'} if a['task_family']=='profile' else {'appointment.next','appointment.confirm'}
            if event.element_key not in allowed:
                conflict('Submission must identify its approved form action')
            if a['task_family']=='appointment' and ((event.element_key=='appointment.confirm') != (a['current_step']==3)):
                conflict('Submission action does not match current step')
            if db.execute('SELECT 1 FROM submissions WHERE task_attempt_id=? AND result IS NULL',(a['task_attempt_id'],)).fetchone():
                conflict('Previous submission needs a result')
            try:
                db.execute('INSERT INTO submissions VALUES (?,?,?,?,NULL)',(m['submit_attempt_id'],a['task_attempt_id'],m['validation_cycle_id'],event.element_key))
            except sqlite3.IntegrityError:
                conflict('Submission or cycle identifier was already used')
        if typ == 'validation_error':
            sub = db.execute('SELECT * FROM submissions WHERE validation_cycle_id=?',(m['validation_cycle_id'],)).fetchone()
            if not sub or sub['task_attempt_id']!=a['task_attempt_id'] or sub['result'] is not None:
                conflict('Validation error requires an open submission cycle')
            try:
                db.execute('INSERT INTO validation_occurrences VALUES (?,?,?,?)',(a['task_attempt_id'],m['validation_cycle_id'],event.element_key,m['rule']))
            except sqlite3.IntegrityError:
                conflict('Duplicate field/rule in validation cycle')
        if typ == 'submit_result':
            sub = db.execute('SELECT * FROM submissions WHERE submit_attempt_id=?',(m['submit_attempt_id'],)).fetchone()
            if not sub or sub['task_attempt_id']!=a['task_attempt_id'] or sub['result'] is not None or sub['element_key']!=event.element_key:
                conflict('Result requires an open matching submission')
            has_errors = db.execute('SELECT 1 FROM validation_occurrences WHERE validation_cycle_id=?',(sub['validation_cycle_id'],)).fetchone()
            if (m['result']=='success' and has_errors) or (m['result']=='validation_blocked' and not has_errors):
                conflict('Submission result contradicts validation cycle')
            db.execute('UPDATE submissions SET result=? WHERE submit_attempt_id=?',(m['result'],m['submit_attempt_id']))
        if typ == 'page_step_change':
            if a['task_family']!='appointment' or m['from_step']!=a['current_step']:
                conflict('Step transition does not match task state')
            if m['direction']=='next':
                preceding = db.execute('SELECT payload FROM events WHERE task_attempt_id=? ORDER BY sequence_no DESC LIMIT 1',(a['task_attempt_id'],)).fetchone()
                last_event = json.loads(preceding['payload']) if preceding else {}
                if last_event.get('event_type')!='submit_result' or last_event.get('metadata',{}).get('result')!='success' or last_event.get('element_key')!='appointment.next':
                    conflict('Next step requires a successful form submission')
            a['current_step'] = m['to_step']
            db.execute('UPDATE attempts SET current_step=? WHERE task_attempt_id=?',(a['current_step'],a['task_attempt_id']))
        try:
            db.execute('INSERT INTO events VALUES (?,?,?,?,?,?)',(event.event_id,a['task_attempt_id'],event.sequence_no,typ,event.timestamp,payload))
        except sqlite3.IntegrityError:
            conflict('Sequence number collision')
        return True

    def owner_hash(self,owner):
        if not owner or len(owner)<32 or len(owner)>128:
            raise HTTPException(403,'A valid task ownership token is required')
        return hashlib.sha256(owner.encode()).hexdigest()

    def require_owner(self,db,attempt_id,owner,allow_expired=False):
        digest=self.owner_hash(owner)
        lease=db.execute('SELECT * FROM attempt_leases WHERE task_attempt_id=?',(attempt_id,)).fetchone()
        if not lease or lease['owner_hash']!=digest or (not allow_expired and lease['expires_at']<=time.time()):
            conflict('This task is active in another tab or its ownership has expired')

    def recover(self,session_id):
        # Recovery and lease expiry must be decided under the same write lock.
        with self.transaction() as db:
            session=self.session(db,session_id)
            if not session['withdrawn_at']:
                for a in session['assignments']:
                    if a['terminal_status']=='running':
                        lease=db.execute('SELECT expires_at FROM attempt_leases WHERE task_attempt_id=?',(a['task_attempt_id'],)).fetchone()
                        if lease and lease['expires_at']>time.time():
                            session['recovery_state']='active_elsewhere'
                            return session
                        db.execute("UPDATE attempts SET terminal_status='incomplete',interruption_reason='owner_expired' WHERE task_attempt_id=?",(a['task_attempt_id'],))
            session=self.session(db,session_id)
            session['recovery_state']='ready'
            return session

    def heartbeat(self,attempt_id,owner,lease_seconds):
        with self.transaction() as db:
            a=self.attempt(db,attempt_id)
            if a['withdrawn_at']: conflict('Session withdrawn')
            if a['terminal_status']!='running': conflict('Attempt is not running')
            self.require_owner(db,attempt_id,owner)
            db.execute('UPDATE attempt_leases SET expires_at=? WHERE task_attempt_id=?',(time.time()+lease_seconds,attempt_id))
        return {'ok':True}

    def start(self,attempt_id,event,owner,lease_seconds):
        with self.transaction() as db:
            a = self.attempt(db,attempt_id)
            if a['withdrawn_at']: conflict('Session withdrawn')
            digest=self.owner_hash(owner)
            if event.event_type!='task_start' or event.sequence_no!=1 or event.timestamp!=0:
                conflict('Start must be task_start, sequence 1, elapsed 0')
            if a['terminal_status']!='not_started':
                self.require_owner(db,attempt_id,owner,allow_expired=a['terminal_status']!='running')
                if db.execute('SELECT 1 FROM events WHERE event_id=?',(event.event_id,)).fetchone():
                    self.add_event(db,a,event,'start')
                    return {'accepted':False}
                conflict('Task already started')
            pending = db.execute('''SELECT 1 FROM attempts a LEFT JOIN ratings r USING(task_attempt_id)
                LEFT JOIN ratings_1_7 v USING(task_attempt_id)
                WHERE a.participant_id=? AND a.task_order<? AND (a.terminal_status IN ('running','not_started') OR (r.task_attempt_id IS NULL AND v.task_attempt_id IS NULL))''',
                (a['participant_id'],a['task_order'])).fetchone()
            if pending:
                conflict('Finish previous task and answer or skip its survey first')
            db.execute('INSERT INTO attempt_leases VALUES (?,?,?)',(attempt_id,digest,time.time()+lease_seconds))
            self.add_event(db,a,event,'start')
            db.execute("UPDATE attempts SET terminal_status='running',started_at=? WHERE task_attempt_id=?",(now(),attempt_id))
            return {'accepted':True}

    def batch(self,attempt_id,events,owner):
        with self.transaction() as db:
            a = self.attempt(db,attempt_id)
            if a['withdrawn_at']: conflict('Session withdrawn')
            self.require_owner(db,attempt_id,owner,allow_expired=a['terminal_status']!='running')
            accepted = sum(self.add_event(db,a,event) for event in events)
            return {'accepted':accepted,'deduplicated':len(events)-accepted}

    def end(self,attempt_id,event,timeout_ms,owner):
        with self.transaction() as db:
            a = self.attempt(db,attempt_id)
            if a['withdrawn_at']: conflict('Session withdrawn')
            self.require_owner(db,attempt_id,owner,allow_expired=a['terminal_status']!='running')
            if event.event_type!='task_end':
                conflict('End requires task_end')
            if a['terminal_status'] not in {'not_started','running'}:
                if db.execute('SELECT 1 FROM events WHERE event_id=?',(event.event_id,)).fetchone():
                    self.add_event(db,a,event,'end')
                    return {'accepted':False}
                conflict('Task is already terminal')
            status = event.metadata['status']
            if status=='timeout' and event.timestamp < timeout_ms:
                conflict('Timeout occurred before configured time limit')
            if db.execute('SELECT 1 FROM submissions WHERE task_attempt_id=? AND result IS NULL',(attempt_id,)).fetchone():
                conflict('Every submission must have a result before task_end')
            if status=='completed':
                last = db.execute('SELECT * FROM submissions WHERE task_attempt_id=? ORDER BY rowid DESC LIMIT 1',(attempt_id,)).fetchone()
                expected = 'profile.submit' if a['task_family']=='profile' else 'appointment.confirm'
                if not last or last['result']!='success' or last['element_key']!=expected:
                    conflict('Completion requires successful final submission')
            self.add_event(db,a,event,'end')
            db.execute('UPDATE attempts SET terminal_status=?,ended_at=?,duration_ms=? WHERE task_attempt_id=?',(status,now(),event.timestamp,attempt_id))
            return {'accepted':True}

    def interrupt(self,attempt_id,reason,owner):
        with self.transaction() as db:
            a = self.attempt(db,attempt_id)
            if a['withdrawn_at']: conflict('Session withdrawn')
            self.require_owner(db,attempt_id,owner)
            if a['terminal_status'] in {'running','not_started'}:
                db.execute("UPDATE attempts SET terminal_status='incomplete',interruption_reason=? WHERE task_attempt_id=?",(reason,attempt_id))
        return {'ok':True}

    def rate(self,attempt_id,rating,instrument):
        with self.transaction() as db:
            a = self.attempt(db,attempt_id)
            if a['withdrawn_at']: conflict('Session withdrawn')
            if a['terminal_status'] in {'not_started','running'}:
                conflict('Survey is only available after task terminal/interrupted state')
            if a['study_mode']=='synthetic' and rating is not None:
                conflict('Synthetic sessions cannot submit difficulty ratings')
            if a['study_mode']=='human':
                if instrument != 'difficulty_rating_1_7' or a['study_phase']!='qa':
                    conflict('New QA human sessions require the versioned 1–7 instrument')
                previous = db.execute('SELECT * FROM ratings_1_7 WHERE task_attempt_id=?',(attempt_id,)).fetchone()
                if previous:
                    if previous['difficulty_rating_1_7'] != rating: conflict('Rating already recorded; immutable survey response')
                    return {'saved':False}
                db.execute('INSERT INTO ratings_1_7 VALUES (?,?,?,?)',(attempt_id,rating,a['instrument_version'],now()))
                return {'saved':True}
            if instrument != 'difficulty_rating_1_5':
                conflict('Synthetic skip uses the legacy null-only instrument')
            previous = db.execute('SELECT * FROM ratings WHERE task_attempt_id=?',(attempt_id,)).fetchone()
            if previous:
                if previous['difficulty_rating_1_5'] != rating:
                    conflict('Rating already recorded; immutable survey response')
                return {'saved':False}
            db.execute('INSERT INTO ratings VALUES (?,?,?,?)',(attempt_id,rating,difficulty_label(rating),now()))
            return {'saved':True}

    def withdraw(self,session_id,owner):
        """Stop an isolated QA session and exclude it; does not promise deletion."""
        with self.transaction() as db:
            session=self.session(db,session_id)
            if session['study_phase']!='qa': conflict('Withdrawal QA is available only for new QA sessions')
            if not session['withdrawn_at']:
                for a in session['assignments']:
                    if a['terminal_status']=='running': self.require_owner(db,a['task_attempt_id'],owner)
                db.execute('UPDATE study_context SET withdrawn_at=? WHERE participant_id=?',(now(),session['participant_id']))
                db.execute("UPDATE attempts SET terminal_status='incomplete',interruption_reason='withdrawn' WHERE participant_id=? AND terminal_status IN ('not_started','running')",(session['participant_id'],))
        return {'withdrawn':True,'deletion_requested':False}

    def snapshot(self):
        with self.transaction() as db:
            participants = [dict(r) for r in db.execute('SELECT * FROM participants')]
            attempts = [self.attempt(db,r[0]) for r in db.execute('SELECT task_attempt_id FROM attempts ORDER BY rowid')]
            events = [json.loads(r[0]) for r in db.execute('SELECT payload FROM events ORDER BY task_attempt_id,sequence_no')]
            ratings = [dict(r) for r in db.execute('SELECT * FROM ratings')]
            if self.has_context:
                ratings += [dict(r) for r in db.execute('SELECT * FROM ratings_1_7')]
        return participants,attempts,events,ratings
