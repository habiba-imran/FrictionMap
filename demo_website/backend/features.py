"""Custom-schema adapter for the prior research, independently of labels and variants."""
import sys
from pathlib import Path
import numpy as np
import pandas as pd
from .contracts import FEATURE_VERSION,FIELDS

# Reuse the tested public-data burst-window primitive without editing research files.
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'scripts'))
from feature_engineering.feature_extraction import rapid_bursts
sys.path.pop(0)

CORE = ['duration_ms','click_count','keypress_count','unique_interacted_elements','validation_error_count','submit_attempt_count','failed_submit_count']
CANDIDATES = ['repeat_target_click_count','rapid_click_burst_count','field_revisit_count','input_change_count',
              'scroll_bout_count','scroll_direction_change_count','interaction_gap_p95_ms','idle_gap_proxy_count',
              'idle_gap_proxy_total_ms','hidden_duration_ms','visible_duration_ms','page_backtrack_count']
PREDICTORS = CORE+CANDIDATES
PURPOSEFUL = {'click','keydown','focusin','input_change','scroll'}

def extract_features(attempt,events):
    """Never receives ratings. Invalid/unfinished streams yield unavailable predictors."""
    events = sorted(events,key=lambda e:e['sequence_no'])
    issues = []
    if attempt['terminal_status'] not in {'completed','abandoned','failed','timeout'}:
        issues.append('missing_terminal_boundary')
    if not events or events[0]['event_type']!='task_start' or events[0]['timestamp']!=0:
        issues.append('missing_start_boundary')
    if sum(e['event_type']=='task_start' for e in events)!=1 or sum(e['event_type']=='task_end' for e in events)!=1:
        issues.append('boundary_count')
    if [e['sequence_no'] for e in events] != list(range(1,len(events)+1)):
        issues.append('sequence_gap')
    if any(a['timestamp']>b['timestamp'] for a,b in zip(events,events[1:])):
        issues.append('timestamp_regression')
    if events and (events[-1]['event_type']!='task_end' or events[-1]['timestamp']!=attempt.get('duration_ms')):
        issues.append('missing_end_boundary')
    if events and events[-1]['event_type']=='task_end' and events[-1]['metadata']['status']!=attempt['terminal_status']:
        issues.append('outcome_mismatch')
    if any(e['task_attempt_id']!=attempt.get('task_attempt_id',e['task_attempt_id']) for e in events):
        issues.append('attempt_identifier_mismatch')
    starts = [e for e in events if e['event_type']=='submit_attempt']
    results = [e for e in events if e['event_type']=='submit_result']
    sid = [e['metadata']['submit_attempt_id'] for e in starts]
    rid = [e['metadata']['submit_attempt_id'] for e in results]
    if len(sid)!=len(set(sid)) or len(rid)!=len(set(rid)) or set(sid)!=set(rid):
        issues.append('submission_pairing')
    row = {'feature_version':FEATURE_VERSION,'capture_valid':not issues,'capture_issues':'|'.join(issues),
           'event_count':len(events),**{f:None for f in PREDICTORS}}
    if issues:
        return row
    clicks = [e for e in events if e['event_type']=='click']
    keys = {e['element_key'] for e in events if e['event_type'] in {'click','focusin','input_change'} and e['element_key']}
    bytarget = pd.Series([e['element_key'] for e in clicks],dtype='string').value_counts()
    clickdf = pd.DataFrame({'timestamp':[e['timestamp'] for e in clicks],'target_key':[e['element_key'] for e in clicks]})
    errors = {(e['metadata']['validation_cycle_id'],e['element_key'],e['metadata']['rule']) for e in events if e['event_type']=='validation_error'}
    field_seen,previous,returns = set(),None,0
    hidden = events[0]['metadata']['visibility']=='hidden'
    hidden_start = 0 if hidden else None
    hidden_ms,previous_interaction = 0,None
    gaps = []
    bout,last_scroll,position,sign,scroll_turns = 0,None,0,0,0
    for e in events:
        typ,t,m = e['event_type'],e['timestamp'],e['metadata']
        if typ=='visibility_change':
            new_hidden = m['state']=='hidden'
            if new_hidden != hidden:
                if new_hidden:
                    hidden_start=t
                else:
                    hidden_ms+=t-hidden_start
                    hidden_start=None
                hidden=new_hidden
                previous_interaction=None
                last_scroll,sign=None,0
        if typ=='focusin' and e['element_key'] in FIELDS:
            key=e['element_key']
            if key!=previous:
                returns+=int(key in field_seen)
                field_seen.add(key)
            previous=key
        if typ in PURPOSEFUL and not hidden:
            if previous_interaction is not None:
                gaps.append(t-previous_interaction)
            previous_interaction=t
        if typ=='page_step_change':
            last_scroll,position,sign=None,0,0
        if typ=='scroll' and not hidden:
            bout+=int(last_scroll is None or t-last_scroll>250)
            new_position=m['scroll_top']
            delta=new_position-position
            if abs(delta)>=2:
                new_sign=int(np.sign(delta))
                scroll_turns+=int(sign!=0 and new_sign!=sign)
                sign=new_sign
            position=new_position
            last_scroll=t
    duration=attempt['duration_ms']
    if hidden and hidden_start is not None:
        hidden_ms+=duration-hidden_start
    row.update({
        'duration_ms':duration,'click_count':len(clicks),'keypress_count':sum(e['event_type']=='keydown' for e in events),
        'unique_interacted_elements':len(keys),'validation_error_count':len(errors),'submit_attempt_count':len(starts),
        'failed_submit_count':sum(e['metadata']['result']!='success' for e in results),
        'repeat_target_click_count':int((bytarget-1).clip(lower=0).sum()),'rapid_click_burst_count':rapid_bursts(clickdf)[0],
        'field_revisit_count':returns,'input_change_count':sum(e['event_type']=='input_change' for e in events),
        'scroll_bout_count':bout,'scroll_direction_change_count':scroll_turns,
        'interaction_gap_p95_ms':float(np.quantile(gaps,.95)) if gaps else None,
        'idle_gap_proxy_count':sum(g>5000 for g in gaps),'idle_gap_proxy_total_ms':sum(g for g in gaps if g>5000),
        'hidden_duration_ms':hidden_ms,'visible_duration_ms':duration-hidden_ms,
        'page_backtrack_count':sum(e['event_type']=='page_step_change' and e['metadata']['direction']=='back' for e in events) if attempt['task_family']=='appointment' else None,
    })
    return row
