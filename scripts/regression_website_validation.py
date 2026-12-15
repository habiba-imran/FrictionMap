"""Offline external-study eligibility and evaluation, gated on coordinator evidence.

Research remains disabled in the website until consent and institutional details
are approved. This tool cannot prove a coordinator's attestations are truthful.
Never use QA, synthetic, historical 1–5 or withdrawn data as human evidence.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
from pathlib import Path
import sys

import numpy as np
import pandas as pd

FEATURES=('duration_ms','click_count','keypress_count')
REQUIRED={'participant_id','session_id','task_attempt_id','study_mode','study_phase',
          'protocol_version','consent_policy_version','instrument_version','terminal_status',
          'capture_valid','task_family','variant_id','task_order','difficulty_rating_1_7',*FEATURES}
INSTRUMENT='eyenalyzer-style-1-7-v1'
ALLOWED=REQUIRED|{'project_id','task_id','scenario_id','schema_version','capture_config_version','feature_version',
    'capture_issues','event_count','difficulty_rating_1_5','difficulty_binary','unique_interacted_elements',
    'validation_error_count','submit_attempt_count','failed_submit_count','repeat_target_click_count',
    'rapid_click_burst_count','field_revisit_count','input_change_count','scroll_bout_count',
    'scroll_direction_change_count','interaction_gap_p95_ms','idle_gap_proxy_count','idle_gap_proxy_total_ms',
    'hidden_duration_ms','visible_duration_ms','page_backtrack_count'}


def digest(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _object(content: bytes, label: str):
    def unique(pairs):
        result={}
        for key,value in pairs:
            if key in result: raise ValueError('Duplicate JSON key')
            result[key]=value
        return result
    try:
        value=json.loads(content,object_pairs_hook=unique)
    except (ValueError,UnicodeError) as exc:
        raise ValueError(f'{label}: invalid JSON') from exc
    _require(isinstance(value,dict),f'{label}: expected an object')
    return value


def prepare_external(data_bytes: bytes, registry_bytes: bytes, approval_bytes: bytes):
    """Reconcile a frozen export against private coordinator and approval records.

    Returns eligible rows and aggregate exclusion counts. This verifies supplied
    attestations and hashes, not actual identity, approval or informed consent.
    """
    approval=_object(approval_bytes,'approval')
    registry=_object(registry_bytes,'registry')
    _require(set(registry)=={'registry_version','sessions'} and registry['registry_version']=='step13-registry-v1',
             'Registry must use the approved pseudonymous registry format')
    _require(approval.get('evaluation_plan_approved') is True and approval.get('institutional_permission_confirmed') is True
             and approval.get('consent_policy_approved') is True,'External evaluation and study permissions must be explicitly confirmed')
    justification=approval.get('feature_comparability_justification')
    _require(isinstance(justification,str) and len(justification.strip())>=40,
             'A substantive feature-comparability justification is required')
    _require(approval.get('dataset_sha256')==digest(data_bytes) and approval.get('registry_sha256')==digest(registry_bytes),
             'Frozen dataset or private registry SHA-256 mismatch')
    _require(approval.get('instrument_version')==INSTRUMENT,'Incorrect approved rating instrument')
    _require(approval.get('study_phase') in ('pilot','main'),'An approved pilot or main phase must be selected')
    for key in ('protocol_version','consent_policy_version'):
        _require(isinstance(approval.get(key),str) and approval[key].strip() and '[' not in approval[key],f'Missing approved {key}')
    for key in ('model_sha256','dummy_sha256','selection_lock_sha256'):
        _require(isinstance(approval.get(key),str) and len(approval[key])==64 and all(c in '0123456789abcdef' for c in approval[key]),
                 f'Missing frozen {key}')
    entries=registry.get('sessions')
    _require(isinstance(entries,list) and entries,'Registry contains no independently confirmed sessions')
    by_session={}
    for entry in entries:
        _require(isinstance(entry,dict),'Malformed registry entry')
        _require(set(entry)=={'session_id','participant_id','person_group_id','phase','coordinator_confirmed','consent_verified','withdrawn'},
                 'Registry entries must contain only approved pseudonymous fields')
        session=entry.get('session_id')
        _require(isinstance(session,str) and session and session not in by_session,'Missing or duplicate registry session')
        _require(all(isinstance(entry.get(k),str) and entry[k].strip() for k in ('participant_id','person_group_id','phase')),
                 'Registry needs pseudonymous participant, person group and phase')
        _require(type(entry.get('coordinator_confirmed')) is bool and type(entry.get('consent_verified')) is bool
                 and type(entry.get('withdrawn')) is bool,'Registry consent, provenance and withdrawal flags must be booleans')
        by_session[session]=entry
    try:
        headers=next(csv.reader(io.StringIO(data_bytes.decode('utf-8-sig'))))
        _require(len(headers)==len(set(headers)), 'Study CSV has duplicate column names')
        _require(set(headers)<=ALLOWED, 'Study CSV has unapproved or potentially identifying columns')
        frame=pd.read_csv(io.BytesIO(data_bytes),dtype={'participant_id':'string','session_id':'string','task_attempt_id':'string'})
    except (UnicodeError,StopIteration,csv.Error,pd.errors.ParserError) as exc:
        raise ValueError('Cannot parse study feature CSV') from exc
    _require(REQUIRED.issubset(frame.columns),f'Study CSV is missing columns: {sorted(REQUIRED-set(frame.columns))}')
    _require(frame.columns.is_unique and not frame.task_attempt_id.isna().any() and frame.task_attempt_id.is_unique,
             'Attempt identifiers must be present and unique')
    _require(not frame.participant_id.isna().any() and not frame.session_id.isna().any(),
             'Participant and session identifiers are required')
    eligible=[]; exclusions={}
    for _,row in frame.iterrows():
        session=row['session_id']; entry=by_session.get(session) if pd.notna(session) else None
        reason=None
        if row['study_mode']!='human' or row['study_phase'] not in ('pilot','main'):
            reason='not_genuine_study_phase'
        elif row['study_phase']!=approval['study_phase']:
            reason='phase_mismatch'
        elif entry is None or entry['participant_id']!=row['participant_id'] or entry['phase']!=row['study_phase'] or not entry['coordinator_confirmed']:
            reason='unconfirmed_provenance'
        elif not entry['consent_verified'] or entry['withdrawn']:
            reason='consent_or_withdrawal'
        elif row['protocol_version']!=approval['protocol_version'] or row['consent_policy_version']!=approval['consent_policy_version'] or row['instrument_version']!=INSTRUMENT:
            reason='version_mismatch'
        elif any(name in frame.columns and pd.notna(row[name]) for name in ('difficulty_rating_1_5','difficulty_binary')):
            reason='mixed_or_legacy_rating'
        elif str(row['capture_valid']).lower()!='true' or row['terminal_status'] not in ('completed','abandoned','failed','timeout'):
            reason='invalid_or_incomplete_capture'
        elif row['task_family'] not in ('profile','appointment') or row['variant_id'] not in ('A','B') or row['task_order'] not in (1,2):
            reason='invalid_task_metadata'
        elif pd.isna(row['difficulty_rating_1_7']):
            reason='missing_rating'
        else:
            try:
                y=float(row['difficulty_rating_1_7']); values=[float(row[x]) for x in FEATURES]
                if (not math.isfinite(y) or not y.is_integer() or not 1<=y<=7 or
                    not all(math.isfinite(v) for v in values) or values[0]<=0 or
                    any(v<0 or not v.is_integer() for v in values[1:])):
                    reason='invalid_rating_or_features'
            except (ValueError,TypeError,OverflowError):
                reason='invalid_rating_or_features'
        if reason:
            exclusions[reason]=exclusions.get(reason,0)+1
        else:
            eligible.append({**row.to_dict(),'person_group_id':entry['person_group_id']})
    _require(bool(eligible),'No verified eligible human attempts; external evaluation is unavailable')
    selected=pd.DataFrame(eligible)
    # A participant ID must never resolve to conflicting person-group IDs.
    _require((selected.groupby('participant_id').person_group_id.nunique()<=1).all(),
             'Participant maps to multiple person-group IDs')
    return selected,exclusions


def summarize_errors(actual, predicted, groups):
    """Compute metrics on explicitly supplied values; no fitting or clipping."""
    actual=np.asarray(actual,dtype=float); predicted=np.asarray(predicted,dtype=float)
    _require(actual.ndim==1 and actual.size>0 and actual.shape==predicted.shape and len(groups)==len(actual),
             'Metric arrays must be nonempty and aligned')
    _require(np.isfinite(actual).all() and np.isfinite(predicted).all(),'Metrics require finite values')
    residual=actual-predicted; absolute=np.abs(residual); sst=float(np.sum((actual-actual.mean())**2))
    persons=pd.DataFrame({'group':groups,'absolute_error':absolute}).groupby('group').absolute_error.mean()
    return {'attempts':len(actual),'participants':int(len(persons)),'mae':float(absolute.mean()),
            'participant_weighted_mae':float(persons.mean()),'rmse':float(np.sqrt(np.mean(residual**2))),
            'r2':None if len(actual)<2 or sst==0 else float(1-np.sum(residual**2)/sst),
            'mean_signed_error_actual_minus_prediction':float(residual.mean()),
            'median_absolute_error':float(np.median(absolute)),
            'within_one_point_fraction':float(np.mean(absolute<=1)),
            'out_of_range_raw_predictions':int(np.sum((predicted<1)|(predicted>7)))}


def evaluate_external(frame, exclusions):
    """Use only existing trusted fitted pipelines after eligibility is established."""
    from scripts.regression_final import load_trusted_model, prediction
    X=frame.loc[:,list(FEATURES)].astype(float)
    observed=frame['difficulty_rating_1_7'].astype(float).to_numpy()
    groups=frame['person_group_id'].tolist()
    raw=prediction(load_trusted_model(),X)
    baseline=prediction(load_trusted_model(baseline=True),X)
    result={'status':'exploratory_external_evaluation', 'eligible_attempts':len(frame),
            'independent_person_groups':len(set(groups)), 'exclusions':exclusions,
            'linear':summarize_errors(observed,raw,groups), 'dummy':summarize_errors(observed,baseline,groups),
            'limitations':'Coordinator attestations are not independently authenticated; ordinal ratings and feature/domain differences limit inference. Small cells may identify participants; keep results private until reviewed.'}
    result['private_prediction_records']=[{'task_attempt_id':str(frame.iloc[i]['task_attempt_id']),
        'person_group_id':str(groups[i]),'observed':float(observed[i]),'linear_raw':float(raw[i]),
        'dummy_raw':float(baseline[i]),'linear_residual_actual_minus_prediction':float(observed[i]-raw[i])}
        for i in range(len(frame))]
    result['private_participant_errors']=[{'person_group_id':str(group),
        'linear_mae':float(np.mean(np.abs(observed[idx]-raw[idx]))),
        'dummy_mae':float(np.mean(np.abs(observed[idx]-baseline[idx])))}
        for group,idx in ((g,np.asarray([i for i,x in enumerate(groups) if x==g],dtype=int)) for g in sorted(set(groups)))]
    details=[]
    for dimension in ('difficulty_rating_1_7','task_family','variant_id'):
        table=[]
        for value,indices in frame.reset_index(drop=True).groupby(dimension,dropna=False).groups.items():
            idx=np.asarray(list(indices),dtype=int)
            table.append({'value':str(value),'count':len(idx),'linear_mae':float(np.mean(np.abs(observed[idx]-raw[idx]))),
                          'dummy_mae':float(np.mean(np.abs(observed[idx]-baseline[idx])))})
        details.append((dimension,table))
    result['descriptive_groups']=dict(details)
    return result


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data',type=Path,required=True)
    parser.add_argument('--registry',type=Path,required=True)
    parser.add_argument('--approval',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True,help='New private JSON file, never a tracked results path')
    args=parser.parse_args(argv)
    try:
        root=Path(__file__).resolve().parents[1]
        output=args.output.resolve()
        if output.is_relative_to(root):
            _require(output.is_relative_to(root/'private_study') or output.is_relative_to(root/'demo_website'/'private_study'),
                     'Output inside the repository must be under an ignored private_study directory')
        data=args.data.read_bytes(); registry=args.registry.read_bytes(); approval=args.approval.read_bytes()
        frame,exclusions=prepare_external(data,registry,approval)
        from scripts.regression_final import sha,MODEL,DUMMY,LOCK
        frozen=_object(approval,'approval')
        _require(all(sha(path)==frozen[key] for path,key in ((MODEL,'model_sha256'),(DUMMY,'dummy_sha256'),(LOCK,'selection_lock_sha256'))),
                 'Approved frozen model, baseline or selection lock hash differs')
        result=evaluate_external(frame,exclusions)
        result.update(dataset_sha256=digest(data),registry_sha256=digest(registry),approval_sha256=digest(approval),
                      model_sha256=frozen['model_sha256'],dummy_sha256=frozen['dummy_sha256'],selection_lock_sha256=frozen['selection_lock_sha256'])
        output.parent.mkdir(parents=True,exist_ok=True)
        with output.open('x',encoding='utf8') as stream:
            json.dump(result,stream,indent=2,allow_nan=False); stream.write('\n')
        print('Private exploratory evaluation saved; review privacy and limitations before sharing.')
    except (ValueError,OSError,KeyError) as exc:
        print(f'External validation unavailable: {exc}',file=sys.stderr);return 1
    return 0


if __name__=='__main__':
    raise SystemExit(main())
