"""Demonstrate Step 14 rules or summarize the existing frozen synthetic dataset."""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
import math
from pathlib import Path
import sys

from demo_website.backend.contracts import Event
from demo_website.backend.features import PREDICTORS, extract_features
from scripts.struggle_detection import DEFAULT_CONFIG, RULES, UNSUPPORTED, VERSION, analyze_attempt, config_id, rule_registry
from scripts.struggle_examples import make_example

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/'datasets/final/synthetic'


def _hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _rows(path):
    with path.open(encoding='utf-8',newline='') as stream:
        return list(csv.DictReader(stream))


def synthetic_summary():
    """Analyze only the hash-verified, pre-existing synthetic export, never QA or human files."""
    manifest=json.loads((ROOT/'datasets/source_manifest.json').read_text(encoding='utf-8'))
    paths={name:DATA/name for name in ('attempts.csv','events.csv','task_features.csv')}
    hashes={name:_hash(path) for name,path in paths.items()}
    if any(manifest.get(path.relative_to(ROOT).as_posix()) != hashes[name] for name,path in paths.items()):
        raise ValueError('Synthetic input hash does not match the trusted manifest')
    attempts=_rows(paths['attempts.csv']); features=_rows(paths['task_features.csv']); events=_rows(paths['events.csv'])
    amap={a['task_attempt_id']:a for a in attempts}; fmap={f['task_attempt_id']:f for f in features}
    if len(amap)!=len(attempts) or len(fmap)!=len(features) or set(amap)!=set(fmap):
        raise ValueError('Synthetic attempts and feature rows are not one-to-one')
    grouped=defaultdict(list); ids=set()
    for row in events:
        if row['study_mode']!='synthetic' or row['task_attempt_id'] not in amap or row['event_id'] in ids:
            raise ValueError('Invalid synthetic event provenance, reference or duplicate ID')
        ids.add(row['event_id'])
        e={k:row[k] for k in Event.model_fields}
        e['sequence_no']=int(e['sequence_no']); e['timestamp']=int(e['timestamp'])
        e['element_key']=e['element_key'] or None; e['metadata']=json.loads(e['metadata'])
        grouped[e['task_attempt_id']].append(e)
    rule_counts=Counter(); severity_counts=Counter(); scope_counts=Counter(); statuses=Counter()
    by_task=defaultdict(lambda:Counter()); with_findings=0; overlaps=0; outcomes=Counter(); unavailable=Counter()
    for aid,a in sorted(amap.items()):
        f=fmap[aid]
        if a['study_mode']!='synthetic' or f['study_mode']!='synthetic' or any(f.get(k) for k in ('difficulty_rating_1_5','difficulty_rating_1_7','difficulty_binary')):
            raise ValueError('Synthetic input has unexpected provenance or labels')
        if any(a[k]!=f[k] for k in ('participant_id','session_id','task_family','variant_id','terminal_status','capture_valid')):
            raise ValueError('Synthetic attempt metadata differs from feature row')
        attempt={k:a[k] for k in ('task_attempt_id','participant_id','session_id','task_family','terminal_status')}
        attempt['duration_ms']=int(a['duration_ms']) if a['duration_ms'] else None
        # These frozen records are simulation-only, not relabeled QA or human sessions.
        result=analyze_attempt(attempt,grouped[aid],withdrawal_state='active')
        statuses[result['status']]+=1
        outcomes[a['terminal_status']]+=1
        if result['status']=='invalid_input':
            raise ValueError('Synthetic event stream violates the detector input contract')
        key=f"{a['task_family']}/{a['variant_id']}"
        by_task[key]['attempts']+=1
        if result['capture_valid']:
            by_task[key]['eligible']+=1
            if f['capture_valid']!='True': raise ValueError('Capture validity mismatch with prepared feature row')
            # Reuse the authoritative extractor and compare all 19 saved feature cells,
            # including not-applicable nulls, without modifying the dataset.
            calculated=extract_features(attempt,grouped[aid])
            for feature in PREDICTORS:
                expected=f[feature]; actual=calculated[feature]
                if not expected:
                    if actual is not None and not (isinstance(actual,float) and math.isnan(actual)):
                        raise ValueError('Prepared feature missingness mismatch')
                elif actual is None or not math.isclose(float(expected),float(actual),rel_tol=1e-9,abs_tol=1e-8):
                    raise ValueError('Prepared synthetic feature does not match extractor')
        else:
            by_task[key]['unavailable']+=1
            unavailable[result['reason']]+=1
            if f['capture_valid']=='True': raise ValueError('Capture validity mismatch with prepared feature row')
        if result['findings']:
            with_findings+=1;by_task[key]['attempts_with_findings']+=1
        overlaps+=len(result['overlap_groups'])
        for item in result['findings']:
            rule_counts[item['rule_id']]+=1;severity_counts[item['severity']]+=1
            scope_counts['element' if item['element_key'] else 'task']+=1
            by_task[key]['findings']+=1
    eligible=sum(v['eligible'] for v in by_task.values())
    return {'analysis':'descriptive_synthetic_software_only', 'rule_version':VERSION,
        'config_sha256':config_id(DEFAULT_CONFIG), 'input_sha256':hashes,
        'total_attempts':len(attempts),'eligible_attempts':eligible,
        'unavailable_attempts':len(attempts)-eligible,'unavailable_reasons':dict(sorted(unavailable.items())),
        'terminal_statuses':dict(sorted(outcomes.items())),'statuses':dict(sorted(statuses.items())),
        'attempts_with_findings':with_findings,'findings_by_rule':{k:rule_counts[k] for k in RULES},
        'findings_by_severity':{k:severity_counts[k] for k in ('Low','Moderate','High')},
        'findings_by_scope':{k:scope_counts[k] for k in ('element','task')},
        'overlap_groups':overlaps,'feature_cells_rechecked':eligible*len(PREDICTORS),
        'code_sha256':{str(p.relative_to(ROOT)).replace('\\','/'):_hash(p) for p in (
            ROOT/'scripts/struggle_detection.py',ROOT/'scripts/struggle_cli.py',
            ROOT/'demo_website/backend/features.py',ROOT/'demo_website/backend/contracts.py',
            ROOT/'scripts/feature_engineering/feature_extraction.py')},
        'by_task_family_variant':{k:dict(sorted(v.items())) for k,v in sorted(by_task.items())},
        'unsupported_rules':UNSUPPORTED,
        'limitations':['Synthetic behavior is not a human struggle label.',
            'Counts are provisional rule detections, not precision, recall, accuracy or causal evidence.',
            'Findings with shared events are linked; finding totals are not independent issue totals.']}


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='command',required=True)
    demo=sub.add_parser('demo');demo.add_argument('scenario',choices=['normal','repeated-click','validation-error','submission-friction','incomplete'])
    sub.add_parser('registry')
    syn=sub.add_parser('synthetic');syn.add_argument('--output',type=Path,help='New JSON file under results/step14/')
    args=parser.parse_args(argv)
    try:
        if args.command=='demo':
            a,e=make_example(args.scenario); result=analyze_attempt(a,e,withdrawal_state='active')
        elif args.command=='registry':
            result=rule_registry()
        else:
            if args.output:
                target=args.output.resolve()
                if not target.is_relative_to((ROOT/'results/step14').resolve()) or target.suffix.lower()!='.json':
                    raise ValueError('Output must be a new JSON file under results/step14')
                if target.exists(): raise ValueError('Output already exists; choose a new name')
            result=synthetic_summary()
        payload=json.dumps(result,indent=2,sort_keys=True,allow_nan=False)+'\n'
        if args.command=='synthetic' and args.output:
            target.parent.mkdir(parents=True,exist_ok=True)
            with target.open('x',encoding='utf-8',newline='\n') as stream: stream.write(payload)
        print(payload,end='')
        return 0
    except (ValueError,KeyError,OSError,TypeError,json.JSONDecodeError) as exc:
        print(f'Step 14: FAIL: {exc}',file=sys.stderr);return 1


if __name__=='__main__':
    raise SystemExit(main())
