"""Standalone handoff integrity and independent 19-feature verification."""
import hashlib,json
from pathlib import Path
import pandas as pd
from load_datasets import ROOT,load_eyenalyzer,load_dux,load_synthetic
from schema import EYE_X
from validate_custom_exports import validate
def main():
    manifest=json.loads((ROOT/'manifest.json').read_text())
    for relative,expected in manifest.items():
        with (ROOT/relative).open('rb') as f:actual=hashlib.file_digest(f,'sha256').hexdigest()
        assert actual==expected,relative
    groups={};full=pd.read_csv(ROOT/'datasets/eyenalyzer/all_task_features.csv').set_index('task_attempt_id')
    for split,count in [('train',429),('test',104)]:
        x,y,g,m=load_eyenalyzer(split);assert len(x)==count and not x.isna().any().any()
        assert y.eq(m.difficulty_raw.isin(['rather difficult','difficult','very difficult']).astype(int)).all()
        observed=pd.concat([m[['task_attempt_id']],x,y],axis=1).set_index('task_attempt_id')
        pd.testing.assert_frame_equal(observed,full.loc[observed.index,EYE_X+['difficulty_binary']],check_dtype=False)
        groups[split]=set(g)
    assert not groups['train']&groups['test']
    dux=load_dux();assert [len(v) for v in dux.values()]==[36,3695,1163]
    assert all(not v.isna().any().any() for v in dux.values())
    x,y,g,rows=load_synthetic();assert x.shape==(500,19) and g.nunique()==250
    assert set(y)=={0,1} and y.value_counts().to_dict()=={0:250,1:250}
    result=validate(ROOT/'datasets');assert result['integrity_passed'],result['errors'][:5]
    assert not any(result['modes']['human']['rows'].values())
    output={'passed':True,'hashes_checked':len(manifest),'eyenalyzer_train':429,'eyenalyzer_test':104,'participant_overlap':0,'dux_rows':[len(v) for v in dux.values()],'synthetic_attempts':500,'synthetic_features':19,'human_numeric_labels':0,'independent_validation':result,'models_trained':0}
    (ROOT/'validation').mkdir(exist_ok=True)
    (ROOT/'validation/package_validation.json').write_text(json.dumps(output,indent=2))
    print(json.dumps({k:v for k,v in output.items() if k!='independent_validation'},indent=2))
if __name__=='__main__':main()
