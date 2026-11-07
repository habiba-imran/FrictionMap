"""Independent replay arithmetic: no application feature function or ratings imported."""
from collections import Counter
import numpy as np
from schema import FIELDS,PREDICTORS,TERMINAL

def burst_episodes(clicks):
    """Union qualifying triple intervals; count disjoint connected components."""
    intervals=[]
    for end in range(2,len(clicks)):
        triple=clicks[end-2:end+1]
        if len({e['element_key'] for e in triple})==1 and triple[-1]['timestamp']-triple[0]['timestamp']<=1000:
            intervals.append((end-2,end))
    episodes,last=0,-1
    for first,end in intervals:
        episodes+=int(first>last)
        last=max(last,end)
    return episodes

def replay(attempt,events):
    events=sorted(events,key=lambda e:e['sequence_no'])
    if attempt['terminal_status'] not in TERMINAL:
        return {c:None for c in PREDICTORS}
    duration=events[-1]['timestamp']
    clicks=[e for e in events if e['event_type']=='click']
    counts=Counter(e['event_type'] for e in events)
    unique={e['element_key'] for e in events if e['event_type'] in {'click','focusin','input_change'} and e['element_key']}
    click_targets=Counter(e['element_key'] for e in clicks)
    returns,visited,previous_field=0,set(),None
    for e in events:
        if e['event_type']=='focusin' and e['element_key'] in FIELDS:
            field=e['element_key']
            if previous_field!=field:
                returns+=int(field in visited)
                visited.add(field)
            previous_field=field
    # Partition time into observed visibility segments, then calculate gaps locally.
    visible=events[0]['metadata']['visibility']=='visible'
    boundary=0
    hidden_ms=0
    segments=[]
    segment=[]
    for e in events:
        if e['event_type']=='visibility_change':
            new_visible=e['metadata']['state']=='visible'
            if new_visible!=visible:
                if not visible:hidden_ms+=e['timestamp']-boundary
                segments.append(segment)
                segment=[]
                boundary=e['timestamp']
                visible=new_visible
        if visible and e['event_type'] in {'click','keydown','focusin','input_change','scroll'}:
            segment.append(e['timestamp'])
    if not visible:hidden_ms+=duration-boundary
    segments.append(segment)
    gaps=[b-a for times in segments for a,b in zip(times,times[1:])]
    # Container starts at offset 0; page changes reset offset and direction.
    visible=events[0]['metadata']['visibility']=='visible'
    position,direction,prior_time=0,0,None
    bouts,turns=0,0
    for e in events:
        typ,m=e['event_type'],e['metadata']
        if typ=='visibility_change':
            new_visible=m['state']=='visible'
            if visible!=new_visible:
                prior_time,direction=None,0
            visible=new_visible
        if typ=='page_step_change':position,direction,prior_time=0,0,None
        if typ=='scroll' and visible:
            bouts+=int(prior_time is None or e['timestamp']-prior_time>250)
            delta=m['scroll_top']-position
            if abs(delta)>=2:
                new_direction=1 if delta>0 else -1
                turns+=int(direction!=0 and new_direction!=direction)
                direction=new_direction
            position=m['scroll_top']
            prior_time=e['timestamp']
    errors={(e['metadata']['validation_cycle_id'],e['element_key'],e['metadata']['rule']) for e in events if e['event_type']=='validation_error'}
    return {
        'duration_ms':duration,'click_count':len(clicks),'keypress_count':counts['keydown'],'unique_interacted_elements':len(unique),
        'validation_error_count':len(errors),'submit_attempt_count':counts['submit_attempt'],
        'failed_submit_count':sum(e['metadata']['result']!='success' for e in events if e['event_type']=='submit_result'),
        'repeat_target_click_count':sum(n-1 for n in click_targets.values()),'rapid_click_burst_count':burst_episodes(clicks),
        'field_revisit_count':returns,'input_change_count':counts['input_change'],'scroll_bout_count':bouts,'scroll_direction_change_count':turns,
        'interaction_gap_p95_ms':float(np.quantile(gaps,.95)) if gaps else None,
        'idle_gap_proxy_count':sum(g>5000 for g in gaps),'idle_gap_proxy_total_ms':sum(g for g in gaps if g>5000),
        'hidden_duration_ms':hidden_ms,'visible_duration_ms':duration-hidden_ms,
        'page_backtrack_count':sum(e['event_type']=='page_step_change' and e['metadata']['direction']=='back' for e in events) if attempt['task_family']=='appointment' else None,
    }
