"""Pilot/final descriptive quality gate. No model fitting, threshold optimization or labels from features."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys
import numpy as np
import pandas as pd

WORKSPACE=Path(__file__).resolve().parents[2]
ROOT=WORKSPACE/'datasets/simulation_runs'
sys.path.insert(0,str(WORKSPACE/'handoff/zainab/scripts'))
from validate_custom_exports import validate
from schema import PREDICTORS,CORE

def clean(value):
    if isinstance(value,dict):return {str(k):clean(v) for k,v in value.items()}
    if isinstance(value,list):return [clean(v) for v in value]
    if isinstance(value,(np.integer,)):return int(value)
    if isinstance(value,(np.floating,float)):return float(value) if np.isfinite(value) else None
    return value
def write_json(path,value):path.write_text(json.dumps(clean(value),indent=2,allow_nan=False),encoding='utf-8')
def summary(d):
    return {c:{'count':int(d[c].count()),'missing':int(d[c].isna().sum()),'mean':d[c].mean(),'std':d[c].std(),'min':d[c].min(),'p05':d[c].quantile(.05),'median':d[c].median(),'p95':d[c].quantile(.95),'max':d[c].max()} for c in PREDICTORS}
def quality(run,expected):
    config=json.loads((run/'run_config.json').read_text());plan=json.loads((run/'pre_execution_plan.json').read_text())
    independent=validate(run/'exports')
    write_json(run/'independent_validation.json',independent)
    f=pd.read_csv(run/'exports/synthetic/task_features.csv');a=pd.read_csv(run/'exports/synthetic/attempts.csv');e=pd.read_csv(run/'exports/synthetic/events.csv')
    m=pd.read_csv(run/'simulation_metadata.csv');labels=pd.read_csv(run/'simulation_conditions.csv')
    audit=json.loads((run/'outcome_audit.json').read_text())
    log=[json.loads(line) for line in (run/'generation_log.jsonl').read_text().splitlines()]
    plans={t['plan_id']:(p,t) for p in plan['plans'] for t in p['tasks'].values()}
    preassigned=True
    for r in m.to_dict('records'):
        if r['generator_scenario_id'] not in plans:preassigned=False;continue
        person,task=plans[r['generator_scenario_id']]
        target=labels[labels.task_attempt_id==r['task_attempt_id']]
        preassigned &= (r['attempt_seed']==task['seed'] and r['profile']==person['profile'] and json.loads(r['parameters_json'])==task['parameters'] and len(target)==1 and int(target.iloc[0].simulated_friction_condition)==task['condition'])
    joined=f.merge(m,on='task_attempt_id',how='left',validate='one_to_one',suffixes=('','_simulation')).merge(labels,on='task_attempt_id',how='left',validate='one_to_one')
    dist=summary(f)
    pd.DataFrame([{'feature':c,**v} for c,v in dist.items()]).to_csv(run/'feature_distributions.csv',index=False)
    corr=f[PREDICTORS].rank().corr()
    corr.to_csv(run/'feature_correlations.csv')
    associations=[]
    for c in PREDICTORS:
        x=joined[c];y=joined.simulated_friction_condition
        r=x.corr(y) if x.nunique()>1 and y.nunique()>1 else np.nan
        by=[joined.loc[y.eq(k),c].dropna() for k in [0,1]]
        separated=bool(all(len(v) for v in by) and (by[0].max()<by[1].min() or by[1].max()<by[0].min()))
        associations.append({'feature':c,'point_biserial_r':r,'nonoverlapping_full_ranges':separated,
                             'routine_median':by[0].median(),'review_pressure_median':by[1].median()})
    pd.DataFrame(associations).to_csv(run/'condition_associations.csv',index=False)
    sigcols=[c for c in PREDICTORS if c not in {'duration_ms','interaction_gap_p95_ms','idle_gap_proxy_total_ms','hidden_duration_ms','visible_duration_ms'}]
    signature=f[sigcols].astype('string').fillna('not_applicable').agg('|'.join,axis=1)
    signature_counts=signature.value_counts();dominance=float(signature_counts.iloc[0]/len(f)) if len(f) else 1
    # Diagnostic pair rule; not a classifier, clustering model or fitted transformation.
    near=[]
    for i in range(len(f)):
        x=f.iloc[i];rest=f.iloc[i+1:]
        if rest.empty:continue
        close=(rest.task_family==x.task_family)&((rest.duration_ms-x.duration_ms).abs()<=np.maximum(1000,.10*np.maximum(rest.duration_ms,x.duration_ms)))
        for col,tolerance in [('click_count',1),('keypress_count',3),('validation_error_count',0),('failed_submit_count',0),('field_revisit_count',0)]:
            close &= (rest[col]-x[col]).abs()<=tolerance
        near.extend((i,int(j)) for j in rest.index[close])
    complete=f[f.terminal_status=='completed']
    fast=complete[((complete.task_family=='profile')&(complete.duration_ms<5000))|((complete.task_family=='appointment')&(complete.duration_ms<2500))]
    slow=f[f.duration_ms>config['task_timeout_ms']+15000]
    coverage=joined.groupby(['task_family','variant_id','condition_name']).size().rename('attempts').reset_index().to_dict('records')
    profile_stats=joined.groupby(['profile','task_family']).agg(attempts=('task_attempt_id','size'),duration_median_ms=('duration_ms','median'),duration_min_ms=('duration_ms','min'),duration_max_ms=('duration_ms','max'),click_mean=('click_count','mean'),error_mean=('validation_error_count','mean')).reset_index().to_dict('records')
    phenotype_overlap={}
    for family,g in joined.groupby('task_family'):
        ranges=g.groupby('profile').duration_ms.agg(['min','max'])
        separated_pairs=[]
        for i,p in enumerate(ranges.index):
            for q in ranges.index[i+1:]:
                if ranges.loc[p,'max']<ranges.loc[q,'min'] or ranges.loc[q,'max']<ranges.loc[p,'min']:separated_pairs.append([p,q])
        phenotype_overlap[family]={'duration_range_separated_profile_pairs':separated_pairs,'note':'Finite-sample descriptive range check only; no profile classifier was trained.'}
    thresholds={'expected_attempts':expected,'required_valid_capture_fraction':1.0,'max_collection_failures':0,'max_condition_abs_feature_correlation':.80,'max_dominant_non_time_signature_share':.40,'max_fast_completed_share':.10,'max_unplanned_timeout_share':.10}
    observed=audit['observations'];unplanned=sum(o['actual_outcome']=='timeout' and o['planned_outcome']!='timeout' for o in observed)
    api_errors=sum(row['kind']=='api_error' for row in log)
    page_errors=sum(row['kind']=='page_error' for row in log)
    gates={
        'exact_attempt_and_metadata_counts':len(f)==len(a)==len(m)==len(labels)==expected and a.task_attempt_id.is_unique and m.task_attempt_id.is_unique and labels.task_attempt_id.is_unique and set(f.task_attempt_id)==set(a.task_attempt_id)==set(m.task_attempt_id)==set(labels.task_attempt_id),
        'metadata_linkage_matches_recorded_assignment':all(joined[c].eq(joined[c+'_simulation']).all() for c in ['participant_id','session_id','task_family','variant_id','task_order']),
        'both_tasks_per_seeded_participant':f.participant_id.nunique()==expected//2 and m.simulated_participant_key.nunique()==expected//2 and f.groupby('participant_id').size().eq(2).all(),
        'task_and_variant_balance':f.task_family.value_counts().eq(expected//2).all() and set(f.task_family)=={'profile','appointment'} and f.variant_id.value_counts().eq(expected//2).all(),
        'six_profiles':set(m.profile)=={'experienced','average','careful','impatient','confused','recovering'},
        'independent_validator_passed':independent['integrity_passed'],
        'all_capture_valid':bool(f.capture_valid.eq(True).all()),'no_missing_core':not f[CORE].isna().any().any(),
        'no_human_data_or_answers':all(v==0 for v in independent['modes']['human']['rows'].values()) and f.difficulty_binary.isna().all() and f.difficulty_rating_1_5.isna().all(),
        'preassigned_conditions_verified':bool(preassigned and plan['created_before_browser_launch'] and labels.simulated_friction_condition.value_counts().eq(expected//2).all()),
        'no_collection_or_runtime_errors':audit['participant_collection_failures']==0 and audit['completed']==expected and api_errors==0 and page_errors==0,
        'no_strong_condition_single_feature_shortcut':all((not np.isfinite(v['point_biserial_r']) or abs(v['point_biserial_r'])<.80) and not v['nonoverlapping_full_ranges'] for v in associations),
        'non_time_signature_diversity':dominance<=.40,'few_implausibly_fast_completions':len(fast)/max(1,len(complete))<=.10,
        'no_excessively_late_timeouts':len(slow)==0,'few_unplanned_timeouts':unplanned/max(1,expected)<=.10,
    }
    report={
        'run_id':config['run_id'],'stage':config['stage'],'seed':config['seed'],'attempts':len(f),'events':len(e),'seeded_simulated_participants':f.participant_id.nunique(),
        'generator_code_hashes':config['generator_code_hashes'],'browser_version':config['browser_version'],'concurrency':config['concurrency'],'task_timeout_ms':config['task_timeout_ms'],
        'gate_passed':bool(all(gates.values())),'gate_criteria_declared_in_source':thresholds,'gate_checks':{k:bool(v) for k,v in gates.items()},
        'successful_collection_attempts':audit['completed'],'failed_participant_collections':audit['participant_collection_failures'],'runtime_api_errors':api_errors,'runtime_page_errors':page_errors,
        'post_terminal_ui_recoveries':sum(row['kind']=='post_terminal_ui_recovered' for row in log),
        'browser_request_failures':sum(row['kind']=='browser_request_failed' for row in log),
        'valid_attempts':int(f.capture_valid.sum()),'incomplete_attempts':int((~f.capture_valid).sum()),'outcomes':f.terminal_status.value_counts().to_dict(),
        'human_difficulty_ratings':0,'synthetic_condition_only':True,'condition_definitions':{'0':'routine stochastic policy','1':'review_pressure policy: +0.08 error/revisit probability and +0.06 backtrack probability; same overlapping ranges, no forced difficulty'},
        'profile_counts':m.profile.value_counts().to_dict(),'coverage':coverage,'feature_distributions':dist,'profile_task_summaries':profile_stats,
        'condition_associations':associations,'profile_overlap_diagnostics':phenotype_overlap,
        'repetition':{'exact_full_feature_duplicates':int(f[PREDICTORS].duplicated().sum()),'non_time_signature_duplicate_rows':int(signature.duplicated().sum()),'largest_signature_share':dominance,'near_identical_pair_count':len(near),'near_identical_definition':'same task; duration within max(1s,10%); clicks +/-1, keys +/-3; equal errors/failed submissions/revisits'},
        'implausible_timing_diagnostics':{'fast_completed_count':len(fast),'profile_fast_threshold_ms':5000,'appointment_fast_threshold_ms':2500,'very_late_count':len(slow),'unplanned_timeouts':unplanned},
        'models_trained':0,'limits':['Actual automation events, not human-observed difficulty.','Timing distributions and persona priors are assumptions informed only loosely by different-task public summaries.','Reproducible seeded actions/parameters; UUIDs and actual wall/monotonic timings are not byte-reproducible.','Descriptive shortcut checks are not classifier performance or proof of human realism.'],
    }
    write_json(run/'quality_report.json',report)
    return report

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);p.add_argument('--expected',type=int,required=True);a=p.parse_args()
    r=quality(a.run,a.expected)
    print(json.dumps({'gate_passed':r['gate_passed'],'attempts':r['attempts'],'events':r['events'],'valid':r['valid_attempts'],'failed_checks':[k for k,v in r['gate_checks'].items() if not v]},indent=2))
