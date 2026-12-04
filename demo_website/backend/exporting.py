"""Snapshot exports with separate study modes and a human-only labeled view."""
import argparse
from collections import defaultdict
import io
import json
from pathlib import Path
import zipfile
import pandas as pd

from .contracts import Event,SCHEMA_VERSION,CAPTURE_VERSION,FEATURE_VERSION,PROJECT
from .features import PREDICTORS,extract_features
from .store import Store

METADATA = ['project_id','participant_id','session_id','task_attempt_id','task_id','task_family','variant_id','task_order',
            'study_mode','study_phase','protocol_version','consent_policy_version','instrument_version','scenario_id','schema_version','capture_config_version','feature_version','terminal_status','capture_valid','capture_issues','event_count']
FEATURE_COLUMNS = [*METADATA,*PREDICTORS,'difficulty_rating_1_5','difficulty_binary','difficulty_rating_1_7']
EVENT_COLUMNS = list(Event.model_fields)+['study_mode','study_phase','protocol_version','consent_policy_version','instrument_version','scenario_id']
ATTEMPT_COLUMNS = ['project_id','participant_id','session_id','task_attempt_id','task_id','task_family','variant_id','task_order',
                   'study_mode','study_phase','protocol_version','consent_policy_version','instrument_version','scenario_id','terminal_status','started_at','ended_at','duration_ms','interruption_reason','capture_valid','capture_issues']
RATING_COLUMNS = ['participant_id','session_id','task_attempt_id','study_mode','study_phase','instrument_version','difficulty_rating_1_5','difficulty_binary','difficulty_rating_1_7','recorded_at']

def build_exports(store):
    participants,attempts,events,ratings = store.snapshot()
    # QA withdrawal immediately excludes every associated row from future exports.
    attempts=[a for a in attempts if not a.get('withdrawn_at')]
    valid_ids={a['task_attempt_id'] for a in attempts}
    events=[e for e in events if e['task_attempt_id'] in valid_ids]
    ratings=[r for r in ratings if r['task_attempt_id'] in valid_ids]
    people={p['participant_id']:p for p in participants}
    amap={a['task_attempt_id']:a for a in attempts}
    rmap={r['task_attempt_id']:r for r in ratings}
    grouped=defaultdict(list)
    for e in events:
        grouped[e['task_attempt_id']].append(e)
    feature_rows,attempt_rows,event_rows,rating_rows = [],[],[],[]
    for attempt in attempts:
        a=attempt.copy()
        # An open attempt has no verifiable terminal boundary at snapshot time.
        if a['terminal_status']=='running':
            a['terminal_status']='incomplete'
            a['interruption_reason']='open_at_export'
        f=extract_features(a,grouped[a['task_attempt_id']])
        rating=rmap.get(a['task_attempt_id'],{})
        metadata={k:a.get(k) for k in METADATA}
        metadata.update(project_id=PROJECT,schema_version=SCHEMA_VERSION,capture_config_version=CAPTURE_VERSION)
        feature_rows.append({**metadata,**f,'difficulty_rating_1_5':rating.get('difficulty_rating_1_5'),'difficulty_binary':rating.get('difficulty_binary'),'difficulty_rating_1_7':rating.get('difficulty_rating_1_7')})
        attempt_rows.append({**a,'project_id':PROJECT,'capture_valid':f['capture_valid'],'capture_issues':f['capture_issues']})
    for e in events:
        p=people[e['participant_id']]
        a=amap[e['task_attempt_id']]
        event_rows.append({**e,'metadata':json.dumps(e['metadata'],sort_keys=True,separators=(',',':')),'study_mode':p['study_mode'],
                           'study_phase':a['study_phase'],'protocol_version':a['protocol_version'],
                           'consent_policy_version':a['consent_policy_version'],'instrument_version':a['instrument_version'],
                           'scenario_id':p['scenario_id']})
    for r in ratings:
        a=amap[r['task_attempt_id']]
        rating_rows.append({**r,'participant_id':a['participant_id'],'session_id':a['session_id'],'study_mode':a['study_mode'],
                            'study_phase':a['study_phase'],'instrument_version':a['instrument_version']})
    frames={
        'events':pd.DataFrame(event_rows,columns=EVENT_COLUMNS),
        'attempts':pd.DataFrame(attempt_rows,columns=ATTEMPT_COLUMNS),
        'ratings':pd.DataFrame(rating_rows,columns=RATING_COLUMNS),
        'task_features':pd.DataFrame(feature_rows,columns=FEATURE_COLUMNS),
    }
    # Validate rating uniqueness before a one-to-one keyed join; labels are never feature inputs.
    rateframe=frames['ratings'][['task_attempt_id','difficulty_rating_1_5','difficulty_binary','difficulty_rating_1_7']]
    checkframe=frames['task_features'].drop(columns=['difficulty_rating_1_5','difficulty_binary','difficulty_rating_1_7']).merge(rateframe,on='task_attempt_id',how='left',validate='one_to_one')
    assert len(checkframe)==len(attempts)
    files={}
    counts={}
    for mode in ['human','synthetic']:
        counts[mode]={}
        for name,frame in frames.items():
            if mode=='synthetic' and name=='ratings':
                continue
            selected=frame[frame.study_mode==mode].copy()
            if name=='task_features':
                for c in PREDICTORS:
                    if c!='interaction_gap_p95_ms':
                        selected[c]=selected[c].astype('Int64')
            for c in ['difficulty_rating_1_5','difficulty_binary','difficulty_rating_1_7']:
                if c in selected:
                    selected[c]=selected[c].astype('Int64')
            files[f'{mode}/{name}.csv']=selected.to_csv(index=False)
            counts[mode][name]=len(selected)
    human=frames['task_features']
    # No QA or legacy record is confirmed genuine by a human-mode flag.
    labeled=human.iloc[0:0].copy()
    for c in ['difficulty_rating_1_5','difficulty_binary','difficulty_rating_1_7']:
        labeled[c]=labeled[c].astype('Int64')
    files['human/labeled_training.csv']=labeled.to_csv(index=False)
    checks={
        'unique_event_ids':len({e['event_id'] for e in events})==len(events),
        'participant_references':all(e['participant_id'] in people for e in events),
        'attempt_references':all(e['task_attempt_id'] in amap and e['participant_id']==amap[e['task_attempt_id']]['participant_id'] and e['session_id']==amap[e['task_attempt_id']]['session_id'] for e in events),
        'unique_ratings':len(rmap)==len(ratings),
        'privacy_schema_valid':True,
        'sequence_and_timestamps':all([e['sequence_no'] for e in g]==list(range(1,len(g)+1)) and all(x['timestamp']<=y['timestamp'] for x,y in zip(g,g[1:])) for g in grouped.values()),
        'no_synthetic_labels':all(r.get('difficulty_rating_1_5') is None and r.get('difficulty_rating_1_7') is None for r in rating_rows if r['study_mode']=='synthetic'),
        'rating_mapping':all(r.get('difficulty_binary')==(None if r.get('difficulty_rating_1_5') is None else int(r['difficulty_rating_1_5']>=4)) for r in rating_rows),
        'human_training_separation':all(labeled.study_mode=='human'),
    }
    for e in events:
        try:
            Event.model_validate(e)
        except ValueError:
            checks['privacy_schema_valid']=False
    report={
        'schema_version':SCHEMA_VERSION,'export_schema_version':'step13a-export-v2','capture_config_version':CAPTURE_VERSION,'feature_version':FEATURE_VERSION,
        'integrity_passed':all(checks.values()),'checks':checks,'rows':counts,
        'human_labeled_training_rows':len(labeled),'predictor_columns':PREDICTORS,
        'capture_valid_attempts':sum(bool(f['capture_valid']) for f in feature_rows),
        'unavailable_attempts':[{'task_attempt_id':f['task_attempt_id'],'terminal_status':f['terminal_status'],'issues':f['capture_issues']} for f in feature_rows if not f['capture_valid']],
        'missing_or_skipped_rating_attempts':sum(f['difficulty_rating_1_5'] is None and f['difficulty_rating_1_7'] is None for f in feature_rows),
        'models_trained':0,
    }
    files['validation_report.json']=json.dumps(report,indent=2,allow_nan=False)
    files['feature_manifest.json']=json.dumps({'feature_version':FEATURE_VERSION,'export_schema_version':'step13a-export-v2','predictors':PREDICTORS,
        'excluded_metadata':METADATA,'label':'difficulty_binary','label_provenance':'difficulty_rating_1_5',
        'new_rating':'difficulty_rating_1_7','new_rating_instrument':'eyenalyzer-style-1-7-v1',
        'human_training_eligibility':'none; QA and legacy are unverified',
        'rules':{'burst_clicks':3,'burst_window_ms':1000,'idle_gap_ms_exclusive':5000,'scroll_bout_gap_ms_exclusive':250,'scroll_jitter_px':2},
        'unsupported':{'profile.page_backtrack_count':'not_applicable'},'invalid_stream_policy':'all predictors unavailable'},indent=2)
    return files,report

def write_exports(store,output):
    files,report=build_exports(store)
    output=Path(output)
    for name,content in files.items():
        path=output/name
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(content,encoding='utf-8',newline='')
    return report

def zipped_exports(store):
    files,_=build_exports(store)
    buffer=io.BytesIO()
    with zipfile.ZipFile(buffer,'w',zipfile.ZIP_DEFLATED) as archive:
        for name,content in files.items():
            archive.writestr(name,content)
    return buffer.getvalue()

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    base=Path(__file__).resolve().parents[1]
    p.add_argument('--db',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    args=p.parse_args()
    output=args.output.resolve()
    root=base.parent.resolve()
    allowed=[root/'private_study',base/'private_study',base/'test-results',base/'exports']
    if output.is_relative_to(root) and not any(output.is_relative_to(p) for p in allowed):
        p.error('Output inside the repository must be under an ignored private study or test export directory')
    store=Store(args.db,read_only=True)
    try:
        output.mkdir(parents=True,exist_ok=False)
    except FileExistsError:
        p.error('Output already exists; choose a new private directory to prevent overwriting')
    report=write_exports(store,output)
    print(json.dumps(report,indent=2))
