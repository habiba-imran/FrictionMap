"""Loopback-only FastAPI application. Run via python -m backend.run."""
import os
from pathlib import Path
from typing import Literal
from fastapi import FastAPI,HTTPException,Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse,Response
from .contracts import Batch,Event,Interrupt,Rating,Registration
from .exporting import build_exports,write_exports,zipped_exports
from .store import Store

BASE=Path(__file__).resolve().parents[1]
ORIGINS=['http://127.0.0.1:5173','http://localhost:5173']

def create_app(db_path=None,export_path=None,timeout_ms=None):
    app=FastAPI(title='FrictionMap local collection',docs_url='/api/docs',redoc_url=None)
    app.state.store=Store(db_path or os.environ.get('FRICTIONMAP_DB',str(BASE/'data'/'study.sqlite')))
    app.state.export_path=Path(export_path or os.environ.get('FRICTIONMAP_EXPORT_DIR',str(BASE/'exports')))
    app.state.timeout_ms=timeout_ms or int(os.environ.get('FRICTIONMAP_TIMEOUT_MS','300000'))
    app.add_middleware(CORSMiddleware,allow_origins=ORIGINS,allow_methods=['GET','POST'],allow_headers=['Content-Type'])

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
        return {'ok':True,'schema_version':'1.0','feature_version':'custom-1.0','task_timeout_ms':app.state.timeout_ms,'test_run_id':os.environ.get('FRICTIONMAP_TEST_RUN')}

    @app.post('/api/sessions')
    def register(payload:Registration):
        return app.state.store.register(payload)

    @app.get('/api/sessions/{session_id}')
    def session(session_id:str):
        with app.state.store.transaction() as db:
            return app.state.store.session(db,session_id)

    @app.post('/api/sessions/{session_id}/recover')
    def recover(session_id:str):
        with app.state.store.transaction() as db:
            session=app.state.store.session(db,session_id)
        for a in session['assignments']:
            if a['terminal_status']=='running':
                app.state.store.interrupt(a['task_attempt_id'],'reload')
        with app.state.store.transaction() as db:
            return app.state.store.session(db,session_id)

    @app.post('/api/attempts/{attempt_id}/start')
    def start(attempt_id:str,event:Event):
        return app.state.store.start(attempt_id,event)

    @app.post('/api/attempts/{attempt_id}/events')
    def batch(attempt_id:str,batch:Batch):
        return app.state.store.batch(attempt_id,batch.events)

    @app.post('/api/attempts/{attempt_id}/end')
    def end(attempt_id:str,event:Event):
        return app.state.store.end(attempt_id,event,app.state.timeout_ms)

    @app.post('/api/attempts/{attempt_id}/interrupt')
    def interrupt(attempt_id:str,payload:Interrupt):
        return app.state.store.interrupt(attempt_id,payload.reason)

    @app.post('/api/attempts/{attempt_id}/rating')
    def rating(attempt_id:str,payload:Rating):
        return app.state.store.rate(attempt_id,payload.difficulty_rating_1_5)

    @app.post('/api/export')
    def export():
        return write_exports(app.state.store,app.state.export_path)

    @app.get('/api/export.zip')
    def download():
        return Response(zipped_exports(app.state.store),media_type='application/zip',headers={'Content-Disposition':'attachment; filename="frictionmap-export.zip"'})

    @app.get('/api/export/{mode}/{dataset}.csv')
    def csv_export(mode:Literal['human','synthetic'],dataset:Literal['events','attempts','ratings','task_features','labeled_training']):
        files,_=build_exports(app.state.store)
        name=f'{mode}/{dataset}.csv'
        if name not in files:
            raise HTTPException(404,'No such source-specific export')
        return Response(files[name],media_type='text/csv',headers={'Content-Disposition':f'attachment; filename="{dataset}.csv"'})

    return app

app=create_app()
