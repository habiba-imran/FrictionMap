"""Offline recommendation demonstrations and frozen synthetic descriptive analysis."""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import sys

from demo_website.backend.contracts import Event
from scripts import struggle_cli
from scripts.recommendation_engine import (DEFAULT_PRIORITY, LIMITATION, PRIORITY_VERSION, SCHEMA, TEMPLATE_VERSION,
    aggregate_attempts, recommend_attempt, template_registry)
from scripts.struggle_detection import analyze_attempt
from scripts.struggle_examples import Example, make_example

ROOT=Path(__file__).resolve().parents[1]


def _hash(path): return hashlib.sha256(path.read_bytes()).hexdigest()


def _context(attempt, variant='A'):
    return {'project_id':'frictionmap-study','element_namespace':'custom-1.0',
            'task_context':attempt['task_family'],'variant_id':variant,'session_id':attempt['session_id']}


def _envelope(attempt,events,state='active',variant='A'):
    return {'detector':analyze_attempt(attempt,events,withdrawal_state=state),
            'context':_context(attempt,variant),'withdrawal_state':state}


def _repeated(name,element='profile.help'):
    ex=Example(name)
    for t in (100,400,900): ex.add('click',t,element,{'button':'primary'})
    return ex.finish()


def demo(name):
    if name in ('normal','repeated-click','validation-error','submission-friction','incomplete'):
        a,e=make_example(name)
    elif name=='revisits':
        ex=Example(name);ex.add('focusin',10,'profile.name')
        for i in range(2):
            ex.add('focusin',100+i*100,'profile.email').add('focusin',101+i*100,'profile.name')
        a,e=ex.finish()
    elif name=='navigation':
        ex=Example(name,'appointment')
        for i in range(2):
            ex.add('page_step_change',100+i*100,None,{'from_step':1,'to_step':2,'direction':'next'})
            ex.add('page_step_change',101+i*100,None,{'from_step':2,'to_step':1,'direction':'back'})
        a,e=ex.finish()
    elif name=='withdrawn':
        a,e=make_example('repeated-click')
        return recommend_attempt(analyze_attempt(a,e,withdrawal_state='withdrawn'),withdrawal_state='withdrawn',context=_context(a))
    elif name=='aggregation':
        cases=[_repeated('aggregate-first'),_repeated('aggregate-second'),make_example('normal')]
        return aggregate_attempts([_envelope(a,e) for a,e in cases])
    elif name=='unrelated':
        ex=Example('unrelated')
        for offset,key in ((100,'profile.help'),(4000,'profile.submit')):
            for t in (offset,offset+100,offset+200): ex.add('click',t,key,{'button':'primary'})
        a,e=ex.finish()
    else: raise ValueError('Unknown demonstration')
    envelope=_envelope(a,e)
    return recommend_attempt(envelope['detector'],withdrawal_state='active',context=envelope['context'])


def synthetic_summary():
    """Check the complete Step 14 baseline, then analyze the underlying events again."""
    baseline_path=ROOT/'results/step14/synthetic_summary.json'
    saved=json.loads(baseline_path.read_text(encoding='utf-8'))
    fresh=struggle_cli.synthetic_summary()
    if saved!=fresh:
        raise ValueError('Step 14 baseline differs from the saved full summary')
    data=struggle_cli.DATA
    attempts=struggle_cli._rows(data/'attempts.csv'); events=struggle_cli._rows(data/'events.csv')
    grouped=defaultdict(list)
    for row in events:
        e={k:row[k] for k in Event.model_fields}
        e['sequence_no']=int(e['sequence_no']);e['timestamp']=int(e['timestamp'])
        e['element_key']=e['element_key'] or None;e['metadata']=json.loads(e['metadata'])
        grouped[e['task_attempt_id']].append(e)
    items=[];by_category=Counter();by_task=defaultdict(Counter);scope=Counter(); partial_recs=0
    raw=0;consolidated=0;with_recs=0;without=0;unavailable=Counter();eligible_sessions=set();affected_sessions=set()
    for row in sorted(attempts,key=lambda x:x['task_attempt_id']):
        a={k:row[k] for k in ('task_attempt_id','participant_id','session_id','task_family','terminal_status')}
        a['duration_ms']=int(row['duration_ms']) if row['duration_ms'] else None
        item=_envelope(a,grouped[a['task_attempt_id']],variant=row['variant_id'])
        rec=recommend_attempt(item['detector'],withdrawal_state='active',context=item['context'])
        if rec['status'] not in ('recommendations','no_recommendations'):
            unavailable[rec['status']]+=1
            if rec['status'] in ('invalid_input','unsupported_detector_schema','unsupported_rule_version','unknown_recommendation_mapping'):
                raise ValueError('Step 14 output rejected by recommendation validation')
        else:
            raw+=rec['raw_finding_count'];consolidated+=len(rec['recommendations'])
            eligible_sessions.add(row['session_id'])
            by_task[row['task_family']+'/'+row['variant_id']]['eligible_attempts']+=1
            if rec['recommendations']:
                with_recs+=1;by_task[row['task_family']+'/'+row['variant_id']]['attempts_with_recommendations']+=1
                affected_sessions.add(row['session_id'])
            else: without+=1
            for x in rec['recommendations']:
                by_category[x['template_id']]+=1
                by_task[row['task_family']+'/'+row['variant_id']]['recommendations']+=1
                scope['element' if x['element_key'] else 'task']+=1
                partial_recs+=int(x['partial_evidence'])
        items.append(item)
    aggregate=aggregate_attempts(items,reference_limit=0)
    if aggregate['status']!='ok': raise ValueError('Synthetic aggregation failed')
    # Only publish safe grouping and counts, never per-attempt, session, event or finding IDs.
    groups=[]; priorities=Counter(); aggregate_categories=Counter()
    for a in aggregate['aggregates']:
        priorities[a['priority']['level']]+=1;aggregate_categories[a['template_id']]+=1
        groups.append({k:a[k] for k in ('template_id','task_context','variant_id','element_key','eligible_attempts',
            'affected_attempts','eligible_sessions','affected_sessions','recurrence','partial_attempts','max_severity')}
            | {'priority':a['priority']['level'],'limited_support':a['priority']['limited_support'],
               'element_exposure_denominator':None})
    return {'analysis':'descriptive_synthetic_software_only', 'schema_version':SCHEMA,'template_version':TEMPLATE_VERSION,
        'priority_policy_version':PRIORITY_VERSION,'priority_policy':asdict(DEFAULT_PRIORITY),
        'source_rule_version':fresh['rule_version'],'source_config_sha256':fresh['config_sha256'],
        'step14_baseline_reproduced':True,
        'step14_summary_sha256':_hash(baseline_path),'input_sha256':fresh['input_sha256'],
        'code_sha256':{p.relative_to(ROOT).as_posix():_hash(p) for p in [ROOT/'scripts/recommendation_engine.py',
            ROOT/'scripts/recommendation_cli.py',ROOT/'scripts/struggle_detection.py',ROOT/'scripts/struggle_cli.py']},
        'attempts_available':len(attempts),'eligible_attempts':aggregate['eligible_attempts'],
        'eligible_sessions':len(eligible_sessions),'affected_sessions':len(affected_sessions),
        'attempts_with_recommendations':with_recs,'attempts_without_recommendations':without,
        'unavailable_attempts':dict(sorted(unavailable.items())),'raw_findings_consumed':raw,
        'attempt_level_recommendations':consolidated,'findings_consolidated':raw-consolidated,
        'recommendations_by_category':dict(sorted(by_category.items())),
        'recommendations_by_scope':dict(sorted(scope.items())), 'partial_evidence_recommendations':partial_recs,
        'by_task_family_variant':{k:dict(sorted(v.items())) for k,v in sorted(by_task.items())},
        'aggregate_recommendations':len(groups),'aggregate_by_category':dict(sorted(aggregate_categories.items())),
        'aggregate_priority':dict(sorted(priorities.items())),'aggregate_scope_results':groups,
        'denominator':'All eligible attempts in the same project, element namespace, task, variant and rule configuration.',
        'limitations':[LIMITATION,'Synthetic data are not human annotations or evidence of recommendation effectiveness.',
            'Element exposure was not measured. Sessions are not verified unique human participants.',
            'Aggregated records share evidence; counts do not establish distinct defects.']}


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);sub=parser.add_subparsers(dest='command',required=True)
    sub.add_parser('templates');sub.add_parser('limitations')
    d=sub.add_parser('demo');d.add_argument('scenario',choices=['normal','repeated-click','validation-error','submission-friction',
        'revisits','navigation','incomplete','withdrawn','aggregation','unrelated'])
    s=sub.add_parser('synthetic');s.add_argument('--output',type=Path)
    args=parser.parse_args(argv)
    try:
        if args.command=='templates': result=template_registry()
        elif args.command=='limitations': result={'limitations':LIMITATION,'trusted_caller':'Validate authorization and withdrawal server-side; structural checks cannot prove evidence authenticity.',
            'current_detector_scope':'profile and appointment only','exposure':'No element-exposure denominator is available.'}
        elif args.command=='demo': result=demo(args.scenario)
        else:
            if args.output:
                target=args.output.resolve()
                if not target.is_relative_to((ROOT/'results/step15').resolve()) or target.suffix.lower()!='.json' or target.exists():
                    raise ValueError('Use a new JSON file under results/step15')
            result=synthetic_summary()
        payload=json.dumps(result,indent=2,sort_keys=True,allow_nan=False)+'\n'
        if args.command=='synthetic' and args.output:
            target.parent.mkdir(parents=True,exist_ok=True)
            with target.open('x',encoding='utf-8',newline='\n') as stream:stream.write(payload)
        print(payload,end='');return 0
    except (ValueError,KeyError,OSError,TypeError) as exc:
        print(f'Step 15: FAIL: {exc}',file=sys.stderr);return 1


if __name__=='__main__': raise SystemExit(main())
