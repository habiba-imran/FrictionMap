"""Training contract tests use small artificial software fixtures only."""

from dataclasses import replace
import json
import shutil

import numpy as np
import pandas as pd
import pytest
import scripts.regression_training as training
from sklearn.base import BaseEstimator, RegressorMixin
from sklearn.linear_model import LinearRegression
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from scripts.regression_data import (
    FEATURES, TARGET, GroupedFold, LockedTestIdentities, TrainingCVData, TrainingData, make_grouped_folds,
)
from scripts.regression_training import (
    ExperimentError, MODEL_NAMES, _configuration, _write_json, build_estimators,
    compare_artifacts, regression_metrics, run_experiment, verify_artifacts,
)


def make_fixture(group_count=10, per_group=2):
    """Generate anonymous software-test rows; these are not research ratings."""
    n = group_count * per_group
    index = np.arange(n)
    train = TrainingData(
        pd.DataFrame({FEATURES[0]: 1000 + index * 17, FEATURES[1]: 3 + index % 7,
                      FEATURES[2]: index % 4}),
        pd.Series(index % 7 + 1, name=TARGET),
        pd.Series([f"fixture-group-{i // per_group}" for i in index], name="participant_id"),
        pd.Series([f"fixture-attempt-{i}" for i in index], name="task_attempt_id"),
    )
    test = LockedTestIdentities(pd.Series([f"held-group-{i // 13}" for i in range(104)]),
                                pd.Series([f"held-attempt-{i}" for i in range(104)]))
    return TrainingCVData(train=train, test=test)


def toy_folds(data):
    return tuple(GroupedFold(a, b) for a, b in GroupKFold(n_splits=5, shuffle=False).split(
        data.train.X, data.train.y, data.train.groups
    ))


def fast_estimators():
    estimators = build_estimators()
    estimators["Random Forest Regressor"].set_params(model__n_estimators=3)
    estimators["Gradient Boosting Regressor"].set_params(model__n_estimators=3)
    return estimators


class RecordingScaler(StandardScaler):
    seen_means = []

    def fit(self, X, y=None, sample_weight=None):
        self.__class__.seen_means.append(np.asarray(X).mean(axis=0))
        return super().fit(X, y, sample_weight=sample_weight)


class BrokenFit(BaseEstimator, RegressorMixin):
    def fit(self, X, y):
        raise RuntimeError("intentional fit failure")


class NonfinitePrediction(BaseEstimator, RegressorMixin):
    def fit(self, X, y):
        self.fitted_ = True
        return self

    def predict(self, X):
        return np.full(len(X), np.nan)


def test_estimators_and_fixed_initial_configuration():
    models = build_estimators()
    assert tuple(models) == MODEL_NAMES
    assert all(isinstance(model, Pipeline) for model in models.values())
    assert models['Dummy Regressor'].named_steps['model'].strategy == 'median'
    assert isinstance(models['Linear Regression'].named_steps['scale'], StandardScaler)
    assert models['Random Forest Regressor'].named_steps['model'].random_state == 42
    assert models['Gradient Boosting Regressor'].named_steps['model'].random_state == 42


def test_metrics_handle_undefined_r2_and_invalid_predictions():
    result = regression_metrics([3, 3], [1, 2])
    assert result['mae'] == 1.5
    assert result['r2'] is None
    assert result['rmse'] >= 0
    assert regression_metrics([3], [3])['r2'] is None
    known = regression_metrics([1, 2, 3], [1, 3, 2])
    assert known['mae'] == pytest.approx(2 / 3)
    assert known['rmse'] == pytest.approx(np.sqrt(2 / 3))
    assert known['r2'] == pytest.approx(0)
    assert regression_metrics([1, 2, 3], [10, 10, 10])['r2'] < 0
    with pytest.raises(ExperimentError, match='non-finite'):
        regression_metrics([1, 2], [np.nan, 1])


def test_real_grouped_training_on_small_software_fixture_is_reproducible():
    data = make_fixture()
    folds = toy_folds(data)
    first_folds, first_oof, summary = run_experiment(data, folds, fast_estimators())
    second_folds, second_oof, _ = run_experiment(data, folds, fast_estimators())
    assert len(first_folds) == 20 and len(first_oof) == 4 * len(data.train.X)
    assert (first_folds.participant_overlap == 0).all()
    assert first_folds.validation_mae.ge(0).all() and first_folds.validation_rmse.ge(0).all()
    assert set(summary) == set(MODEL_NAMES)
    assert np.isfinite(first_oof.prediction).all()
    assert np.allclose(first_oof.prediction, second_oof.prediction, rtol=0, atol=1e-10)
    pd.testing.assert_frame_equal(first_folds, second_folds)
    for name in MODEL_NAMES:
        oof = first_oof[first_oof.model.eq(name)]
        assert sorted(oof.training_row) == list(range(1, len(data.train.X) + 1))
        assert summary[name]['folds_completed'] == 5
        assert summary[name]['full_training_smoke']['prediction_count'] == len(data.train.X)


def test_scaler_fits_only_fold_training_rows_then_full_training():
    data = make_fixture()
    folds = toy_folds(data)
    models = fast_estimators()
    models['Linear Regression'] = Pipeline([('scale', RecordingScaler()), ('model', LinearRegression())])
    RecordingScaler.seen_means = []
    run_experiment(data, folds, models)
    expected = [data.train.X.iloc[f.train_indices].to_numpy().mean(axis=0) for f in folds]
    expected.append(data.train.X.to_numpy().mean(axis=0))
    assert len(RecordingScaler.seen_means) == 6
    for seen, wanted in zip(RecordingScaler.seen_means, expected):
        assert np.allclose(seen, wanted)


@pytest.mark.parametrize('kind,message', [
    ('order', 'Feature schema/order'), ('missing', 'Feature schema/order'),
    ('nan', 'non-finite'), ('binary', 'binary target'), ('duplicate', 'Duplicate or missing'),
    ('misaligned', 'indices are not aligned'), ('test_id', 'Held-out attempt'),
    ('group_overlap', 'Participant overlap'),
])
def test_invalid_training_inputs_fail(kind, message):
    data = make_fixture()
    folds = toy_folds(data)
    train = data.train
    if kind == 'order':
        train = replace(train, X=train.X[list(reversed(FEATURES))])
    elif kind == 'missing':
        train = replace(train, X=train.X.drop(columns=[FEATURES[0]]))
    elif kind == 'nan':
        X = train.X.copy(); X.iloc[0, 0] = np.nan; train = replace(train, X=X)
    elif kind == 'binary':
        train = replace(train, y=train.y.rename('difficulty_binary'))
    elif kind == 'duplicate':
        ids = train.attempt_ids.copy(); ids.iloc[1] = ids.iloc[0]; train = replace(train, attempt_ids=ids)
    elif kind == 'misaligned':
        train = replace(train, y=train.y.iloc[::-1])
    elif kind == 'test_id':
        ids = train.attempt_ids.copy(); ids.iloc[0] = data.test.attempt_ids.iloc[0]; train = replace(train, attempt_ids=ids)
    elif kind == 'group_overlap':
        first = folds[0]
        overlap_index = int(first.train_indices[0])
        valid_index = int(first.validation_indices[0])
        groups = train.groups.copy(); groups.iloc[overlap_index] = groups.iloc[valid_index]
        train = replace(train, groups=groups)
    with pytest.raises(ExperimentError, match=message):
        run_experiment(replace(data, train=train), folds, fast_estimators())


def test_fit_failures_and_nonfinite_predictions_are_reported():
    data = make_fixture()
    for model, message in [(BrokenFit(), 'fit failed'), (NonfinitePrediction(), 'non-finite predictions')]:
        models = fast_estimators(); models['Dummy Regressor'] = Pipeline([('model', model)])
        with pytest.raises(ExperimentError, match=message):
            run_experiment(data, toy_folds(data), models)


def test_artifacts_round_trip_and_corruption_detection(tmp_path, monkeypatch):
    data = make_fixture(group_count=33, per_group=13)
    folds = make_grouped_folds(data)
    fold_rows, oof, summary = run_experiment(data, folds, fast_estimators())
    _write_json(tmp_path / 'configuration.json', _configuration())
    _write_json(tmp_path / 'summary.json', summary)
    _write_json(tmp_path / 'status.json', {'status': 'complete', 'locked_test_evaluated': False,
                                           'model_artifacts_saved': False})
    fold_rows.to_csv(tmp_path / 'fold_metrics.csv', index=False, float_format='%.17g')
    oof.to_csv(tmp_path / 'oof_predictions.csv', index=False, float_format='%.17g')
    assert verify_artifacts(tmp_path, data=data)['status'] == 'PASS'
    second = tmp_path / 'second'
    second.mkdir()
    for name in ['configuration.json', 'summary.json', 'status.json', 'fold_metrics.csv', 'oof_predictions.csv']:
        shutil.copy2(tmp_path / name, second / name)
    config = json.loads((second / 'configuration.json').read_text(encoding='utf8'))
    config['git_head_before_run'] = 'different-commit-same-source'
    _write_json(second / 'configuration.json', config)
    monkeypatch.setattr(training, 'load_regression_data', lambda **kwargs: data)
    assert compare_artifacts(tmp_path, second)['status'] == 'PASS'
    altered = pd.read_csv(tmp_path / 'oof_predictions.csv')
    altered.loc[0, 'prediction'] += 0.5
    altered.to_csv(tmp_path / 'oof_predictions.csv', index=False)
    with pytest.raises(ExperimentError, match='residual'):
        verify_artifacts(tmp_path, data=data)


def test_missing_artifact_and_existing_output_are_rejected(tmp_path, monkeypatch):
    with pytest.raises(ExperimentError, match='Cannot read experiment artifacts'):
        verify_artifacts(tmp_path / 'missing')
    output = tmp_path / 'results/regression_step9/existing'
    output.mkdir(parents=True)
    sentinel = output / 'keep.txt'
    sentinel.write_text('keep', encoding='utf8')
    fake = make_fixture()
    monkeypatch.setattr(training, 'PROJECT_ROOT', tmp_path)
    monkeypatch.setattr(training, 'load_regression_data', lambda **kwargs: fake)
    monkeypatch.setattr(training, 'make_grouped_folds', lambda data: toy_folds(data))
    monkeypatch.setattr(training, 'verify_prepared_hashes', lambda: 34)
    fake = replace(fake, train=replace(fake.train,
        X=pd.concat([fake.train.X] * 22, ignore_index=True).iloc[:429],
        y=pd.concat([fake.train.y] * 22, ignore_index=True).iloc[:429],
        groups=pd.concat([fake.train.groups] * 22, ignore_index=True).iloc[:429],
        attempt_ids=pd.concat([fake.train.attempt_ids] * 22, ignore_index=True).iloc[:429]))
    with pytest.raises(ExperimentError, match='Cannot create new run directory'):
        training.execute(output)
    assert sentinel.read_text(encoding='utf8') == 'keep'
