"""Trusted frozen-model inference for explicitly compatible product features."""
from functools import lru_cache
import math
import os
from pathlib import Path
import pandas as pd
from scripts.difficulty_interpretation import interpret_score

PROJECT_ROOT=Path(__file__).resolve().parents[1]
FEATURES=('duration_ms','click_count','keypress_count')
VERSION='step11-linear-research-v1'
MODEL=PROJECT_ROOT/'artifacts/regression_step11/initial_v1/linear_pipeline.joblib'
MANIFEST=PROJECT_ROOT/'artifacts/regression_step11/initial_v1/model_manifest.json'
LOCK=PROJECT_ROOT/'results/regression_step11/initial_v1/selection_lock.json'

def sha(path):
    import hashlib
    with path.open('rb') as stream: return hashlib.file_digest(stream,'sha256').hexdigest()

TRUSTED_MODEL_SHA256='37670ee93df16d25dc0e7ac786c4eee90d2ab2f280fc3c731937fe396035e15b'
TRUSTED_LOCK_SHA256='2defd9ba7588194802856d61a29de9c092df33bed248e5f0a5b98033f20dd1ff'
TRUSTED_MANIFEST_SHA256='df44e9c2e772fd9478ab964f8fc766e3e571e98804d9a484ea2b7c4eb8a7a884'
LIMITATION=('Experimental research-only estimate; website capture and Eyenalyzer measurement '
            'equivalence and external predictive validity have not been established.')


@lru_cache(maxsize=1)
def _verified_pipeline():
    if sha(MODEL)!=TRUSTED_MODEL_SHA256 or sha(LOCK)!=TRUSTED_LOCK_SHA256:
        raise ValueError('Trusted model or lock hash mismatch')
    if os.environ.get('FRICTIONMAP_HOSTED_INFERENCE') != '1':
        # Preserve the original full research-side verification locally.
        from scripts.regression_final import load_trusted_model
        return load_trusted_model()
    # Hosted inference has no research rows. Verify fixed byte-level trust
    # anchors before deserialization, then check the locked pipeline itself.
    import json, platform, joblib, numpy, sklearn
    if sha(MANIFEST)!=TRUSTED_MANIFEST_SHA256:
        raise ValueError('Trusted manifest hash mismatch')
    lock=json.loads(LOCK.read_text(encoding='utf-8'))
    manifest=json.loads(MANIFEST.read_text(encoding='utf-8'))
    versions={'python':platform.python_version(),'scikit_learn':sklearn.__version__,
              'numpy':numpy.__version__,'pandas':pd.__version__,'joblib':joblib.__version__}
    if manifest.get('versions')!=versions or lock.get('versions')!=versions:
        raise ValueError('Unsupported frozen model environment')
    if (manifest.get('artifact_sha256')!=TRUSTED_MODEL_SHA256 or
        manifest.get('selection_lock_sha256')!=TRUSTED_LOCK_SHA256 or
        manifest.get('features')!=list(FEATURES) or lock.get('features')!=list(FEATURES) or
        manifest.get('pipeline')!=lock.get('pipeline')):
        raise ValueError('Frozen model metadata mismatch')
    model=joblib.load(MODEL)
    spec={'stages':[name for name,_ in model.steps],
          'scaler':model.named_steps['scale'].get_params(),
          'estimator':model.named_steps['model'].get_params()}
    if spec!=lock['pipeline'] or list(model.feature_names_in_)!=list(FEATURES):
        raise ValueError('Frozen model schema mismatch')
    return model


@lru_cache(maxsize=1)
def _training_ranges():
    if os.environ.get('FRICTIONMAP_HOSTED_INFERENCE') == '1':
        # Exact extrema verified against the locked training CSV locally; no
        # individual research observations are present in the hosted image.
        return {'duration_ms':(8655.0,339335.0),'click_count':(4.0,108.0),'keypress_count':(0.0,198.0)}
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
