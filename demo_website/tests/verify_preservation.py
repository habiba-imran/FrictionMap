"""Verify every pre-existing research/data artifact fingerprint without rewriting it."""
import hashlib
import json
from pathlib import Path

app=Path(__file__).resolve().parents[1]
workspace=app.parent
baseline=json.loads((app/'research_baseline.json').read_text())
mismatches=[]
for relative,expected in baseline.items():
    path=(workspace/relative).resolve()
    if not path.is_relative_to(workspace.resolve()) or not path.is_file():
        mismatches.append(relative)
        continue
    with path.open('rb') as stream:
        actual=hashlib.file_digest(stream,'sha256').hexdigest()
    if actual!=expected:mismatches.append(relative)
result={'status':'passed' if not mismatches else 'failed','protected_files':len(baseline),'changed_or_missing':mismatches}
(app/'test-results').mkdir(exist_ok=True)
(app/'test-results/research-preservation.json').write_text(json.dumps(result,indent=2))
print(json.dumps(result))
assert not mismatches,'Pre-existing research file changed'
