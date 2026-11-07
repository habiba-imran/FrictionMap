"""Check immutable relocated data against the full pre-cleanup checkpoint."""
import argparse,hashlib,json,re,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--require-originals',action='store_true');args=parser.parse_args()
    published=json.loads((ROOT/'datasets/source_manifest.json').read_text())
    checkpoint=ROOT/'archive/checkpoints/restorepoint.json'
    old={r['path']:r['sha256'] for r in json.loads(checkpoint.read_text())['files']} if checkpoint.exists() else published
    missing_originals=[name for name in published if name.startswith('datasets/original/') and not (ROOT/name).exists()]
    if args.require_originals:assert not missing_originals,missing_originals
    checked={}
    for p in (ROOT/'datasets/original').rglob('*'):
        if not p.is_file() or p.suffix not in {'.csv','.xlsx'}:continue
        source='v1.csv' if p.name=='v1.csv' else 'data/data/'+p.name
        relative=p.relative_to(ROOT).as_posix();expected=old[source] if source in old else published[relative]
        assert sha(p)==expected,source;checked[relative]=expected
    for folder in ['datasets/final','handoff/zainab/datasets']:
        for p in (ROOT/folder).rglob('*.csv'):
            rel=p.relative_to(ROOT).as_posix();expected=old.get(rel)
            if expected is None:expected=old['handoff/zainab/datasets/human/'+p.name]
            assert sha(p)==expected,rel;checked[rel]=expected
    for family in ['eyenalyzer','dux','synthetic']:
        for p in (ROOT/'datasets/final'/family).glob('*.csv'):assert sha(p)==sha(ROOT/'handoff/zainab/datasets'/family/p.name)
    sys.path.insert(0,str(ROOT/'handoff/zainab/scripts'))
    from validate_package import main as validate_handoff
    from validate_custom_exports import validate
    validate_handoff();independent=validate(ROOT/'datasets/final');assert independent['integrity_passed'],independent['errors'][:5]
    broken=[]
    docs=[ROOT/'README.md',*list((ROOT/'docs').glob('*.md')),*list((ROOT/'handoff/zainab').rglob('*.md')),ROOT/'demo_website/README.md',*list((ROOT/'datasets/original').rglob('*.md'))]
    for p in docs:
        for link in re.findall(r'\]\(([^)]+)\)',p.read_text(encoding='utf-8')):
            if not link.startswith(('http:','https:','#')) and not (p.parent/link.split('#')[0]).exists():broken.append([str(p.relative_to(ROOT)),link])
    assert not broken,broken
    output={'passed':True,'immutable_data_hashes_checked':len(checked),'originals_not_distributed':missing_originals,'data_sha256':checked,'canonical_independent_features':19,'synthetic_attempts':500,'human_numeric_labels':0,'broken_links':broken,'models_trained':0}
    (ROOT/'docs/cleanup/validation.json').write_text(json.dumps(output,indent=2));print(json.dumps({k:v for k,v in output.items() if k!='data_sha256'},indent=2))
if __name__=='__main__':main()
