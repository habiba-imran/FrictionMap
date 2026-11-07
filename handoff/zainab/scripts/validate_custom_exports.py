"""Read-only export validator. Reports only counts/field locations, never rejected values.

Example: python validate_custom_exports.py --exports ../../frictionmap/exports --output ../validation/custom_validation.json
No source CSV or prior validation file is overwritten. Exit 1 on integrity failure.
"""
from __future__ import annotations
import argparse
from collections import Counter,defaultdict
import csv
from datetime import datetime
import json
import math
from pathlib import Path
from uuid import UUID

from schema import *
from custom_oracle import replay

class Invalid(ValueError):pass
def require(condition,code):
    if not condition:raise Invalid(code)
def uuid(value):
    try:UUID(value)
    except (ValueError,TypeError,AttributeError):raise Invalid('invalid_uuid')
def integer(value,minimum=0,maximum=86400000):
    try:n=float(value)
    except (TypeError,ValueError):raise Invalid('invalid_integer')
    require(math.isfinite(n) and n.is_integer() and minimum<=n<=maximum,'invalid_integer')
    return int(n)
def number(value):
    if value=='':return None
    try:n=float(value)
    except (TypeError,ValueError):raise Invalid('invalid_number')
    require(math.isfinite(n) and n>=0,'invalid_number')
    return n
def truth(value):
    require(value in {'True','False'},'invalid_boolean')
    return value=='True'
def matches(value,expected):
    actual=number(value)
    return (actual is None if expected is None else actual is not None and math.isclose(actual,expected,rel_tol=1e-10,abs_tol=1e-8))
def read_table(path,columns):
    with path.open(encoding='utf-8-sig',newline='') as f:
        reader=csv.DictReader(f)
        require(reader.fieldnames==columns,'unexpected_columns')
        data=list(reader)
    require(all(set(r)==set(columns) and None not in r.values() for r in data),'malformed_csv_record')
    return data
def event_payload(row):
    e={k:v for k,v in row.items() if k not in {'study_mode','scenario_id'}}
    for k in ['participant_id','session_id','task_attempt_id','event_id']:uuid(e[k])
    require(e['schema_version']=='1.0' and e['sdk_version']=='0.1.0' and e['capture_config_version']=='pilot-1' and e['project_id']=='frictionmap-study','unsupported_event_version_or_project')
    e['sequence_no']=integer(e['sequence_no'],1,500000)
    e['timestamp']=integer(e['timestamp'])
    e['element_key']=e['element_key'] or None
    require(e['page_path'] in {'profile','appointment'},'unapproved_page')
    typ,key=e['event_type'],e['element_key']
    require(typ in EVENT_META and key in CONTROLS|{'task.scroll',None},'unapproved_event_or_element')
    try:m=json.loads(e['metadata'])
    except (ValueError,TypeError):raise Invalid('invalid_metadata_json')
    require(isinstance(m,dict) and set(m)==EVENT_META[typ] and all(type(v) in {str,bool,int,float} for v in m.values()),'unapproved_metadata')
    if key:require(key.startswith((e['page_path']+'.','task.')),'element_page_mismatch')
    if typ in {'click','keydown','focusin','focusout','input_change'}:require(key in CONTROLS,'unapproved_interaction_element')
    if typ in {'focusin','focusout','input_change'}:require(key in FIELDS,'unapproved_field')
    if typ=='click':require(m['button']=='primary','invalid_click_button')
    if typ=='keydown':require(type(m['repeat']) is bool,'invalid_repeat_flag')
    if typ=='scroll':
        require(key==m['container_key']=='task.scroll','unapproved_scroll_container')
        require(all(type(m[k]) in {int,float} and math.isfinite(m[k]) and 0<=m[k]<=1000000 for k in ['scroll_top','scroll_left']),'invalid_scroll_offset')
    if typ in {'task_start','task_end','visibility_change','page_step_change'}:require(key is None,'lifecycle_element_not_null')
    if typ in {'task_start','visibility_change'}:require(m.get('visibility',m.get('state')) in {'visible','hidden'},'invalid_visibility')
    if typ=='task_end':require(m['status'] in TERMINAL,'invalid_outcome')
    for k in ['submit_attempt_id','validation_cycle_id']:
        if k in m:uuid(m[k])
    if typ=='submit_result':require(m['result'] in {'success','validation_blocked','failed'},'invalid_submission_result')
    if typ=='validation_error':require(key in FIELDS and m['rule'] in RULES,'invalid_error_code')
    if typ=='page_step_change':
        a,b=m['from_step'],m['to_step']
        require(type(a) is int and type(b) is int and a in [1,2,3] and b in [1,2,3] and abs(a-b)==1 and m['direction']==('back' if b<a else 'next'),'invalid_step_transition')
    e['metadata']=m
    return e

def validate(exports,registry=None):
    exports=Path(exports)
    result={'validator_version':'handoff-validator-1.0','source':str(exports.resolve()),'integrity_passed':False,'errors':[],'warnings':[],
            'modes':{},'features_checked':PREDICTORS,'models_trained':0}
    errors=result['errors']
    def check(condition,code,**location):
        if not condition:errors.append({'code':code,**location})
        return bool(condition)
    all_ids={k:set() for k in ['event_id','task_attempt_id','participant_id','session_id']}
    registry_rows=[]
    if registry:
        try:registry_rows=read_table(Path(registry),['person_group_id','participant_id','session_id','phase','provenance_confirmed'])
        except (OSError,Invalid):check(False,'invalid_participant_registry')
    for mode in MODES:
        try:
            tables={n:read_table(exports/mode/(n+'.csv'),cols) for n,cols in [('events',EVENT_COLUMNS),('attempts',ATTEMPT_COLUMNS),('task_features',FEATURE_COLUMNS)]}
            tables['ratings']=read_table(exports/mode/'ratings.csv',RATING_COLUMNS) if mode=='human' else []
            tables['labeled_training']=read_table(exports/mode/'labeled_training.csv',FEATURE_COLUMNS) if mode=='human' else []
            if mode=='synthetic':check(not (exports/mode/'ratings.csv').exists(),'unexpected_synthetic_ratings_file',mode=mode)
        except (OSError,Invalid) as exc:
            check(False,str(exc) if isinstance(exc,Invalid) else 'missing_or_unreadable_table',mode=mode)
            continue
        attempts,features,events,ratings=[tables[n] for n in ['attempts','task_features','events','ratings']]
        summary={'rows':{n:len(v) for n,v in tables.items()},'participant_identifiers':len({a['participant_id'] for a in attempts}),'sessions':len({a['session_id'] for a in attempts}),
                 'terminal_status_counts':dict(Counter(a['terminal_status'] for a in attempts)),'capture_valid_attempts':0,'incomplete_or_unstarted_attempts':0,
                 'labeled_attempts':0,'missing_rating_attempts':0,'feature_mismatches':0,
                 'missing_cells':{n:{c:sum(r[c]=='' for r in rs) for c in (list(rs[0]) if rs else [])} for n,rs in tables.items()}}
        result['modes'][mode]=summary
        amap={a['task_attempt_id']:a for a in attempts};fmap={f['task_attempt_id']:f for f in features};rmap={r['task_attempt_id']:r for r in ratings}
        for n,rows in [('attempts',attempts),('task_features',features),('ratings',ratings)]:
            check(len({r['task_attempt_id'] for r in rows})==len(rows),'duplicate_attempt_key',mode=mode,table=n)
        check(set(amap)==set(fmap),'feature_attempt_key_set_mismatch',mode=mode)
        for key in ['task_attempt_id','participant_id','session_id']:
            ids={a[key] for a in attempts}
            check(not (ids&all_ids[key]),'cross_mode_identifier_overlap',mode=mode,field=key)
            all_ids[key].update(ids)
        identities={}
        grouped=defaultdict(list)
        try:
            for i,a in enumerate(attempts,1):
                for k in ['task_attempt_id','participant_id','session_id']:uuid(a[k])
                require(a['study_mode']==mode and a['project_id']=='frictionmap-study','attempt_mode_or_project')
                require(a['task_family'] in {'profile','appointment'} and a['task_id']==a['task_family']+'-1' and a['variant_id'] in {'A','B'},'invalid_assignment')
                integer(a['task_order'],1,2)
                require(a['terminal_status'] in TERMINAL|{'incomplete','not_started'},'invalid_terminal_status')
                require((mode=='human' and not a['scenario_id']) or (mode=='synthetic' and a['scenario_id'] in SCENARIOS),'scenario_mode_mismatch')
                prior=identities.setdefault(a['session_id'],a['participant_id'])
                require(prior==a['participant_id'],'session_participant_mismatch')
                for date in ['started_at','ended_at']:
                    if a[date]:datetime.fromisoformat(a[date])
        except (Invalid,ValueError,TypeError):
            check(False,'invalid_attempt_record',mode=mode,row=i)
        valid_events=True
        for i,row in enumerate(events,1):
            try:
                e=event_payload(row)
                require(e['event_id'] not in all_ids['event_id'],'duplicate_event_id')
                all_ids['event_id'].add(e['event_id'])
                require(e['task_attempt_id'] in amap,'orphan_event')
                a=amap[e['task_attempt_id']]
                require(all(row[k]==a[k] for k in ['participant_id','session_id','study_mode','scenario_id']),'event_reference_mismatch')
                require(row['page_path']==a['task_family'],'event_task_family_mismatch')
                grouped[e['task_attempt_id']].append(e)
            except (Invalid,ValueError,TypeError):
                valid_events=False;check(False,'invalid_event_record_or_privacy_schema',mode=mode,row=i)
        byperson=defaultdict(list)
        for a in attempts:byperson[a['participant_id']].append(a)
        for group in byperson.values():
            check(len(group)==2 and {a['task_family'] for a in group}=={'profile','appointment'} and {a['variant_id'] for a in group}=={'A','B'} and {a['task_order'] for a in group}=={'1','2'},'assignment_counterbalance_within_participant',mode=mode)
        for i,r in enumerate(ratings,1):
            try:
                require(r['task_attempt_id'] in amap,'orphan_rating')
                a=amap[r['task_attempt_id']]
                require(all(r[k]==a[k] for k in ['participant_id','session_id','study_mode']),'rating_reference_mismatch')
                require(a['terminal_status']!='not_started','rating_before_task')
                raw=integer(r['difficulty_rating_1_5'],1,5) if r['difficulty_rating_1_5'] else None
                expected='' if raw is None else str(int(raw>=4))
                require(r['difficulty_binary']==expected,'rating_label_mapping')
                require(bool(r['recorded_at']),'missing_rating_receipt_time')
            except (Invalid,ValueError):check(False,'invalid_rating_record',mode=mode,row=i)
        for i,f in enumerate(features,1):
            try:
                require(f['task_attempt_id'] in amap,'orphan_feature_row')
                a=amap[f['task_attempt_id']]
                for k in ['participant_id','session_id','task_id','task_family','variant_id','task_order','study_mode','scenario_id','terminal_status','capture_valid','capture_issues','project_id']:
                    require(f[k]==a[k],'feature_metadata_link_mismatch')
                require(f['schema_version']=='1.0' and f['feature_version']=='custom-1.0' and f['capture_config_version']=='pilot-1','unsupported_feature_version')
                g=sorted(grouped[f['task_attempt_id']],key=lambda e:e['sequence_no'])
                require(integer(f['event_count'])==len(g),'event_count_mismatch')
                require([e['sequence_no'] for e in g]==list(range(1,len(g)+1)),'sequence_gap')
                require(all(x['timestamp']<=y['timestamp'] for x,y in zip(g,g[1:])),'timestamp_regression')
                complete=a['terminal_status'] in TERMINAL
                require(truth(f['capture_valid'])==complete,'incorrect_capture_validity')
                if complete:
                    require(g and g[0]['event_type']=='task_start' and g[0]['timestamp']==0 and g[-1]['event_type']=='task_end','task_boundaries')
                    require(sum(e['event_type']=='task_start' for e in g)==sum(e['event_type']=='task_end' for e in g)==1,'boundary_multiplicity')
                    require(g[-1]['metadata']['status']==a['terminal_status'] and integer(a['duration_ms'])==g[-1]['timestamp'],'outcome_or_duration_mismatch')
                    require(not f['capture_issues'],'unexpected_capture_issues')
                    summary['capture_valid_attempts']+=1
                else:
                    require(bool(f['capture_issues']) and not a['duration_ms'],'incomplete_capture_not_explicit')
                    require(not any(e['event_type']=='task_end' for e in g),'incomplete_with_terminal_boundary')
                    summary['incomplete_or_unstarted_attempts']+=1
                submits={};cycles={};results=set();error_tuples=set();step=1
                for e in g:
                    typ,m=e['event_type'],e['metadata']
                    if typ=='submit_attempt':
                        sid=m['submit_attempt_id'];cycle=m['validation_cycle_id']
                        require(sid not in submits and cycle not in cycles,'duplicate_submission_or_cycle')
                        submits[sid]=e;cycles[cycle]=sid
                    if typ=='validation_error':
                        code=(m['validation_cycle_id'],e['element_key'],m['rule'])
                        require(code[0] in cycles and code not in error_tuples and cycles[code[0]] not in results,'invalid_or_duplicate_validation_episode')
                        error_tuples.add(code)
                    if typ=='submit_result':
                        sid=m['submit_attempt_id']
                        require(sid in submits and sid not in results and e['element_key']==submits[sid]['element_key'],'invalid_submission_pairing')
                        results.add(sid)
                        had_errors=any(c[0]==submits[sid]['metadata']['validation_cycle_id'] for c in error_tuples)
                        require(not (m['result']=='success' and had_errors) and not (m['result']=='validation_blocked' and not had_errors),'submission_result_contradiction')
                    if typ=='page_step_change':
                        require(a['task_family']=='appointment' and m['from_step']==step,'invalid_step_state')
                        step=m['to_step']
                if complete:require(set(submits)==results,'unpaired_submission')
                if a['terminal_status']=='completed':
                    final=[e for e in g if e['event_type']=='submit_result'][-1]
                    require(final['metadata']['result']=='success' and final['element_key']==('profile.submit' if a['task_family']=='profile' else 'appointment.confirm'),'completion_without_final_success')
                expected=replay(a,g) if valid_events else {c:None for c in PREDICTORS}
                for feature in PREDICTORS:
                    if not matches(f[feature],expected[feature]):
                        summary['feature_mismatches']+=1
                        check(False,'feature_recalculation_mismatch',mode=mode,row=i,field=feature)
                    if feature!='interaction_gap_p95_ms' and f[feature]:integer(f[feature])
                r=rmap.get(f['task_attempt_id'],{})
                require(all(f[k]==r.get(k,'') for k in LABELS),'feature_rating_join_mismatch')
                summary['labeled_attempts']+=int(bool(f['difficulty_binary']))
                summary['missing_rating_attempts']+=int(not f['difficulty_binary'])
                if mode=='synthetic':require(not any(f[k] for k in LABELS),'synthetic_difficulty_label')
            except (Invalid,ValueError,KeyError,IndexError,TypeError) as exc:
                check(False,str(exc) if isinstance(exc,Invalid) else 'invalid_feature_row_'+type(exc).__name__,mode=mode,row=i)
        if mode=='human':
            expected={f['task_attempt_id']:f for f in features if f['capture_valid']=='True' and f['difficulty_binary']!=''}
            selected=tables['labeled_training']
            check(len(selected)==len(expected) and {r['task_attempt_id'] for r in selected}==set(expected),'human_labeled_view_key_mismatch')
            check(all(r==expected.get(r['task_attempt_id']) for r in selected),'human_labeled_view_value_mismatch')
            if attempts:
                result['warnings'].append('Human mode is an enrollment flag, not independent proof of genuine participation. Confirm provenance and repeated-person grouping with the registry.')
            if registry_rows:
                rids=[r['participant_id'] for r in registry_rows]
                check(len(rids)==len(set(rids)),'duplicate_registry_participant')
                check(set(a['participant_id'] for a in attempts).issubset(rids),'human_participant_missing_from_registry')
                check(all(r['phase'] in {'pilot','main','excluded'} and r['provenance_confirmed'] in {'True','False'} and r['person_group_id'] for r in registry_rows),'invalid_registry_status')
                sessions={a['participant_id']:a['session_id'] for a in attempts}
                relevant=[r for r in registry_rows if r['participant_id'] in sessions]
                check(all(r['session_id']==sessions[r['participant_id']] for r in relevant),'registry_session_mismatch')
                confirmed=[r for r in relevant if r['provenance_confirmed']=='True' and r['phase']!='excluded']
                summary['confirmed_unique_people']=len({r['person_group_id'] for r in confirmed})
                summary['confirmed_enrollment_identifiers']=len(confirmed)
                summary['repeated_enrollments_beyond_unique_people']=len(confirmed)-summary['confirmed_unique_people']
        summary['duplicate_event_ids']=len(events)-len({e['event_id'] for e in events})
    human=result['modes'].get('human',{})
    result['human_difficulty_labels_present']=human.get('labeled_attempts',0)>0
    result['human_provenance']='no_human_records' if not human.get('rows',{}).get('attempts',0) else 'coordinator_registry_required' if not registry_rows else 'registry_provided_review_phase_and_grouping'
    result['warnings'].append('Incomplete streams remain quarantined as missing predictors. Synthetic behavior and scenarios are never difficulty labels.')
    result['integrity_passed']=not errors
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--exports',type=Path,required=True)
    p.add_argument('--output',type=Path)
    p.add_argument('--participant-registry',type=Path)
    args=p.parse_args()
    report=validate(args.exports,args.participant_registry)
    if args.output:
        # Prevent accidental report writes over an input CSV or prior source report.
        if args.output.suffix.lower()!='.json' or args.output.resolve().is_relative_to(args.exports.resolve()):
            p.error('--output must be a JSON path outside the source export directory')
        args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text(json.dumps(report,indent=2,allow_nan=False),encoding='utf-8')
    print(json.dumps({'integrity_passed':report['integrity_passed'],'modes':{k:v['rows'] for k,v in report['modes'].items()},'error_count':len(report['errors']),'human_provenance':report['human_provenance']},indent=2))
    raise SystemExit(0 if report['integrity_passed'] else 1)
