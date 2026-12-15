"""Product recommendation contract with validation against trusted source events.

The historical Step 15 validator is deliberately unchanged: it only accepts
the study's task and element registry. This separate validator recomputes the
versioned product detector from authorized evidence before using its findings.
"""
from collections import defaultdict
import hashlib
import json
from uuid import UUID
from scripts.recommendation_engine import RULE_TEMPLATE,TEMPLATES,TEMPLATE_VERSION,SEVERITIES,LIMITATION
from .product_detection import detect_product
from .product_features import extract_product_features
from .schemas import Task
from .telemetry_contract import validate_event

VERSION='product-recommendations-1.0'
TEMPLATES_VERSION='product-adapter-'+TEMPLATE_VERSION+'-1.0'


def recommend_product(detector,*,attempt_id,task,events,terminal_status,withdrawal_state):
    """Reject incompatible or altered detector results; never accept visitor findings.

    The caller is responsible for obtaining task and events from the authorized
    database transaction, and for supplying the trusted withdrawal state.
    """
    empty={'schema_version':VERSION,'template_version':TEMPLATES_VERSION,'recommendations':[],'limitations':LIMITATION}
    if withdrawal_state!='active': return {**empty,'status':'excluded' if withdrawal_state=='withdrawn' else 'invalid_input'}
    try:
        if str(UUID(attempt_id))!=attempt_id: raise ValueError('Invalid attempt')
        config=Task.model_validate(task).model_dump()
        clean=[validate_event(e) for e in events]
        caps=set(config['event_types']);elements=set(config['elements']);fields=set(config['fields']);steps=config['ordered_steps']
        current_step=0; submissions={}
        for event in clean:
            kind=event['event_type']
            if kind not in ('task_start','task_end') and kind not in caps: raise ValueError('Unsupported event')
            if 'element_id' in event and event['element_id'] not in elements: raise ValueError('Unknown element')
            if kind in ('focusin','input_change','validation_error') and event['element_id'] not in fields: raise ValueError('Unknown field')
            if kind=='page_step_change' and (len(steps)<2 or event['from_step']>=len(steps) or event['to_step']>=len(steps)
                                             or abs(event['from_step']-event['to_step'])!=1): raise ValueError('Invalid steps')
            if kind=='page_step_change':
                if event['from_step']!=current_step: raise ValueError('Inconsistent step sequence')
                current_step=event['to_step']
            if kind=='submit_attempt':
                if event['submission_id'] in submissions: raise ValueError('Duplicate submission')
                submissions[event['submission_id']]=False
            if kind=='submit_result':
                if event['submission_id'] not in submissions or submissions[event['submission_id']]: raise ValueError('Invalid submission result')
                submissions[event['submission_id']]=True
        features=extract_product_features(clean,caps,fields,steps)
        if not features['capture_valid'] or terminal_status not in ('completed','failed','abandoned'):
            return {**empty,'status':'insufficient_evidence'}
        if clean[-1]['outcome']!=terminal_status: raise ValueError('Terminal mismatch')
        expected=detect_product(attempt_id,clean,caps,fields,steps,terminal_status,True)
        # Full equality checks version, configuration, identity, severity, event
        # references, scope, partial evidence, and transitive overlap groups.
        if detector!=expected: raise ValueError('Detector evidence mismatch')
        groups=defaultdict(list)
        for finding in expected['findings']:
            groups[(RULE_TEMPLATE[finding['rule_id']],finding['element_key'])].append(finding)
        result=[]
        for (template_id,element),found in sorted(groups.items(),key=lambda x:(x[0][0],x[0][1] or '')):
            found=sorted(found,key=lambda f:f['finding_id']); t=TEMPLATES[template_id]
            ids=[f['finding_id'] for f in found]; event_ids=sorted({e for f in found for e in f['event_ids']})
            identity=[VERSION,TEMPLATES_VERSION,attempt_id,config['task_id'],template_id,element,ids]
            result.append({'recommendation_id':hashlib.sha256(json.dumps(identity,separators=(',',':')).encode()).hexdigest(),
                'template_id':template_id,'template_version':TEMPLATES_VERSION,'task_attempt_id':attempt_id,
                'task_id':config['task_id'],'element_key':element,'source_rule_version':expected['rule_version'],
                'source_config_sha256':expected['config_sha256'],'source_finding_ids':ids,
                'supporting_rule_ids':sorted({f['rule_id'] for f in found}),'event_ids':event_ids,
                'unique_event_count':len(event_ids),'max_severity':max((f['severity'] for f in found),key=SEVERITIES.get),
                'partial_evidence':terminal_status!='completed',
                'title':t['title'] if template_id!='REC05' else 'Review task navigation and flow',
                'explanation':t['explanation'] if template_id!='REC05' else 'Repeated backward transitions were observed in this configured task flow.',
                'investigation':t['investigate'],'potential_improvements':t['improvements'],
                'verify_after_change':t['verify'],'limitations':LIMITATION})
        return {**empty,'status':'recommendations' if result else 'no_recommendations','recommendations':result}
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError):
        return {**empty,'status':'invalid_input'}
