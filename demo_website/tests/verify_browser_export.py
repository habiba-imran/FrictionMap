"""Independent checks against browser-generated CSVs, not scenario labels as difficulty."""
import json
import os
import sys
from pathlib import Path
import pandas as pd

scenario,*ids=sys.argv[1:]
root=Path(os.environ.get('FRICTIONMAP_BROWSER_EXPORT','test-results/e2e-exports'))
events=pd.read_csv(root/'synthetic/events.csv')
features=pd.read_csv(root/'synthetic/task_features.csv')
for attempt_id in ids:
    g=events[events.task_attempt_id==attempt_id].sort_values('sequence_no')
    row=features[features.task_attempt_id==attempt_id].iloc[0]
    assert row.capture_valid
    assert g.event_type.iloc[0]=='task_start' and g.event_type.iloc[-1]=='task_end'
    assert g.timestamp.iloc[0]==0 and row.duration_ms==g.timestamp.iloc[-1]
    assert list(g.sequence_no)==list(range(1,len(g)+1))
    assert row.click_count==(g.event_type=='click').sum()
    assert row.keypress_count==(g.event_type=='keydown').sum()
    assert row.validation_error_count==(g.event_type=='validation_error').sum()
    assert row.submit_attempt_count==(g.event_type=='submit_attempt').sum()
    results=[json.loads(m)['result'] for m in g.loc[g.event_type=='submit_result','metadata']]
    assert row.failed_submit_count==sum(r!='success' for r in results)
    assert pd.isna(row.difficulty_binary) and pd.isna(row.difficulty_rating_1_5)
    assert row.study_mode=='synthetic' and row.scenario_id==scenario
    if scenario=='smooth':assert row.failed_submit_count==0 and row.validation_error_count==0
    if scenario=='validation':assert row.validation_error_count>0 and row.failed_submit_count>0
    if scenario=='repeated' and row.task_family=='profile':assert row.rapid_click_burst_count>=1 and row.field_revisit_count>=1
    if scenario=='slow':assert row.idle_gap_proxy_count>=1 and row.idle_gap_proxy_total_ms>5000
    if scenario=='backtracking' and row.task_family=='appointment':assert row.page_backtrack_count==2
assert pd.read_csv(root/'human/events.csv').empty
assert pd.read_csv(root/'human/labeled_training.csv').empty
print(f'PASS: {scenario}, {len(ids)} real browser attempt streams reconcile with CSV features; no human labels generated')
