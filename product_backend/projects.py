"""Project service and owned project routes; all SQL uses bound parameters."""
import json
import time
from uuid import uuid4
from fastapi import APIRouter,HTTPException,Request
from .config import website_url
from .schemas import (Instrumentation,InstrumentationView,OriginsUpdate,OriginsView,
                      ProjectCreate,ProjectList,ProjectUpdate,ProjectView,SDKView)
from .security import current_developer,issue_token
from .sdk_delivery import sdk_status

router=APIRouter(prefix='/api/v1/projects',tags=['owned projects'])


def owned_project(db,project_id,developer_id):
    """Reusable server-side authorization for future private analytics routes."""
    row=db.execute('SELECT * FROM projects WHERE id=? AND developer_id=?',(project_id,developer_id)).fetchone()
    if not row: raise HTTPException(404,'Project not found')
    return row


def public_project(row):
    return {k:row[k] for k in ('id','public_id','name','website_url','status','created_at','updated_at')}


def require_active(row):
    if row['status']!='active': raise HTTPException(409,'Project is archived')


@router.post('',status_code=201,response_model=ProjectView)
def create(payload:ProjectCreate,request:Request):
    user=current_developer(request,csrf=True);now=int(time.time());pid=str(uuid4());public='fm_pub_'+issue_token()
    with request.app.state.db.transaction() as db:
        if db.execute('SELECT COUNT(*) FROM projects WHERE developer_id=?',(user['id'],)).fetchone()[0]>=request.app.state.settings.max_projects:
            raise HTTPException(429,'Project limit reached')
        db.execute('INSERT INTO projects VALUES (?,?,?,?,?,?,?,?)',(pid,user['id'],public,payload.name,payload.website_url,'active',now,now))
        db.execute('INSERT INTO origins VALUES (?,?,1)',(pid,website_url(payload.website_url)[1]))
        db.execute('INSERT INTO instrumentation VALUES (?,?,?,?)',(pid,1,'{"tasks":[]}',now))
        row=owned_project(db,pid,user['id'])
    return public_project(row)


@router.get('',response_model=ProjectList)
def list_projects(request:Request):
    user=current_developer(request)
    with request.app.state.db.connect() as db:
        rows=db.execute('SELECT * FROM projects WHERE developer_id=? ORDER BY created_at,id',(user['id'],)).fetchall()
    return {'projects':[public_project(r) for r in rows]}


@router.get('/{project_id}',response_model=ProjectView)
def details(project_id:str,request:Request):
    user=current_developer(request)
    with request.app.state.db.connect() as db: return public_project(owned_project(db,project_id,user['id']))


@router.patch('/{project_id}',response_model=ProjectView)
def update(project_id:str,payload:ProjectUpdate,request:Request):
    user=current_developer(request,csrf=True)
    with request.app.state.db.transaction() as db:
        row=owned_project(db,project_id,user['id']);changes=payload.model_dump(exclude_unset=True)
        name=changes.get('name',row['name']);url=changes.get('website_url',row['website_url']);status=changes.get('status',row['status'])
        db.execute('UPDATE projects SET name=?,website_url=?,status=?,updated_at=? WHERE id=?',(name,url,status,int(time.time()),project_id))
        return public_project(owned_project(db,project_id,user['id']))


@router.post('/{project_id}/archive',response_model=ProjectView)
def archive(project_id:str,request:Request):
    user=current_developer(request,csrf=True)
    with request.app.state.db.transaction() as db:
        owned_project(db,project_id,user['id'])
        db.execute("UPDATE projects SET status='archived',updated_at=? WHERE id=?",(int(time.time()),project_id))
        return public_project(owned_project(db,project_id,user['id']))


@router.get('/{project_id}/origins',response_model=OriginsView)
def list_origins(project_id:str,request:Request):
    user=current_developer(request)
    with request.app.state.db.connect() as db:
        owned_project(db,project_id,user['id'])
        rows=db.execute('SELECT origin FROM origins WHERE project_id=? AND active=1 ORDER BY origin',(project_id,)).fetchall()
    return {'origins':[r['origin'] for r in rows]}


@router.put('/{project_id}/origins',response_model=OriginsView)
def replace_origins(project_id:str,payload:OriginsUpdate,request:Request):
    user=current_developer(request,csrf=True)
    with request.app.state.db.transaction() as db:
        require_active(owned_project(db,project_id,user['id']))
        db.execute('UPDATE origins SET active=0 WHERE project_id=?',(project_id,))
        db.executemany('INSERT INTO origins VALUES (?,?,1) ON CONFLICT(project_id,origin) DO UPDATE SET active=1',[(project_id,x) for x in payload.origins])
        db.execute('UPDATE projects SET updated_at=? WHERE id=?',(int(time.time()),project_id))
    return {'origins':payload.origins}


def get_config(db,project_id,version=None):
    if version is None:
        row=db.execute('SELECT version,config_json FROM instrumentation WHERE project_id=? ORDER BY version DESC LIMIT 1',(project_id,)).fetchone()
    else:
        row=db.execute('SELECT version,config_json FROM instrumentation WHERE project_id=? AND version=?',(project_id,version)).fetchone()
    if not row: raise HTTPException(404,'Configuration not found')
    return {'version':row['version'],**json.loads(row['config_json'])}


@router.get('/{project_id}/instrumentation',response_model=InstrumentationView,response_model_exclude_unset=True)
def read_instrumentation(project_id:str,request:Request,version:int|None=None):
    user=current_developer(request)
    with request.app.state.db.connect() as db:
        owned_project(db,project_id,user['id']);return get_config(db,project_id,version)


@router.put('/{project_id}/instrumentation',response_model=InstrumentationView,response_model_exclude_unset=True)
def update_instrumentation(project_id:str,payload:Instrumentation,request:Request):
    user=current_developer(request,csrf=True)
    with request.app.state.db.transaction() as db:
        require_active(owned_project(db,project_id,user['id']))
        version=get_config(db,project_id)['version']+1
        db.execute('INSERT INTO instrumentation VALUES (?,?,?,?)',(project_id,version,json.dumps(payload.model_dump(exclude_unset=True),sort_keys=True,separators=(',',':')),int(time.time())))
        db.execute('UPDATE projects SET updated_at=? WHERE id=?',(int(time.time()),project_id))
        return get_config(db,project_id,version)


@router.get('/{project_id}/sdk-config',response_model=SDKView,response_model_exclude_unset=True)
def sdk_config(project_id:str,request:Request):
    user=current_developer(request)
    with request.app.state.db.connect() as db:
        project=owned_project(db,project_id,user['id']);config=get_config(db,project_id)
        origins=[r['origin'] for r in db.execute('SELECT origin FROM origins WHERE project_id=? AND active=1 ORDER BY origin',(project_id,))]
        schema_version=db.execute('PRAGMA user_version').fetchone()[0]
    return {'public_project_id':project['public_id'],'sdk_config_version':'foundation-1',
            'project_status':project['status'],'approved_origins':origins,'instrumentation':config,
            'ingestion_endpoint':'/api/v1/ingest/sessions' if schema_version==2 else None,
            'ingestion_status':'available' if schema_version==2 else 'pending','sdk_status':sdk_status(),
            'notice':'Public project identifiers do not authenticate developer or visitor access; domain ownership is not verified.'}
