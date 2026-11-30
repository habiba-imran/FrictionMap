"""Evaluation tests: test fixtures do not represent research observations."""
import json
import shutil
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from scripts import regression_data as rd
from scripts import regression_evaluation as ev
from scripts.regression_training import regression_metrics

SOURCE = Path("results/regression_step9/initial_v3")


@pytest.fixture
def real_artifacts():
    if not (SOURCE / "oof_predictions.csv").exists():
        pytest.skip("Local ignored Step 9 OOF file is unavailable; reproduce Step 9 explicitly")
    return ev.load_inputs(SOURCE)


@pytest.fixture
def participants():
    rows = []
    # Unequal task counts distinguish participant-balanced and row-weighted means.
    for person, n, errors in [("a", 1, [1, 0, 2, 1]), ("b", 9, [3, 2, 1, 3]),
                              ("c", 2, [2, 1, 3, 2])]:
        for model, value in zip(ev.MODEL_NAMES, errors):
            rows.append({"participant_id": person, "model": model, "n": n, "mae": value})
    return pd.DataFrame(rows)


def test_actual_artifacts_counts_models_alignment(real_artifacts):
    oof, folds, summary, config, verified = real_artifacts
    assert verified == {"models": 4, "fold_rows": 20, "oof_rows": 1716, "status": "PASS"}
    assert set(oof.model) == set(ev.MODEL_NAMES)
    assert oof.groupby("model").size().eq(429).all()
    assert not oof.duplicated(["model", "task_attempt_id"]).any()
    assert np.isfinite(oof.prediction).all()
    assert oof.observed.isin(range(1, 8)).all()
    assert oof.groupby(["model", "participant_id"]).fold.nunique().eq(1).all()
    assert set(folds.fold) == set(range(1, 6))
    assert (folds.participant_overlap == 0).all()
    assert config["features"] == list(rd.FEATURES)


def test_actual_metrics_and_fold_vs_pooled(real_artifacts):
    oof, folds, summary, _, _ = real_artifacts
    p = ev.participant_table(oof)
    comparison, _, ratings, _ = ev.summarize(oof, folds, p)
    for row in comparison.itertuples():
        assert row.pooled_mae == pytest.approx(summary[row.model]["pooled_oof"]["mae"], abs=1e-10)
        assert row.pooled_rmse == pytest.approx(summary[row.model]["pooled_oof"]["rmse"], abs=1e-10)
        assert row.pooled_r2 == pytest.approx(summary[row.model]["pooled_oof"]["r2"], abs=1e-10)
        assert row.fold_mae_mean == pytest.approx(summary[row.model]["fold_metrics"]["mae"]["mean"])
        assert row.fold_mae_mean != pytest.approx(row.pooled_mae, abs=1e-5)
    assert ratings.groupby("model").n.sum().eq(429).all()
    assert ratings.query("rating == 7").n.eq(2).all()


def test_metrics_rmse_and_undefined_r2():
    m = regression_metrics([1, 3], [2, 1])
    assert m["mae"] == 1.5
    assert m["rmse"] == pytest.approx(np.sqrt(2.5))
    assert m["r2"] == pytest.approx(-1.5)
    assert regression_metrics([2, 2], [2, 3])["r2"] is None
    assert regression_metrics([2], [3])["r2"] is None


def test_participant_balanced_not_row_weighted(participants):
    p = participants.query("model == @ev.LINEAR")
    assert p.mae.mean() == 1
    assert np.average(p.mae, weights=p.n) == pytest.approx(20 / 12)


def test_bootstrap_reproducible_and_shared_paired_resamples(participants):
    first, first_intervals = ev.bootstrap_participants(participants, seed=9, replicates=500)
    second, second_intervals = ev.bootstrap_participants(participants, seed=9, replicates=500)
    pd.testing.assert_frame_equal(first, second)
    pd.testing.assert_frame_equal(first_intervals, second_intervals)
    linear_boost = first.iloc[0]
    # All participant-wise Linear minus Boost differences equal -1; paired
    # participant bootstrap must preserve that value, including multiplicity.
    assert linear_boost.observed_difference == -1
    assert linear_boost.ci_low == pytest.approx(-1)
    assert linear_boost.ci_high == pytest.approx(-1)


def test_bootstrap_requires_complete_participants(participants):
    with pytest.raises(ValueError, match="Incomplete"):
        ev.bootstrap_participants(participants.iloc[:-1], replicates=10)


def test_bootstrap_rejects_invalid_count(participants):
    with pytest.raises(ValueError, match="at least two"):
        ev.bootstrap_participants(participants, replicates=1)


def test_residual_sign_and_no_clipping(real_artifacts):
    oof = real_artifacts[0]
    assert np.allclose(oof.residual, oof.observed - oof.prediction)
    assert np.allclose(oof.absolute_error, abs(oof.observed - oof.prediction))
    # Outside-range values remain valid raw outputs, not silently clipped.
    sample = pd.DataFrame({"observed": [1, 7], "prediction": [-1, 8]})
    assert regression_metrics(sample.observed, sample.prediction)["mae"] == 1.5


def test_constant_spearman_is_explicitly_undefined():
    assert np.isnan(ev.spearman([1, 2, 3], [2, 2, 2]))
    assert ev.spearman([1, 2, 3], [1, 3, 2]) == pytest.approx(.5)


def test_missing_oof_file_fails(tmp_path):
    for name in ("configuration.json", "fold_metrics.csv", "summary.json", "status.json"):
        shutil.copy(SOURCE / name, tmp_path / name)
    with pytest.raises((OSError, ValueError), match="artifacts"):
        ev.load_inputs(tmp_path)


@pytest.mark.parametrize("mutation", ["duplicate", "missing", "nonfinite", "bad_target", "bad_fold"])
def test_malformed_oof_fails(tmp_path, real_artifacts, mutation):
    for name in ("configuration.json", "fold_metrics.csv", "summary.json", "status.json", "oof_predictions.csv"):
        shutil.copy(SOURCE / name, tmp_path / name)
    path = tmp_path / "oof_predictions.csv"
    d = pd.read_csv(path)
    if mutation == "duplicate": d.loc[0, "training_row"] = d.loc[1, "training_row"]
    if mutation == "missing": d = d.iloc[1:]
    if mutation == "nonfinite": d.loc[0, "prediction"] = np.inf
    if mutation == "bad_target": d.loc[0, "observed"] = 8
    if mutation == "bad_fold": d.loc[0, "fold"] = 9
    d.to_csv(path, index=False)
    with pytest.raises(ValueError):
        ev.load_inputs(tmp_path)


def test_configuration_tampering_fails(tmp_path):
    config = json.loads((SOURCE / "configuration.json").read_text())
    config["features"] = ["duration_ms"]
    (tmp_path / "configuration.json").write_text(json.dumps(config))
    with pytest.raises(ValueError, match="provenance mismatch: features"):
        ev.load_inputs(tmp_path)


def test_training_only_never_reads_test_features(monkeypatch, real_artifacts):
    original = rd._read_features
    seen = []
    def guard(path):
        seen.append(path.name)
        assert path.name != "eyenalyzer_test.csv"
        return original(path)
    monkeypatch.setattr(rd, "_read_features", guard)
    ev.load_inputs(SOURCE)
    assert seen == ["eyenalyzer_train.csv"]


def test_no_model_fit_and_outputs_reload(tmp_path, monkeypatch, real_artifacts):
    from sklearn.pipeline import Pipeline
    def no_fit(*args, **kwargs):
        raise AssertionError("Step 10 attempted to fit a model")
    monkeypatch.setattr(Pipeline, "fit", no_fit)
    out = tmp_path / "evaluation"
    ev.execute(SOURCE, out, replicates=100)
    assert json.loads((out / "status.json").read_text())["models_fitted"] is False
    assert len(pd.read_csv(out / "model_comparison.csv")) == 4
    assert len(pd.read_csv(out / "rating_analysis.csv")) == 28
    assert len(list((out / "figures").glob("*.png"))) == 9
    with pytest.raises(ValueError, match="already exists"):
        ev.execute(SOURCE, out, replicates=100)


def test_empty_rating_group_is_reported(real_artifacts):
    oof, folds, _, _, _ = real_artifacts
    reduced = oof[oof.observed != 7]
    p = ev.participant_table(reduced)
    _, _, ratings, _ = ev.summarize(reduced, folds, p)
    empty = ratings[ratings.rating == 7]
    assert empty.n.eq(0).all()
    assert empty.mae.isna().all()


def test_output_figures_do_not_label_participants(real_artifacts, tmp_path, monkeypatch):
    # Capture axes text before PNG rendering; names must never be labels.
    oof, folds, _, _, _ = real_artifacts
    p = ev.participant_table(oof)
    c, _, ratings, _ = ev.summarize(oof, folds, p)
    pairs, _ = ev.bootstrap_participants(p, replicates=20)
    original = ev.plt.close
    seen = []
    def inspect(fig):
        seen.extend(t.get_text() for ax in fig.axes for t in ax.findobj(match=ev.matplotlib.text.Text))
        original(fig)
    monkeypatch.setattr(ev.plt, "close", inspect)
    ev.make_figures(oof, folds, p, ratings, pairs, c, tmp_path)
    assert not set(oof.participant_id).intersection(seen)
