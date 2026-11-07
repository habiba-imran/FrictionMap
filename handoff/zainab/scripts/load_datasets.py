"""Portable, explicit predictor allowlists. No estimators or fitted transformations."""
from pathlib import Path
import pandas as pd
from schema import EYE_X,PREDICTORS
ROOT=Path(__file__).resolve().parents[1]
def load_eyenalyzer(split='train',root=ROOT):
    if split not in {'train','test'}:raise ValueError('train or test required')
    d=Path(root)/'datasets/eyenalyzer'
    rows=pd.read_csv(d/f'eyenalyzer_{split}.csv')
    meta=pd.read_csv(d/'eyenalyzer_split_metadata.csv')
    meta=meta[meta.split.eq(split)].sort_values('split_data_row').reset_index(drop=True)
    assert len(rows)==len(meta) and meta.split_data_row.tolist()==list(range(1,len(rows)+1))
    assert rows.columns.tolist()==EYE_X+['difficulty_binary']
    return rows[EYE_X],rows.difficulty_binary,meta.participant_id,meta
def load_dux(root=ROOT):
    return {name:pd.read_csv(Path(root)/'datasets/dux'/f'{name}.csv') for name in ['dux_session_features','dux_session_element_features','dux_event_type_transitions']}
def load_synthetic(root=ROOT):
    d=Path(root)/'datasets/synthetic'
    rows=pd.read_csv(d/'task_features.csv')
    assert rows.study_mode.eq('synthetic').all() and rows.capture_valid.all()
    assert rows[['difficulty_rating_1_5','difficulty_binary']].isna().all().all()
    conditions=pd.read_csv(d/'simulation_conditions.csv')
    joined=rows.merge(conditions,on='task_attempt_id',validate='one_to_one')
    assert len(joined)==len(rows) and joined.simulated_friction_condition.notna().all()
    return rows[PREDICTORS],joined.simulated_friction_condition,rows.participant_id,rows
if __name__=='__main__':
    for split in ['train','test']:
        x,y,g,_=load_eyenalyzer(split);print('Eyenalyzer',split,x.shape,y.value_counts().to_dict(),g.nunique(),'groups')
    print('DUX:',{k:v.shape for k,v in load_dux().items()})
    x,condition,g,_=load_synthetic();print('Synthetic:',x.shape,condition.value_counts().to_dict(),g.nunique(),'seeded groups; condition is not human difficulty')
