"""Initial grouped regression experiment; no held-out test evaluation.

Run and verify with ``python -m scripts.regression_training --help``.
Row-level out-of-fold outputs are research data; keep them local/private.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import sklearn
from sklearn.base import clone
from sklearn.dummy import DummyRegressor
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from scripts.regression_data import (
    DataValidationError, FEATURES, TARGET, PROJECT_ROOT,
    load_regression_data, make_grouped_folds, verify_prepared_hashes,
)

SEED = 42
MODEL_NAMES = ("Dummy Regressor", "Linear Regression", "Random Forest Regressor", "Gradient Boosting Regressor")
METRICS = ("mae", "rmse", "r2")


class ExperimentError(ValueError):
    """An experiment input, fit, prediction or output is invalid."""


def _require(ok: bool, message: str) -> None:
    if not ok:
        raise ExperimentError(message)


def build_estimators() -> dict[str, Pipeline]:
    """Return the four fixed initial pipelines; no search or fitting occurs."""
    return {
        "Dummy Regressor": Pipeline([("model", DummyRegressor(strategy="median"))]),
        "Linear Regression": Pipeline([("scale", StandardScaler()), ("model", LinearRegression())]),
        "Random Forest Regressor": Pipeline([("model", RandomForestRegressor(
            n_estimators=200, max_depth=6, min_samples_split=2, min_samples_leaf=3,
            max_features=1.0, random_state=SEED, n_jobs=1,
        ))]),
        "Gradient Boosting Regressor": Pipeline([("model", GradientBoostingRegressor(
            n_estimators=100, learning_rate=0.03, max_depth=2, min_samples_leaf=3,
            subsample=1.0, random_state=SEED,
        ))]),
    }


def regression_metrics(observed, predicted) -> dict[str, float | None]:
    """Return MAE, RMSE and R²; R² is None for constant or insufficient y."""
    y = np.asarray(observed, dtype=float)
    p = np.asarray(predicted, dtype=float)
    _require(y.ndim == p.ndim == 1 and len(y) == len(p) and len(y) > 0, "Metric inputs must be equal nonempty vectors")
    _require(np.isfinite(y).all() and np.isfinite(p).all(), "Metric inputs contain non-finite values")
    r2 = None if len(y) < 2 or np.ptp(y) == 0 else float(r2_score(y, p, force_finite=False))
    _require(r2 is None or np.isfinite(r2), "R² is non-finite for nonconstant targets")
    return {"mae": float(mean_absolute_error(y, p)),
            "rmse": float(np.sqrt(mean_squared_error(y, p))), "r2": r2}


def _validate_inputs(train, folds, test_attempt_ids, test_groups) -> None:
    X, y, groups, ids = train.X, train.y, train.groups, train.attempt_ids
    n = len(X)
    _require(list(X.columns) == list(FEATURES), f"Feature schema/order must be {list(FEATURES)}")
    _require(len(y) == len(groups) == len(ids) == n and n > 0, "Training arrays are not row-aligned")
    _require(y.name == TARGET, f"Training target must be {TARGET}; binary target is not permitted")
    _require(X.index.equals(y.index) and X.index.equals(groups.index) and X.index.equals(ids.index),
             "Training indices are not aligned")
    _require(ids.is_unique and not ids.isna().any() and not groups.isna().any(), "Duplicate or missing row IDs/groups")
    _require(set(ids).isdisjoint(set(test_attempt_ids)), "Held-out attempt found in training")
    _require(set(groups).isdisjoint(set(test_groups)), "Held-out participant found in training")
    try:
        x_numeric = X.to_numpy(dtype=float)
        y_numeric = y.to_numpy(dtype=float)
    except (TypeError, ValueError) as exc:
        raise ExperimentError("Features and target must be numeric") from exc
    _require(np.isfinite(x_numeric).all() and np.isfinite(y_numeric).all(), "Features/target contain non-finite values")
    _require(np.isin(y_numeric, np.arange(1, 8)).all(), "Ordinal target must contain integer ratings 1–7")
    _require(len(folds) == 5, "Exactly five grouped folds are required")
    coverage = np.zeros(n, dtype=int)
    for f in folds:
        ti, vi = np.asarray(f.train_indices), np.asarray(f.validation_indices)
        _require(ti.ndim == vi.ndim == 1 and len(ti) > 0 and len(vi) > 0, "Invalid fold indices")
        _require(np.issubdtype(ti.dtype, np.integer) and np.issubdtype(vi.dtype, np.integer), "Fold indices must be integers")
        _require(len(set(ti)) == len(ti) and len(set(vi)) == len(vi), "Duplicate fold indices")
        _require(set(ti).isdisjoint(set(vi)) and set(ti) | set(vi) == set(range(n)), "Fold partitions are not complementary")
        _require(set(groups.iloc[ti]).isdisjoint(set(groups.iloc[vi])), "Participant overlap in fold")
        _require(set(ids.iloc[ti]).isdisjoint(set(test_attempt_ids)) and set(ids.iloc[vi]).isdisjoint(set(test_attempt_ids)),
                 "Held-out attempt in fold")
        coverage[vi] += 1
    _require(bool((coverage == 1).all()), "Every training row must receive exactly one validation prediction")


def _predict(pipeline, X, expected: int, context: str) -> np.ndarray:
    try:
        result = np.asarray(pipeline.predict(X), dtype=float)
    except Exception as exc:
        raise ExperimentError(f"{context}: prediction failed: {exc}") from exc
    _require(result.shape == (expected,) and np.isfinite(result).all(), f"{context}: invalid or non-finite predictions")
    return result


def run_experiment(data, folds, estimators: dict[str, Pipeline] | None = None) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Fit fixed candidates in grouped folds and on full training data.

    `data` contains training records and held-out identities only. Returned
    frames contain fold metrics and row-aligned out-of-fold predictions; the
    summary also records full-training smoke-test prediction ranges.
    """
    train = data.train
    _validate_inputs(train, folds, data.test.attempt_ids, data.test.groups)
    estimators = build_estimators() if estimators is None else estimators
    _require(tuple(estimators) == MODEL_NAMES, "Expected the four fixed estimators in the documented order")
    fold_rows, predictions, summary = [], [], {}
    for name, estimator in estimators.items():
        oof = np.full(len(train.X), np.nan)
        fold_assignment = np.zeros(len(train.X), dtype=int)
        model_rows = []
        for fold_number, fold in enumerate(folds, 1):
            ti, vi = fold.train_indices, fold.validation_indices
            fitted = clone(estimator)
            try:
                fitted.fit(train.X.iloc[ti], train.y.iloc[ti])
            except Exception as exc:
                raise ExperimentError(f"{name}, fold {fold_number}: fit failed: {exc}") from exc
            valid_pred = _predict(fitted, train.X.iloc[vi], len(vi), f"{name}, fold {fold_number}")
            train_pred = _predict(fitted, train.X.iloc[ti], len(ti), f"{name}, fold {fold_number} training")
            _require(bool(np.isnan(oof[vi]).all()), f"{name}: duplicate OOF assignment")
            oof[vi] = valid_pred
            fold_assignment[vi] = fold_number
            validation = regression_metrics(train.y.iloc[vi], valid_pred)
            training = regression_metrics(train.y.iloc[ti], train_pred)
            row = {"model": name, "fold": fold_number, "training_rows": len(ti), "validation_rows": len(vi),
                   "training_participants": int(train.groups.iloc[ti].nunique()),
                   "validation_participants": int(train.groups.iloc[vi].nunique()), "participant_overlap": 0}
            row.update({f"validation_{k}": v for k, v in validation.items()})
            row.update({f"training_{k}": v for k, v in training.items()})
            row.update({f"validation_rating_{k}": int((train.y.iloc[vi] == k).sum()) for k in range(1, 8)})
            fold_rows.append(row)
            model_rows.append(row)
        _require(np.isfinite(oof).all() and (fold_assignment > 0).all(), f"{name}: incomplete OOF predictions")
        for i, value in enumerate(oof):
            observed = int(train.y.iloc[i])
            predictions.append({"model": name, "training_row": i + 1, "fold": int(fold_assignment[i]),
                                "observed": observed, "prediction": float(value),
                                "residual": float(observed - value), "absolute_error": float(abs(observed - value))})
        aggregate = {}
        for metric in METRICS:
            values = [row[f"validation_{metric}"] for row in model_rows if row[f"validation_{metric}"] is not None]
            aggregate[metric] = {"mean": float(np.mean(values)) if values else None,
                                 "std_population": float(np.std(values, ddof=0)) if values else None,
                                 "defined_folds": len(values)}
        fitted_all = clone(estimator)
        try:
            fitted_all.fit(train.X, train.y)
        except Exception as exc:
            raise ExperimentError(f"{name}: full-training fit failed: {exc}") from exc
        in_sample = _predict(fitted_all, train.X, len(train.X), f"{name}, full-training smoke test")
        summary[name] = {"folds_completed": len(model_rows), "fold_metrics": aggregate,
                         "pooled_oof": regression_metrics(train.y, oof),
                         "full_training_smoke": {"prediction_count": len(in_sample),
                                                 "prediction_min": float(in_sample.min()),
                                                 "prediction_max": float(in_sample.max())}}
    return pd.DataFrame(fold_rows), pd.DataFrame(predictions), summary


def _write_json(path: Path, obj: dict) -> None:
    path.write_text(json.dumps(obj, indent=2, allow_nan=False) + "\n", encoding="utf8")


def _configuration() -> dict:
    manifest = json.loads((PROJECT_ROOT / "datasets/source_manifest.json").read_text(encoding="utf8"))
    keys = ["datasets/final/eyenalyzer/eyenalyzer_train.csv", "datasets/final/eyenalyzer/eyenalyzer_split_metadata.csv",
            "datasets/final/eyenalyzer/all_task_features.csv"]
    estimators = build_estimators()
    source_paths = ("scripts/regression_data.py", "scripts/regression_training.py")
    source_hashes = {}
    for relative in source_paths:
        with (PROJECT_ROOT / relative).open("rb") as stream:
            source_hashes[relative] = hashlib.file_digest(stream, "sha256").hexdigest()
    try:
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=PROJECT_ROOT, capture_output=True,
                              text=True, check=True).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        head = None
    return {"schema_version": "step9-initial-1", "experiment": "fixed_initial_grouped_regression",
            "features": list(FEATURES), "target": TARGET, "seed": SEED,
            "cross_validation": {"method": "GroupKFold", "n_splits": 5, "shuffle": False},
            "models": {name: {"pipeline": [stage for stage, _ in estimator.steps],
                              "parameters": estimator.named_steps['model'].get_params()}
                       for name, estimator in estimators.items()},
            "versions": {"python": platform.python_version(), "scikit_learn": sklearn.__version__,
                         "numpy": np.__version__, "pandas": pd.__version__, "platform": platform.system()},
            "input_sha256": {key: manifest[key] for key in keys},
            "source_sha256": source_hashes, "git_head_before_run": head,
            "limitations": ["Fixed initial configurations; no hyperparameter search or final selection.",
                            "Ordinal 1–7 ratings are treated as equally spaced for regression metrics.",
                            "The held-out test set is excluded from fitting, diagnostics and selection."]}


def verify_artifacts(directory: str | Path, data=None) -> dict:
    """Read artifacts back and cross-check schema, fold coverage and metrics."""
    path = Path(directory)
    try:
        config = json.loads((path / "configuration.json").read_text(encoding="utf8"))
        summary = json.loads((path / "summary.json").read_text(encoding="utf8"))
        status = json.loads((path / "status.json").read_text(encoding="utf8"))
        folds = pd.read_csv(path / "fold_metrics.csv")
        oof = pd.read_csv(path / "oof_predictions.csv")
    except (OSError, ValueError, pd.errors.ParserError) as exc:
        raise ExperimentError(f"Cannot read experiment artifacts: {exc}") from exc
    _require(config.get("features") == list(FEATURES) and config.get("target") == TARGET, "Artifact feature/target schema mismatch")
    _require(config.get("cross_validation") == {"method": "GroupKFold", "n_splits": 5, "shuffle": False}, "Artifact CV schema mismatch")
    _require(status.get("status") == "complete", "Run status is not complete")
    _require(status.get("locked_test_evaluated") is False and status.get("model_artifacts_saved") is False,
             "Run status has an unexpected test/model-artifact flag")
    _require(set(summary) == set(MODEL_NAMES), "Summary model schema mismatch")
    required_folds = {"model", "fold", "training_rows", "validation_rows", "training_participants", "validation_participants",
                      "participant_overlap", *(f"validation_{x}" for x in METRICS), *(f"training_{x}" for x in METRICS),
                      *(f"validation_rating_{i}" for i in range(1, 8))}
    _require(set(folds.columns) == required_folds and len(folds) == 20, "Fold metrics schema/count mismatch")
    _require(set(oof.columns) == {"model", "training_row", "fold", "observed", "prediction", "residual", "absolute_error"},
             "OOF schema mismatch")
    _require(len(oof) == 429 * 4 and set(oof.model) == set(MODEL_NAMES), "OOF row count/model mismatch")
    data = load_regression_data(training_only=True) if data is None else data
    expected_folds = make_grouped_folds(data)
    expected_assignment = np.zeros(429, dtype=int)
    for i, fold in enumerate(expected_folds, 1):
        expected_assignment[fold.validation_indices] = i
    for name in MODEL_NAMES:
        f = folds[folds.model == name].sort_values("fold")
        rows = oof[oof.model == name].sort_values("training_row")
        _require(f.fold.tolist() == [1, 2, 3, 4, 5] and rows.training_row.tolist() == list(range(1, 430)),
                 f"{name}: incomplete/duplicate fold or OOF rows")
        _require((f.participant_overlap == 0).all() and (f.training_rows + f.validation_rows == 429).all(),
                 f"{name}: invalid fold group/size summary")
        _require(set(rows.fold) == {1, 2, 3, 4, 5} and np.isfinite(rows.prediction.to_numpy()).all(), f"{name}: invalid OOF predictions")
        _require(np.array_equal(rows.fold.to_numpy(), expected_assignment)
                 and np.array_equal(rows.observed.to_numpy(), data.train.y.to_numpy()),
                 f"{name}: OOF assignments or training targets do not match the verified loader")
        _require(np.isin(rows.observed, range(1, 8)).all(), f"{name}: invalid observed target")
        _require(np.allclose(rows.residual, rows.observed - rows.prediction, rtol=0, atol=1e-12)
                 and np.allclose(rows.absolute_error, np.abs(rows.residual), rtol=0, atol=1e-12), f"{name}: invalid residuals")
        pooled = regression_metrics(rows.observed, rows.prediction)
        for key in METRICS:
            _require(np.isclose(pooled[key], summary[name]['pooled_oof'][key], rtol=0, atol=1e-12), f"{name}: pooled {key} mismatch")
        for _, fold in f.iterrows():
            valid = rows[rows.fold == fold['fold']]
            expected = expected_folds[int(fold['fold']) - 1]
            _require(len(valid) == fold.validation_rows, f"{name}: validation fold count mismatch")
            _require(fold.training_rows == len(expected.train_indices) and fold.validation_rows == len(expected.validation_indices)
                     and fold.training_participants == data.train.groups.iloc[expected.train_indices].nunique()
                     and fold.validation_participants == data.train.groups.iloc[expected.validation_indices].nunique(),
                     f"{name}: fold counts do not match verified participant groups")
            _require(all(int(fold[f"validation_rating_{i}"]) == int((valid.observed == i).sum()) for i in range(1, 8)),
                     f"{name}: fold target distribution mismatch")
            computed = regression_metrics(valid.observed, valid.prediction)
            for key in METRICS:
                actual = fold[f"validation_{key}"]
                _require((pd.isna(actual) and computed[key] is None) or
                         (computed[key] is not None and np.isclose(actual, computed[key], rtol=0, atol=1e-12)),
                         f"{name}: fold {key} mismatch")
        _require(summary[name].get("folds_completed") == 5 and
                 summary[name]["full_training_smoke"]["prediction_count"] == 429,
                 f"{name}: incomplete fold or full-training smoke-test summary")
        for metric in METRICS:
            values = f[f"validation_{metric}"].dropna().to_numpy(dtype=float)
            recorded = summary[name]['fold_metrics'][metric]
            _require(recorded['defined_folds'] == len(values), f"{name}: defined {metric} fold count mismatch")
            if len(values):
                _require(np.isclose(recorded['mean'], np.mean(values), rtol=0, atol=1e-12) and
                         np.isclose(recorded['std_population'], np.std(values, ddof=0), rtol=0, atol=1e-12),
                         f"{name}: aggregate {metric} mismatch")
            else:
                _require(recorded['mean'] is None and recorded['std_population'] is None,
                         f"{name}: undefined {metric} must remain missing")
    return {"models": len(MODEL_NAMES), "fold_rows": len(folds), "oof_rows": len(oof), "status": "PASS"}


def compare_artifacts(left: str | Path, right: str | Path, atol: float = 1e-10) -> dict:
    """Compare two validated runs, including every unrounded OOF prediction."""
    _require(np.isfinite(atol) and atol >= 0, "Tolerance must be finite and nonnegative")
    verify_artifacts(left)
    verify_artifacts(right)
    config_a = json.loads((Path(left) / "configuration.json").read_text(encoding="utf8"))
    config_b = json.loads((Path(right) / "configuration.json").read_text(encoding="utf8"))
    # A later commit changes HEAD without changing the exact trained source.
    # Compare recorded source hashes, inputs and versions, not commit identity.
    comparable_a = {k: v for k, v in config_a.items() if k != "git_head_before_run"}
    comparable_b = {k: v for k, v in config_b.items() if k != "git_head_before_run"}
    _require(comparable_a == comparable_b, "Runs use different configurations, source/input hashes or package versions")
    a = pd.read_csv(Path(left) / "oof_predictions.csv").sort_values(["model", "training_row"]).reset_index(drop=True)
    b = pd.read_csv(Path(right) / "oof_predictions.csv").sort_values(["model", "training_row"]).reset_index(drop=True)
    _require(a[["model", "training_row", "fold", "observed"]].equals(b[["model", "training_row", "fold", "observed"]]),
             "Runs use different model, row, fold or target assignments")
    maximum = float(np.max(np.abs(a.prediction.to_numpy() - b.prediction.to_numpy())))
    _require(maximum <= atol, f"Runs differ beyond tolerance: maximum difference {maximum}")
    fa = pd.read_csv(Path(left) / "fold_metrics.csv").sort_values(["model", "fold"]).reset_index(drop=True)
    fb = pd.read_csv(Path(right) / "fold_metrics.csv").sort_values(["model", "fold"]).reset_index(drop=True)
    _require(fa.model.equals(fb.model) and fa.fold.equals(fb.fold), "Runs have different fold identities")
    numeric = fa.select_dtypes(include="number").columns
    _require(np.allclose(fa[numeric], fb[numeric], rtol=0, atol=atol, equal_nan=True),
             "Runs have different fold metrics or fold composition")
    sa = json.loads((Path(left) / "summary.json").read_text(encoding="utf8"))
    sb = json.loads((Path(right) / "summary.json").read_text(encoding="utf8"))
    for model in MODEL_NAMES:
        for key in ("prediction_min", "prediction_max"):
            _require(np.isclose(sa[model]['full_training_smoke'][key], sb[model]['full_training_smoke'][key],
                                rtol=0, atol=atol), f"{model}: full-training prediction range differs")
    return {"status": "PASS", "tolerance": atol, "maximum_absolute_prediction_difference": maximum,
            "predictions_compared": len(a)}


def execute(output: str | Path) -> None:
    """Execute the real training experiment in a new, non-overwritten directory."""
    data = load_regression_data(training_only=True)
    folds = make_grouped_folds(data)
    _require(len(data.train.X) == 429, "Expected 429 training observations")
    verified = verify_prepared_hashes()
    path = Path(output)
    absolute = path.resolve()
    allowed = [(PROJECT_ROOT / "results/regression_step9").resolve(), (PROJECT_ROOT / "scratch").resolve()]
    _require(any(absolute.is_relative_to(base) and absolute != base for base in allowed),
             "Run output must be a new directory under results/regression_step9 or scratch")
    try:
        path.mkdir(parents=True, exist_ok=False)
    except OSError as exc:
        raise ExperimentError(f"Cannot create new run directory: {exc}") from exc
    try:
        fold_frame, oof, summary = run_experiment(data, folds)
        _write_json(path / "configuration.json", _configuration())
        fold_frame.to_csv(path / "fold_metrics.csv", index=False, float_format="%.17g")
        oof.to_csv(path / "oof_predictions.csv", index=False, float_format="%.17g")
        _write_json(path / "summary.json", summary)
        _require(verify_prepared_hashes() == verified, "Prepared-data hash verification changed during training")
        _write_json(path / "status.json", {"status": "complete", "run_id": path.name, "prepared_hashes_verified": verified,
                                         "model_artifacts_saved": False, "locked_test_evaluated": False})
        verify_artifacts(path)
    except Exception:
        try:
            _write_json(path / "status.json", {"status": "failed"})
        except OSError:
            pass
        raise
    for name in MODEL_NAMES:
        metric = summary[name]['pooled_oof']
        print(f"{name}: folds=5, pooled OOF MAE={metric['mae']:.6f}, RMSE={metric['rmse']:.6f}, R2={metric['r2']:.6f}")
    print(f"Prepared hashes verified: {verified}; output: {path.as_posix()}")
    print("Training experiment: PASS (initial candidates only; no final model selected)")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="Run the fixed experiment in a new directory")
    run.add_argument("--output", required=True, help="New output directory; never overwrites")
    verify = sub.add_parser("verify", help="Check written experiment artifacts")
    verify.add_argument("--output", required=True)
    compare = sub.add_parser("compare", help="Compare two completed runs")
    compare.add_argument("--left", required=True)
    compare.add_argument("--right", required=True)
    compare.add_argument("--atol", type=float, default=1e-10)
    args = parser.parse_args(argv)
    try:
        if args.command == "run":
            execute(args.output)
        elif args.command == "verify":
            print(json.dumps(verify_artifacts(args.output), indent=2))
        else:
            print(json.dumps(compare_artifacts(args.left, args.right, args.atol), indent=2))
    except (DataValidationError, ExperimentError, OSError, ValueError, KeyError) as exc:
        print(f"Training experiment: FAIL — {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
