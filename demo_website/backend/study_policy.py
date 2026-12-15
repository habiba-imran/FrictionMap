"""Versioned study-policy configuration; genuine enrollment is deliberately disabled."""
import json
import os
from pathlib import Path

DEVELOPMENT_POLICY = {
    'version': 'development-unapproved-1', 'approved': False,
    'contact': '[researcher contact pending]', 'retention': '[retention period pending]',
    'withdrawal_deadline': '[withdrawal deadline pending]',
    'institutional_permission': '[institutional requirements pending]',
}


def load_policy(path=None):
    path = path or os.environ.get('FRICTIONMAP_CONSENT_POLICY')
    if not path:
        return DEVELOPMENT_POLICY.copy()
    data = json.loads(Path(path).read_text(encoding='utf8'))
    if not isinstance(data,dict) or set(data) != set(DEVELOPMENT_POLICY):
        raise ValueError('Consent policy must contain exactly the documented version and policy fields')
    if type(data['approved']) is not bool or any(type(data[k]) is not str or not data[k].strip()
                                               for k in data if k != 'approved'):
        raise ValueError('Consent policy values must be nonempty strings and an explicit boolean')
    return data


def missing_policy_items(policy):
    missing = [k for k,v in policy.items() if k != 'approved' and ('[' in v or ']' in v)]
    if not policy['approved']:
        missing.append('policy_approval')
    return missing
