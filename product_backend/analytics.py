"""Durable, synchronous product attempt processing; never trains a model."""
import hashlib
import json
import time
from fastapi import APIRouter,HTTPException,Request
from .projects import owned_project
from .security import current_developer
from .product_features import extract_product_features,VERSION as FEATURE_VERSION
from .product_prediction import predict_product
from .product_detection import detect_product
from .product_recommendations import recommend_product
from .telemetry_contract import validate_event
from demo_website.backend.features import PREDICTORS
from .storage import upsert_analytics,savepoint,DatabaseUnavailable

router=APIRouter(prefix='/api/v1/projects',tags=['owned attempt analytics'])
SCHEMA='product-attempt-analytics-1.0'


def persist_unavailable(db,attempt,status):
    """Persist a non-predictive reason without claiming a timed-out capture was evaluated."""
    valid=False if status in ('incomplete','invalid') else None
    capture={'feature_version':FEATURE_VERSION,'capture_valid':valid,'capture_issues':[status],
             'features':{key:None for key in PREDICTORS},'availability':{key:'capture_unavailable' for key in PREDICTORS}}
    result={'schema_version':SCHEMA,'processing_status':'unavailable','reason':status,'capture':capture,
            'prediction':predict_product(capture['features'],False,status),
            'detection':{'status':'insufficient_evidence','findings':[]},
            'recommendations':{'status':'insufficient_evidence','recommendations':[]},
            'provenance':{'project_id':attempt['project_id'],'session_id':attempt['visitor_session_id'],
                'attempt_id':attempt['id'],'task_id':attempt['task_id'],
                'instrumentation_version':attempt['instrumentation_version'],'feature_version':FEATURE_VERSION}}
    upsert_analytics(db,
        (attempt['id'],SCHEMA,json.dumps(result,sort_keys=True,separators=(',',':'),allow_nan=False),int(time.time())))


def process_attempt(database,attempt_id,*,retry_model_failure=False):
    """Serialize processing with withdrawal; commit evidence and state atomically.

    A process crash rolls its transaction back to the previously committed
    pending/failed state. A retry never rewrites a completed result.
    """
    with database.transaction() as db:
        attempt=db.execute('''SELECT a.*,v.revoked_at FROM task_attempts a
            JOIN visitor_sessions v ON v.id=a.visitor_session_id WHERE a.id=?''',(attempt_id,)).fetchone()
        if not attempt or attempt['revoked_at'] is not None: return 'excluded'
        allowed=('pending','failed','processing','partial') if retry_model_failure else ('pending','failed','processing')
        if attempt['processing_status'] not in allowed:
            return attempt['processing_status']
        if attempt['processing_status']=='partial':
            existing=db.execute('SELECT result_json FROM attempt_analytics WHERE attempt_id=?',(attempt_id,)).fetchone()
            if not existing or json.loads(existing['result_json']).get('prediction',{}).get('reason')!='trusted_model_or_inference_unavailable':
                return 'partial'
        db.execute("UPDATE task_attempts SET processing_status='processing' WHERE id=?",(attempt_id,))
        try:
            with savepoint(db):
                configrow=db.execute('SELECT config_json FROM instrumentation WHERE project_id=? AND version=?',
                    (attempt['project_id'],attempt['instrumentation_version'])).fetchone()
                if not configrow: raise ValueError('Missing instrumentation')
                config=json.loads(configrow['config_json']);task=next(x for x in config['tasks'] if x['task_id']==attempt['task_id'])
                records=db.execute('SELECT * FROM interaction_events WHERE attempt_id=? ORDER BY sequence_no',(attempt_id,)).fetchall()
                events=[]
                for row in records:
                    if row['project_id']!=attempt['project_id'] or row['visitor_session_id']!=attempt['visitor_session_id']:
                        raise ValueError('Event scope mismatch')
                    if hashlib.sha256(row['event_json'].encode()).hexdigest()!=row['payload_hash']: raise ValueError('Event hash mismatch')
                    event=validate_event(json.loads(row['event_json']))
                    if (event['event_id']!=row['event_id'] or event['sequence_no']!=row['sequence_no'] or
                        event['elapsed_ms']!=row['elapsed_ms'] or event['event_type']!=row['event_type']):
                        raise ValueError('Event record mismatch')
                    events.append(event)
                caps=task['event_types'];fields=task.get('fields',[]);steps=task.get('ordered_steps',[])
                features=extract_product_features(events,caps,fields,steps)
                if events and events[-1]['event_type']=='task_end' and events[-1]['outcome']!=attempt['status']:
                    features['capture_valid']=False;features['capture_issues'].append('outcome_mismatch')
                    features['features']={key:None for key in features['features']}
                    features['availability']={key:'invalid_capture' for key in features['features']}
                prediction=predict_product(features['features'],features['capture_valid'],attempt['status'])
                detection=detect_product(attempt_id,events,caps,fields,steps,attempt['status'],features['capture_valid'])
                recommendations=recommend_product(detection,attempt_id=attempt_id,task=task,events=events,
                    terminal_status=attempt['status'],withdrawal_state='active')
                if not features['capture_valid']:
                    status='unavailable'
                elif recommendations['status'] in ('invalid_input','insufficient_evidence','excluded'):
                    raise ValueError('Recommendation validation failed')
                elif not prediction['available'] or any(v is None for v in features['features'].values()):
                    status='partial'
                else: status='completed'
                result={'schema_version':SCHEMA,'processing_status':status,'capture':features,'prediction':prediction,
                        'detection':detection,'recommendations':recommendations,
                        'provenance':{'project_id':attempt['project_id'],'session_id':attempt['visitor_session_id'],
                            'attempt_id':attempt_id,'task_id':attempt['task_id'],
                            'instrumentation_version':attempt['instrumentation_version'],'feature_version':FEATURE_VERSION}}
                upsert_analytics(db,
                    (attempt_id,SCHEMA,json.dumps(result,sort_keys=True,separators=(',',':'),allow_nan=False),int(time.time())))
                db.execute('UPDATE task_attempts SET processing_status=? WHERE id=?',(status,attempt_id))
                return status
        except DatabaseUnavailable:
            raise
        except Exception:
            # Keep internal errors and source data out of responses and logs.
            failure={'schema_version':SCHEMA,'processing_status':'failed','reason':'analytics_processing_failed'}
            upsert_analytics(db,
                (attempt_id,SCHEMA,json.dumps(failure,separators=(',',':')),int(time.time())))
            db.execute("UPDATE task_attempts SET processing_status='failed' WHERE id=?",(attempt_id,))
            return 'failed'


def _owned_attempt(db,project_id,attempt_id,developer_id):
    owned_project(db,project_id,developer_id)
    row=db.execute('''SELECT a.id,a.status,a.processing_status FROM task_attempts a
        JOIN visitor_sessions v ON v.id=a.visitor_session_id
        WHERE a.id=? AND a.project_id=? AND v.revoked_at IS NULL''',(attempt_id,project_id)).fetchone()
    if not row: raise HTTPException(404,'Attempt not found')
    return row


@router.get('/{project_id}/attempts/{attempt_id}/analytics')
def read_analytics(project_id:str,attempt_id:str,request:Request):
    user=current_developer(request)
    with request.app.state.db.connect() as db:
        row=_owned_attempt(db,project_id,attempt_id,user['id'])
        result=db.execute('SELECT result_json FROM attempt_analytics WHERE attempt_id=?',(attempt_id,)).fetchone()
        return {'attempt_id':attempt_id,'status':row['status'],'processing_status':row['processing_status'],
                'analytics':json.loads(result['result_json']) if result else None}


@router.post('/{project_id}/attempts/{attempt_id}/analytics/retry')
def retry_analytics(project_id:str,attempt_id:str,request:Request):
    user=current_developer(request,csrf=True)
    with request.app.state.db.connect() as db:
        row=_owned_attempt(db,project_id,attempt_id,user['id'])
        retry_model=False
        if row['processing_status']=='partial':
            result=db.execute('SELECT result_json FROM attempt_analytics WHERE attempt_id=?',(attempt_id,)).fetchone()
            retry_model=bool(result and json.loads(result['result_json']).get('prediction',{}).get('reason')=='trusted_model_or_inference_unavailable')
        if row['processing_status'] not in ('pending','processing','failed') and not retry_model:
            raise HTTPException(409,'Attempt is not eligible for retry')
    status=process_attempt(request.app.state.db,attempt_id,retry_model_failure=retry_model)
    if status=='excluded': raise HTTPException(404,'Attempt not found')
    return {'attempt_id':attempt_id,'processing_status':status}
