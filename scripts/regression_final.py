"""Freeze, fit and use the approved experimental Step 11 regression pipeline.

The final test is deliberately in a separate guarded module. Joblib files are
executable on deserialization: load only artifacts created locally by this
workflow, after checking their manifest and SHA-256 digest.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import platform
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn

from scripts.regression_data import FEATURES, TARGET, PROJECT_ROOT, load_regression_data, verify_prepared_hashes
from scripts.regression_training import build_estimators
from scripts.regression_evaluation import load_inputs, participant_table, bootstrap_participants

ROOT = PROJECT_ROOT
RESULTS = ROOT / "results/regression_step11/initial_v1"
ARTIFACTS = ROOT / "artifacts/regression_step11/initial_v1"
SOURCE = ROOT / "results/regression_step9/initial_v3"
STEP10 = ROOT / "results/regression_step10/initial_v3"
LOCK = RESULTS / "selection_lock.json"
LOCK_HASH = RESULTS / "selection_lock.sha256"
MANIFEST = ARTIFACTS / "model_manifest.json"
MODEL = ARTIFACTS / "linear_pipeline.joblib"
DUMMY = ARTIFACTS / "dummy_pipeline.joblib"
SOURCE_FILES = ("scripts/regression_data.py", "scripts/regression_training.py", "scripts/regression_evaluation.py",
                "scripts/regression_final.py", "scripts/regression_final_evaluation.py")
DATA_FILES = tuple("datasets/final/eyenalyzer/" + n for n in
                   ("eyenalyzer_train.csv", "eyenalyzer_test.csv", "eyenalyzer_split_metadata.csv", "all_task_features.csv"))
MODEL_NAME = "Linear Regression"
VERSION = "step11-linear-research-v1"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def json_new(path, data):
    path = Path(path)
    with path.open("x", encoding="utf8", newline="\n") as stream:
        json.dump(data, stream, indent=2, allow_nan=False)
        stream.write("\n")


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf8"))


def versions():
    return {"python": platform.python_version(), "scikit_learn": sklearn.__version__,
            "numpy": np.__version__, "pandas": pd.__version__, "joblib": joblib.__version__}


def model_spec(pipeline):
    return {"stages": [name for name, _ in pipeline.steps],
            "scaler": pipeline.named_steps["scale"].get_params(),
            "estimator": pipeline.named_steps["model"].get_params()}


def validate_features(frame):
    """Require exact ordered named columns and valid original measurement units."""
    require(isinstance(frame, pd.DataFrame), "Input must be a pandas DataFrame")
    require(frame.columns.is_unique, "Duplicate feature columns are not allowed")
    require(list(frame.columns) == list(FEATURES), f"Expected exactly these features in order: {list(FEATURES)}")
    require(len(frame) > 0, "Input must contain at least one row")
    require(all(pd.api.types.is_numeric_dtype(frame[c]) and not pd.api.types.is_bool_dtype(frame[c]) for c in FEATURES),
            "Feature values must be numeric, not strings or booleans")
    values = frame.to_numpy(dtype=float)
    require(np.isfinite(values).all(), "Features must be finite and non-missing")
    require((frame.duration_ms > 0).all(), "duration_ms must be positive")
    for name in ("click_count", "keypress_count"):
        require((frame[name] >= 0).all() and ((frame[name] % 1) == 0).all(), f"{name} must be a nonnegative integer")
    return frame


def prediction(pipeline, frame):
    result = np.asarray(pipeline.predict(validate_features(frame)), dtype=float)
    require(result.shape == (len(frame),) and np.isfinite(result).all(), "Predictions must be finite and aligned")
    return result


def verify_preflight():
    """Training-side verification only; no held-out targets are returned."""
    data = load_regression_data(training_only=True)
    require(len(data.train.X) == 429 and data.train.groups.nunique() == 33, "Unexpected training shape/groups")
    require(len(data.test.groups) == 104 and data.test.groups.nunique() == 8, "Unexpected held-out identities")
    require(set(data.train.groups).isdisjoint(set(data.test.groups)), "Participant overlap")
    validate_features(data.train.X)
    oof, folds, summary, config, checked = load_inputs(SOURCE)
    require(checked["status"] == "PASS" and len(oof) == 1716, "Step 9 verification failed")
    step10cfg = read_json(STEP10 / "configuration.json")
    require(step10cfg["step9_artifacts_sha256"] == {p.name: sha(p) for p in
            (SOURCE / n for n in ("configuration.json", "fold_metrics.csv", "summary.json", "status.json", "oof_predictions.csv"))},
            "Step 10 provenance does not match Step 9 artifacts")
    require(step10cfg["evaluation_source_sha256"] == sha(ROOT / "scripts/regression_evaluation.py"),
            "Step 10 evaluation source hash mismatch")
    pair, _ = bootstrap_participants(participant_table(oof), seed=step10cfg["seed"], replicates=step10cfg["bootstrap_replicates"])
    pd.testing.assert_frame_equal(pd.read_csv(STEP10 / "paired_bootstrap.csv"), pair,
                                  check_dtype=False, check_exact=False, rtol=1e-10, atol=1e-10)
    require(verify_prepared_hashes() == 34, "Prepared dataset integrity failed")
    return data, config


def create_lock(acknowledge):
    require(acknowledge, "Explicit approval acknowledgement is required")
    require(not LOCK.exists() and not LOCK_HASH.exists(), "Selection lock already exists; never overwrite it")
    data, config = verify_preflight()
    model = build_estimators()[MODEL_NAME]
    require(model.named_steps["model"].get_params() == config["models"][MODEL_NAME]["parameters"],
            "Selected estimator differs from Step 9")
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, check=True, capture_output=True, text=True).stdout.strip()
    record = {"lock_version": "step11-selection-lock-v1", "selection_id": VERSION,
      "approval": {"status": "approved", "source": "Zainab's explicit Step 11 approval in this conversation",
                   "recorded_utc": datetime.now(timezone.utc).isoformat()},
      "selected_model": MODEL_NAME, "pipeline": model_spec(model),
      "baseline": {"model": "Dummy Regressor", "parameters": build_estimators()["Dummy Regressor"].named_steps["model"].get_params()},
      "features": list(FEATURES), "feature_units": {"duration_ms": "milliseconds", "click_count": "count", "keypress_count": "count"},
      "target": TARGET, "target_scale": [1, 7], "training_rows": 429, "training_participants": 33,
      "heldout_rows": 104, "heldout_participants": 8,
      "selection": {"primary_metric": "training-side grouped CV MAE", "linear_mean_fold_mae": summary_value(config, 'mean'),
         "rationale": "Lowest observed grouped CV MAE; simple, interpretable model; difference versus Gradient Boosting is uncertain.",
         "limitations": "33 training participants, only two training rating-7 tasks, ordinal scale, no website validation."},
      "evaluation_protocol": {"test_access": "one predefined held-out evaluation; exact frozen predictions may be audited",
        "models": ["Linear Regression", "Dummy Regressor"], "metrics": ["MAE", "RMSE", "R2", "mean_signed_error_actual_minus_prediction",
        "median_absolute_error", "within_1_point", "absolute_error_distribution", "out_of_range_counts", "participant_mae", "rating_errors"],
        "predictions": "raw, unrounded, unclipped", "quality_threshold": "none; report observed performance honestly"},
      "git_head_before_lock": head, "source_sha256": {p: sha(ROOT/p) for p in SOURCE_FILES},
      "data_sha256": {p: sha(ROOT/p) for p in DATA_FILES}, "step9_configuration_sha256": sha(SOURCE / "configuration.json"),
      "step10_comparison_sha256": sha(STEP10 / "model_comparison.csv"), "versions": versions(),
      "intended_use": "Experimental research only; not validated on the FrictionMap website or for production."}
    RESULTS.mkdir(parents=True, exist_ok=True)
    json_new(LOCK, record)
    with LOCK_HASH.open("x", encoding="ascii", newline="\n") as stream:
        stream.write(sha(LOCK) + "  selection_lock.json\n")
    verified = verify_lock()
    print("Selection lock verified SHA-256:", sha(LOCK))
    print("Approved model:", verified["selected_model"], "; source revision:", head)


def summary_value(config, kind):
    # Read the independently verified Step 9 result; never use held-out outcomes.
    return read_json(SOURCE / "summary.json")[MODEL_NAME]["fold_metrics"]["mae"]["mean"]


def verify_lock(lock_path=LOCK, hash_path=LOCK_HASH, root=ROOT):
    lock_path, hash_path, root = Path(lock_path), Path(hash_path), Path(root)
    recorded = hash_path.read_text(encoding="ascii").split()[0]
    require(len(recorded) == 64 and sha(lock_path) == recorded, "Selection lock SHA-256 mismatch")
    lock = read_json(lock_path)
    require(lock.get("lock_version") == "step11-selection-lock-v1" and lock.get("selection_id") == VERSION, "Invalid lock identity")
    require(lock.get("approval", {}).get("status") == "approved" and
            lock["approval"].get("source") == "Zainab's explicit Step 11 approval in this conversation", "Approval missing")
    require(lock.get("selected_model") == MODEL_NAME and lock.get("features") == list(FEATURES) and lock.get("target") == TARGET,
            "Lock model, features or target mismatch")
    require(lock.get("pipeline") == model_spec(build_estimators()[MODEL_NAME]), "Selected pipeline differs from approved lock")
    require(lock.get("baseline") == {"model": "Dummy Regressor", "parameters": build_estimators()["Dummy Regressor"].named_steps["model"].get_params()},
            "Dummy baseline differs from approved lock")
    require(lock.get("evaluation_protocol") == {"test_access": "one predefined held-out evaluation; exact frozen predictions may be audited",
        "models": ["Linear Regression", "Dummy Regressor"], "metrics": ["MAE", "RMSE", "R2", "mean_signed_error_actual_minus_prediction",
        "median_absolute_error", "within_1_point", "absolute_error_distribution", "out_of_range_counts", "participant_mae", "rating_errors"],
        "predictions": "raw, unrounded, unclipped", "quality_threshold": "none; report observed performance honestly"},
        "Evaluation protocol differs from the approved lock")
    require(lock.get("training_rows") == 429 and lock.get("training_participants") == 33 and
            lock.get("heldout_rows") == 104 and lock.get("heldout_participants") == 8, "Lock split mismatch")
    require(lock.get("versions") == versions(), "Runtime versions differ from lock")
    require(set(lock.get("data_sha256", {})) == set(DATA_FILES) and set(lock.get("source_sha256", {})) == set(SOURCE_FILES), "Incomplete lock hashes")
    for relative, expected in {**lock["data_sha256"], **lock["source_sha256"]}.items():
        require(sha(root / relative) == expected, f"Locked file hash mismatch: {relative}")
    require(sha(root / "results/regression_step9/initial_v3/configuration.json") == lock["step9_configuration_sha256"], "Step 9 config mismatch")
    require(sha(root / "results/regression_step10/initial_v3/model_comparison.csv") == lock["step10_comparison_sha256"], "Step 10 evidence mismatch")
    return lock


def fit_and_save():
    lock = verify_lock()
    require(not ARTIFACTS.exists(), "Artifact directory already exists; never overwrite")
    data = load_regression_data(training_only=True)
    validate_features(data.train.X)
    require(len(data.train.X) == 429 and data.train.groups.nunique() == 33, "Wrong training population")
    pipelines = build_estimators()
    model, dummy = pipelines[MODEL_NAME], pipelines["Dummy Regressor"]
    model.fit(data.train.X, data.train.y)
    dummy.fit(data.train.X, data.train.y)
    require(model_spec(model) == lock["pipeline"], "Fitted pipeline differs from lock")
    require(np.isfinite(model.named_steps["model"].coef_).all() and np.isfinite(model.named_steps["model"].intercept_), "Non-finite coefficients")
    sample = data.train.X.iloc[:8].copy()
    before = prediction(model, sample)
    ARTIFACTS.mkdir(parents=True)
    joblib.dump(model, MODEL, compress=3)
    joblib.dump(dummy, DUMMY, compress=3)
    manifest = {"model_id": VERSION, "status": "experimental / research-only", "family": MODEL_NAME,
        "pipeline": lock["pipeline"], "baseline": lock["baseline"], "features": lock["features"],
        "feature_units": lock["feature_units"], "target": TARGET, "target_scale": [1, 7],
        "training_rows": 429, "training_participants": 33, "selection_lock_sha256": sha(LOCK),
        "training_data_sha256": lock["data_sha256"], "git_head_before_lock": lock["git_head_before_lock"],
        "versions": versions(), "random_seed": None, "artifact_sha256": sha(MODEL), "baseline_sha256": sha(DUMMY),
        "artifact": MODEL.name, "baseline_artifact": DUMMY.name,
        "intended_use": lock["intended_use"],
        "security": "Joblib deserialization may execute code; load only trusted local artifacts after hash validation.",
        "limitations": lock["selection"]["limitations"]}
    json_new(MANIFEST, manifest)
    loaded = load_trusted_model()
    after = prediction(loaded, sample)
    difference = float(np.max(np.abs(before - after)))
    require(difference <= 1e-12, "Reloaded model predictions changed")
    require(list(loaded.feature_names_in_) == list(FEATURES), "Reloaded feature names mismatch")
    json_new(RESULTS / "fit_verification.json", {"status": "PASS", "training_rows": 429, "training_participants": 33,
       "fit_used_test_data": False, "reload_training_sample_rows": len(sample), "reload_max_abs_difference": difference,
       "reload_tolerance": 1e-12, "model_sha256": sha(MODEL), "baseline_sha256": sha(DUMMY), "lock_sha256": sha(LOCK)})
    print("Fit and reload verification: PASS; max prediction difference:", difference)
    print("Experimental model SHA-256:", sha(MODEL))


def load_trusted_model(baseline=False):
    """Load only the local fixed artifact after provenance and version checks."""
    lock = verify_lock()
    manifest = read_json(MANIFEST)
    require(manifest.get("model_id") == VERSION and manifest.get("selection_lock_sha256") == sha(LOCK), "Manifest/lock mismatch")
    require(manifest.get("features") == list(FEATURES) and manifest.get("pipeline") == lock["pipeline"], "Manifest schema mismatch")
    require(manifest.get("versions") == versions(), "Unsupported model environment versions")
    name, key = (DUMMY, "baseline_sha256") if baseline else (MODEL, "artifact_sha256")
    require(sha(name) == manifest[key], "Local artifact SHA-256 mismatch")
    fitted = joblib.load(name)  # Only after checking the locally generated artifact and manifest.
    require(list(fitted.feature_names_in_) == list(FEATURES), "Artifact input feature names mismatch")
    if baseline:
        require(fitted.named_steps["model"].get_params() == lock["baseline"]["parameters"], "Baseline parameters mismatch")
    else:
        require(model_spec(fitted) == lock["pipeline"], "Loaded pipeline differs from lock")
    return fitted


def infer_json(value):
    def unique_object(pairs):
        obj = {}
        for key, item in pairs:
            require(key not in obj, f"Duplicate feature: {key}")
            obj[key] = item
        return obj
    item = json.loads(value, object_pairs_hook=unique_object,
                      parse_constant=lambda x: (_ for _ in ()).throw(ValueError("Non-finite JSON number")))
    require(isinstance(item, dict) and list(item) == list(FEATURES), "JSON must contain exactly the approved features in order")
    require(all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in item.values()), "Feature values must be numeric")
    model = load_trusted_model()
    return float(prediction(model, pd.DataFrame([item], columns=FEATURES))[0])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("preflight")
    lock = sub.add_parser("lock"); lock.add_argument("--acknowledge-approval", action="store_true")
    sub.add_parser("verify-lock"); sub.add_parser("fit")
    pred = sub.add_parser("predict"); pred.add_argument("--json", required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "preflight":
            verify_preflight(); print("Training-side preflight: PASS")
        elif args.command == "lock": create_lock(args.acknowledge_approval)
        elif args.command == "verify-lock": verify_lock(); print("Selection lock PASS; SHA-256:", sha(LOCK))
        elif args.command == "fit": fit_and_save()
        else: print(json.dumps({"status": "experimental / research-only", "raw_prediction": infer_json(args.json)}))
    except (ValueError, OSError, KeyError, subprocess.SubprocessError, AssertionError) as exc:
        print("Step 11: FAIL:", exc, file=sys.stderr); return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
