"""Load the frozen Eyenalyzer regression split without exposing test targets.

This module validates existing CSVs; it never trains a model or writes data.
The held-out-target boundary is an API/research convention, not access control.
"""

from __future__ import annotations

import csv
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.model_selection import GroupKFold

PROJECT_ROOT = Path(__file__).resolve().parents[1]
FEATURES = ("duration_ms", "click_count", "keypress_count")
TARGET = "difficulty_ordinal_7"
RATINGS = {
    name: value
    for value, name in enumerate(
        ("very easy", "easy", "rather easy", "indecisive", "rather difficult", "difficult", "very difficult"), 1
    )
}
EYE_FILES = (
    "eyenalyzer_train.csv", "eyenalyzer_test.csv", "eyenalyzer_split_metadata.csv", "all_task_features.csv"
)


class DataValidationError(ValueError):
    """The prepared data violate the frozen regression-data contract."""


@dataclass(frozen=True)
class TrainingData:
    """Aligned training X (429×3), ordinal y, groups and attempt IDs (429 each)."""

    X: pd.DataFrame
    y: pd.Series
    groups: pd.Series
    attempt_ids: pd.Series


@dataclass(frozen=True)
class LockedTestFeatures:
    """Locked test X (104×3), groups and attempt IDs; no target is returned."""

    X: pd.DataFrame
    groups: pd.Series
    attempt_ids: pd.Series


@dataclass(frozen=True)
class LockedTestIdentities:
    """Held-out identities for overlap checks, without features or targets."""

    groups: pd.Series
    attempt_ids: pd.Series


@dataclass(frozen=True)
class RegressionData:
    """Training data and target-free test features from the frozen split."""

    train: TrainingData
    test: LockedTestFeatures


@dataclass(frozen=True)
class TrainingCVData:
    """Training rows plus held-out identities; no test features or targets."""

    train: TrainingData
    test: LockedTestIdentities


@dataclass(frozen=True)
class GroupedFold:
    """Zero-based training and validation indices into RegressionData.train."""

    train_indices: np.ndarray
    validation_indices: np.ndarray


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise DataValidationError(message)


def _rows(path: Path, required: set[str], *, metadata: bool = False,
          training_ids: set[str] | None = None, omit_test_features: bool = False) -> list[dict[str, str]]:
    try:
        with path.open(newline="", encoding="utf-8-sig") as stream:
            reader = csv.DictReader(stream)
            headers = reader.fieldnames or []
            _require(len(headers) == len(set(headers)), f"{path.name}: duplicate column names")
            _require(required.issubset(headers), f"{path.name}: missing columns {sorted(required - set(headers))}")
            result = []
            for row in reader:
                _require(None not in row, f"{path.name}: malformed CSV row")
                locked = (metadata and row.get("split") != "train") or (
                    training_ids is not None and row.get("task_attempt_id") not in training_ids
                )
                columns = required - {"difficulty_raw", TARGET} if locked else required
                if locked and omit_test_features:
                    columns = columns - set(FEATURES)
                result.append({name: row.get(name) for name in columns})
            return result
    except (OSError, csv.Error, UnicodeError) as exc:
        raise DataValidationError(f"Cannot read {path.name}: {exc}") from exc


def _identity(row: dict[str, str], context: str) -> tuple[str, str, str]:
    participant = (row.get("participant_id") or "").strip()
    task = (row.get("task_id") or "").strip()
    attempt = (row.get("task_attempt_id") or "").strip()
    _require(bool(participant), f"{context}: missing participant_id")
    _require(bool(task) and bool(attempt), f"{context}: missing task or task_attempt_id")
    _require(attempt == participant + "_" + task, f"{context}: mismatched task_attempt_id and participant/task identity")
    return participant, task, attempt


def _training_rating(row: dict[str, str], context: str) -> int:
    raw = (row.get("difficulty_raw") or "").strip().lower()
    value = (row.get(TARGET) or "").strip()
    _require(bool(raw) and bool(value), f"{context}: missing training target")
    _require(raw in RATINGS, f"{context}: invalid difficulty rating")
    _require(value in {str(i) for i in range(1, 8)}, f"{context}: invalid difficulty_ordinal_7; expected 1–7")
    _require(int(value) == RATINGS[raw], f"{context}: difficulty target does not match original rating")
    return int(value)


def _read_features(path: Path) -> pd.DataFrame:
    try:
        # Explicit usecols excludes difficulty_binary, including on the test side.
        frame = pd.read_csv(path, usecols=list(FEATURES))
    except (OSError, ValueError, pd.errors.ParserError) as exc:
        raise DataValidationError(f"{path.name}: missing predictor columns or invalid CSV: {exc}") from exc
    frame = frame.loc[:, list(FEATURES)]
    for col in FEATURES:
        try:
            frame[col] = pd.to_numeric(frame[col], errors="raise")
        except (TypeError, ValueError) as exc:
            raise DataValidationError(f"{path.name}: {col} must be numeric") from exc
        _require(bool(frame[col].notna().all()) and bool(np.isfinite(frame[col].to_numpy()).all()),
                 f"{path.name}: {col} contains missing or non-finite values")
    _require(bool((frame.duration_ms > 0).all()), f"{path.name}: duration_ms must be positive")
    for col in ("click_count", "keypress_count"):
        _require(bool((frame[col] >= 0).all()), f"{path.name}: {col} must be nonnegative")
        _require(bool((frame[col] % 1 == 0).all()), f"{path.name}: {col} must be an integer count")
    return frame.reset_index(drop=True)


def verify_prepared_hashes(project_root: str | Path = PROJECT_ROOT) -> int:
    """Verify every distributed prepared-data SHA-256 in the source manifest.

    Args:
        project_root: Repository root containing datasets and the handoff.
    Returns:
        Number of checked prepared files.
    Raises:
        DataValidationError: A manifest entry, file or digest is invalid.
    """
    root = Path(project_root)
    manifest = _manifest(root)
    entries = {k: v for k, v in manifest.items() if k.startswith(("datasets/final/", "handoff/zainab/datasets/"))}
    _require(bool(entries), "Source manifest contains no prepared-data entries")
    for relative, expected in entries.items():
        path = (root / relative).resolve()
        _require(path.is_relative_to(root.resolve()), "Source manifest contains a path outside the project")
        try:
            with path.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
        except OSError as exc:
            raise DataValidationError(f"Cannot read manifest file {relative}: {exc}") from exc
        _require(digest == expected, f"SHA-256 mismatch: {relative}")
    return len(entries)


def _manifest(root: Path) -> dict[str, str]:
    try:
        data = json.loads((root / "datasets/source_manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise DataValidationError(f"Cannot read source manifest: {exc}") from exc
    _require(isinstance(data, dict), "Source manifest must be a JSON object")
    return data


def _check_eye_hashes(root: Path) -> None:
    manifest = _manifest(root)
    for name in EYE_FILES:
        relative = f"datasets/final/eyenalyzer/{name}"
        _require(relative in manifest, f"Source manifest missing {relative}")
        try:
            with (root / relative).open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
        except OSError as exc:
            raise DataValidationError(f"Cannot hash {relative}: {exc}") from exc
        _require(digest == manifest[relative], f"SHA-256 mismatch: {relative}")


def load_regression_data(project_root: str | Path = PROJECT_ROOT, *,
                         training_only: bool = False) -> RegressionData | TrainingCVData:
    """Load and reconcile the frozen split without returning test targets.

    Args:
        project_root: Repository root; defaults to the module's project root.
        training_only: Return held-out identities only, without test features.
    Returns:
        RegressionData with train X (429×3), y/groups/attempt_ids (429), and
        target-free test X (104×3), groups and attempt_ids (104). When
        training_only is True, return TrainingCVData without test features.
    Raises:
        DataValidationError: Missing, invalid, unaligned or modified data.

    The held-out target fields in metadata and the full table are not inspected.
    In training-only mode, test feature values are not retained or checked;
    the frozen test CSV is still read as bytes for its integrity hash.
    Training target values are checked against both source rating and attempt ID.
    """
    root = Path(project_root)
    directory = root / "datasets/final/eyenalyzer"
    meta = _rows(directory / "eyenalyzer_split_metadata.csv", {
        "split", "split_data_row", "participant_id", "task_id", "task_attempt_id", "difficulty_raw", TARGET
    }, metadata=True)
    _require(len(meta) == 533, "Expected 533 metadata rows")
    per_split: dict[str, list[tuple[dict[str, str], str, str, str]]] = {"train": [], "test": []}
    seen: set[str] = set()
    for row in meta:
        split = row.get("split")
        _require(split in per_split, "Metadata contains an invalid split")
        person, task, attempt = _identity(row, "Metadata")
        _require(attempt not in seen, "Metadata has duplicate task_attempt_id")
        seen.add(attempt)
        expected_index = len(per_split[split]) + 1
        _require((row.get("split_data_row") or "").strip() == str(expected_index),
                 f"{split}: metadata row order or split_data_row is invalid")
        per_split[split].append((row, person, task, attempt))
    _require(len(per_split['train']) == 429 and len(per_split['test']) == 104, "Expected 429 training and 104 test rows")
    train_ids = {entry[3] for entry in per_split['train']}
    test_ids = {entry[3] for entry in per_split['test']}
    train_people = {entry[1] for entry in per_split['train']}
    test_people = {entry[1] for entry in per_split['test']}
    _require(train_ids.isdisjoint(test_ids), "Train/test task attempt overlap")
    _require(train_people.isdisjoint(test_people), "Train/test participant overlap")
    _require(len(train_people) == 33 and len(test_people) == 8, "Expected 33 training and 8 test participants")

    full = _rows(directory / "all_task_features.csv", {
        "participant_id", "task_id", "task_attempt_id", "difficulty_raw", TARGET, *FEATURES
    }, training_ids=train_ids, omit_test_features=training_only)
    _require(len(full) == 533, "Expected 533 full-feature rows")
    full_by_id: dict[str, dict[str, str]] = {}
    for row in full:
        _, _, attempt = _identity(row, "Full task features")
        _require(attempt not in full_by_id, "Full task features have duplicate task_attempt_id")
        full_by_id[attempt] = row
    _require(set(full_by_id) == seen, "Feature/metadata task attempt identity mismatch")

    output = {}
    for split in ("train", "test"):
        entries = per_split[split]
        if training_only and split == "test":
            for _, person, task, attempt in entries:
                _require(_identity(full_by_id[attempt], "Full task features") == (person, task, attempt),
                         "test: feature/metadata identity mismatch")
            output[split] = LockedTestIdentities(
                pd.Series([entry[1] for entry in entries], name="participant_id", dtype="string"),
                pd.Series([entry[3] for entry in entries], name="task_attempt_id", dtype="string"),
            )
            continue
        X = _read_features(directory / f"eyenalyzer_{split}.csv")
        _require(len(X) == len(entries), f"{split}: feature and metadata row counts differ")
        labels = []
        for i, (row, person, task, attempt) in enumerate(entries):
            source = full_by_id[attempt]
            _require(_identity(source, "Full task features") == (person, task, attempt),
                     f"{split}: feature/metadata identity mismatch")
            for col in FEATURES:
                try:
                    value = float(source[col])
                except (TypeError, ValueError) as exc:
                    raise DataValidationError(f"{split}: invalid source predictor {col}") from exc
                _require(np.isfinite(value) and X.iloc[i][col] == value,
                         f"{split}: feature/metadata alignment mismatch for {col} at row {i + 1}")
            if split == "train":
                y = _training_rating(row, "Training metadata")
                _require(y == _training_rating(source, "Training full task features"),
                         f"train: target/attempt identity mismatch at row {i + 1}")
                labels.append(y)
        groups = pd.Series([entry[1] for entry in entries], name="participant_id", dtype="string")
        attempts = pd.Series([entry[3] for entry in entries], name="task_attempt_id", dtype="string")
        if split == "train":
            output[split] = TrainingData(X, pd.Series(labels, name=TARGET, dtype="int64"), groups, attempts)
        else:
            output[split] = LockedTestFeatures(X, groups, attempts)
    _check_eye_hashes(root)
    if training_only:
        return TrainingCVData(train=output['train'], test=output['test'])
    return RegressionData(train=output['train'], test=output['test'])


def make_grouped_folds(data: RegressionData | TrainingCVData) -> tuple[GroupedFold, ...]:
    """Build five participant-separated folds over training rows only.

    Args:
        data: Full or training-only output, including locked test identities.
    Returns:
        Five GroupedFold objects containing zero-based training-row indices.
    Raises:
        DataValidationError: Input alignment, group separation or coverage fails.
    """
    train, test = data.train, data.test
    _require(len(train.X) == len(train.y) == len(train.groups) == len(train.attempt_ids) == 429,
             "Grouped CV requires 429 aligned training rows")
    _require(len(test.groups) == len(test.attempt_ids) == 104,
             "Grouped CV requires 104 held-out identities")
    if isinstance(test, LockedTestFeatures):
        _require(len(test.X) == 104, "Grouped CV requires 104 held-out feature rows")
    _require(not train.groups.isna().any() and not train.attempt_ids.isna().any(), "Missing CV group or attempt ID")
    _require(train.attempt_ids.is_unique and test.attempt_ids.is_unique, "Duplicate CV attempt ID")
    _require(set(train.attempt_ids).isdisjoint(set(test.attempt_ids)), "Locked test attempt in training data")
    _require(set(train.groups).isdisjoint(set(test.groups)), "Locked test participant in training data")
    folds = []
    coverage = np.zeros(len(train.X), dtype=int)
    splitter = GroupKFold(n_splits=5, shuffle=False)
    for train_idx, valid_idx in splitter.split(train.X, train.y, groups=train.groups):
        _require(set(train.groups.iloc[train_idx]).isdisjoint(set(train.groups.iloc[valid_idx])),
                 "Participant overlap within CV fold")
        fold_ids = set(train.attempt_ids.iloc[train_idx]) | set(train.attempt_ids.iloc[valid_idx])
        _require(fold_ids.isdisjoint(set(test.attempt_ids)), "Locked test attempt in CV fold")
        coverage[valid_idx] += 1
        folds.append(GroupedFold(train_idx, valid_idx))
    _require(len(folds) == 5 and bool((coverage == 1).all()), "CV must validate each training row exactly once")
    return tuple(folds)


def main() -> int:
    """Run read-only integrity and fold checks; return 0 on success, 1 on failure."""
    try:
        data = load_regression_data()
        folds = make_grouped_folds(data)
        checked = verify_prepared_hashes()
    except DataValidationError as exc:
        print(f"Step 8 verification: FAIL — {exc}")
        return 1
    print(f"Training: {data.train.X.shape}; participants: {data.train.groups.nunique()}")
    print(f"Locked test features: {data.test.X.shape}; participants: {data.test.groups.nunique()}")
    print(f"Predictors: {', '.join(FEATURES)}; regression target: {TARGET}")
    print(f"Prepared-data SHA-256 checks: {checked} passed")
    for i, fold in enumerate(folds, 1):
        train_groups = set(data.train.groups.iloc[fold.train_indices])
        valid_groups = set(data.train.groups.iloc[fold.validation_indices])
        print(f"Fold {i}: train={len(fold.train_indices)}, validation={len(fold.validation_indices)}, "
              f"train groups={len(train_groups)}, validation groups={len(valid_groups)}, overlap={len(train_groups & valid_groups)}")
    print("Locked test targets not returned or used; no preprocessing or model fitted.")
    print("Step 8 verification: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
