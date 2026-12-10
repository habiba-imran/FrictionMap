"""Generalized deterministic detector for validated product event streams.

This module is not exposed as an API. It must be called only after authenticated
scope, capabilities, ordering and capture validation have all succeeded.
"""
from collections import defaultdict
from dataclasses import asdict
import hashlib
import json
from scripts.struggle_detection import DEFAULT_CONFIG, _windows, _overlaps, severity

VERSION='product-rules-1.0'
SCHEMA='product-detector-result-1.0'
CONFIG=asdict(DEFAULT_CONFIG)
CONFIG_HASH=hashlib.sha256(json.dumps({'version':VERSION,'rules':CONFIG},sort_keys=True,separators=(',',':')).encode()).hexdigest()
LIMITATION='Provisional pattern; not proof of intent, emotion, confusion or a causal interface defect.'
REQUIRES={'R01':{'click','visibility_change'},'R02':{'click','visibility_change'},
          'R03':{'validation_error','submit_attempt','submit_result'},'R04':{'submit_attempt','submit_result'},
          'R05':{'focusin'},'R08':{'page_step_change'}}


def _finding(attempt_id,rule,element,events,metric,value,terminal):
    ids=[e['event_id'] for e in events]
    identity=[VERSION,CONFIG_HASH,attempt_id,rule,element,ids]
    fid=hashlib.sha256(json.dumps(identity,separators=(',',':')).encode()).hexdigest()
    is_click=rule in ('R01','R02')
    level=severity(value,CONFIG['click_moderate'] if is_click else CONFIG['count_moderate'],
                   CONFIG['click_high'] if is_click else CONFIG['count_high'])
    evidence={metric:value}
    if is_click: evidence['window_ms']=CONFIG['repeated_click_window_ms' if rule=='R01' else 'rapid_click_window_ms']
    return {'finding_id':fid,'task_attempt_id':attempt_id,'rule_id':rule,'rule_version':VERSION,
            'element_key':element,'severity':level,'event_ids':ids,'evidence':evidence,
            'time_range_ms':[events[0]['elapsed_ms'],events[-1]['elapsed_ms']],
            'partial_evidence':terminal!='completed','limitations':LIMITATION}


def detect_product(attempt_id,events,capabilities,fields,ordered_steps,terminal_status,capture_valid):
    """Evaluate supported rules only; invalid capture never emits findings."""
    caps=set(capabilities);fields=set(fields)
    available={rule:required<=caps and (rule!='R08' or len(ordered_steps)>=2) for rule,required in REQUIRES.items()}
    base={'schema_version':SCHEMA,'task_attempt_id':attempt_id,'terminal_status':terminal_status,
          'capture_valid':capture_valid,'evidence_scope':'complete' if terminal_status=='completed' else 'partial_terminal_outcome',
          'rule_version':VERSION,'config_sha256':CONFIG_HASH,'configuration':CONFIG,
          'available_rules':available,'unsupported_rules':['R06','R07','R09'],
          'task_status_rule':'R10 is status, not severity','findings':[],'overlap_groups':[]}
    if not capture_valid: return {**base,'status':'insufficient_evidence'}
    found=[];visible=events[0]['visibility']=='visible';clicks=[];epochs=[]
    for e in events:
        if e['event_type']=='visibility_change':
            if clicks: epochs.append(clicks);clicks=[]
            visible=e['state']=='visible'
        elif e['event_type']=='click' and visible: clicks.append(e)
    if clicks: epochs.append(clicks)
    for rule,window in (('R01',CONFIG['repeated_click_window_ms']),('R02',CONFIG['rapid_click_window_ms'])):
        if available[rule]:
            for epoch in epochs:
                # Reuse the established window primitive without inventing study task identifiers.
                adapted=[{**e,'timestamp':e['elapsed_ms'],'element_key':e['element_id']} for e in epoch]
                for group in _windows(adapted,CONFIG['click_low'],window):
                    found.append(_finding(attempt_id,rule,group[0]['element_id'],group,'clicks',len(group),terminal_status))
    if available['R03']:
        errors=defaultdict(dict)
        for e in events:
            if e['event_type']=='validation_error': errors[e['element_id']].setdefault(e['validation_cycle_id'],e)
        submissions={e['submission_id']:e for e in events if e['event_type']=='submit_attempt'}
        results={e['submission_id']:e for e in events if e['event_type']=='submit_result'}
        for field,cycles in sorted(errors.items()):
            if len(cycles)>=CONFIG['count_low']:
                evidence=list(cycles.values())
                evidence += [results[sid] for sid,start in submissions.items() if start['validation_cycle_id'] in cycles and sid in results]
                evidence.sort(key=lambda x:x['sequence_no'])
                found.append(_finding(attempt_id,'R03',field,evidence,'distinct_validation_cycles',len(cycles),terminal_status))
    if available['R04']:
        failed=[e for e in events if e['event_type']=='submit_result' and e['result']!='success']
        if len(failed)>=CONFIG['count_low']:
            found.append(_finding(attempt_id,'R04',None,failed,'failed_submission_results',len(failed),terminal_status))
    if available['R05']:
        seen=set();previous=None;returns=defaultdict(list)
        for e in events:
            if e['event_type']=='focusin' and e['element_id'] in fields:
                key=e['element_id']
                if key!=previous and key in seen: returns[key].append(e)
                seen.add(key);previous=key
        for field,group in sorted(returns.items()):
            if len(group)>=CONFIG['count_low']:
                found.append(_finding(attempt_id,'R05',field,group,'field_returns',len(group),terminal_status))
    if available['R08']:
        back=[e for e in events if e['event_type']=='page_step_change' and e['to_step']<e['from_step']]
        if len(back)>=CONFIG['count_low']:
            found.append(_finding(attempt_id,'R08',None,back,'backward_transitions',len(back),terminal_status))
    found.sort(key=lambda f:(f['time_range_ms'][0],f['rule_id'],f['finding_id']))
    return {**base,'status':'findings_detected' if found else 'no_findings','findings':found,'overlap_groups':_overlaps(found)}
