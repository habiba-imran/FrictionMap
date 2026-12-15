"""Profile recorded fictional fixtures without writing to the database."""
import json, resource, sqlite3, time
from product_backend.product_features import extract_product_features
from product_backend.product_prediction import _verified_pipeline, predict_product
from product_backend.product_detection import detect_product
from product_backend.product_recommendations import recommend_product
from product_backend.telemetry_contract import validate_event

def measure(fn):
    start=time.perf_counter();value=fn()
    return value,round((time.perf_counter()-start)*1000,1),round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,1)

_,load_ms,load_peak=measure(_verified_pipeline)
conn=sqlite3.connect('file:/probe/product.sqlite?mode=ro',uri=True);conn.row_factory=sqlite3.Row
result=[]
for kind in ('normal','missing'):
    a=conn.execute("SELECT a.* FROM task_attempts a JOIN visitor_sessions v ON v.id=a.visitor_session_id WHERE a.task_id=? AND a.status='completed' AND v.revoked_at IS NULL LIMIT 1",(kind,)).fetchone()
    if a is None: raise RuntimeError('Required disposable fixture unavailable')
    config=json.loads(conn.execute('SELECT config_json FROM instrumentation WHERE project_id=? AND version=?',(a['project_id'],a['instrumentation_version'])).fetchone()[0])
    task=next(x for x in config['tasks'] if x['task_id']==kind)
    rows=conn.execute('SELECT event_json FROM interaction_events WHERE attempt_id=? ORDER BY sequence_no',(a['id'],)).fetchall()
    events=[validate_event(json.loads(row[0])) for row in rows]
    caps=task['event_types'];fields=task.get('fields',[]);steps=task.get('ordered_steps',[])
    features,f_ms,f_mem=measure(lambda:extract_product_features(events,caps,fields,steps))
    prediction,p_ms,p_mem=measure(lambda:predict_product(features['features'],features['capture_valid'],a['status']))
    detection,d_ms,d_mem=measure(lambda:detect_product(a['id'],events,caps,fields,steps,a['status'],features['capture_valid']))
    rec,r_ms,r_mem=measure(lambda:recommend_product(detection,attempt_id=a['id'],task=task,events=events,terminal_status=a['status'],withdrawal_state='active'))
    saved=json.loads(conn.execute('SELECT result_json FROM attempt_analytics WHERE attempt_id=?',(a['id'],)).fetchone()[0])
    assert saved['prediction']==prediction and saved['capture']==features and saved['detection']==detection and saved['recommendations']==rec
    result.append({'fixture':kind,'events':len(events),'feature_ms':f_ms,'prediction_ms':p_ms,'detection_ms':d_ms,'recommendation_ms':r_ms,'peak_mib_after_each':[f_mem,p_mem,d_mem,r_mem],'prediction_available':prediction['available'],'findings':len(detection['findings']),'recommendations':len(rec['recommendations'])})
print(json.dumps({'model_load_ms':load_ms,'model_load_process_peak_mib':load_peak,'fixtures':result,'parity':'PASS'}))
