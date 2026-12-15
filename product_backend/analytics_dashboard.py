"""Owner-only, bounded project analytics from a consistent SQLite read snapshot."""
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
import json
from typing import Generic, Literal, TypeVar
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict
from .projects import owned_project
from .security import current_developer
from . import analytics_aggregation as agg

router=APIRouter(prefix='/api/v1/projects/{project_id}',tags=['project analytics'])
MAX_ROWS=5000
TERMINAL=Literal['active','completed','failed','abandoned','timed_out','incomplete','invalid']
PROCESSING=Literal['not_ready','pending','processing','completed','partial','unavailable','failed']
LEVEL=Literal['Low','Moderate','High']
RULE=Literal['R01','R02','R03','R04','R05','R08']
CATEGORY=Literal['REC01','REC02','REC03','REC04','REC05']


class Cohort:
    def __init__(self,start:datetime|None=None,end:datetime|None=None,
                 task_id:str|None=Query(None,min_length=1,max_length=64),
                 instrumentation_version:int|None=Query(None,ge=1),
                 terminal_status:TERMINAL|None=None,processing_status:PROCESSING|None=None,
                 capture_valid:bool|None=None,prediction_available:bool|None=None,
                 difficulty_level:LEVEL|None=None):
        now=datetime.now(timezone.utc)
        if start and start.tzinfo is None or end and end.tzinfo is None:
            raise HTTPException(422,'Date values require a timezone')
        self.end=(end or now).astimezone(timezone.utc)
        self.start=(start or self.end-timedelta(days=30)).astimezone(timezone.utc)
        if self.start>=self.end or self.end-self.start>timedelta(days=366):
            raise HTTPException(422,'Date range must be positive and at most 366 days')
        self.task_id=task_id;self.version=instrumentation_version;self.terminal=terminal_status
        self.processing=processing_status;self.valid=capture_valid;self.prediction=prediction_available;self.level=difficulty_level

    def info(self):
        return {'start':self.start.isoformat(),'end':self.end.isoformat(),
                'timestamp':'attempt.created_at; start inclusive, end exclusive',
                'session_timestamp':'visitor_sessions.consented_at', 'timezone':'UTC'}


T=TypeVar('T')


class Record(BaseModel):
    model_config=ConfigDict(extra='allow')


class OverviewData(Record):
    sessions_created_in_range:int
    sessions_represented_by_attempts:int
    attempts:int
    terminal_states:dict[str,int]
    processing_states:dict[str,int]
    completion:dict
    prediction_available:int
    prediction_unavailable:int
    recommendation_groups:int


class DifficultyData(Record):
    available:int
    unavailable:int
    cohort_attempts:int
    coverage:float|None
    mean_raw:float|None
    mean_bounded:float|None
    categories:dict
    outside_training_range:int
    by_task:list[dict]


class TrendsData(Record):
    bucket:Literal['day','week']
    buckets:list[dict]


class IntegrationData(Record):
    project_created:bool
    project_status:str
    instrumentation_configured:bool
    ready_for_integration:bool
    retained_attempts_in_cohort:int
    retained_analytics_in_cohort:int
    browser_sdk_installed:str
    domain_ownership_verified:bool


class AttemptItem(Record):
    attempt_id:str
    session_id:str
    task_id:str
    instrumentation_version:int
    status:str
    processing_status:str
    capture_valid:bool|None
    prediction_available:bool
    difficulty_level:LEVEL|None
    finding_count:int
    recommendation_count:int


class TaskItem(Record):
    task_id:str
    instrumentation_version:int
    capabilities:list[str]
    overview:dict
    difficulty:dict


class ElementItem(Record):
    task_id:str
    instrumentation_version:int
    element_id:str
    findings:list[dict]
    limitation:str


class FindingItem(Record):
    task_id:str
    instrumentation_version:int
    rule_id:str
    element_id:str|None
    severity:LEVEL
    finding_count:int
    affected_attempts:int
    eligible_attempts:int
    attempt_proportion:float|None


class RecommendationItem(Record):
    aggregate_id:str
    task_id:str
    instrumentation_version:int
    template_id:str
    element_id:str|None
    affected_attempts:int
    eligible_attempts:int
    partial_evidence_affected_attempts:int
    partial_evidence_eligible_attempts:int
    priority:dict
    limitation:str


class Envelope(BaseModel,Generic[T]):
    schema_version:Literal['product-project-analytics-1.0']='product-project-analytics-1.0'
    cohort:dict
    data:T


class Page(BaseModel,Generic[T]):
    schema_version:Literal['product-project-analytics-1.0']='product-project-analytics-1.0'
    cohort:dict
    items:list[T]
    total:int
    limit:int
    offset:int


def snapshot(request,project_id,cohort):
    user=current_developer(request)
    common={'start','end','task_id','instrumentation_version','terminal_status','processing_status',
            'capture_valid','prediction_available','difficulty_level'}
    path=request.url.path.rsplit('/',1)[-1]
    extras={'trends':{'bucket'},'tasks':{'limit','offset'},'elements':{'element_id','limit','offset'},
            'attempts':{'sort','limit','offset'},'findings':{'rule','severity','element_id','limit','offset'},
            'recommendations':{'category','rule','severity','priority','element_id','sort','limit','offset'}}
    if set(request.query_params)-common-extras.get(path,set()):
        raise HTTPException(422,'Unsupported analytics filter')
    with request.app.state.db.connect() as db:
        db.execute('BEGIN')
        try:
            project=owned_project(db,project_id,user['id'])
            if db.execute('PRAGMA user_version').fetchone()[0]!=2:
                raise HTTPException(503,'Product analytics requires schema 2')
            start=cohort.start.timestamp();end=cohort.end.timestamp()
            rows=db.execute('''SELECT a.id,a.visitor_session_id,a.task_id,a.instrumentation_version,a.status,
                a.created_at,a.finalized_at,a.processing_status,x.result_json,
                EXISTS(SELECT 1 FROM interaction_events e WHERE e.attempt_id=a.id) AS has_events FROM task_attempts a
                JOIN visitor_sessions v ON v.id=a.visitor_session_id AND v.project_id=a.project_id
                LEFT JOIN attempt_analytics x ON x.attempt_id=a.id
                WHERE a.project_id=? AND v.revoked_at IS NULL AND a.created_at>=? AND a.created_at<?
                ORDER BY a.created_at DESC,a.id ASC LIMIT ?''',(project_id,start,end,MAX_ROWS+1)).fetchall()
            if len(rows)>MAX_ROWS: raise HTTPException(422,'Cohort exceeds 5000 attempts; narrow the date range')
            sessions=db.execute('''SELECT COUNT(*) FROM visitor_sessions WHERE project_id=? AND revoked_at IS NULL
                AND consented_at>=? AND consented_at<?''',(project_id,start,end)).fetchone()[0]
            configs={r['version']:json.loads(r['config_json']) for r in db.execute(
                'SELECT version,config_json FROM instrumentation WHERE project_id=?',(project_id,))}
            output=[]
            for row in rows:
                item=dict(row);item['analytics']=json.loads(item.pop('result_json') or 'null')
                p=agg.prediction(item);valid=agg.capture(item).get('capture_valid')
                if cohort.task_id is not None and item['task_id']!=cohort.task_id:continue
                if cohort.version is not None and item['instrumentation_version']!=cohort.version:continue
                if cohort.terminal is not None and item['status']!=cohort.terminal:continue
                if cohort.processing is not None and item['processing_status']!=cohort.processing:continue
                if cohort.valid is not None and valid is not cohort.valid:continue
                if cohort.prediction is not None and (p.get('available') is True)!=cohort.prediction:continue
                if cohort.level is not None and p.get('interpretation',{}).get('difficulty_level')!=cohort.level:continue
                output.append(item)
            return dict(project),output,sessions,configs
        finally:
            db.execute('ROLLBACK')


def wrap(cohort,data): return {'cohort':cohort.info(),'data':data}
def page(cohort,items,limit,offset):
    return {'cohort':cohort.info(),'items':items[offset:offset+limit],'total':len(items),'limit':limit,'offset':offset}


@router.get('/analytics/overview',response_model=Envelope[OverviewData])
def overview(project_id:str,request:Request,cohort:Cohort=Depends()):
    _,rows,sessions,_=snapshot(request,project_id,cohort)
    data=agg.overview(rows,sessions);data['recommendation_groups']=len(agg.recommendation_groups(rows,project_id))
    return wrap(cohort,data)


@router.get('/analytics/difficulty',response_model=Envelope[DifficultyData])
def difficulty(project_id:str,request:Request,cohort:Cohort=Depends()):
    _,rows,_,_=snapshot(request,project_id,cohort)
    data=agg.difficulty(rows)
    groups=defaultdict(list)
    for row in rows: groups[(row['task_id'],row['instrumentation_version'])].append(row)
    data['by_task']=[{'task_id':k[0],'instrumentation_version':k[1],**agg.difficulty(v)} for k,v in sorted(groups.items())]
    return wrap(cohort,data)


@router.get('/analytics/trends',response_model=Envelope[TrendsData])
def trends(project_id:str,request:Request,cohort:Cohort=Depends(),bucket:Literal['day','week']='day'):
    _,rows,_,_=snapshot(request,project_id,cohort)
    first=cohort.start.replace(hour=0,minute=0,second=0,microsecond=0)
    if bucket=='week': first-=timedelta(days=first.weekday())
    step=timedelta(days=1 if bucket=='day' else 7);data=[];cursor=first
    while cursor<cohort.end:
        subset=[r for r in rows if cursor.timestamp()<=r['created_at']<(cursor+step).timestamp()]
        d=agg.difficulty(subset)
        data.append({'bucket_start':cursor.isoformat(),'attempts':len(subset),
                     'completed':sum(r['status']=='completed' for r in subset),
                     'prediction_available':d['available'],'mean_raw':d['mean_raw'],
                     'affected_attempts':sum(bool(agg.detector(r).get('findings')) for r in subset)})
        cursor+=step
    return wrap(cohort,{'bucket':bucket,'buckets':data})


@router.get('/analytics/tasks',response_model=Page[TaskItem])
def tasks(project_id:str,request:Request,cohort:Cohort=Depends(),limit:int=Query(50,ge=1,le=100),offset:int=Query(0,ge=0,le=5000)):
    _,rows,_,configs=snapshot(request,project_id,cohort);groups=defaultdict(list)
    for row in rows:groups[(row['task_id'],row['instrumentation_version'])].append(row)
    items=[]
    for (task,version),group in sorted(groups.items()):
        config=next((t for t in configs.get(version,{}).get('tasks',[]) if t['task_id']==task),{})
        items.append({'task_id':task,'instrumentation_version':version,'capabilities':config.get('event_types',[]),
                      'overview':agg.overview(group,0),'difficulty':agg.difficulty(group),
                      'recommendation_groups':len(agg.recommendation_groups(group,project_id))})
        items[-1]['overview'].pop('sessions_created_in_range')
    return page(cohort,items,limit,offset)


@router.get('/analytics/elements',response_model=Page[ElementItem])
def elements(project_id:str,request:Request,cohort:Cohort=Depends(),element_id:str|None=Query(None,max_length=64),
             limit:int=Query(50,ge=1,le=100),offset:int=Query(0,ge=0,le=5000)):
    _,rows,_,configs=snapshot(request,project_id,cohort);groups=defaultdict(list)
    for f in agg.finding_groups(rows):
        if f['element_id'] is not None and (element_id is None or f['element_id']==element_id):
            groups[(f['task_id'],f['instrumentation_version'],f['element_id'])].append(f)
    items=[]
    for k,v in sorted(groups.items()):
        task,version,element=k
        relevant=[r for r in rows if r['task_id']==task and r['instrumentation_version']==version]
        affected={r['id'] for r in relevant if any(f.get('element_key')==element for f in agg.detector(r).get('findings',[]))}
        sessions={r['visitor_session_id'] for r in relevant if r['id'] in affected}
        config=next((t for t in configs.get(version,{}).get('tasks',[]) if t['task_id']==task),{})
        categories=sorted({rec['template_id'] for r in relevant for rec in agg.recommendations(r).get('recommendations',[])
                           if rec.get('element_key')==element})
        items.append({'task_id':task,'instrumentation_version':version,'element_id':element,'findings':v,
                      'affected_attempts':len(affected),'affected_sessions':len(sessions),
                      'recommendation_categories':categories,'capabilities':config.get('event_types',[]),
                      'limitation':agg.LIMITATION})
    return page(cohort,items,limit,offset)


@router.get('/attempts',response_model=Page[AttemptItem])
def attempts(project_id:str,request:Request,cohort:Cohort=Depends(),sort:Literal['newest','oldest']='newest',limit:int=Query(50,ge=1,le=100),offset:int=Query(0,ge=0,le=5000)):
    _,rows,_,_=snapshot(request,project_id,cohort);items=[]
    if sort=='oldest': rows.sort(key=lambda r:(r['created_at'],r['id']))
    for r in rows:
        p=agg.prediction(r);d=agg.detector(r);recs=agg.recommendations(r)
        items.append({'attempt_id':r['id'],'session_id':r['visitor_session_id'],'task_id':r['task_id'],
                      'instrumentation_version':r['instrumentation_version'],'started_at':r['created_at'],
                      'finalized_at':r['finalized_at'],'status':r['status'],'processing_status':r['processing_status'],
                      'capture_valid':agg.capture(r).get('capture_valid'),'prediction_available':p.get('available') is True,
                      'difficulty_level':p.get('interpretation',{}).get('difficulty_level'),
                      'finding_count':len(d.get('findings',[])),'recommendation_count':len(recs.get('recommendations',[]))})
    return page(cohort,items,limit,offset)


@router.get('/findings',response_model=Page[FindingItem])
def findings(project_id:str,request:Request,cohort:Cohort=Depends(),rule:RULE|None=None,severity:LEVEL|None=None,
             element_id:str|None=Query(None,max_length=64),limit:int=Query(50,ge=1,le=100),offset:int=Query(0,ge=0,le=5000)):
    _,rows,_,_=snapshot(request,project_id,cohort)
    items=[g for g in agg.finding_groups(rows) if (rule is None or g['rule_id']==rule) and
           (severity is None or g['severity']==severity) and (element_id is None or g['element_id']==element_id)]
    return page(cohort,items,limit,offset)


@router.get('/recommendations',response_model=Page[RecommendationItem])
def recommendations(project_id:str,request:Request,cohort:Cohort=Depends(),category:CATEGORY|None=None,rule:RULE|None=None,
                    severity:LEVEL|None=None,priority:LEVEL|None=None,element_id:str|None=Query(None,max_length=64),
                    sort:Literal['identity','priority','recurrence']='identity',limit:int=Query(50,ge=1,le=100),offset:int=Query(0,ge=0,le=5000)):
    _,rows,_,_=snapshot(request,project_id,cohort)
    items=[g for g in agg.recommendation_groups(rows,project_id) if (category is None or g['template_id']==category) and
           (rule is None or rule in g['supporting_rule_ids']) and (severity is None or g['source_severity']==severity) and
           (priority is None or g['priority']['level']==priority) and (element_id is None or g['element_id']==element_id)]
    if sort=='priority': items.sort(key=lambda x:(-agg.SEVERITIES[x['priority']['level']],x['aggregate_id']))
    if sort=='recurrence': items.sort(key=lambda x:(-x['priority']['recurrence'],x['aggregate_id']))
    return page(cohort,items,limit,offset)


@router.get('/integration-status',response_model=Envelope[IntegrationData])
def integration_status(project_id:str,request:Request,cohort:Cohort=Depends()):
    project,rows,_,configs=snapshot(request,project_id,cohort)
    configured=bool(configs and configs[max(configs)].get('tasks'))
    data={'project_created':True,'project_status':project['status'],'instrumentation_configured':configured,
          'ready_for_integration':project['status']=='active' and configured,
          'retained_attempts_in_cohort':len(rows),'retained_analytics_in_cohort':sum(bool(agg.result(r)) for r in rows),
          'retained_telemetry_attempts_in_cohort':sum(bool(r['has_events']) for r in rows),
          'telemetry_status':'retained_telemetry_available' if any(r['has_events'] for r in rows) else 'no_retained_telemetry_observed',
          'browser_sdk_installed':'unknown','domain_ownership_verified':False,
          'note':'Absence of retained telemetry does not establish that telemetry never existed.'}
    return wrap(cohort,data)
