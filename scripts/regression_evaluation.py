"""Analyze the fixed Step 9 training-side OOF results; never fit a model.

Run: python -m scripts.regression_evaluation --input results/regression_step9/initial_v3
     --output results/regression_step10/initial
Participant-linked details are private and ignored by Git.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import platform
import subprocess
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from scripts.regression_data import FEATURES, PROJECT_ROOT, load_regression_data, verify_prepared_hashes
from scripts.regression_training import MODEL_NAMES, _configuration, regression_metrics, verify_artifacts

SEED = 42
REPLICATES = 5000
TOLERANCE = 1e-10
DUMMY, LINEAR, FOREST, BOOST = MODEL_NAMES
SHORT = {DUMMY: "Dummy", LINEAR: "Linear", FOREST: "Random Forest", BOOST: "Gradient Boosting"}
COLORS = ["#718096", "#21618c", "#bd7130", "#417d56"]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def spearman(a, b):
    """Return an undefined correlation as NaN without emitting warnings."""
    a, b = pd.Series(a).reset_index(drop=True), pd.Series(b).reset_index(drop=True)
    if a.nunique(dropna=True) < 2 or b.nunique(dropna=True) < 2:
        return float("nan")
    return float(a.corr(b, method="spearman"))


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def load_inputs(path):
    """Validate data, Step 9 provenance, OOF identity/folds and all saved metrics."""
    path = Path(path)
    config = json.loads((path / "configuration.json").read_text(encoding="utf-8"))
    current = _configuration()  # Constructs specifications only; does not fit.
    for key in ("features", "target", "cross_validation", "models", "input_sha256", "source_sha256"):
        require(config.get(key) == current.get(key), f"Step 9 provenance mismatch: {key}")
    for key in ("python", "scikit_learn", "numpy", "pandas"):
        require(config["versions"][key] == current["versions"][key], f"Step 9 version mismatch: {key}")
    require(config.get("seed") == SEED, "Unexpected Step 9 seed")
    data = load_regression_data(training_only=True)
    verified = verify_artifacts(path, data=data)
    oof = pd.read_csv(path / "oof_predictions.csv")
    folds = pd.read_csv(path / "fold_metrics.csv")
    summary = json.loads((path / "summary.json").read_text(encoding="utf-8"))
    # The verified 1-based training row maps to the validated training-only loader.
    lookup = data.train.X.copy()
    lookup["participant_id"] = data.train.groups.to_numpy()
    lookup["task_attempt_id"] = data.train.attempt_ids.to_numpy()
    lookup["training_row"] = np.arange(1, len(lookup) + 1)
    merged = oof.merge(lookup, on="training_row", how="left", validate="many_to_one")
    require(len(merged) == 1716 and not merged.isna().any().any(), "Missing or malformed aligned OOF records")
    require(not merged.duplicated(["model", "task_attempt_id"]).any(), "Duplicate model/task OOF assignment")
    return merged, folds, summary, config, verified


def participant_table(oof):
    rows = []
    for (model, person), frame in oof.groupby(["model", "participant_id"], sort=True):
        error = frame.residual.to_numpy(dtype=float)
        row = {"model": model, "participant_id": person, "n": len(frame),
               "mae": float(np.mean(np.abs(error))), "rmse": float(np.sqrt(np.mean(error**2))),
               "mean_residual": float(np.mean(error)), "max_absolute_error": float(np.max(np.abs(error))),
               "mean_rating": float(frame.observed.mean()),
               "high_rating_fraction": float((frame.observed >= 5).mean())}
        row.update({"mean_" + f: float(frame[f].mean()) for f in FEATURES})
        rows.append(row)
    result = pd.DataFrame(rows)
    wide = result.pivot(index="participant_id", columns="model", values="mae")
    result["mae_minus_dummy"] = [r.mae - wide.loc[r.participant_id, DUMMY] for r in result.itertuples()]
    result["linear_minus_boost"] = [wide.loc[r.participant_id, LINEAR] - wide.loc[r.participant_id, BOOST]
                                     for r in result.itertuples()]
    return result


def bootstrap_participants(participants, seed=SEED, replicates=REPLICATES):
    """Paired participant-cluster percentile bootstrap, preserving multiplicity.

    Columns in the matrix are fixed model order; one random sample is shared.
    The estimand is the equally weighted mean of participant MAEs.
    """
    wide = participants.pivot(index="participant_id", columns="model", values="mae").loc[:, list(MODEL_NAMES)]
    require(not wide.isna().any().any() and len(wide) > 1, "Incomplete participant/model matrix")
    require(replicates >= 2, "Bootstrap needs at least two replicates")
    values = wide.to_numpy(dtype=float)
    rng = np.random.default_rng(seed)
    sampled = rng.integers(0, len(values), size=(replicates, len(values)))
    means = values[sampled].mean(axis=1)
    pairs = [(LINEAR, BOOST), (LINEAR, DUMMY), (BOOST, DUMMY), (FOREST, DUMMY)]
    rows = []
    for a, b in pairs:
        ia, ib = MODEL_NAMES.index(a), MODEL_NAMES.index(b)
        diffs = means[:, ia] - means[:, ib]
        lo, hi = np.percentile(diffs, [2.5, 97.5])
        rows.append({"model_a": a, "model_b": b, "estimand": "participant-balanced MAE(A)-MAE(B)",
                     "observed_difference": float(np.mean(values[:, ia] - values[:, ib])),
                     "ci_low": float(lo), "ci_high": float(hi), "spans_zero": bool(lo <= 0 <= hi),
                     "participants_a_better": int(np.sum(values[:, ia] < values[:, ib])),
                     "participants_b_better": int(np.sum(values[:, ib] < values[:, ia])),
                     "participants_tied": int(np.sum(values[:, ia] == values[:, ib]))})
    intervals = []
    for i, name in enumerate(MODEL_NAMES):
        lo, hi = np.percentile(means[:, i], [2.5, 97.5])
        intervals.append({"model": name, "estimand": "participant-balanced MAE", "estimate": float(values[:, i].mean()),
                          "ci_low": float(lo), "ci_high": float(hi)})
    return pd.DataFrame(rows), pd.DataFrame(intervals)


def summarize(oof, folds, participants):
    comparisons, person_summary, ratings, diagnostics = [], [], [], []
    dummy_oof = float(oof.loc[oof.model == DUMMY, "absolute_error"].mean())
    dummy_cv = float(folds.loc[folds.model == DUMMY, "validation_mae"].mean())
    pwide = participants.pivot(index="participant_id", columns="model", values="mae")
    for model in MODEL_NAMES:
        d = oof[oof.model == model]
        f = folds[folds.model == model]
        p = participants[participants.model == model]
        met = regression_metrics(d.observed, d.prediction)
        pooled_improve = dummy_oof - met["mae"]
        comparisons.append({"model": model, "n_predictions": len(d),
            "fold_mae_mean": f.validation_mae.mean(), "fold_mae_std_population": f.validation_mae.std(ddof=0),
            "fold_rmse_mean": f.validation_rmse.mean(), "fold_r2_mean": f.validation_r2.mean(),
            "pooled_mae": met["mae"], "pooled_rmse": met["rmse"], "pooled_r2": met["r2"],
            "pooled_mae_improvement_vs_dummy": pooled_improve,
            "pooled_mae_improvement_percent": 100 * pooled_improve / dummy_oof,
            "mean_fold_improvement_vs_dummy": dummy_cv - f.validation_mae.mean(),
            "participant_balanced_improvement_vs_dummy": (pwide[DUMMY] - pwide[model]).mean()})
        person_summary.append({"model": model, "participants": len(p), "mean_mae": p.mae.mean(),
            "median_mae": p.mae.median(), "std_population": p.mae.std(ddof=0), "min_mae": p.mae.min(),
            "max_mae": p.mae.max(), "q1_mae": p.mae.quantile(.25), "q3_mae": p.mae.quantile(.75),
            "beats_dummy_count": int((pwide[model] < pwide[DUMMY]).sum()),
            "beats_dummy_fraction": float((pwide[model] < pwide[DUMMY]).mean())})
        for rating in range(1, 8):
            subset = d[d.observed == rating]
            ratings.append({"model": model, "rating": rating, "n": len(subset),
                "mae": subset.absolute_error.mean() if len(subset) else np.nan,
                "rmse": np.sqrt(np.mean(subset.residual**2)) if len(subset) else np.nan,
                "mean_residual": subset.residual.mean() if len(subset) else np.nan,
                "mean_prediction": subset.prediction.mean() if len(subset) else np.nan,
                "min_prediction": subset.prediction.min() if len(subset) else np.nan,
                "max_prediction": subset.prediction.max() if len(subset) else np.nan})
        row = {"model": model, "mean_residual_actual_minus_predicted": d.residual.mean(),
               "median_absolute_error": d.absolute_error.median(), "max_absolute_error": d.absolute_error.max(),
               "within_0_5_fraction": (d.absolute_error <= .5).mean(),
               "within_1_fraction": (d.absolute_error <= 1).mean(),
               "within_2_fraction": (d.absolute_error <= 2).mean(),
               "below_1": int((d.prediction < 1).sum()), "above_7": int((d.prediction > 7).sum()),
               "mean_train_mae": f.training_mae.mean(), "mean_validation_mae": f.validation_mae.mean(),
               "mean_train_rmse": f.training_rmse.mean(), "mean_validation_rmse": f.validation_rmse.mean()}
        for feature in (*FEATURES, "observed", "prediction"):
            row["residual_spearman_" + feature] = spearman(d.residual, d[feature])
        for feature in (*FEATURES, "mean_rating", "high_rating_fraction"):
            col = "mean_" + feature if feature in FEATURES else feature
            row["participant_mae_spearman_" + feature] = spearman(p.mae, p[col])
        diagnostics.append(row)
    return tuple(pd.DataFrame(x) for x in (comparisons, person_summary, ratings, diagnostics))


def make_figures(oof, folds, participants, ratings, pairs, comparison, output):
    output.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"font.size": 10, "axes.titlesize": 12, "figure.dpi": 110, "savefig.dpi": 160})
    def save(fig, filename):
        fig.text(.01, -.12, "Source: Eyenalyzer training-side grouped OOF; Step 9 fixed models", fontsize=7, color="dimgray")
        fig.savefig(output / filename, bbox_inches="tight", metadata={"Software": "FrictionMap Step 10"})
        plt.close(fig)
    fig, ax = plt.subplots(figsize=(8, 4.5))
    bars = ax.bar([SHORT[x] for x in MODEL_NAMES], comparison.fold_mae_mean, color=COLORS)
    ax.bar_label(bars, fmt="%.3f", padding=3); ax.set_ylim(0, max(comparison.fold_mae_mean) * 1.2)
    ax.set(title="Mean grouped cross-validation MAE", ylabel="MAE (rating points)"); save(fig, "01_model_comparison.png")
    fig, ax = plt.subplots(figsize=(8, 4.5))
    for name, color in zip(MODEL_NAMES, COLORS):
        f = folds[folds.model == name].sort_values("fold")
        ax.plot(f.fold, f.validation_mae, marker="o", label=SHORT[name], color=color)
    ax.set(title="Validation MAE by participant-held-out fold", xlabel="Fold", ylabel="MAE (rating points)", xticks=range(1, 6))
    ax.legend(); save(fig, "02_fold_mae.png")
    fig, axes = plt.subplots(2, 2, figsize=(9, 7), sharex=True, sharey=True)
    for ax, name, color in zip(axes.flat, MODEL_NAMES, COLORS):
        d = oof[oof.model == name]
        ax.scatter(d.observed, d.prediction, alpha=.25, s=12, color=color)
        ax.plot([1, 7], [1, 7], "k--", lw=1); ax.set(title=SHORT[name], xlabel="Observed rating", ylabel="OOF prediction")
    fig.suptitle("Observed versus raw predicted difficulty"); fig.tight_layout(); save(fig, "03_actual_predicted.png")
    fig, axes = plt.subplots(2, 2, figsize=(9, 7), sharex=True, sharey=True)
    for ax, name, color in zip(axes.flat, MODEL_NAMES, COLORS):
        d = oof[oof.model == name]
        ax.scatter(d.prediction, d.residual, alpha=.25, s=12, color=color); ax.axhline(0, color="black", lw=1)
        ax.set(title=SHORT[name], xlabel="OOF prediction", ylabel="Actual minus prediction")
    fig.suptitle("Residual versus prediction"); fig.tight_layout(); save(fig, "04_residuals.png")
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.boxplot([participants.loc[participants.model == x, "mae"] for x in MODEL_NAMES], tick_labels=[SHORT[x] for x in MODEL_NAMES])
    ax.set(title="Participant-level MAE distributions (33 participants)", ylabel="Participant MAE (rating points)")
    save(fig, "05_participant_mae.png")
    fig, ax = plt.subplots(figsize=(8, 4.5))
    for name, color in zip(MODEL_NAMES, COLORS):
        r = ratings[ratings.model == name]
        ax.plot(r.rating, r.mae, marker="o", color=color, label=SHORT[name])
    counts = ratings[ratings.model == DUMMY].set_index("rating")["n"]
    ax.set_xticks(range(1, 8), [f"{i}\n(n={counts[i]})" for i in range(1, 8)])
    ax.set(title="OOF error by observed difficulty rating", xlabel="Observed rating and sample size", ylabel="MAE (rating points)")
    ax.legend(); save(fig, "06_rating_mae.png")
    fig, ax = plt.subplots(figsize=(9, 4.5))
    for i, row in enumerate(pairs.itertuples()):
        ax.plot([row.ci_low, row.ci_high], [i, i], color="#21618c", lw=2)
        ax.scatter([row.observed_difference], [i], color="#21618c")
    ax.axvline(0, color="black", linestyle="--", lw=1)
    ax.set_yticks(range(len(pairs)), [f"{SHORT[r.model_a]} − {SHORT[r.model_b]}" for r in pairs.itertuples()])
    ax.invert_yaxis(); ax.set(title="Paired participant bootstrap: 95% percentile intervals",
                              xlabel="Participant-balanced MAE difference (A − B; rating points)")
    save(fig, "07_paired_intervals.png")
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.5))
    for ax, metric in zip(axes, ("mae", "rmse")):
        for name, color in zip(MODEL_NAMES, COLORS):
            f = folds[folds.model == name].sort_values("fold")
            ax.plot(f.fold, f["validation_"+metric], marker="o", color=color, label=SHORT[name])
            ax.plot(f.fold, f["training_"+metric], linestyle="--", color=color)
        ax.set(title=metric.upper(), xlabel="Fold", ylabel=f"{metric.upper()} (rating points)", xticks=range(1, 6))
    axes[1].legend(fontsize=8); fig.suptitle("Training (dashed) versus validation (solid)")
    fig.tight_layout(); save(fig, "08_training_validation.png")
    fig, axes = plt.subplots(4, 4, figsize=(12, 10), sharey=True)
    variables = ("observed", *FEATURES)
    labels = ("Observed rating", "Duration (ms)", "Click count", "Keypress count")
    for row, (name, color) in enumerate(zip(MODEL_NAMES, COLORS)):
        d = oof[oof.model == name]
        for col, (feature, label) in enumerate(zip(variables, labels)):
            ax = axes[row, col]
            ax.scatter(d[feature], d.residual, alpha=.25, s=8, color=color)
            ax.axhline(0, color="black", lw=.6)
            if row == 0: ax.set_title(label)
            if col == 0: ax.set_ylabel(SHORT[name] + "\nActual − prediction")
    fig.suptitle("Residuals against observed rating and interaction features")
    fig.tight_layout(); save(fig, "09_residual_features.png")


def write_json(path, value):
    Path(path).write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def execute(source, output, replicates=REPLICATES, seed=SEED):
    source, output = Path(source), Path(output)
    require(not output.exists(), f"Output already exists; select a new directory: {output}")
    oof, folds, summary, config, verified = load_inputs(source)
    participants = participant_table(oof)
    require(len(participants) == 132 and participants.participant_id.nunique() == 33, "Expected 33 participants per model")
    comparisons, person_summary, ratings, diagnostics = summarize(oof, folds, participants)
    pairs, intervals = bootstrap_participants(participants, seed, replicates)
    for model in MODEL_NAMES:
        actual = comparisons.set_index("model").loc[model]
        for key in ("mae", "rmse", "r2"):
            require(np.isclose(actual["pooled_"+key], summary[model]["pooled_oof"][key], atol=TOLERANCE, rtol=0),
                    f"Step 9 pooled {key} mismatch: {model}")
        require(np.isclose(actual.fold_mae_mean, summary[model]["fold_metrics"]["mae"]["mean"], atol=TOLERANCE, rtol=0),
                f"Step 9 fold MAE mismatch: {model}")
    require(all(ratings.groupby("model")["n"].sum() == 429), "Rating counts do not reconcile")
    output.mkdir(parents=True)
    frames = {"model_comparison.csv": comparisons, "fold_comparison.csv": folds,
              "participant_summary.csv": person_summary, "participant_details.csv": participants,
              "paired_bootstrap.csv": pairs, "participant_bootstrap.csv": intervals,
              "rating_analysis.csv": ratings, "residual_diagnostics.csv": diagnostics}
    for filename, frame in frames.items():
        frame.to_csv(output / filename, index=False, float_format="%.15g")
        require(len(pd.read_csv(output / filename)) == len(frame), f"Output read-back failed: {filename}")
    # Aggregate paired prediction and error contrasts; no task or participant IDs.
    wide = oof.pivot(index="training_row", columns="model", values="prediction")
    errors = oof.pivot(index="training_row", columns="model", values="absolute_error")
    participant_wide = participants.pivot(index="participant_id", columns="model", values="mae")
    participant_delta = participant_wide[LINEAR] - participant_wide[BOOST]
    contrast = {"linear_boost_prediction_pearson": float(wide[LINEAR].corr(wide[BOOST])),
        "linear_boost_prediction_spearman": float(wide[LINEAR].corr(wide[BOOST], method="spearman")),
        "linear_better_observations": int((errors[LINEAR] < errors[BOOST]).sum()),
        "boost_better_observations": int((errors[BOOST] < errors[LINEAR]).sum()),
        "tied_observations": int((errors[LINEAR] == errors[BOOST]).sum()),
        "max_absolute_error_difference": float((errors[LINEAR] - errors[BOOST]).abs().max()),
        "participant_mae_difference_min": float(participant_delta.min()),
        "participant_mae_difference_max": float(participant_delta.max())}
    write_json(output / "paired_observation_summary.json", contrast)
    make_figures(oof, folds, participants, ratings, pairs, comparisons, output / "figures")
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=PROJECT_ROOT, capture_output=True, text=True, check=True).stdout.strip()
    artifact_names = ("configuration.json", "fold_metrics.csv", "summary.json", "status.json", "oof_predictions.csv")
    provenance = {"experiment": "training-side OOF analysis only", "seed": seed, "bootstrap_replicates": replicates,
        "bootstrap_method": "paired participant-cluster percentile; participant-balanced MAE; resample 33 participants with replacement",
        "residual": "actual minus predicted", "mae_difference": "model A minus model B; negative favors A",
        "fold_std": "population (ddof=0)", "step9_artifacts_sha256": {n: digest(source / n) for n in artifact_names},
        "evaluation_source_sha256": digest(Path(__file__)), "git_head_before_evaluation": head,
        "versions": {"python": platform.python_version(), "numpy": np.__version__, "pandas": pd.__version__,
                     "matplotlib": matplotlib.__version__}, "step9_artifact_check": verified,
        "limitations": ["Conditional on fixed OOF predictions and one grouped CV design; not retraining uncertainty.",
                        "Ordinal ratings assumed equally spaced; only 33 participants and two rating-7 observations.",
                        "No website-specific validation; no held-out test metrics or final model selection."]}
    write_json(output / "configuration.json", provenance)
    checked = verify_prepared_hashes()
    write_json(output / "status.json", {"status": "complete", "models": 4, "oof_rows": len(oof),
               "participants": 33, "figures": 9, "prepared_hashes_verified": checked,
               "models_fitted": False, "held_out_test_evaluated": False})
    print(f"Evaluation PASS: {len(oof)} OOF rows, 33 participants, {replicates} paired participant bootstraps, 9 figures")
    print(f"34 prepared data hashes verified ({checked}); output: {output}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", default="results/regression_step9/initial_v3")
    parser.add_argument("--output", required=True, help="New output directory; never overwrite an existing run")
    parser.add_argument("--replicates", type=int, default=REPLICATES)
    parser.add_argument("--seed", type=int, default=SEED)
    args = parser.parse_args(argv)
    try:
        execute(args.input, args.output, args.replicates, args.seed)
    except (ValueError, OSError, KeyError, subprocess.SubprocessError) as exc:
        print(f"Evaluation FAIL: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
