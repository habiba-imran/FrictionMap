"""Consent-scoped product telemetry and finalization."""
from __future__ import annotations
import hashlib
import json
import time
from uuid import UUID, uuid4
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import HTTPBearer
from pydantic import Field, field_validator
from .config import origin
from .schemas import Strict, safe_id
from .security import digest, issue_token
from .telemetry_contract import ProductEvent
from .sdk_delivery import sdk_status
from .storage import schema_version

router=APIRouter(tags=['public product telemetry'])
visitor_bearer=HTTPBearer(auto_error=False,scheme_name='VisitorBearer',description='Scoped visitor session credential; not a developer credential.')
POLICY='product-consent-ack-v1'
CONTRACT='product-events-1.0'
BATCH_MAX=50
ATTEMPT_MAX=1000
SESSION_MAX=5000
ATTEMPTS_MAX=20
ACTIVE_SESSIONS_MAX=500
SESSION_LIFETIME=3600
WITHDRAWAL_LIFETIME=7*86400
INACTIVITY=1800


def uuid_value(value):
    try:
        if str(UUID(value))!=value: raise ValueError()
    except (ValueError,AttributeError,TypeError): raise ValueError('Invalid canonical identifier') from None
    return value


class SessionCreate(Strict):
    integration_id: str=Field(min_length=10,max_length=100)
    request_id: str
    instrumentation_version: int=Field(ge=1,le=1000000)
    consent: bool
    consent_policy_version: Literal[POLICY]
    @field_validator('request_id')
    @classmethod
    def request_uuid(cls,v): return uuid_value(v)
    @field_validator('consent')
    @classmethod
    def explicit_consent(cls,v):
        if v is not True: raise ValueError('Explicit consent required')
        return v


class AttemptCreate(Strict):
    request_id: str
    task_id: str=Field(min_length=1,max_length=64)
    instrumentation_version: int=Field(ge=1,le=1000000)
    @field_validator('request_id')
    @classmethod
    def request_uuid(cls,v): return uuid_value(v)
    @field_validator('task_id')
    @classmethod
    def task(cls,v): return safe_id(v)


class EventBatch(Strict):
    attempt_id: str
    instrumentation_version: int=Field(ge=1,le=1000000)
    events: list[ProductEvent]=Field(min_length=1,max_length=BATCH_MAX)
    @field_validator('attempt_id')
    @classmethod
    def attempt_uuid(cls,v): return uuid_value(v)


class ConfigView(Strict):
    public_project_id: str
    instrumentation: dict
    consent_policy_version: str
    event_contract_version: str
    ingestion_status: Literal['available']
    sdk_status: Literal['pending','available']
    endpoints: dict[str,str]
    limits: dict[str,int]


class SessionView(Strict):
    session_id: str
    credential: str
    expires_at: int
    withdrawal_expires_at: int
    instrumentation_version: int


class AttemptView(Strict):
    attempt_id: str
    status: str
    processing_status: str
    replayed: bool


class BatchView(Strict):
    accepted: int
    replayed: int


class WithdrawalView(Strict):
    withdrawn: bool
    replayed: bool


def _schema(db):
    if schema_version(db)!=2:
        raise HTTPException(503,'Product telemetry requires an isolated schema 2 database')


def _origin(request):
    raw=request.headers.get('origin')
    if not raw: raise HTTPException(403,'Origin required')
    try: return origin(raw)
    except ValueError: raise HTTPException(403,'Origin not allowed') from None


def _project(db,public_id,request_origin):
    row=db.execute('''SELECT p.id,p.public_id,p.status FROM projects p JOIN origins o ON o.project_id=p.id
                      WHERE p.public_id=? AND p.status='active' AND o.origin=? AND o.active=1''',
                   (public_id,request_origin)).fetchone()
    if not row: raise HTTPException(404,'Integration not available')
    return row


def _config(db,project_id,version=None):
    if version is None:
        row=db.execute('SELECT version,config_json FROM instrumentation WHERE project_id=? ORDER BY version DESC LIMIT 1',(project_id,)).fetchone()
    else:
        row=db.execute('SELECT version,config_json FROM instrumentation WHERE project_id=? AND version=?',(project_id,version)).fetchone()
    if not row: raise HTTPException(409,'Instrumentation version unavailable')
    return {'version':row['version'],**json.loads(row['config_json'])}


def _credential(request):
    header=request.headers.get('authorization','')
    if not header.startswith('Bearer '): raise HTTPException(401,'Visitor credential required')
    token=header[7:]
    if not token or len(token)>128 or not token.isascii() or ' ' in token:
        raise HTTPException(401,'Visitor credential required')
    return digest(token)


def _visitor(db,request,withdrawal=False,session_id=None):
    """Authenticate inside the write transaction to serialize against withdrawal."""
    _schema(db); request_origin=_origin(request); token_hash=_credential(request);now=int(time.time())
    row=db.execute('''SELECT v.*,p.status AS project_status FROM visitor_sessions v
                      JOIN projects p ON p.id=v.project_id WHERE v.token_hash=?''',(token_hash,)).fetchone()
    if not row or row['origin']!=request_origin or (session_id is not None and row['id']!=session_id):
        raise HTTPException(401,'Visitor credential invalid')
    if withdrawal:
        if row['withdrawal_expires_at']<=now: raise HTTPException(401,'Withdrawal credential expired')
        return row
    if row['revoked_at'] is not None or row['expires_at']<=now: raise HTTPException(401,'Visitor credential invalid')
    if row['project_status']!='active' or not db.execute(
        'SELECT 1 FROM origins WHERE project_id=? AND origin=? AND active=1',(row['project_id'],request_origin)).fetchone():
        raise HTTPException(403,'Integration no longer active for this origin')
    return row


def _attempt(db,visitor,attempt_id):
    row=db.execute('SELECT * FROM task_attempts WHERE id=? AND visitor_session_id=? AND project_id=?',
                   (attempt_id,visitor['id'],visitor['project_id'])).fetchone()
    if not row: raise HTTPException(404,'Attempt not found')
    return row


def _task(db,visitor,task_id):
    config=_config(db,visitor['project_id'],visitor['instrumentation_version'])
    task=next((x for x in config['tasks'] if x['task_id']==task_id),None)
    if task is None: raise HTTPException(422,'Task not configured')
    return task


@router.get('/api/v1/sdk/{integration_id}/config',response_model=ConfigView)
def public_config(integration_id:str,request:Request):
    with request.app.state.db.connect() as db:
        _schema(db);project=_project(db,integration_id,_origin(request));config=_config(db,project['id'])
    return {'public_project_id':project['public_id'],'instrumentation':config,'consent_policy_version':POLICY,
            'event_contract_version':CONTRACT,'ingestion_status':'available','sdk_status':sdk_status(),
            'endpoints':{'sessions':'/api/v1/ingest/sessions','attempts':'/api/v1/ingest/attempts',
                         'events':'/api/v1/ingest/events','finalize':'/api/v1/ingest/attempts/{attempt_id}/finalize',
                         'withdraw':'/api/v1/ingest/sessions/{session_id}/withdraw'},
            'limits':{'batch_events':BATCH_MAX,'attempt_events':ATTEMPT_MAX,'session_events':SESSION_MAX,
                      'session_attempts':ATTEMPTS_MAX,'credential_seconds':SESSION_LIFETIME,
                      'project_active_sessions':ACTIVE_SESSIONS_MAX,
                      'withdrawal_seconds':WITHDRAWAL_LIFETIME,'inactivity_seconds':INACTIVITY,
                      'body_bytes':request.app.state.settings.max_body_bytes}}


@router.post('/api/v1/ingest/sessions',status_code=201,response_model=SessionView)
def create_session(payload:SessionCreate,request:Request):
    request_origin=_origin(request);now=int(time.time())
    fingerprint=hashlib.sha256((payload.model_dump_json()+request_origin).encode()).hexdigest()
    with request.app.state.db.transaction() as db:
        _schema(db);project=_project(db,payload.integration_id,request_origin);config=_config(db,project['id'])
        if payload.instrumentation_version!=config['version']: raise HTTPException(409,'Instrumentation version is not current')
        old=db.execute('SELECT request_hash FROM visitor_sessions WHERE project_id=? AND request_key=?',
                       (project['id'],payload.request_id)).fetchone()
        if old:
            if old['request_hash']!=fingerprint: raise HTTPException(409,'Session request conflict')
            # A plaintext token is deliberately not recoverable on retry.
            raise HTTPException(409,'Session already created; credential cannot be reissued')
        if db.execute('SELECT COUNT(*) FROM visitor_sessions WHERE project_id=? AND revoked_at IS NULL AND expires_at>?',
                      (project['id'],now)).fetchone()[0]>=ACTIVE_SESSIONS_MAX:
            raise HTTPException(429,'Active session limit reached')
        token=issue_token();session_id=str(uuid4())
        db.execute('INSERT INTO visitor_sessions VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',
                   (session_id,project['id'],request_origin,config['version'],POLICY,now,digest(token),
                    now+SESSION_LIFETIME,None,payload.request_id,fingerprint,now+WITHDRAWAL_LIFETIME))
    return {'session_id':session_id,'credential':token,'expires_at':now+SESSION_LIFETIME,
            'withdrawal_expires_at':now+WITHDRAWAL_LIFETIME,'instrumentation_version':config['version']}


@router.post('/api/v1/ingest/attempts',status_code=201,response_model=AttemptView,dependencies=[Depends(visitor_bearer)])
def create_attempt(payload:AttemptCreate,request:Request):
    now=int(time.time())
    with request.app.state.db.transaction() as db:
        visitor=_visitor(db,request)
        if payload.instrumentation_version!=visitor['instrumentation_version']: raise HTTPException(409,'Instrumentation version mismatch')
        _task(db,visitor,payload.task_id)
        old=db.execute('SELECT id,task_id,instrumentation_version,status,processing_status FROM task_attempts WHERE visitor_session_id=? AND client_attempt_id=?',
                       (visitor['id'],payload.request_id)).fetchone()
        if old:
            if old['task_id']!=payload.task_id or old['instrumentation_version']!=payload.instrumentation_version:
                raise HTTPException(409,'Attempt request conflict')
            return {'attempt_id':old['id'],'status':old['status'],'processing_status':old['processing_status'],'replayed':True}
        if db.execute('SELECT COUNT(*) FROM task_attempts WHERE visitor_session_id=?',(visitor['id'],)).fetchone()[0]>=ATTEMPTS_MAX:
            raise HTTPException(429,'Attempt limit reached')
        aid=str(uuid4())
        db.execute('INSERT INTO task_attempts VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                   (aid,visitor['project_id'],visitor['id'],payload.request_id,payload.task_id,
                    visitor['instrumentation_version'],'active',now,now,None,'not_ready'))
    return {'attempt_id':aid,'status':'active','processing_status':'not_ready','replayed':False}


def _event_allowed(event,task):
    kind=event['event_type'];capabilities=set(task['event_types']);elements=set(task['elements'])
    if kind not in ('task_start','task_end') and kind not in capabilities: raise HTTPException(422,'Event capability unavailable')
    if 'element_id' in event and event['element_id'] not in elements: raise HTTPException(422,'Element not configured')
    if kind in ('focusin','input_change','validation_error') and event['element_id'] not in task.get('fields',[]):
        raise HTTPException(422,'Field not configured')
    if kind=='page_step_change':
        steps=task.get('ordered_steps',[])
        if len(steps)<2 or event['from_step']>=len(steps) or event['to_step']>=len(steps) or abs(event['from_step']-event['to_step'])!=1:
            raise HTTPException(422,'Ordered transition unavailable')


@router.post('/api/v1/ingest/events',response_model=BatchView,dependencies=[Depends(visitor_bearer)])
def ingest_events(payload:EventBatch,request:Request):
    now=int(time.time());timed_out=False;added=0;replayed=0
    with request.app.state.db.transaction() as db:
        visitor=_visitor(db,request);attempt=_attempt(db,visitor,payload.attempt_id)
        if payload.instrumentation_version!=attempt['instrumentation_version']: raise HTTPException(409,'Instrumentation version mismatch')
        if attempt['status']!='active': raise HTTPException(409,'Attempt is finalized')
        if now-attempt['last_activity_at']>=INACTIVITY:
            db.execute("UPDATE task_attempts SET status='timed_out',processing_status='unavailable',finalized_at=? WHERE id=?",(now,attempt['id']))
            from .analytics import persist_unavailable
            persist_unavailable(db,attempt,'timed_out')
            timed_out=True
        else:
            task=_task(db,visitor,attempt['task_id'])
            last=db.execute('SELECT sequence_no,elapsed_ms,event_type FROM interaction_events WHERE attempt_id=? ORDER BY sequence_no DESC LIMIT 1',(attempt['id'],)).fetchone()
            seq=last['sequence_no'] if last else 0; elapsed=last['elapsed_ms'] if last else 0; ended=bool(last and last['event_type']=='task_end')
            current=db.execute('SELECT COUNT(*) FROM interaction_events WHERE attempt_id=?',(attempt['id'],)).fetchone()[0]
            total=db.execute('SELECT COUNT(*) FROM interaction_events WHERE visitor_session_id=?',(visitor['id'],)).fetchone()[0]
            for obj in payload.events:
                event=obj.model_dump();_event_allowed(event,task)
                encoded=json.dumps(event,sort_keys=True,separators=(',',':'),allow_nan=False);hashed=hashlib.sha256(encoded.encode()).hexdigest()
                previous=db.execute('SELECT payload_hash FROM interaction_events WHERE attempt_id=? AND event_id=?',(attempt['id'],event['event_id'])).fetchone()
                if previous:
                    if previous['payload_hash']!=hashed: raise HTTPException(409,'Conflicting event replay')
                    replayed+=1;continue
                if ended or event['sequence_no']!=seq+1 or event['elapsed_ms']<elapsed: raise HTTPException(409,'Event order or boundary invalid')
                if (seq==0 and (event['event_type']!='task_start' or event['elapsed_ms']!=0)) or (seq>0 and event['event_type']=='task_start'):
                    raise HTTPException(409,'Task start boundary invalid')
                if event['event_type']=='page_step_change':
                    previous_step=db.execute('''SELECT event_json FROM interaction_events
                        WHERE attempt_id=? AND event_type='page_step_change' ORDER BY sequence_no DESC LIMIT 1''',
                        (attempt['id'],)).fetchone()
                    expected=json.loads(previous_step['event_json'])['to_step'] if previous_step else 0
                    if event['from_step']!=expected: raise HTTPException(409,'Ordered step sequence invalid')
                current+=1;total+=1
                if current>ATTEMPT_MAX or total>SESSION_MAX: raise HTTPException(429,'Event limit reached')
                db.execute('INSERT INTO interaction_events VALUES (?,?,?,?,?,?,?,?,?)',
                           (attempt['id'],visitor['project_id'],visitor['id'],event['event_id'],event['sequence_no'],
                            event['elapsed_ms'],event['event_type'],encoded,hashed))
                seq=event['sequence_no'];elapsed=event['elapsed_ms'];ended=event['event_type']=='task_end';added+=1
            db.execute('UPDATE task_attempts SET last_activity_at=? WHERE id=?',(now,attempt['id']))
    if timed_out: raise HTTPException(409,'Attempt timed out')
    return {'accepted':added,'replayed':replayed}


@router.post('/api/v1/ingest/attempts/{attempt_id}/finalize',response_model=AttemptView,dependencies=[Depends(visitor_bearer)])
def finalize(attempt_id:str,request:Request):
    now=int(time.time());replayed=False
    with request.app.state.db.transaction() as db:
        visitor=_visitor(db,request);attempt=_attempt(db,visitor,attempt_id)
        if attempt['status']!='active':
            status=attempt['status'];processing=attempt['processing_status'];replayed=True
        else:
            last=db.execute('SELECT event_type,event_json FROM interaction_events WHERE attempt_id=? ORDER BY sequence_no DESC LIMIT 1',(attempt_id,)).fetchone()
            if now-attempt['last_activity_at']>=INACTIVITY: status='timed_out'
            elif not last or last['event_type']!='task_end': status='incomplete'
            else:
                outcome=json.loads(last['event_json'])['outcome']
                status={'completed':'completed','abandoned':'abandoned','failed':'failed','timeout':'timed_out'}[outcome]
                records=[json.loads(row['event_json']) for row in db.execute(
                    'SELECT event_json FROM interaction_events WHERE attempt_id=? ORDER BY sequence_no',(attempt_id,))]
                starts=[e['submission_id'] for e in records if e['event_type']=='submit_attempt']
                ends=[e['submission_id'] for e in records if e['event_type']=='submit_result']
                positions={e['submission_id']:e['sequence_no'] for e in records if e['event_type']=='submit_attempt'}
                if (len(starts)!=len(set(starts)) or len(ends)!=len(set(ends)) or set(starts)!=set(ends)
                        or any(e['sequence_no']<=positions.get(e['submission_id'],e['sequence_no'])
                               for e in records if e['event_type']=='submit_result')):
                    status='invalid'
            processing='pending' if status in ('completed','failed','abandoned') else 'unavailable'
            db.execute('UPDATE task_attempts SET status=?,processing_status=?,finalized_at=? WHERE id=?',(status,processing,now,attempt_id))
            if processing=='unavailable':
                from .analytics import persist_unavailable
                persist_unavailable(db,attempt,status)
    if processing=='pending':
        from .analytics import process_attempt
        processing=process_attempt(request.app.state.db,attempt_id)
        if processing=='excluded': raise HTTPException(404,'Attempt not found')
    return {'attempt_id':attempt_id,'status':status,'processing_status':processing,'replayed':replayed}


@router.post('/api/v1/ingest/sessions/{session_id}/withdraw',response_model=WithdrawalView,dependencies=[Depends(visitor_bearer)])
def withdraw(session_id:str,request:Request):
    with request.app.state.db.transaction() as db:
        visitor=_visitor(db,request,withdrawal=True,session_id=session_id)
        already=visitor['revoked_at'] is not None
        if not already:
            db.execute('DELETE FROM task_attempts WHERE visitor_session_id=?',(visitor['id'],))
            db.execute('UPDATE visitor_sessions SET revoked_at=? WHERE id=?',(int(time.time()),visitor['id']))
    return {'withdrawn':True,'replayed':already}


def load_finalized_evidence(db,project_id,session_id,attempt_id):
    """Internal Step 16.2B interface; caller must already authorize the owner."""
    row=db.execute('''SELECT a.* FROM task_attempts a JOIN visitor_sessions v ON v.id=a.visitor_session_id
                      WHERE a.id=? AND a.project_id=? AND a.visitor_session_id=? AND a.status!='active'
                      AND v.revoked_at IS NULL''',(attempt_id,project_id,session_id)).fetchone()
    if not row: raise ValueError('Finalized evidence unavailable')
    events=[json.loads(x['event_json']) for x in db.execute('SELECT event_json FROM interaction_events WHERE attempt_id=? ORDER BY sequence_no',(attempt_id,))]
    return dict(row),events
