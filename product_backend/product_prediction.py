"""Trusted frozen-model inference for explicitly compatible product features."""
from functools import lru_cache
import math
import pandas as pd
from scripts.difficulty_interpretation import interpret_score
from scripts.regression_final import MODEL, MANIFEST, LOCK, VERSION, load_trusted_model, sha
from scripts.regression_data import FEATURES, PROJECT_ROOT

TRUSTED_MODEL_SHA256='37670ee93df16d25dc0e7ac786c4eee90d2ab2f280fc3c731937fe396035e15b'
TRUSTED_LOCK_SHA256='2defd9ba7588194802856d61a29de9c092df33bed248e5f0a5b98033f20dd1ff'
LIMITATION=('Experimental research-only estimate; website capture and Eyenalyzer measurement '
            'equivalence and external predictive validity have not been established.')


@lru_cache(maxsize=1)
def _verified_pipeline():
    if sha(MODEL)!=TRUSTED_MODEL_SHA256 or sha(LOCK)!=TRUSTED_LOCK_SHA256:
        raise ValueError('Trusted model or lock hash mismatch')
    # The existing loader also checks the manifest, locked inputs and exact
    # dependency versions before deserializing the local artifact.
    model=load_trusted_model()
    return model


@lru_cache(maxsize=1)
def _training_ranges():
    import json
    path=PROJECT_ROOT/'datasets/final/eyenalyzer/eyenalyzer_train.csv'
    manifest=json.loads((PROJECT_ROOT/'datasets/source_manifest.json').read_text(encoding='utf-8'))
    if sha(path)!=manifest['datasets/final/eyenalyzer/eyenalyzer_train.csv']:
        raise ValueError('Training feature integrity mismatch')
    frame=pd.read_csv(path,usecols=list(FEATURES))
    if len(frame)!=429 or frame.isna().any().any(): raise ValueError('Training feature ranges unavailable')
    return {name:(float(frame[name].min()),float(frame[name].max())) for name in FEATURES}


def predict_product(features,capture_valid,terminal_status):
    """Return explicit availability; never substitute for missing predictors."""
    result={'available':False,'model_version':VERSION,'model_sha256':TRUSTED_MODEL_SHA256,
            'limitations':LIMITATION}
    if not capture_valid or terminal_status!='completed':
        return {**result,'reason':'capture_ineligible'}
    values=[features.get(k) for k in FEATURES]
    if any(isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or v<0 for v in values):
        return {**result,'reason':'predictors_unavailable_or_invalid'}
    try:
        model=_verified_pipeline();ranges=_training_ranges()
        frame=pd.DataFrame([values],columns=list(FEATURES))
        raw=float(model.predict(frame)[0])
        interpreted=interpret_score(raw)
        outside={name:{'value':float(value),'training_min':ranges[name][0],'training_max':ranges[name][1]}
                 for name,value in zip(FEATURES,values) if not ranges[name][0]<=value<=ranges[name][1]}
        return {**result,'available':True,'reason':None,'predictors':dict(zip(FEATURES,values)),
                'outside_training_range':outside,'interpretation':interpreted}
    except Exception:
        # Keep internal exception details out of API results; behavioral analysis
        # must remain independent of an unavailable prediction.
        return {**result,'reason':'trusted_model_or_inference_unavailable'}
