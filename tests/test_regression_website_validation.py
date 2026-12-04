"""External validation logic tested only on fabricated software fixtures."""
import io
import json
import math

import numpy as np
import pandas as pd
import pytest

from scripts import regression_website_validation as external


def fixture():
    rows=[]; sessions=[]
    for i in range(3):
        person=f'fixture-person-{i//2}'; session=f'fixture-session-{i//2}'
        rows.append({'participant_id':person,'session_id':session,'task_attempt_id':f'fixture-attempt-{i}',
            'study_mode':'human','study_phase':'pilot','protocol_version':'fixture-v1','consent_policy_version':'fixture-consent',
            'instrument_version':external.INSTRUMENT,'terminal_status':'completed','capture_valid':True,
            'task_family':'profile' if i%2==0 else 'appointment','variant_id':'A','task_order':i%2+1,
            'difficulty_rating_1_7':i+1,'duration_ms':1000+i,'click_count':i,'keypress_count':0})
        if i%2==0:
            sessions.append({'participant_id':person,'session_id':session,'person_group_id':f'fixture-group-{i//2}',
                'phase':'pilot','coordinator_confirmed':True,'consent_verified':True,'withdrawn':False})
    return pd.DataFrame(rows),{'registry_version':'step13-registry-v1','sessions':sessions}


def packets(frame,registry,**changes):
    data=frame.to_csv(index=False).encode(); reg=json.dumps(registry).encode()
    approval={'evaluation_plan_approved':True,'institutional_permission_confirmed':True,'consent_policy_approved':True,
        'feature_comparability_justification':'Software fixture only; no claim about the real measurement definitions.',
        'dataset_sha256':external.digest(data),'registry_sha256':external.digest(reg),
        'model_sha256':'0'*64,'dummy_sha256':'1'*64,'selection_lock_sha256':'2'*64,
        'instrument_version':external.INSTRUMENT,'protocol_version':'fixture-v1','consent_policy_version':'fixture-consent',
        'study_phase':'pilot',**changes}
    return data,reg,json.dumps(approval).encode()


def test_private_fixture_eligibility_and_participant_grouping():
    frame,registry=fixture(); selected,excluded=external.prepare_external(*packets(frame,registry))
    assert len(selected)==3 and not excluded
    assert selected.person_group_id.nunique()==2


@pytest.mark.parametrize('field', ['evaluation_plan_approved','institutional_permission_confirmed','consent_policy_approved'])
def test_missing_approval_never_allows_evaluation(field):
    frame,registry=fixture()
    with pytest.raises(ValueError,match='permissions'):
        external.prepare_external(*packets(frame,registry,**{field:False}))


def test_hash_instrument_and_comparability_are_required():
    frame,registry=fixture(); data,reg,approval=packets(frame,registry)
    with pytest.raises(ValueError,match='SHA-256'):
        external.prepare_external(data+b' ',reg,approval)
    with pytest.raises(ValueError,match='rating instrument'):
        external.prepare_external(*packets(frame,registry,instrument_version='legacy-1-5'))
    with pytest.raises(ValueError,match='comparability'):
        external.prepare_external(*packets(frame,registry,feature_comparability_justification='unknown'))


@pytest.mark.parametrize(('column','value','reason'),[
    ('study_phase','qa','not_genuine_study_phase'),('study_mode','synthetic','not_genuine_study_phase'),
    ('study_phase','main','phase_mismatch'),('capture_valid',False,'invalid_or_incomplete_capture'),
    ('terminal_status','incomplete','invalid_or_incomplete_capture'),('difficulty_rating_1_7',None,'missing_rating'),
    ('difficulty_rating_1_7',8,'invalid_rating_or_features'),('duration_ms',0,'invalid_rating_or_features'),
    ('click_count',-1,'invalid_rating_or_features'),('keypress_count',float('inf'),'invalid_rating_or_features'),
    ('instrument_version','legacy-1-5','version_mismatch'),('task_family','unknown','invalid_task_metadata'),
])
def test_ineligible_fixture_rows_excluded_with_reason(column,value,reason):
    frame,registry=fixture()
    if isinstance(value,float) and math.isinf(value): frame[column]=frame[column].astype(float)
    frame.loc[0,column]=value
    selected,excluded=external.prepare_external(*packets(frame,registry))
    assert len(selected)==2 and excluded[reason]==1


@pytest.mark.parametrize(('flag','value','reason'),[
    ('coordinator_confirmed',False,'unconfirmed_provenance'),('consent_verified',False,'consent_or_withdrawal'),
    ('withdrawn',True,'consent_or_withdrawal')])
def test_registry_gate_excludes_both_attempts_for_person(flag,value,reason):
    frame,registry=fixture();registry['sessions'][0][flag]=value
    selected,excluded=external.prepare_external(*packets(frame,registry))
    assert len(selected)==1 and excluded[reason]==2


def test_qa_only_legacy_only_or_missing_ratings_cannot_be_evaluated():
    frame,registry=fixture()
    for column,value in [('study_phase','qa'),('instrument_version','legacy-1-5'),('difficulty_rating_1_7',None)]:
        data=frame.copy();data[column]=value
        with pytest.raises(ValueError,match='No verified eligible'):
            external.prepare_external(*packets(data,registry))


def test_mixed_old_and_new_scales_are_never_evaluated():
    frame,registry=fixture();frame['difficulty_rating_1_5']=[4,None,None]
    selected,excluded=external.prepare_external(*packets(frame,registry))
    assert len(selected)==2 and excluded['mixed_or_legacy_rating']==1


def test_duplicate_ids_and_identifying_columns_rejected():
    frame,registry=fixture();frame.loc[1,'task_attempt_id']=frame.loc[0,'task_attempt_id']
    with pytest.raises(ValueError,match='unique'):
        external.prepare_external(*packets(frame,registry))
    frame,registry=fixture();frame['email']='fixture-only'
    with pytest.raises(ValueError,match='potentially identifying'):
        external.prepare_external(*packets(frame,registry))


def test_duplicate_json_keys_and_csv_headers_rejected():
    frame,registry=fixture();data,reg,approval=packets(frame,registry)
    with pytest.raises(ValueError,match='invalid JSON'):
        external.prepare_external(data,reg,b'{"evaluation_plan_approved":true,"evaluation_plan_approved":false}')
    text=data.decode();header,body=text.split('\n',1);bad=(header.rstrip('\r')+',session_id\n'+body).encode()
    parsed=json.loads(approval);parsed['dataset_sha256']=external.digest(bad)
    with pytest.raises(ValueError,match='duplicate column'):
        external.prepare_external(bad,reg,json.dumps(parsed).encode())


def test_metric_math_and_undefined_r2_without_fitting():
    result=external.summarize_errors([1,5],[2,3],['a','b'])
    assert result['mae']==1.5 and result['rmse']==pytest.approx(math.sqrt(2.5))
    assert result['r2']==pytest.approx(.375) and result['within_one_point_fraction']==.5
    assert external.summarize_errors([2,2],[2,3],['a','a'])['r2'] is None


def test_fake_approved_software_fixture_exercises_frozen_inference_without_fit(monkeypatch):
    from scripts import regression_final
    frame,registry=fixture();selected,excluded=external.prepare_external(*packets(frame,registry))
    class Stub:
        def __init__(self,value): self.value=value
        def predict(self,X): return np.full(len(X),self.value)
        def fit(self,*args,**kwargs): pytest.fail('No fitting allowed')
    monkeypatch.setattr(regression_final,'load_trusted_model',lambda baseline=False:Stub(2. if baseline else 2.5))
    result=external.evaluate_external(selected,excluded)
    assert result['eligible_attempts']==3 and result['independent_person_groups']==2
    assert result['linear']['mae']==pytest.approx(5/6)
    assert result['dummy']['mae']==pytest.approx(2/3)
    assert len(result['private_prediction_records'])==3 and len(result['private_participant_errors'])==2


def test_cli_refuses_unapproved_or_missing_data_without_output(tmp_path):
    frame,registry=fixture();data,reg,approval=packets(frame,registry,evaluation_plan_approved=False)
    paths=[tmp_path/'features.csv',tmp_path/'registry.json',tmp_path/'approval.json']
    for path,content in zip(paths,(data,reg,approval)):path.write_bytes(content)
    out=tmp_path/'private.json'
    assert external.main(['--data',str(paths[0]),'--registry',str(paths[1]),'--approval',str(paths[2]),'--output',str(out)])==1
    assert not out.exists()
