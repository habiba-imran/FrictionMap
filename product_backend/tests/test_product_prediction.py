"""Software-only inference checks; no model fitting or test-set evaluation."""
import pytest
from product_backend import product_prediction as prediction
from scripts.difficulty_interpretation import interpret_score


def test_missing_invalid_and_partial_are_unavailable():
    features={'duration_ms':10000,'click_count':4,'keypress_count':None}
    assert prediction.predict_product(features,True,'completed')['reason']=='predictors_unavailable_or_invalid'
    features['keypress_count']=float('nan')
    assert not prediction.predict_product(features,True,'completed')['available']
    assert prediction.predict_product(features,True,'abandoned')['reason']=='capture_ineligible'


def test_frozen_pipeline_parity_and_extrapolation():
    features={'duration_ms':10000,'click_count':4,'keypress_count':0}
    result=prediction.predict_product(features,True,'completed')
    assert result['available'], result
    model=prediction._verified_pipeline()
    import pandas as pd
    raw=float(model.predict(pd.DataFrame([features],columns=list(prediction.FEATURES)))[0])
    assert result['interpretation']==interpret_score(raw)
    assert result['model_sha256']==prediction.TRUSTED_MODEL_SHA256
    assert 'Experimental' in result['limitations']
    extreme=prediction.predict_product({**features,'duration_ms':9999999},True,'completed')
    assert extreme['available'] and 'duration_ms' in extreme['outside_training_range']


def test_failed_model_load_does_not_fabricate_prediction(monkeypatch):
    def fail(): raise ValueError('fixture failure')
    monkeypatch.setattr(prediction,'_verified_pipeline',fail)
    r=prediction.predict_product({'duration_ms':10000,'click_count':4,'keypress_count':0},True,'completed')
    assert not r['available'] and r['reason']=='trusted_model_or_inference_unavailable'


def test_inference_failure_does_not_fabricate_score(monkeypatch):
    class FailedModel:
        def predict(self,frame): raise RuntimeError('failure')
    monkeypatch.setattr(prediction,'_verified_pipeline',lambda:FailedModel())
    monkeypatch.setattr(prediction,'_training_ranges',lambda:{name:(0,100000) for name in prediction.FEATURES})
    result=prediction.predict_product({'duration_ms':10000,'click_count':4,'keypress_count':0},True,'completed')
    assert not result['available'] and result['reason']=='trusted_model_or_inference_unavailable'
    assert 'interpretation' not in result
