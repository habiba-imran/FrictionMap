"""Read-only progress for a named generation run; never touches the database."""
import argparse
from collections import Counter
import json
from pathlib import Path

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--run',type=Path,required=True)
args=parser.parse_args()
config=json.loads((args.run/'run_config.json').read_text(encoding='utf-8'))
entries=[]
log=args.run/'generation_log.jsonl'
if log.exists():
    for line in log.read_text(encoding='utf-8').splitlines():
        try:entries.append(json.loads(line))
        except json.JSONDecodeError:pass  # An append may be in progress; next read includes it.
counts=Counter(e['kind'] for e in entries)
result={'run_id':config['run_id'],'target_attempts':config['attempts'],'saved_workflows':counts['attempt_saved'],
        'participant_collection_failures':counts['participant_collection_failure'],'post_terminal_ui_recoveries':counts['post_terminal_ui_recovered'],
        'api_errors':counts['api_error'],'page_errors':counts['page_error'],'browser_request_failures':counts['browser_request_failed'],
        'last_recorded_at':entries[-1]['recorded_at'] if entries else None}
quality=args.run/'quality_report.json'
if quality.exists():result['quality_gate_passed']=json.loads(quality.read_text())['gate_passed']
print(json.dumps(result,indent=2))
