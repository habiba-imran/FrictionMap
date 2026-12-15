"""Pure aggregation of authorized persisted attempt analytics, never model inference."""
from collections import Counter, defaultdict
import hashlib
import json
from scripts.recommendation_engine import priority_for, SEVERITIES

RULES = {'R01', 'R02', 'R03', 'R04', 'R05', 'R08'}
CATEGORY_RULES = {'REC01': {'R01', 'R02'}, 'REC02': {'R03'}, 'REC03': {'R04'},
                  'REC04': {'R05'}, 'REC05': {'R08'}}
LIMITATION = ('Task-scope recurrence, not an element exposure rate, probability, '
              'proof of a defect, or a validated usability measure.')


def result(row):
    return row.get('analytics') or {}


def capture(row):
    return result(row).get('capture', {})


def prediction(row):
    return result(row).get('prediction', {})


def detector(row):
    return result(row).get('detection', {})


def recommendations(row):
    return result(row).get('recommendations', {})


def eligible(row, rules):
    d = detector(row)
    return (capture(row).get('capture_valid') is True and
            d.get('status') in ('no_findings', 'findings_detected') and
            all(d.get('available_rules', {}).get(rule) is True for rule in rules))


def difficulty(rows):
    values = [prediction(r) for r in rows if prediction(r).get('available') is True]
    categories = Counter(x['interpretation']['difficulty_level'] for x in values)
    reasons = Counter((prediction(r).get('reason') or ('not_processed' if not result(r) else 'unavailable'))
                      for r in rows if prediction(r).get('available') is not True)
    n = len(values)
    return {'available': n, 'unavailable': len(rows)-n, 'cohort_attempts': len(rows),
            'coverage': n / len(rows) if rows else None,
            'unavailable_reasons': dict(sorted(reasons.items())),
            'mean_raw': sum(x['interpretation']['raw_prediction'] for x in values)/n if n else None,
            'mean_bounded': sum(x['interpretation']['bounded_score'] for x in values)/n if n else None,
            'categories': {k: {'count': categories[k], 'proportion': categories[k]/n if n else None}
                           for k in ('Low', 'Moderate', 'High')},
            'outside_training_range': sum(bool(x.get('outside_training_range')) for x in values),
            'models': sorted({x['model_sha256'] for x in values}),
            'interpretation_policies': sorted({x['interpretation']['policy_version'] for x in values}),
            'limitation': 'Experimental predictions, not human-reported difficulty or accuracy.'}


def overview(rows, sessions_created):
    states=Counter(r['status'] for r in rows)
    process=Counter(r['processing_status'] for r in rows)
    finalized=sum(v for k,v in states.items() if k!='active')
    predictions=sum(prediction(r).get('available') is True for r in rows)
    return {'sessions_created_in_range': sessions_created,
            'sessions_represented_by_attempts': len({r['visitor_session_id'] for r in rows}),
            'attempts': len(rows), 'terminal_states': {k:states[k] for k in
                ('active','completed','failed','abandoned','timed_out','incomplete','invalid')},
            'processing_states': {k:process[k] for k in
                ('not_ready','pending','processing','completed','partial','unavailable','failed')},
            'capture_valid': sum(capture(r).get('capture_valid') is True for r in rows),
            'capture_invalid': sum(capture(r).get('capture_valid') is False for r in rows),
            'capture_not_evaluated': sum(capture(r).get('capture_valid') is None for r in rows),
            'completion': {'numerator':states['completed'], 'denominator':finalized,
                           'rate':states['completed']/finalized if finalized else None},
            'prediction_available':predictions, 'prediction_unavailable':len(rows)-predictions,
            'attempts_with_findings':sum(bool(detector(r).get('findings')) for r in rows),
            'attempts_with_recommendations':sum(bool(recommendations(r).get('recommendations')) for r in rows)}


def finding_groups(rows):
    groups=defaultdict(list)
    for r in rows:
        d=detector(r)
        for f in d.get('findings', []):
            key=(r['task_id'],r['instrumentation_version'],d.get('rule_version'),d.get('config_sha256'),
                 f['rule_id'],f.get('element_key'),f['severity'],f['partial_evidence'])
            groups[key].append((r,f))
    out=[]
    for key, items in sorted(groups.items(),key=lambda x:str(x[0])):
        task,version,rule_version,config,rule,element,severity,partial=key
        scope=[r for r in rows if r['task_id']==task and r['instrumentation_version']==version and
               detector(r).get('config_sha256')==config and detector(r).get('rule_version')==rule_version and eligible(r,{rule})]
        attempts={r['id'] for r,_ in items}; sessions={r['visitor_session_id'] for r,_ in items}
        out.append({'task_id':task,'instrumentation_version':version,'detector_version':rule_version,
                    'config_sha256':config,'rule_id':rule,'element_id':element,'severity':severity,
                    'partial_evidence':partial,'finding_count':len(items),'affected_attempts':len(attempts),
                    'affected_sessions':len(sessions),'eligible_attempts':len(scope),
                    'attempt_proportion':len(attempts)/len(scope) if scope else None,
                    'overlapping_findings':sum(any(f['finding_id'] in g['finding_ids'] for g in detector(r).get('overlap_groups',[])) for r,f in items),
                    'limitation':LIMITATION})
    return out


def recommendation_groups(rows, project_id):
    groups=defaultdict(list)
    for r in rows:
        d=detector(r)
        for rec in recommendations(r).get('recommendations',[]):
            key=(r['task_id'],r['instrumentation_version'],rec['template_id'],rec.get('element_key'),
                 d.get('rule_version'),d.get('config_sha256'),rec['template_version'])
            groups[key].append((r,rec))
    output=[]
    for key,items in sorted(groups.items(),key=lambda x:str(x[0])):
        task,version,category,element,rule_version,config,template_version=key
        required=CATEGORY_RULES.get(category)
        if required is None: continue
        scope=[r for r in rows if r['task_id']==task and r['instrumentation_version']==version and
               detector(r).get('rule_version')==rule_version and detector(r).get('config_sha256')==config and
               recommendations(r).get('template_version')==template_version and eligible(r,required)]
        eligible_ids={r['id'] for r in scope}
        items=[(r,rec) for r,rec in items if r['id'] in eligible_ids]
        if not items: continue
        affected={r['id'] for r,_ in items};sessions={r['visitor_session_id'] for r,_ in items}
        partial_affected={r['id'] for r,rec in items if rec.get('partial_evidence') is True}
        partial_eligible={r['id'] for r in scope if detector(r).get('evidence_scope')=='partial_terminal_outcome'}
        highest=max((rec['max_severity'] for _,rec in items),key=SEVERITIES.get)
        priority=priority_for(highest,len(affected),len(scope))
        priority['partial_evidence_attempts']=len(partial_affected)
        priority['partial_evidence_note']=('Some affected attempts have partial evidence; interpret priority cautiously.'
                                           if partial_affected else None)
        identity=hashlib.sha256(json.dumps([project_id,*key],separators=(',',':')).encode()).hexdigest()
        finding_ids=sorted({f for _,rec in items for f in rec['source_finding_ids']})
        event_ids=sorted({e for _,rec in items for e in rec['event_ids']})
        example=items[0][1]
        output.append({'aggregate_id':identity,'task_id':task,'instrumentation_version':version,
                       'template_id':category,'template_version':template_version,'element_id':element,
                       'detector_version':rule_version,'config_sha256':config,'required_rules':sorted(required),
                       'affected_attempts':len(affected),'eligible_attempts':len(scope),
                       'affected_sessions':len(sessions),'eligible_sessions':len({r['visitor_session_id'] for r in scope}),
                       'partial_evidence_affected_attempts':len(partial_affected),
                       'partial_evidence_eligible_attempts':len(partial_eligible),
                       'attempt_recommendations':len(items), 'source_severity':highest,'priority':priority,
                       'supporting_rule_ids':sorted({rule for _,rec in items for rule in rec['supporting_rule_ids']}),
                       'source_attempt_ids':sorted(affected)[:20],
                       'source_recommendation_ids':sorted(rec['recommendation_id'] for _,rec in items)[:20],
                       'source_finding_ids':finding_ids[:20], 'source_event_ids':event_ids[:20],
                       'reference_limit':20,'source_finding_count':len(finding_ids),'source_event_count':len(event_ids),
                       'title':example['title'],'explanation':example['explanation'],
                       'investigation':example['investigation'],'potential_improvements':example['potential_improvements'],
                       'verify_after_change':example['verify_after_change'],
                       'limitation':LIMITATION})
    return output
