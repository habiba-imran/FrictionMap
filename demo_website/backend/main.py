"""Loopback-only FastAPI application. Run via python -m backend.run."""
import os
from pathlib import Path
from fastapi import FastAPI,HTTPException,Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from .contracts import Batch,Event,Interrupt,Rating,Registration
from .store import Store
from .study_policy import load_policy,missing_policy_items

BASE=Path(__file__).resolve().parents[1]
ORIGINS=['http://127.0.0.1:5173','http://localhost:5173']

def create_app(db_path=None,export_path=None,timeout_ms=None,phase=None,consent_policy=None):
    app=FastAPI(title='FrictionMap local collection',docs_url='/api/docs',redoc_url=None)
    app.state.phase=phase or os.environ.get('FRICTIONMAP_PHASE','disabled')
    if app.state.phase not in {'disabled','qa','pilot','main'}:
        raise ValueError('FRICTIONMAP_PHASE must be disabled, qa, pilot or main')
    app.state.policy=load_policy(consent_policy)
    app.state.store=Store(db_path or os.environ.get('FRICTIONMAP_DB',str(BASE/'test-results'/'disabled-default.sqlite')))
    app.state.export_path=Path(export_path or os.environ.get('FRICTIONMAP_EXPORT_DIR',str(BASE/'exports')))
    app.state.timeout_ms=timeout_ms or int(os.environ.get('FRICTIONMAP_TIMEOUT_MS','300000'))
    app.state.lease_seconds=30
    app.add_middleware(CORSMiddleware,allow_origins=ORIGINS,allow_methods=['GET','POST'],allow_headers=['Content-Type','X-FrictionMap-Owner'])

    @app.middleware('http')
    async def local_only(request:Request,call_next):
        if request.client and request.client.host not in {'127.0.0.1','::1','testclient'}:
            return JSONResponse({'detail':'Loopback access only'},status_code=403)
        host=request.headers.get('host','').split(':')[0]
        if host not in {'localhost','127.0.0.1','testserver'}:
            return JSONResponse({'detail':'Local host required'},status_code=403)
        origin=request.headers.get('origin')
        if origin and origin not in ORIGINS:
            return JSONResponse({'detail':'Local application origin required'},status_code=403)
        if int(request.headers.get('content-length','0'))>2000000:
            return JSONResponse({'detail':'Request too large'},status_code=413)
        response=await call_next(request)
        response.headers['Cache-Control']='no-store'
        response.headers['X-Content-Type-Options']='nosniff'
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid_payload(request,exc):
        # Pydantic's normal error details may echo a rejected field value.
        return JSONResponse({'detail':'Payload rejected: unknown fields, invalid identifiers or unapproved event metadata'},status_code=422)

    @app.get('/api/health')
    def health():
        return {'ok':True,'schema_version':'1.0','feature_version':'custom-1.0','task_timeout_ms':app.state.timeout_ms,
                'test_run_id':os.environ.get('FRICTIONMAP_TEST_RUN'),'study_phase':app.state.phase,
                'qa_enabled':app.state.phase=='qa','research_enrollment_enabled':False,
                'consent_policy':app.state.policy,'missing_policy_items':missing_policy_items(app.state.policy)}

    @app.post('/api/sessions')
    def register(payload:Registration):
        if app.state.phase!='qa' or (payload.study_mode=='human' and payload.study_phase!='qa') or (payload.study_mode=='synthetic' and payload.study_phase is not None):
            raise HTTPException(403,'Genuine study enrollment is disabled; only explicitly configured isolated QA is available')
        return app.state.store.register(payload,app.state.policy['version'])

    @app.get('/api/sessions/{session_id}')
    def session(session_id:str):
        with app.state.store.transaction() as db:
            return app.state.store.session(db,session_id)

    @app.post('/api/sessions/{session_id}/recover')
    def recover(session_id:str):
        return app.state.store.recover(session_id)

    @app.post('/api/attempts/{attempt_id}/start')
    def start(attempt_id:str,event:Event,request:Request):
        return app.state.store.start(attempt_id,event,request.headers.get('X-FrictionMap-Owner'),app.state.lease_seconds)

    @app.post('/api/attempts/{attempt_id}/events')
    def batch(attempt_id:str,batch:Batch,request:Request):
        return app.state.store.batch(attempt_id,batch.events,request.headers.get('X-FrictionMap-Owner'))

    @app.post('/api/attempts/{attempt_id}/end')
    def end(attempt_id:str,event:Event,request:Request):
        return app.state.store.end(attempt_id,event,app.state.timeout_ms,request.headers.get('X-FrictionMap-Owner'))

    @app.post('/api/attempts/{attempt_id}/interrupt')
    def interrupt(attempt_id:str,payload:Interrupt,request:Request):
        return app.state.store.interrupt(attempt_id,payload.reason,request.headers.get('X-FrictionMap-Owner'))

    @app.post('/api/attempts/{attempt_id}/heartbeat')
    def heartbeat(attempt_id:str,request:Request):
        return app.state.store.heartbeat(attempt_id,request.headers.get('X-FrictionMap-Owner'),app.state.lease_seconds)

    @app.post('/api/attempts/{attempt_id}/rating')
    def rating(attempt_id:str,payload:Rating):
        instrument=next(iter(payload.model_fields_set))
        return app.state.store.rate(attempt_id,getattr(payload,instrument),instrument)

    @app.post('/api/sessions/{session_id}/withdraw')
    def withdraw(session_id:str,request:Request):
        return app.state.store.withdraw(session_id,request.headers.get('X-FrictionMap-Owner'))

    return app

app=create_app()
