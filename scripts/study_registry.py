"""Maintain a private coordinator registry; entries are attestations, not identity proof.

Never add genuine participant records until institutional and consent requirements
have been confirmed. Do not store names, contact information or form contents.
"""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import sys
import tempfile
from uuid import UUID

ROOT=Path(__file__).resolve().parents[1]
FIELDS={'session_id','participant_id','person_group_id','phase','coordinator_confirmed','consent_verified','withdrawn'}


def _private_path(path):
    target=Path(path).resolve()
    if target.is_relative_to(ROOT) and not (target.is_relative_to(ROOT/'private_study') or target.is_relative_to(ROOT/'demo_website'/'private_study')):
        raise ValueError('Registry inside the repository must be under an ignored private_study directory')
    return target


def _read(path):
    data=json.loads(path.read_text(encoding='utf8'))
    if not isinstance(data,dict) or set(data)!={'registry_version','sessions'} or data['registry_version']!='step13-registry-v1' or not isinstance(data['sessions'],list):
        raise ValueError('Invalid registry format')
    for row in data['sessions']:
        if not isinstance(row,dict) or set(row)!=FIELDS:
            raise ValueError('Registry contains unapproved fields')
    return data


def _replace(path,data):
    name=None
    try:
        with tempfile.NamedTemporaryFile(mode='w',encoding='utf8',dir=path.parent,delete=False) as stream:
            name=stream.name;json.dump(data,stream,indent=2,allow_nan=False);stream.write('\n')
        os.replace(name,path)
    finally:
        if name and os.path.exists(name): os.unlink(name)


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='command',required=True)
    init=sub.add_parser('init');init.add_argument('--registry',required=True)
    add=sub.add_parser('add');add.add_argument('--registry',required=True)
    for field in ('session-id','participant-id','person-group-id'):
        add.add_argument('--'+field,required=True)
    add.add_argument('--phase',choices=['qa','pilot','main'],required=True)
    add.add_argument('--confirmed-genuine',action='store_true');add.add_argument('--consent-verified',action='store_true')
    withdrawal=sub.add_parser('withdraw');withdrawal.add_argument('--registry',required=True);withdrawal.add_argument('--session-id',required=True)
    args=parser.parse_args(argv)
    try:
        path=_private_path(args.registry)
        if args.command=='init':
            path.parent.mkdir(parents=True,exist_ok=True)
            with path.open('x',encoding='utf8') as stream:json.dump({'registry_version':'step13-registry-v1','sessions':[]},stream,indent=2);stream.write('\n')
        elif args.command=='add':
            data=_read(path)
            for value in (args.session_id,args.participant_id,args.person_group_id):UUID(value)
            if any(r['session_id']==args.session_id for r in data['sessions']): raise ValueError('Session already registered')
            if args.phase=='qa' and args.confirmed_genuine: raise ValueError('QA cannot be confirmed as a genuine study session')
            if args.phase in ('pilot','main') and not (args.confirmed_genuine and args.consent_verified):
                raise ValueError('Pilot/main registry entry requires coordinator and consent attestations')
            data['sessions'].append({'session_id':args.session_id,'participant_id':args.participant_id,
                'person_group_id':args.person_group_id,'phase':args.phase,'coordinator_confirmed':args.confirmed_genuine,
                'consent_verified':args.consent_verified,'withdrawn':False})
            _replace(path,data)
        else:
            data=_read(path);matches=[r for r in data['sessions'] if r['session_id']==args.session_id]
            if len(matches)!=1:raise ValueError('Unknown or duplicate registry session')
            matches[0]['withdrawn']=True;_replace(path,data)
        print('Private registry updated. This records coordinator attestations, not independent identity proof.')
    except (ValueError,OSError,KeyError,json.JSONDecodeError) as exc:
        print(f'Registry: FAIL: {exc}',file=sys.stderr);return 1
    return 0


if __name__=='__main__':
    raise SystemExit(main())
