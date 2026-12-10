"""Step 15: provisional recommendations from trusted Step 14 observations.

Structural checks cannot prove an observation, consent, scope, or withdrawal
assertion is authentic. A trusted caller must supply freshly authorized data.
No models, HTTP services, user content, or predicted difficulty are required.
"""
from __future__ import annotations
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
import hashlib
import json
import re
from uuid import UUID

from demo_website.backend.contracts import CONTROLS, FIELDS
from scripts.difficulty_interpretation import interpret_score
from scripts.struggle_detection import RuleConfig, VERSION as RULE_VERSION, RULES, UNSUPPORTED, config_id, severity, _overlaps

SCHEMA='step15-result-1.0'
TEMPLATE_VERSION='step15-templates-1.0'
PRIORITY_VERSION='step15-priority-1.0'
SEVERITIES={'Low':0,'Moderate':1,'High':2}
RULE_TEMPLATE={'R01':'REC01','R02':'REC01','R03':'REC02','R04':'REC03','R05':'REC04','R08':'REC05'}
CURRENT_CONTEXTS={key.split('.')[0] for key in CONTROLS if not key.startswith('task.')}
LIMITATION=('A provisional investigation hypothesis, not proof of confusion, intent, a defect, '
            'accessibility compliance or improvement effectiveness.')

TEMPLATES={
 'REC01':{'rules':['R01','R02'],'scope':'element','title':'Investigate control feedback',
  'explanation':'Repeated clicks on an observed control may warrant a responsiveness review.',
  'investigate':['Check response timing and visible feedback.','Investigate legitimate reasons for repeated clicks.'],
  'improvements':['Consider clear processing and completion feedback.','Consider duplicate-action safeguards only when the control semantics justify them.'],
  'verify':'Recheck response feedback and repeat interactions in a suitable follow-up.'},
 'REC02':{'rules':['R03'],'scope':'field','title':'Review field validation guidance',
  'explanation':'Repeated validation cycles were recorded for this field.',
  'investigate':['Review requirements, format guidance and validation timing.','Review error identification and accessible messages.'],
  'improvements':['Consider actionable inline guidance and preserve entered information.'],
  'verify':'Check the field using valid and invalid examples and accessible interaction methods.'},
 'REC03':{'rules':['R04'],'scope':'task','title':'Review submission feedback and recovery',
  'explanation':'Repeated blocked or failed submission results were recorded for this task.',
  'investigate':['Inspect validation and submission handling without assuming a cause.','Check whether feedback explains the next action.'],
  'improvements':['Consider actionable feedback, information preservation and suitable retry options.'],
  'verify':'Exercise expected failure and recovery paths in a controlled test.'},
 'REC04':{'rules':['R05'],'scope':'field','title':'Review field clarity and organization',
  'explanation':'Repeated returns to this field were observed; returning may be intentional.',
  'investigate':['Review the field label, instructions, examples and format.','Investigate legitimate reasons for returning to the field.'],
  'improvements':['Consider clearer guidance and form organization.'],
  'verify':'Observe whether the guidance is understandable in an appropriate follow-up.'},
 'REC05':{'rules':['R08'],'scope':'task','title':'Review appointment navigation and task flow',
  'explanation':'Repeated backward transitions were observed in the appointment task.',
  'investigate':['Review step labels and reasons for backtracking.','Check task progress and whether prior entries are preserved.'],
  'improvements':['Consider clearer navigation and appropriate progress feedback.'],
  'verify':'Exercise forward and backward navigation and verify saved inputs.'},
}


def template_registry():
    return {'schema_version':SCHEMA,'template_version':TEMPLATE_VERSION,
            'templates':{key:{'template_id':key,'version':TEMPLATE_VERSION,**value,'limitations':LIMITATION,
                         'applicable_contexts':['appointment'] if key=='REC05' else sorted(CURRENT_CONTEXTS),
                         'conditions':'Eligible validated Step 14 evidence and trusted active withdrawal state.'}
                         for key,value in sorted(TEMPLATES.items())}}


@dataclass(frozen=True)
class PriorityPolicy:
    minimum_eligible: int=3
    minimum_affected: int=2
    moderate_recurrence: float=0.25
    high_recurrence: float=0.5

    def __post_init__(self):
        if type(self.minimum_eligible) is not int or type(self.minimum_affected) is not int or self.minimum_eligible < 2 or self.minimum_affected < 2:
            raise ValueError('Support thresholds must be integers of at least two')
        if (isinstance(self.moderate_recurrence,bool) or isinstance(self.high_recurrence,bool) or
            not isinstance(self.moderate_recurrence,(int,float)) or not isinstance(self.high_recurrence,(int,float)) or
            not (0 < self.moderate_recurrence <= self.high_recurrence <= 1)):
            raise ValueError('Invalid recurrence boundaries')


DEFAULT_PRIORITY=PriorityPolicy()


def _hash(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def _valid_uuid(value):
    if not isinstance(value,str): raise ValueError('Invalid identifier')
    UUID(value)


def _scope(context):
    if not isinstance(context,dict) or set(context)!={'project_id','element_namespace','task_context','variant_id','session_id'}:
        raise ValueError('Missing or unexpected trusted context')
    for k in ('project_id','element_namespace'):
        if not isinstance(context[k],str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,63}',context[k]):
            raise ValueError('Invalid scope')
    if context['task_context'] not in CURRENT_CONTEXTS:
        raise ValueError('Unsupported detector task context')
    if context['variant_id'] is not None and (not isinstance(context['variant_id'],str) or
            not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,31}',context['variant_id'])):
        raise ValueError('Invalid variant')
    if context['session_id'] is not None: _valid_uuid(context['session_id'])
    return dict(context)


def _validate_detector(d, context):
    if not isinstance(d,dict): raise ValueError('Invalid detector output')
    if d.get('schema_version')!='step14-result-1.0': raise ValueError('unsupported_detector_schema')
    if d.get('rule_version')!=RULE_VERSION: raise ValueError('unsupported_rule_version')
    _valid_uuid(d.get('task_attempt_id'))
    if d.get('status') not in ('findings_detected','no_findings') or d.get('capture_valid') is not True:
        raise ValueError('insufficient_evidence')
    terminal=d.get('terminal_status')
    if terminal not in ('completed','abandoned','failed','timeout'):
        raise ValueError('invalid_capture_status')
    partial=terminal!='completed'
    if d.get('evidence_scope')!=('partial_terminal_outcome' if partial else 'complete'):
        raise ValueError('invalid_capture_status')
    config=RuleConfig(**d['configuration'])
    cfg=config_id(config)
    if d.get('config_sha256')!=cfg: raise ValueError('configuration_mismatch')
    supported=d.get('supported_rules')
    if (not isinstance(supported,list) or len(supported)!=len(RULES) or set(supported)!=set(RULES) or
            d.get('unsupported_rules')!=UNSUPPORTED or d.get('unavailable_rules')!=
            ({'R08':'Not applicable to profile tasks'} if context['task_context']=='profile' else {})):
        raise ValueError('invalid_rule_availability')
    findings=d.get('findings')
    if not isinstance(findings,list) or (d['status']=='no_findings') != (len(findings)==0):
        raise ValueError('inconsistent_findings')
    ids=set()
    for f in findings:
        keys={'finding_id','task_attempt_id','issue_type','rule_id','rule_version','source_type','element_key','task_context','severity','evidence','event_ids','time_range_ms','explanation','limitations','partial_evidence'}
        if not isinstance(f,dict) or set(f)!=keys: raise ValueError('invalid_finding')
        rid=f['rule_id']
        if rid not in RULE_TEMPLATE: raise ValueError('unknown_recommendation_mapping')
        if f['rule_version']!=RULE_VERSION or f['source_type']!='rule_based' or f['issue_type']!=RULES[rid]: raise ValueError('invalid_finding')
        if f['task_attempt_id']!=d['task_attempt_id'] or f['task_context']!=context['task_context'] or f['partial_evidence'] is not partial:
            raise ValueError('finding_context_mismatch')
        element=f['element_key']
        if rid in ('R01','R02') and (element not in CONTROLS or not element.startswith((context['task_context']+'.','task.'))):
            raise ValueError('invalid_element')
        if rid in ('R03','R05') and (element not in FIELDS or not element.startswith(context['task_context']+'.')):
            raise ValueError('invalid_element')
        if rid in ('R04','R08') and element is not None: raise ValueError('invalid_element')
        if rid=='R08' and context['task_context']!='appointment': raise ValueError('invalid_context')
        event_ids=f['event_ids']
        if not isinstance(event_ids,list) or not event_ids or len(event_ids)!=len(set(event_ids)): raise ValueError('invalid_event_references')
        for event_id in event_ids: _valid_uuid(event_id)
        interval=f['time_range_ms']
        if not isinstance(interval,list) or len(interval)!=2 or any(type(x) is not int or x<0 for x in interval) or interval[0]>interval[1]: raise ValueError('invalid_evidence_range')
        ev=f['evidence']
        if not isinstance(ev,dict): raise ValueError('invalid_evidence')
        metric={'R01':'clicks','R02':'clicks','R03':'distinct_validation_cycles','R04':'failed_submission_results','R05':'field_returns','R08':'backward_transitions'}[rid]
        expected_keys={metric}|({'window_ms'} if rid in ('R01','R02') else {'linked_submission_results_included'} if rid=='R03' else set())
        if set(ev)!=expected_keys or type(ev[metric]) is not int or ev[metric]>len(event_ids): raise ValueError('invalid_evidence')
        count=ev[metric]; click=rid in ('R01','R02')
        if rid!='R03' and count!=len(event_ids): raise ValueError('invalid_evidence')
        if count < (config.click_low if click else config.count_low): raise ValueError('invalid_evidence')
        if rid in ('R01','R02') and ev['window_ms']!=(config.repeated_click_window_ms if rid=='R01' else config.rapid_click_window_ms): raise ValueError('invalid_evidence')
        if rid=='R03' and ev['linked_submission_results_included'] is not True: raise ValueError('invalid_evidence')
        if f['severity']!=severity(count,config.click_moderate if click else config.count_moderate,config.click_high if click else config.count_high):
            raise ValueError('invalid_severity')
        expected=_hash([RULE_VERSION,cfg,d['task_attempt_id'],rid,element,event_ids])
        if f['finding_id']!=expected or expected in ids: raise ValueError('duplicate_or_invalid_finding_id')
        ids.add(expected)
    supplied=d.get('overlap_groups')
    if not isinstance(supplied,list): raise ValueError('invalid_overlap')
    def groups(items):
        answer=[]
        for g in items:
            if not isinstance(g,dict) or set(g)!={'finding_ids','reason','evidence_cluster_count'} or g['reason']!='shared_event_evidence' or g['evidence_cluster_count']!=1:
                raise ValueError('invalid_overlap')
            members=g['finding_ids']
            if not isinstance(members,list) or len(members)<2 or len(set(members))!=len(members) or not set(members)<=ids: raise ValueError('invalid_overlap')
            answer.append(tuple(sorted(members)))
        return sorted(answer)
    if groups(supplied)!=groups(_overlaps(findings)): raise ValueError('invalid_overlap')
    return cfg,partial,findings


def _empty(status,reason=None):
    return {'schema_version':SCHEMA,'template_version':TEMPLATE_VERSION,'status':status,'reason':reason,
            'recommendations':[],'limitations':LIMITATION}


def recommend_attempt(detector, *, withdrawal_state, context, difficulty_context=None):
    """Validate a Step 14 result and return deterministic attempt recommendations."""
    if withdrawal_state=='withdrawn': return _empty('excluded','withdrawn')
    if withdrawal_state=='unknown': return _empty('insufficient_evidence','withdrawal_state_unknown')
    if withdrawal_state!='active': return _empty('invalid_input','invalid_withdrawal_state')
    try:
        scope=_scope(context)
        if isinstance(detector,dict):
            if detector.get('schema_version')!='step14-result-1.0': return _empty('unsupported_detector_schema')
            if detector.get('rule_version')!=RULE_VERSION: return _empty('unsupported_rule_version')
            if detector.get('status')=='excluded': return _empty('excluded','detector_excluded')
            if detector.get('status')=='insufficient_evidence':
                return _empty('insufficient_evidence','detector_capture_unavailable')
        cfg,partial,findings=_validate_detector(detector,scope)
        difficulty=None
        if difficulty_context is not None:
            if not isinstance(difficulty_context,dict) or difficulty_context!=interpret_score(difficulty_context['raw_prediction']):
                raise ValueError('invalid_difficulty_context')
            difficulty={k:difficulty_context[k] for k in ('raw_prediction','display_score','difficulty_level','policy_version')}
        grouped=defaultdict(list)
        for f in findings:
            grouped[(RULE_TEMPLATE[f['rule_id']],f['element_key'])].append(f)
        recommendations=[]
        for (template,element),fs in sorted(grouped.items(),key=lambda x:(x[0][0],x[0][1] or '')):
            fs=sorted(fs,key=lambda f:f['finding_id']); t=TEMPLATES[template]
            event_ids=sorted({v for f in fs for v in f['event_ids']})
            source_ids=[f['finding_id'] for f in fs]
            identity=[SCHEMA,TEMPLATE_VERSION,scope,detector['task_attempt_id'],template,element,cfg,source_ids]
            recommendations.append({'schema_version':SCHEMA,'recommendation_id':_hash(identity),'template_id':template,'template_version':TEMPLATE_VERSION,
                'task_attempt_id':detector['task_attempt_id'],'task_context':scope['task_context'],'element_key':element,
                'source_rule_version':RULE_VERSION,'source_config_sha256':cfg,'source_finding_ids':source_ids,
                'supporting_rule_ids':sorted({f['rule_id'] for f in fs}), 'event_ids':event_ids,
                'unique_event_count':len(event_ids),'evidence_metrics':[{'finding_id':f['finding_id'],'rule_id':f['rule_id'],
                    'evidence':f['evidence'],'time_range_ms':f['time_range_ms']} for f in fs],
                'max_severity':max((f['severity'] for f in fs),key=SEVERITIES.get), 'partial_evidence':partial,
                'title':t['title'],'explanation':t['explanation'],'investigation':t['investigate'],
                'potential_improvements':t['improvements'],'verify_after_change':t['verify'],
                'limitations':LIMITATION})
        return {'schema_version':SCHEMA,'template_version':TEMPLATE_VERSION,'status':'recommendations' if recommendations else 'no_recommendations',
                'task_attempt_id':detector['task_attempt_id'],'context':scope,'source_config_sha256':cfg,
                'partial_evidence':partial,'raw_finding_count':len(findings),'recommendations':recommendations,
                'difficulty_context':difficulty,'limitations':LIMITATION}
    except ValueError as exc:
        if str(exc)=='unknown_recommendation_mapping': return _empty('unknown_recommendation_mapping')
        return _empty('invalid_input','Detector result or context failed validation; no evidence was echoed.')
    except (TypeError,KeyError,AttributeError,OverflowError):
        return _empty('invalid_input','Detector result or context failed validation; no evidence was echoed.')


def priority_for(max_severity, affected, eligible, policy=DEFAULT_PRIORITY):
    """Transparent ordering heuristic; not a risk score or confidence estimate."""
    if max_severity not in SEVERITIES or type(affected) is not int or type(eligible) is not int or not 0<affected<=eligible:
        raise ValueError('Invalid priority evidence')
    recurrence=affected/eligible
    enough=eligible>=policy.minimum_eligible and affected>=policy.minimum_affected
    if max_severity=='High' and enough and recurrence>=policy.high_recurrence:
        level='High'; reason='High source severity and supported high recurrence.'
    elif max_severity=='High':
        level='Moderate'; reason='High source severity remains visible; recurrence alone does not establish widespread impact.'
    elif max_severity=='Moderate' and enough and recurrence>=policy.moderate_recurrence:
        level='Moderate'; reason='Moderate source severity with supported recurrence.'
    else:
        level='Low'; reason='Insufficient evidence for a higher investigation priority under this policy.'
    return {'level':level,'reason':reason,'limited_support':not enough,'affected':affected,'eligible':eligible,
            'recurrence':recurrence,'policy_version':PRIORITY_VERSION,'policy':asdict(policy)}


def aggregate_attempts(items, *, policy=DEFAULT_PRIORITY, reference_limit=20):
    """Revalidate detector envelopes; use all eligible attempts as scoped denominators.

    Each item is {'detector', 'context', 'withdrawal_state'}; optional difficulty
    is deliberately omitted from aggregation. Duplicate attempt IDs fail closed.
    """
    if not isinstance(items,list) or not isinstance(policy,PriorityPolicy) or type(reference_limit) is not int or not 0<=reference_limit<=100:
        return {'status':'invalid_input','aggregates':[]}
    analyzed=[]; seen=set(); unavailable=Counter()
    for item in items:
        if not isinstance(item,dict) or set(item)!={'detector','context','withdrawal_state'}:
            return {'status':'invalid_input','aggregates':[]}
        d=item['detector']; aid=d.get('task_attempt_id') if isinstance(d,dict) else None
        if aid is not None:
            if not isinstance(aid,str): return {'status':'invalid_input','aggregates':[]}
            if aid in seen: return {'status':'invalid_input','reason':'duplicate_attempt','aggregates':[]}
            seen.add(aid)
        out=recommend_attempt(d,withdrawal_state=item['withdrawal_state'],context=item['context'])
        if out['status'] in ('invalid_input','unsupported_rule_version','unsupported_detector_schema','unknown_recommendation_mapping'):
            return {'status':'invalid_input','reason':'invalid_attempt','aggregates':[]}
        if out['status'] not in ('recommendations','no_recommendations'):
            unavailable[out['status']]+=1;continue
        analyzed.append(out)
    def scope_key(a):
        c=a['context']; return (c['project_id'],c['element_namespace'],c['task_context'],c['variant_id'],a['source_config_sha256'])
    buckets=defaultdict(list)
    for a in analyzed: buckets[scope_key(a)].append(a)
    rec_groups=defaultdict(list)
    for a in analyzed:
        for r in a['recommendations']: rec_groups[(scope_key(a),r['template_id'],r['element_key'])].append((a,r))
    aggregates=[]
    for (key,template,element),pairs in rec_groups.items():
        universe=buckets[key]; affected={a['task_attempt_id'] for a,r in pairs}; n=len(universe)
        sessions=[a['context']['session_id'] for a in universe]
        affected_sessions=[a['context']['session_id'] for a,r in pairs]
        ss=Counter(r['max_severity'] for a,r in pairs)
        maximum=max(ss,key=SEVERITIES.get); priority=priority_for(maximum,len(affected),n,policy)
        partial_attempts=sum(a['partial_evidence'] for a,r in pairs)
        priority['partial_evidence_attempts']=partial_attempts
        priority['partial_evidence_note']='Some observations are partial; interpret priority cautiously.' if partial_attempts else None
        t=TEMPLATES[template]; refs=sorted(r['recommendation_id'] for a,r in pairs)
        findings=sorted({f for a,r in pairs for f in r['source_finding_ids']})
        aggregates.append({'schema_version':SCHEMA,'aggregate_id':_hash([SCHEMA,key,template,element]),'template_id':template,
            'template_version':TEMPLATE_VERSION,'source_rule_version':RULE_VERSION,
            'project_id':key[0],'element_namespace':key[1],'task_context':key[2],'variant_id':key[3],
            'source_config_sha256':key[4],'element_key':element,'eligible_attempts':n,'affected_attempts':len(affected),
            'analysis_time_range':None,
            'eligible_sessions':len(set(sessions)) if all(sessions) else None,
            'affected_sessions':len(set(affected_sessions)) if all(affected_sessions) else None,
            'recurrence':len(affected)/n,'denominator':'eligible attempts with same project, namespace, task, variant and rule configuration',
            'element_exposure_denominator':None,'element_exposure_note':'Element exposure was not measured.',
            'underlying_findings':sum(len(r['source_finding_ids']) for a,r in pairs),
            'attempt_recommendations':len(pairs),'severity_by_affected_attempt':dict(sorted(ss.items())),
            'max_severity':maximum,'partial_attempts':partial_attempts,
            'priority':priority,'supporting_recommendation_ids':refs[:reference_limit],
            'supporting_finding_ids':findings[:reference_limit],
            'references_truncated':len(refs)>reference_limit or len(findings)>reference_limit,
            'title':t['title'],'explanation':t['explanation'],'investigation':t['investigate'],
            'potential_improvements':t['improvements'],'verify_after_change':t['verify'],'limitations':LIMITATION})
    aggregates.sort(key=lambda a:(-SEVERITIES[a['priority']['level']],a['project_id'],a['element_namespace'],
                                  a['task_context'],a['variant_id'] or '',a['template_id'],a['element_key'] or '',a['aggregate_id']))
    return {'schema_version':SCHEMA,'status':'ok' if analyzed else 'no_eligible_attempts',
            'eligible_attempts':len(analyzed),'unavailable':dict(sorted(unavailable.items())),
            'aggregates':aggregates,'priority_policy_version':PRIORITY_VERSION,
            'limitations':LIMITATION+' Sessions are not verified unique people.'}
