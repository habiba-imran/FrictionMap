"""Product feature calculations with explicit capability-based missingness.

No historical study event identifiers are generated or changed. This adapter
is not an ingestion endpoint and callers must validate event scope themselves.
"""
from collections import Counter
import math
import numpy as np
import pandas as pd
from demo_website.backend.features import PREDICTORS
from scripts.feature_engineering.feature_extraction import rapid_bursts

VERSION='product-features-1.0'
PURPOSEFUL={'click','keydown','focusin','input_change','scroll'}


def extract_product_features(events,capabilities,fields=(),ordered_steps=()):
    """Return nullable 19-feature measurements; require complete boundaries.

    Events must already be strictly schema validated and authorized. Capability
    declarations describe the entire instrumented task, not merely observed
    event types; absent capabilities therefore never become numerical zeroes.
    """
    caps=set(capabilities); fields=set(fields); steps=list(ordered_steps)
    values={key:None for key in PREDICTORS}; issues=[]
    if not events or events[0].get('event_type')!='task_start' or events[0].get('elapsed_ms')!=0:
        issues.append('missing_start_boundary')
    if not events or events[-1].get('event_type')!='task_end': issues.append('missing_end_boundary')
    if sum(e.get('event_type')=='task_start' for e in events)!=1 or sum(e.get('event_type')=='task_end' for e in events)!=1:
        issues.append('boundary_count')
    if [e.get('sequence_no') for e in events]!=list(range(1,len(events)+1)): issues.append('sequence_gap')
    if any(a.get('elapsed_ms',0)>b.get('elapsed_ms',0) for a,b in zip(events,events[1:])): issues.append('timestamp_regression')
    starts=[e['submission_id'] for e in events if e.get('event_type')=='submit_attempt']
    ends=[e['submission_id'] for e in events if e.get('event_type')=='submit_result']
    if len(starts)!=len(set(starts)) or len(ends)!=len(set(ends)) or set(starts)!=set(ends): issues.append('submission_pairing')
    if issues:
        return {'feature_version':VERSION,'capture_valid':False,'capture_issues':issues,'features':values,
                'availability':{key:'invalid_capture' for key in values}}
    duration=events[-1]['elapsed_ms'];values['duration_ms']=duration
    clicks=[e for e in events if e['event_type']=='click']
    if 'click' in caps:
        values['click_count']=len(clicks)
        counts=Counter(e['element_id'] for e in clicks)
        values['repeat_target_click_count']=sum(max(n-1,0) for n in counts.values())
        clickdf=pd.DataFrame({'timestamp':[e['elapsed_ms'] for e in clicks],
                              'target_key':[e['element_id'] for e in clicks]})
        values['rapid_click_burst_count']=int(rapid_bursts(clickdf)[0])
    if 'keydown' in caps: values['keypress_count']=sum(e['event_type']=='keydown' for e in events)
    if {'click','focusin','input_change'}<=caps:
        values['unique_interacted_elements']=len({e['element_id'] for e in events if e['event_type'] in {'click','focusin','input_change'}})
    if 'validation_error' in caps:
        values['validation_error_count']=len({(e['validation_cycle_id'],e['element_id'],e['rule']) for e in events if e['event_type']=='validation_error'})
    if {'submit_attempt','submit_result'}<=caps:
        values['submit_attempt_count']=len(starts)
        values['failed_submit_count']=sum(e['result']!='success' for e in events if e['event_type']=='submit_result')
    if 'input_change' in caps: values['input_change_count']=sum(e['event_type']=='input_change' for e in events)
    seen=set();previous=None;returns=0
    hidden=events[0]['visibility']=='hidden';hidden_start=0 if hidden else None
    hidden_ms=0; previous_interaction=None; gaps=[];bout=0;last_scroll=None;position=0;sign=0;turns=0;backs=0
    for e in events:
        typ=e['event_type']; t=e['elapsed_ms']
        if typ=='visibility_change':
            new_hidden=e['state']=='hidden'
            if new_hidden!=hidden:
                if new_hidden: hidden_start=t
                else: hidden_ms+=t-hidden_start;hidden_start=None
                hidden=new_hidden;previous_interaction=None;last_scroll=None;sign=0
        if typ=='focusin' and e['element_id'] in fields:
            key=e['element_id']
            if key!=previous: returns+=int(key in seen);seen.add(key)
            previous=key
        if typ in PURPOSEFUL and not hidden:
            if previous_interaction is not None: gaps.append(t-previous_interaction)
            previous_interaction=t
        if typ=='page_step_change':
            last_scroll=None;position=0;sign=0
            backs+=int(e['to_step']<e['from_step'])
        if typ=='scroll' and not hidden:
            bout+=int(last_scroll is None or t-last_scroll>250)
            new_position=e['scroll_top'];delta=new_position-position
            if abs(delta)>=2:
                new_sign=1 if delta>0 else -1
                turns+=int(sign!=0 and new_sign!=sign);sign=new_sign
            position=new_position;last_scroll=t
    if hidden and hidden_start is not None: hidden_ms+=duration-hidden_start
    if 'focusin' in caps: values['field_revisit_count']=returns
    if {'scroll','visibility_change','page_step_change'}<=caps:
        values['scroll_bout_count']=bout;values['scroll_direction_change_count']=turns
    if PURPOSEFUL|{'visibility_change'}<=caps:
        values['interaction_gap_p95_ms']=float(np.quantile(gaps,.95)) if gaps else None
        values['idle_gap_proxy_count']=sum(g>5000 for g in gaps)
        values['idle_gap_proxy_total_ms']=sum(g for g in gaps if g>5000)
    if 'visibility_change' in caps:
        values['hidden_duration_ms']=hidden_ms;values['visible_duration_ms']=duration-hidden_ms
    if 'page_step_change' in caps and len(steps)>=2: values['page_backtrack_count']=backs
    assert all(v is None or (isinstance(v,(int,float)) and math.isfinite(v)) for v in values.values())
    availability={key:('available' if value is not None else 'capability_unavailable') for key,value in values.items()}
    if values['interaction_gap_p95_ms'] is None and PURPOSEFUL|{'visibility_change'}<=caps:
        availability['interaction_gap_p95_ms']='insufficient_visible_interactions'
    if values['page_backtrack_count'] is None and 'page_step_change' in caps and len(steps)<2:
        availability['page_backtrack_count']='ordered_flow_unavailable'
    return {'feature_version':VERSION,'capture_valid':True,'capture_issues':[],'features':values,'availability':availability}
