"""One locked held-out evaluation of the approved research model and baseline.

`run` writes an irreversible local start marker before reading held-out labels.
It refuses a second run, including after failure. `verify` audits saved private
predictions and outputs without reopening held-out targets or fitting models.
"""
from __future__ import annotations
import argparse
import csv
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from scripts.regression_data import FEATURES, RATINGS, TARGET, load_regression_data, verify_prepared_hashes
from scripts.regression_training import regression_metrics
from scripts import regression_final as final

RESULTS = final.RESULTS
START = RESULTS / "evaluation_started.json"
FAILED = RESULTS / "evaluation_failed.json"
STATUS = RESULTS / "test_evaluation_status.json"
PRIVATE = RESULTS / "private_predictions.csv"
SUMMARY = RESULTS / "test_summary.json"
RATINGS_FILE = RESULTS / "rating_metrics.csv"
PARTICIPANTS = RESULTS / "participant_summary.csv"
NAMES = ("Linear Regression", "Dummy Regressor")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def load_locked_outcomes(data, root=final.ROOT):
    """Load held-out labels only after the caller has created the start marker.

    Features and identities come from the existing loader. The original raw
    rating and ordinal label are reconciled across metadata and full table by
    stable attempt identity and split row, without changing any source data.
    """
    directory = Path(root) / "datasets/final/eyenalyzer"
    with (directory / "eyenalyzer_split_metadata.csv").open(encoding="utf-8-sig", newline="") as stream:
        meta = [r for r in csv.DictReader(stream) if r.get("split") == "test"]
    ids = list(data.test.attempt_ids)
    require(len(meta) == len(ids) == 104, "Expected 104 held-out metadata rows")
    require([r["task_attempt_id"] for r in meta] == ids, "Held-out metadata/feature order mismatch")
    require([r["split_data_row"] for r in meta] == [str(i) for i in range(1, 105)], "Held-out split row mismatch")
    require(len(set(ids)) == len(ids), "Duplicate held-out attempt identity")
    with (directory / "all_task_features.csv").open(encoding="utf-8-sig", newline="") as stream:
        full_rows = [r for r in csv.DictReader(stream) if r.get("task_attempt_id") in set(ids)]
    require(len(full_rows) == 104 and len({r["task_attempt_id"] for r in full_rows}) == 104, "Missing or duplicate source attempt")
    full = {r["task_attempt_id"]: r for r in full_rows}
    values = []
    for i, row in enumerate(meta):
        source = full[ids[i]]
        raw = row["difficulty_raw"].strip().lower()
        source_raw = source["difficulty_raw"].strip().lower()
        require(raw in RATINGS and raw == source_raw, "Held-out raw rating mismatch")
        require(row[TARGET] == source[TARGET] == str(RATINGS[raw]), "Held-out ordinal rating mismatch")
        require(row["participant_id"] == source["participant_id"] == str(data.test.groups.iloc[i]), "Held-out participant mismatch")
        require(row["task_id"] == source["task_id"], "Held-out task mismatch")
        values.append(RATINGS[raw])
    return np.asarray(values, dtype=int)


def summarize_predictions(records):
    """Create metrics from already aligned predictions; no fitting or target I/O."""
    require(set(records.model) == set(NAMES), "Exactly the frozen model and Dummy baseline are required")
    summaries, ratings, participants = {}, [], []
    for model in NAMES:
        frame = records[records.model == model].sort_values("test_row")
        require(len(frame) == 104 and frame.test_row.tolist() == list(range(1, 105)), "Missing or duplicate test rows")
        require(frame.participant_id.nunique() == 8, "Expected eight held-out participants")
        require(np.isin(frame.observed, range(1, 8)).all(), "Invalid held-out rating")
        observed, predicted = frame.observed.to_numpy(dtype=float), frame.prediction.to_numpy(dtype=float)
        metrics = regression_metrics(observed, predicted)
        error = observed - predicted
        require(np.allclose(frame.residual, error, rtol=0, atol=1e-12), "Residual mismatch")
        require(np.allclose(frame.absolute_error, abs(error), rtol=0, atol=1e-12), "Absolute error mismatch")
        by_person = frame.groupby("participant_id").absolute_error.mean()
        summaries[model] = {**metrics, "n": len(frame), "participants": len(by_person),
            "mean_signed_error_actual_minus_prediction": float(error.mean()),
            "median_absolute_error": float(np.median(abs(error))),
            "within_one_point_fraction": float(np.mean(abs(error) <= 1)),
            "absolute_error_q25": float(np.percentile(abs(error), 25)),
            "absolute_error_q75": float(np.percentile(abs(error), 75)),
            "maximum_absolute_error": float(np.max(abs(error))),
            "prediction_below_1": int(np.sum(predicted < 1)), "prediction_above_7": int(np.sum(predicted > 7)),
            "participant_mae_mean": float(by_person.mean()), "participant_mae_min": float(by_person.min()),
            "participant_mae_median": float(by_person.median()), "participant_mae_max": float(by_person.max())}
        participants.append({"model": model, "participants": len(by_person), "mean_mae": by_person.mean(),
          "median_mae": by_person.median(), "min_mae": by_person.min(), "max_mae": by_person.max(),
          "std_population": by_person.std(ddof=0), "q1_mae": by_person.quantile(.25), "q3_mae": by_person.quantile(.75)})
        for rating in range(1, 8):
            subset = frame[frame.observed == rating]
            ratings.append({"model": model, "rating": rating, "n": len(subset),
                "mae": float(subset.absolute_error.mean()) if len(subset) else None,
                "rmse": float(np.sqrt(np.mean(subset.residual**2))) if len(subset) else None,
                "mean_residual": float(subset.residual.mean()) if len(subset) else None,
                "mean_prediction": float(subset.prediction.mean()) if len(subset) else None})
    first, second = [records[records.model == n].sort_values("test_row") for n in NAMES]
    for col in ("test_row", "observed", "participant_id", "task_attempt_id"):
        require(first[col].reset_index(drop=True).equals(second[col].reset_index(drop=True)), "Paired test rows do not align")
    return summaries, pd.DataFrame(ratings), pd.DataFrame(participants)


def run_once():
    """Run once after lock and fit; preserve an audit marker even on failure."""
    lock = final.verify_lock()
    require(not START.exists(), "A test evaluation was already started; approval is required before any corrected rerun")
    require((RESULTS / "fit_verification.json").exists(), "Final model fit verification is missing")
    model, dummy = final.load_trusted_model(), final.load_trusted_model(baseline=True)
    train_only = load_regression_data(training_only=True)
    require(len(train_only.train.X) == 429 and len(train_only.test.groups) == 104, "Wrong frozen split")
    final.json_new(START, {"status": "started", "recorded_utc": datetime.now(timezone.utc).isoformat(),
      "selection_lock_sha256": final.sha(final.LOCK), "model_sha256": final.sha(final.MODEL),
      "baseline_sha256": final.sha(final.DUMMY), "test_outcomes_access_may_follow": True})
    try:
        data = load_regression_data()  # Test features and identities only; no target returned by loader.
        y = load_locked_outcomes(data)  # The first and only planned held-out outcome access.
        frame = final.validate_features(data.test.X)
        rows = []
        for name, estimator in zip(NAMES, (model, dummy)):
            predicted = final.prediction(estimator, frame)
            for i, value in enumerate(predicted):
                rows.append({"model": name, "test_row": i+1, "participant_id": str(data.test.groups.iloc[i]),
                  "task_attempt_id": str(data.test.attempt_ids.iloc[i]), "observed": int(y[i]), "prediction": float(value),
                  "residual": float(y[i]-value), "absolute_error": float(abs(y[i]-value)),
                  **{col: float(frame.iloc[i][col]) for col in FEATURES}})
        records = pd.DataFrame(rows)
        summaries, ratings, people = summarize_predictions(records)
        # Keep row-linked features, labels and identities out of Git.
        records.to_csv(PRIVATE, index=False, float_format="%.17g")
        ratings.to_csv(RATINGS_FILE, index=False, float_format="%.17g")
        people.to_csv(PARTICIPANTS, index=False, float_format="%.17g")
        final.json_new(SUMMARY, {"selection_id": final.VERSION, "scope": "one frozen Eyenalyzer held-out evaluation",
          "raw_predictions": True, "residual_definition": "actual minus prediction", "models": summaries,
          "limitations": ["Only eight held-out participants", "Ordinal seven-category target treated numerically",
             "Not validated on the FrictionMap website", "Experimental research only"]})
        require(verify_prepared_hashes() == 34, "Post-evaluation dataset hash mismatch")
        files = (PRIVATE, RATINGS_FILE, PARTICIPANTS, SUMMARY)
        final.json_new(STATUS, {"status": "complete", "evaluation_count": 1, "test_rows": 104, "test_participants": 8,
          "selection_lock_sha256": final.sha(final.LOCK), "models_fitted_in_evaluation": False,
          "models_evaluated": list(NAMES), "prepared_hashes_verified": 34,
          "outputs_sha256": {p.name: final.sha(p) for p in files}})
        print("Held-out evaluation: PASS; 104 tasks, 8 participants, selected model and frozen Dummy only")
        print(json.dumps(summaries, indent=2))
    except Exception as exc:
        try:
            final.json_new(FAILED, {"status": "failed", "error_type": type(exc).__name__, "message": str(exc),
              "held_out_outcomes_may_have_been_accessed": True,
              "action": "Preserve all files; request Zainab's approval before a corrected rerun."})
        finally:
            raise


def verify_saved():
    """Audit outputs and reproduce saved predictions without accessing test files."""
    final.verify_lock()
    status = final.read_json(STATUS)
    require(status.get("status") == "complete" and status.get("evaluation_count") == 1, "Incomplete or invalid evaluation")
    require(status.get("selection_lock_sha256") == final.sha(final.LOCK), "Evaluation lock mismatch")
    for name, expected in status["outputs_sha256"].items():
        require(final.sha(RESULTS / name) == expected, f"Evaluation output changed: {name}")
    records = pd.read_csv(PRIVATE)
    summaries, ratings, participants = summarize_predictions(records)
    saved = final.read_json(SUMMARY)["models"]
    for name in NAMES:
        for key, value in summaries[name].items():
            if value is None: require(saved[name][key] is None, "Undefined metric mismatch")
            else: require(np.isclose(saved[name][key], value, rtol=0, atol=1e-12), f"Saved metric mismatch: {name}/{key}")
    pd.testing.assert_frame_equal(pd.read_csv(RATINGS_FILE), ratings, check_dtype=False, check_exact=False, rtol=1e-10, atol=1e-10)
    pd.testing.assert_frame_equal(pd.read_csv(PARTICIPANTS), participants, check_dtype=False, check_exact=False, rtol=1e-10, atol=1e-10)
    max_diff = 0.0
    for name, baseline in ((NAMES[0], False), (NAMES[1], True)):
        block = records[records.model == name].sort_values("test_row")
        recomputed = final.prediction(final.load_trusted_model(baseline=baseline), block.loc[:, list(FEATURES)])
        max_diff = max(max_diff, float(np.max(abs(recomputed - block.prediction.to_numpy()))))
    require(max_diff <= 1e-12, "Saved frozen prediction reproduction failed")
    print("Recorded evaluation and frozen prediction reproduction: PASS; maximum difference:", max_diff)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("run", "verify"))
    args = parser.parse_args(argv)
    try:
        run_once() if args.command == "run" else verify_saved()
    except Exception as exc:
        print("Held-out evaluation: FAIL:", exc, file=sys.stderr)
        if START.exists() and not STATUS.exists():
            print("Evaluation start marker exists. Preserve the evidence and ask Zainab before any corrected rerun.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
