"""Audit every checkpoint entry after relocation and report final canonical paths."""
import hashlib,json,zipfile
from collections import Counter
from pathlib import Path
R=Path(__file__).resolve().parents[2];S=R/'docs/cleanup'
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
before=json.loads((R/'archive/checkpoints/restorepoint.json').read_text())
movements=sorted(json.loads((S/'relocations.json').read_text()),key=lambda r:len(r['from']),reverse=True)
canonical={sha(p):p.relative_to(R).as_posix() for p in (R/'datasets').rglob('*.csv')}
canonical.update({sha(p):p.relative_to(R).as_posix() for p in (R/'handoff/zainab/datasets').rglob('*.csv')})
legacy=['data','frictionmap','ml_data_preparation','ml_handoff','synthetic_dataset']
entries=[]
for row in before['files']:
    original=row['path'];mapped=original
    for move in movements:
        if original==move['from'] or original.startswith(move['from']+'/'):
            mapped=move['to']+original[len(move['from']):];break
    p=R/mapped
    if p.is_file():
        actual=sha(p);action='unchanged' if mapped==original else 'relocated'
        if actual!=row['sha256']:action='updated_source_or_test_evidence'
        entry={'original':original,'action':action,'current':mapped,'before_sha256':row['sha256'],'current_sha256':actual}
    elif row['sha256'] in canonical:entry={'original':original,'action':'removed_byte_identical_working_duplicate','canonical':canonical[row['sha256']],'before_sha256':row['sha256']}
    elif '__pycache__' in Path(original).parts or original.endswith('.pyc'):entry={'original':original,'action':'removed_generated_cache','checkpoint_sha256':row['sha256']}
    else:entry={'original':original,'action':'retired_or_archived_snapshot','checkpoint_member':original,'checkpoint_sha256':row['sha256']}
    entries.append(entry)
assert not any((R/name).exists() for name in legacy)
assert all((R/name).is_dir() for name in ['datasets','scripts','demo_website','docs','handoff','archive'])
assert json.loads((S/'validation.json').read_text())['passed']
(S/'complete_file_audit.json').write_text(json.dumps(entries,indent=2))
counts=dict(Counter(e['action'] for e in entries));(S/'file_audit_summary.json').write_text(json.dumps(counts,indent=2))
print(json.dumps({'checkpoint_entries_classified':len(entries),'classification':counts,'legacy_root_directories_absent':True},indent=2))
