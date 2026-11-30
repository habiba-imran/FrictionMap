"""Step 11 software tests: synthetic fixtures never access real test outcomes."""
import csv
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from sklearn.dummy import DummyRegressor
from sklearn.linear_model import LinearRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from scripts import regression_final as final
from scripts import regression_final_evaluation as evaluation
from scripts.regression_data import FEATURES, RATINGS, TARGET


def valid_frame():
    return pd.DataFrame({"duration_ms": [1000., 2000., 3000.], "click_count": [0, 1, 2], "keypress_count": [0, 2, 4]})


@pytest.mark.parametrize("kind", ["missing", "extra", "reorder", "duplicate", "nan", "inf", "negative_duration",
                                    "zero_duration", "negative_click", "fractional_count", "text", "boolean", "empty"])
def test_invalid_feature_schema_and_values_fail(kind):
    frame = valid_frame()
    if kind == "missing": frame = frame.drop(columns="keypress_count")
    if kind == "extra": frame["extra"] = 1
    if kind == "reorder": frame = frame[list(reversed(FEATURES))]
    if kind == "duplicate": frame.columns = [FEATURES[0], FEATURES[1], FEATURES[1]]
    if kind == "nan": frame.loc[0, "duration_ms"] = np.nan
    if kind == "inf": frame.loc[0, "duration_ms"] = np.inf
    if kind == "negative_duration": frame.loc[0, "duration_ms"] = -1
    if kind == "zero_duration": frame.loc[0, "duration_ms"] = 0
    if kind == "negative_click": frame.loc[0, "click_count"] = -1
    if kind == "fractional_count": frame["click_count"] = [1.5, 1., 2.]
    if kind == "text": frame["duration_ms"] = ["1", "2", "3"]
    if kind == "boolean": frame["click_count"] = [True, False, True]
    if kind == "empty": frame = frame.iloc[:0]
    with pytest.raises(ValueError): final.validate_features(frame)


def test_valid_zero_counts_and_raw_prediction_no_clipping():
    frame = valid_frame()
    assert final.validate_features(frame).equals(frame)
    class Outside:
        def predict(self, X): return np.array([-3., 2., 9.])
    assert final.prediction(Outside(), frame).tolist() == [-3., 2., 9.]


def test_json_validation_including_duplicate(monkeypatch):
    class Mock:
        def predict(self, X): return np.full(len(X), 2.5)
    monkeypatch.setattr(final, "load_trusted_model", lambda: Mock())
    assert final.infer_json('{"duration_ms":1000,"click_count":0,"keypress_count":2}') == 2.5
    for text in ['{"duration_ms":1000,"click_count":0,"click_count":1,"keypress_count":2}',
                 '{"click_count":0,"duration_ms":1000,"keypress_count":2}',
                 '{"duration_ms":1000,"click_count":0,"keypress_count":NaN}',
                 '{"duration_ms":true,"click_count":0,"keypress_count":2}']:
        with pytest.raises(ValueError): final.infer_json(text)


def test_toy_fit_scaler_and_joblib_reload(tmp_path):
    # These small artificial values are software fixtures, not research data.
    import joblib
    frame = valid_frame(); y = np.array([1, 2, 5])
    pipe = Pipeline([("scale", StandardScaler()), ("model", LinearRegression())])
    pipe.fit(frame, y)
    assert np.allclose(pipe.named_steps["scale"].mean_, frame.mean().to_numpy())
    before = final.prediction(pipe, frame)
    path = tmp_path / "trusted_local_fixture.joblib"; joblib.dump(pipe, path)
    loaded = joblib.load(path)
    assert np.allclose(final.prediction(loaded, frame), before, rtol=0, atol=1e-12)
    assert list(loaded.feature_names_in_) == list(FEATURES)


def records_fixture():
    rows = []
    for model, shift in [(evaluation.NAMES[0], .5), (evaluation.NAMES[1], 1.)]:
        for i in range(104):
            y = i % 6 + 1  # category 7 intentionally absent
            pred = y - shift
            rows.append({"model": model, "test_row": i+1, "participant_id": f"fixture-{i//13}",
              "task_attempt_id": f"attempt-{i}", "observed": y, "prediction": pred,
              "residual": y-pred, "absolute_error": abs(y-pred)})
    return pd.DataFrame(rows)


def test_metrics_rating_and_participant_reconciliation():
    summary, ratings, people = evaluation.summarize_predictions(records_fixture())
    assert summary[evaluation.NAMES[0]]["mae"] == .5
    assert summary[evaluation.NAMES[0]]["rmse"] == .5
    assert summary[evaluation.NAMES[0]]["mean_signed_error_actual_minus_prediction"] == .5
    assert summary[evaluation.NAMES[0]]["within_one_point_fraction"] == 1.
    assert summary[evaluation.NAMES[0]]["participants"] == 8
    assert ratings.groupby("model").n.sum().eq(104).all()
    assert ratings.query("rating == 7").n.eq(0).all()
    assert ratings.query("rating == 7").mae.isna().all()
    assert len(people) == 2


@pytest.mark.parametrize("kind", ["duplicate", "missing", "wrong_target", "wrong_residual", "wrong_pair", "nonfinite", "wrong_model"])
def test_malformed_evaluation_rows_fail(kind):
    rows = records_fixture()
    if kind == "duplicate": rows.loc[0, "test_row"] = 2
    if kind == "missing": rows = rows.iloc[1:]
    if kind == "wrong_target": rows.loc[0, "observed"] = 9
    if kind == "wrong_residual": rows.loc[0, "residual"] = 42
    if kind == "wrong_pair": rows.loc[104, "participant_id"] = "other"
    if kind == "nonfinite": rows.loc[0, "prediction"] = np.inf
    if kind == "wrong_model": rows.loc[0, "model"] = "unapproved"
    with pytest.raises(ValueError): evaluation.summarize_predictions(rows)


def test_no_approval_fails_before_target_access(monkeypatch, tmp_path):
    touched = []
    monkeypatch.setattr(final, "verify_lock", lambda: (_ for _ in ()).throw(ValueError("no approval")))
    monkeypatch.setattr(evaluation, "load_locked_outcomes", lambda *args: touched.append(True))
    monkeypatch.setattr(evaluation, "START", tmp_path / "start.json")
    with pytest.raises(ValueError, match="no approval"): evaluation.run_once()
    assert not touched and not evaluation.START.exists()


def test_existing_start_marker_prevents_reopening_test(monkeypatch, tmp_path):
    marker = tmp_path / "start.json"; marker.write_text("{}")
    touched = []
    monkeypatch.setattr(final, "verify_lock", lambda: {})
    monkeypatch.setattr(evaluation, "START", marker)
    monkeypatch.setattr(evaluation, "load_locked_outcomes", lambda *args: touched.append(True))
    with pytest.raises(ValueError, match="already started"): evaluation.run_once()
    assert not touched


def test_selection_lock_rejects_missing_approval_and_hash_mismatch(tmp_path):
    lock = tmp_path / "selection_lock.json"; checksum = tmp_path / "selection_lock.sha256"
    lock.write_text('{}'); checksum.write_text('0' * 64)
    with pytest.raises(ValueError, match="SHA-256"): final.verify_lock(lock, checksum, tmp_path)
    checksum.write_text(final.sha(lock))
    with pytest.raises(ValueError, match="lock identity"): final.verify_lock(lock, checksum, tmp_path)


def test_metric_edge_cases_are_explicit():
    from scripts.regression_training import regression_metrics
    assert regression_metrics([2, 2], [1, 3])["r2"] is None
    assert regression_metrics([1, 3], [2, 1])["rmse"] == pytest.approx(np.sqrt(2.5))


def test_lock_cannot_be_created_without_acknowledgement():
    with pytest.raises(ValueError, match="acknowledgement"): final.create_lock(False)


def test_reviewed_step9_model_matches_expected_parameters():
    model = final.build_estimators()[final.MODEL_NAME]
    spec = final.model_spec(model)
    assert spec["stages"] == ["scale", "model"]
    assert spec["scaler"] == {"copy": True, "with_mean": True, "with_std": True}
    assert spec["estimator"] == {"copy_X": True, "fit_intercept": True, "n_jobs": None, "positive": False, "tol": 1e-6}


def test_guarded_end_to_end_with_artificial_data(tmp_path, monkeypatch):
    """Exercise output write/read and rerun guard without real research outcomes."""
    from types import SimpleNamespace
    n = 104
    x = pd.DataFrame({"duration_ms": np.arange(n) * 100. + 1000.,
                      "click_count": np.arange(n) % 8, "keypress_count": np.arange(n) % 5})
    y = np.arange(n) % 6 + 1
    groups = pd.Series([f"fixture-{i//13}" for i in range(n)])
    ids = pd.Series([f"attempt-{i}" for i in range(n)])
    toy = SimpleNamespace(train=SimpleNamespace(X=pd.DataFrame(index=range(429))),
                          test=SimpleNamespace(X=x, groups=groups, attempt_ids=ids))
    model = Pipeline([("scale", StandardScaler()), ("model", LinearRegression())]).fit(x, y)
    dummy = Pipeline([("model", DummyRegressor(strategy="median"))]).fit(x, y)
    monkeypatch.setattr(final, "verify_lock", lambda: {})
    monkeypatch.setattr(final, "load_trusted_model", lambda baseline=False: dummy if baseline else model)
    monkeypatch.setattr(evaluation, "load_regression_data", lambda **kwargs: toy)
    monkeypatch.setattr(evaluation, "load_locked_outcomes", lambda data: y)
    monkeypatch.setattr(evaluation, "verify_prepared_hashes", lambda: 34)
    monkeypatch.setattr(evaluation, "RESULTS", tmp_path)
    for name, filename in (("START", "evaluation_started.json"), ("FAILED", "evaluation_failed.json"),
                           ("STATUS", "test_evaluation_status.json"), ("PRIVATE", "private_predictions.csv"),
                           ("SUMMARY", "test_summary.json"), ("RATINGS_FILE", "rating_metrics.csv"),
                           ("PARTICIPANTS", "participant_summary.csv")):
        monkeypatch.setattr(evaluation, name, tmp_path / filename)
    for name, filename in (("LOCK", "lock.json"), ("MODEL", "model.bin"), ("DUMMY", "dummy.bin")):
        path = tmp_path / filename; path.write_bytes(filename.encode()); monkeypatch.setattr(final, name, path)
    (tmp_path / "fit_verification.json").write_text('{}')
    # Once the toy models have been fitted, the evaluation must never call fit.
    monkeypatch.setattr(Pipeline, "fit", lambda *a, **k: (_ for _ in ()).throw(AssertionError("unexpected fit")))
    evaluation.run_once()
    assert json.loads(evaluation.STATUS.read_text())["evaluation_count"] == 1
    assert len(pd.read_csv(evaluation.PRIVATE)) == 208
    evaluation.verify_saved()
    with pytest.raises(ValueError, match="already started"): evaluation.run_once()


@pytest.mark.parametrize("corrupt", [None, "target", "raw", "order", "participant"])
def test_test_outcome_alignment_uses_only_artificial_fixture(tmp_path, corrupt):
    from types import SimpleNamespace
    folder = tmp_path / "datasets/final/eyenalyzer"; folder.mkdir(parents=True)
    names = list(RATINGS)
    metadata, full = [], []
    for i in range(104):
        person = f"fixture-{i//13}"; task = f"task-{i}"; attempt = person + "_" + task
        rating = names[i % 7]
        row = {"split": "test", "split_data_row": str(i+1), "participant_id": person, "task_id": task,
               "task_attempt_id": attempt, "difficulty_raw": rating, TARGET: str(RATINGS[rating])}
        metadata.append(row); full.append(dict(row))
    if corrupt == "target": full[0][TARGET] = "7"
    if corrupt == "raw": full[0]["difficulty_raw"] = "difficult"
    if corrupt == "order": metadata[0]["split_data_row"] = "2"
    if corrupt == "participant": full[0]["participant_id"] = "other"
    for filename, rows in (("eyenalyzer_split_metadata.csv", metadata), ("all_task_features.csv", full)):
        with (folder / filename).open("w", encoding="utf8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=metadata[0].keys()); writer.writeheader(); writer.writerows(rows)
    data = SimpleNamespace(test=SimpleNamespace(attempt_ids=pd.Series([r["task_attempt_id"] for r in metadata]),
                                               groups=pd.Series([r["participant_id"] for r in metadata])))
    if corrupt is None:
        assert evaluation.load_locked_outcomes(data, tmp_path).tolist() == [i % 7 + 1 for i in range(104)]
    else:
        with pytest.raises(ValueError): evaluation.load_locked_outcomes(data, tmp_path)


@pytest.mark.parametrize("fault", ["none", "approval", "configuration", "data_hash", "protocol"])
def test_lock_rejects_unapproved_or_modified_fixture(tmp_path, fault):
    for name in (*final.DATA_FILES, *final.SOURCE_FILES, "results/regression_step9/initial_v3/configuration.json",
                 "results/regression_step10/initial_v3/model_comparison.csv"):
        path = tmp_path / name; path.parent.mkdir(parents=True, exist_ok=True); path.write_text("artificial fixture")
    lock = {"lock_version": "step11-selection-lock-v1", "selection_id": final.VERSION,
      "approval": {"status": "approved", "source": "Zainab's explicit Step 11 approval in this conversation"},
      "selected_model": final.MODEL_NAME, "features": list(FEATURES), "target": TARGET,
      "pipeline": final.model_spec(final.build_estimators()[final.MODEL_NAME]),
      "baseline": {"model": "Dummy Regressor", "parameters": final.build_estimators()["Dummy Regressor"].named_steps["model"].get_params()},
      "training_rows": 429, "training_participants": 33, "heldout_rows": 104, "heldout_participants": 8,
      "versions": final.versions(), "data_sha256": {p: final.sha(tmp_path/p) for p in final.DATA_FILES},
      "source_sha256": {p: final.sha(tmp_path/p) for p in final.SOURCE_FILES},
      "step9_configuration_sha256": final.sha(tmp_path/"results/regression_step9/initial_v3/configuration.json"),
      "step10_comparison_sha256": final.sha(tmp_path/"results/regression_step10/initial_v3/model_comparison.csv"),
      "evaluation_protocol": {"test_access": "one predefined held-out evaluation; exact frozen predictions may be audited",
        "models": ["Linear Regression", "Dummy Regressor"], "metrics": ["MAE", "RMSE", "R2", "mean_signed_error_actual_minus_prediction",
        "median_absolute_error", "within_1_point", "absolute_error_distribution", "out_of_range_counts", "participant_mae", "rating_errors"],
        "predictions": "raw, unrounded, unclipped", "quality_threshold": "none; report observed performance honestly"}}
    if fault == "approval": lock["approval"]["status"] = "pending"
    if fault == "configuration": lock["pipeline"]["estimator"]["positive"] = True
    if fault == "protocol": lock["evaluation_protocol"]["models"].append("unapproved")
    path = tmp_path / "selection_lock.json"; path.write_text(json.dumps(lock), encoding="utf8")
    checksum = tmp_path / "selection_lock.sha256"; checksum.write_text(final.sha(path))
    if fault == "data_hash": (tmp_path/final.DATA_FILES[0]).write_text("changed")
    if fault == "none": assert final.verify_lock(path, checksum, tmp_path)["selection_id"] == final.VERSION
    else:
        with pytest.raises(ValueError): final.verify_lock(path, checksum, tmp_path)
