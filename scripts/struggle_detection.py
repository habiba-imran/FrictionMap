"""Deterministic, provisional interaction signals; no model or human labels.

Input is the allowlisted custom event contract, not arbitrary browser telemetry.
Capture validity is checked by the existing website feature extractor. This module
does not infer emotions, diagnose users, recommend changes, or score difficulty.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import asdict, dataclass
import hashlib
import json
from uuid import UUID

from demo_website.backend.contracts import Event, FIELDS
from demo_website.backend.features import extract_features

VERSION = 'step14-rules-1.0'
UNSUPPORTED = {
    'R06': 'Input changes alone do not establish corrections or their intent.',
    'R07': 'A visible gap can be reading or another legitimate activity; hesitation is not established.',
    'R09': 'Scroll direction changes do not establish confusion or a problematic element.',
    'R10': 'Terminal and interruption status are reported separately, not as behavioral severity.',
}


@dataclass(frozen=True)
class RuleConfig:
    repeated_click_window_ms: int = 2000
    rapid_click_window_ms: int = 1000
    click_low: int = 3
    click_moderate: int = 4
    click_high: int = 6
    count_low: int = 2
    count_moderate: int = 3
    count_high: int = 4

    def __post_init__(self):
        if any(type(v) is not int or v <= 0 for v in asdict(self).values()):
            raise ValueError('All thresholds must be positive integers')
        if not (3 <= self.click_low < self.click_moderate < self.click_high):
            raise ValueError('Click thresholds must increase and start at three or more')
        if not (2 <= self.count_low < self.count_moderate < self.count_high):
            raise ValueError('Count thresholds must increase and start at two or more')


DEFAULT_CONFIG = RuleConfig()
RULES = {
    'R01': 'Same-element repeated primary clicks',
    'R02': 'Same-element rapid primary click burst',
    'R03': 'Validation errors on the same field in distinct validation cycles',
    'R04': 'Failed or validation-blocked submission results in the task',
    'R05': 'Returns to a previously visited field after another field was focused',
    'R08': 'Backward step transitions in an appointment task',
}
LIMITATION = ('Provisional rule-based observation; repetition can be intentional and does not prove '
              'frustration, user intent, or a causal interface defect.')


def config_id(config: RuleConfig) -> str:
    return hashlib.sha256(json.dumps(asdict(config), sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def rule_registry(config=DEFAULT_CONFIG):
    """Machine-readable provisional rules; configuration and boundaries are explicit."""
    common={'required_attempt_fields':['task_attempt_id','participant_id','session_id','task_family','terminal_status','duration_ms'],
            'requires':'Validated event stream, valid existing feature extraction, explicit active withdrawal state',
            'exclusions':'Invalid or missing captures and withdrawn/unknown-withdrawal attempts',
            'severity':'Counts below minimum do not trigger; Low from minimum, Moderate and High inclusive at configured boundaries',
            'limitations':LIMITATION}
    count_bounds={'low':config.count_low,'moderate':config.count_moderate,'high':config.count_high}
    click_bounds={'low':config.click_low,'moderate':config.click_moderate,'high':config.click_high}
    definitions={
        'R01':{'events':['click','task_start','visibility_change'],'window_ms':config.repeated_click_window_ms,
               'thresholds':click_bounds,'scope':'element','unit':'primary clicks',
               'context':'Consecutive same-control clicks in the click stream; ignore hidden clicks and reset on visibility changes'},
        'R02':{'events':['click','task_start','visibility_change'],'window_ms':config.rapid_click_window_ms,
               'thresholds':click_bounds,'scope':'element','unit':'primary clicks',
               'context':'Consecutive same-control clicks in the click stream; ignore hidden clicks and reset on visibility changes'},
        'R03':{'events':['validation_error','submit_attempt','submit_result'],'window_ms':None,
               'thresholds':count_bounds,'scope':'field','unit':'distinct validation cycles',
               'context':'Distinct cycles per field across the attempt; linked submission results included as evidence'},
        'R04':{'events':['submit_attempt','submit_result'],'window_ms':None,
               'thresholds':count_bounds,'scope':'task','unit':'failed or blocked submission results',
               'context':'Across the attempt; a cause or responsible element is not inferred'},
        'R05':{'events':['focusin'],'window_ms':None,'thresholds':count_bounds,'scope':'field',
               'unit':'returns to a field','context':'Returns after focus moves to another approved field; across the attempt'},
        'R08':{'events':['page_step_change'],'window_ms':None,'thresholds':count_bounds,'scope':'task',
               'unit':'backward transitions','context':'Appointment tasks only; profile is not applicable'},
    }
    return {'rule_version':VERSION,'config_sha256':config_id(config),'configuration':asdict(config),
            'common':common,'rules':{k:{'description':RULES[k],**v} for k,v in definitions.items()},
            'unsupported_rules':UNSUPPORTED.copy(),
            'overlap_policy':'Link findings sharing event IDs transitively; retain separate rule evidence, never sum severities.'}


def severity(n: int, moderate: int, high: int) -> str:
    return 'High' if n >= high else 'Moderate' if n >= moderate else 'Low'


def _base(attempt_id, terminal, status, reason=None):
    return {'schema_version': 'step14-result-1.0', 'rule_version': VERSION,
            'task_attempt_id': attempt_id, 'terminal_status': terminal,
            'status': status, 'reason': reason, 'capture_valid': False,
            'evidence_scope': 'unavailable', 'findings': [], 'overlap_groups': [],
            'unsupported_rules': UNSUPPORTED.copy(),
            'note': 'No finding is proof of usability, emotion, intent, or a causal defect.'}


def _invalid():
    # Never echo rejected values, including accidental sensitive fields.
    return _base(None, None, 'invalid_input', 'Input failed the strict detector contract.')


def _validated(attempt, events):
    required = {'task_attempt_id', 'participant_id', 'session_id', 'task_family', 'terminal_status', 'duration_ms'}
    if not isinstance(attempt, dict) or set(attempt) != required or not isinstance(events, list):
        raise ValueError('Invalid attempt or event list')
    for key in ('task_attempt_id', 'participant_id', 'session_id'):
        UUID(attempt[key])
    if attempt['task_family'] not in ('profile', 'appointment'):
        raise ValueError('Unknown task family')
    if attempt['terminal_status'] not in ('completed', 'failed', 'timeout', 'abandoned', 'incomplete', 'not_started', 'running'):
        raise ValueError('Unknown terminal status')
    duration = attempt['duration_ms']
    if duration is not None and (type(duration) is not int or duration < 0):
        raise ValueError('Invalid duration')
    clean = []
    for event in events:
        # No extra field is silently discarded. The existing contract rejects raw values and selectors.
        if not isinstance(event, dict) or set(event) != set(Event.model_fields):
            raise ValueError('Incomplete or extraneous event fields')
        obj = Event.model_validate(event).model_dump()
        if any(obj[k] != attempt[k] for k in ('task_attempt_id', 'participant_id', 'session_id')) or obj['page_path'] != attempt['task_family']:
            raise ValueError('Event identity mismatch')
        clean.append(obj)
    if len({e['event_id'] for e in clean}) != len(clean):
        raise ValueError('Duplicate event ID')
    if [e['sequence_no'] for e in clean] != list(range(1, len(clean)+1)):
        raise ValueError('Event order or sequence invalid')
    if any(a['timestamp'] > b['timestamp'] for a, b in zip(clean, clean[1:])):
        raise ValueError('Event timestamps regress')
    return clean


def _windows(clicks, minimum, window):
    """Merge overlapping qualifying windows in consecutive same-target click runs."""
    windows = []
    for end in range(minimum-1, len(clicks)):
        start = end-minimum+1
        subset = clicks[start:end+1]
        if (subset[-1]['timestamp'] - subset[0]['timestamp'] <= window and
                all(e['element_key'] == subset[0]['element_key'] for e in subset)):
            if windows and start <= windows[-1][1]:
                windows[-1][1] = end
            else:
                windows.append([start, end])
    return [clicks[a:b+1] for a,b in windows]


def _finding(attempt, rule, element, events, metric, value, level, config, message, extra=None):
    ids = [e['event_id'] for e in events]
    identity = json.dumps([VERSION, config_id(config), attempt['task_attempt_id'], rule, element, ids], separators=(',', ':'))
    item = {'finding_id': hashlib.sha256(identity.encode()).hexdigest(),
            'task_attempt_id': attempt['task_attempt_id'], 'issue_type': RULES[rule],
            'rule_id': rule, 'rule_version': VERSION, 'source_type': 'rule_based',
            'element_key': element, 'task_context': attempt['task_family'], 'severity': level,
            'evidence': {metric: value}, 'event_ids': ids,
            'time_range_ms': [events[0]['timestamp'], events[-1]['timestamp']],
            'explanation': message, 'limitations': LIMITATION,
            'partial_evidence': attempt['terminal_status'] != 'completed'}
    if extra:
        item['evidence'].update(extra)
    return item


def _evaluate(attempt, events, config):
    findings = []
    # Ignore interactions recorded while hidden and never join bursts across a
    # visibility transition, even if their timestamps happen to be close.
    click_epochs, clicks, visible = [], [], True
    for e in events:
        if e['event_type'] == 'task_start':
            visible = e['metadata']['visibility'] == 'visible'
        elif e['event_type'] == 'visibility_change':
            if clicks: click_epochs.append(clicks); clicks=[]
            visible = e['metadata']['state'] == 'visible'
        elif e['event_type'] == 'click' and visible:
            clicks.append(e)
    if clicks: click_epochs.append(clicks)
    for rid, window in (('R01', config.repeated_click_window_ms), ('R02', config.rapid_click_window_ms)):
        for epoch in click_epochs:
            for group in _windows(epoch, config.click_low, window):
                n = len(group)
                findings.append(_finding(attempt, rid, group[0]['element_key'], group, 'clicks', n,
                    severity(n,config.click_moderate,config.click_high), config,
                    f'{n} primary clicks on the same control included a qualifying {window} ms window.',
                    {'window_ms': window}))
    errors = defaultdict(dict)
    submissions = {e['metadata']['submit_attempt_id']:e for e in events if e['event_type']=='submit_attempt'}
    results = {e['metadata']['submit_attempt_id']:e for e in events if e['event_type']=='submit_result'}
    for e in events:
        if e['event_type'] == 'validation_error':
            # Distinct cycles, rather than multiple rules emitted for the same validation cycle.
            errors[e['element_key']].setdefault(e['metadata']['validation_cycle_id'], e)
    for element, cycles in sorted(errors.items()):
        count = len(cycles)
        if count >= config.count_low:
            related = list(cycles.values())
            for submit_id, start in submissions.items():
                if start['metadata']['validation_cycle_id'] in cycles and submit_id in results:
                    related.append(results[submit_id])
            group = sorted(related, key=lambda e: e['sequence_no'])
            findings.append(_finding(attempt,'R03',element,group,'distinct_validation_cycles',count,
                severity(count,config.count_moderate,config.count_high),config,
                f'{count} validation cycles reported an error on this field.',
                {'linked_submission_results_included':True}))
    failed = [e for e in events if e['event_type']=='submit_result' and e['metadata']['result'] != 'success']
    if len(failed) >= config.count_low:
        findings.append(_finding(attempt,'R04',None,failed,'failed_submission_results',len(failed),
            severity(len(failed),config.count_moderate,config.count_high),config,
            f'{len(failed)} submission attempts were blocked or failed.'))
    seen, previous, revisits = set(), None, defaultdict(list)
    for e in events:
        if e['event_type']=='focusin' and e['element_key'] in FIELDS:
            key=e['element_key']
            if key != previous and key in seen:
                revisits[key].append(e)
            seen.add(key); previous=key
    for element, group in sorted(revisits.items()):
        if len(group) >= config.count_low:
            findings.append(_finding(attempt,'R05',element,group,'field_returns',len(group),
                severity(len(group),config.count_moderate,config.count_high),config,
                f'The field was revisited {len(group)} times after focus moved to another field.'))
    backs = [e for e in events if e['event_type']=='page_step_change' and e['metadata']['direction']=='back']
    if attempt['task_family']=='appointment' and len(backs) >= config.count_low:
        findings.append(_finding(attempt,'R08',None,backs,'backward_transitions',len(backs),
            severity(len(backs),config.count_moderate,config.count_high),config,
            f'The appointment flow moved backward {len(backs)} times.'))
    return sorted(findings, key=lambda x:(x['time_range_ms'][0],x['rule_id'],x['finding_id']))


def _overlaps(findings):
    """Link intersecting event evidence transitively; do not add severities."""
    remaining=set(range(len(findings))); groups=[]
    while remaining:
        component={min(remaining)}; remaining-=component
        while True:
            evidence=set().union(*(set(findings[i]['event_ids']) for i in component))
            new={i for i in remaining if evidence.intersection(findings[i]['event_ids'])}
            if not new: break
            component |= new; remaining -= new
        if len(component)>1:
            groups.append({'finding_ids':[findings[i]['finding_id'] for i in sorted(component)],
                           'reason':'shared_event_evidence', 'evidence_cluster_count':1})
    return groups


def analyze_attempt(attempt, events, *, withdrawal_state, config=DEFAULT_CONFIG):
    """Analyze a single explicitly non-withdrawn attempt; return privacy-safe structured data.

    withdrawal_state must be 'active', 'withdrawn', or 'unknown', supplied by a
    trusted source. Existing exports exclude withdrawn sessions upstream; their
    omission of a withdrawal field is not itself proof of active status.
    """
    if not isinstance(config, RuleConfig) or withdrawal_state not in ('active','withdrawn','unknown'):
        return _invalid()
    try:
        clean=_validated(attempt,events)
        aid=attempt['task_attempt_id']; terminal=attempt['terminal_status']
        if withdrawal_state != 'active':
            return _base(aid,terminal,'excluded' if withdrawal_state=='withdrawn' else 'insufficient_evidence',
                         'Withdrawn attempt excluded.' if withdrawal_state=='withdrawn' else 'Withdrawal status is unknown.')
        if not clean:
            return _base(aid,terminal,'insufficient_evidence','No event stream is available.')
        if attempt['duration_ms'] is None:
            return _base(aid,terminal,'insufficient_evidence','Task duration is unavailable.')
        features=extract_features(attempt,clean)
        if not features['capture_valid']:
            return _base(aid,terminal,'insufficient_evidence','Capture is incomplete or invalid: '+features['capture_issues'])
        findings=_evaluate(attempt,clean,config)
        result=_base(aid,terminal,'findings_detected' if findings else 'no_findings')
        result.update(capture_valid=True, evidence_scope='complete' if terminal=='completed' else 'partial_terminal_outcome',
                      findings=findings, overlap_groups=_overlaps(findings), config_sha256=config_id(config),
                      configuration=asdict(config),
                      supported_rules=list(RULES), unavailable_rules={'R08':'Not applicable to profile tasks'} if attempt['task_family']=='profile' else {})
        return result
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError):
        return _invalid()
