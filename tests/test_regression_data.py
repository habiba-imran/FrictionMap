"""Contract and corruption tests; fixtures never modify the research CSVs."""

import csv
import hashlib
import json
import shutil
import subprocess
import sys
from dataclasses import fields, replace
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import scripts.regression_data as regression

from scripts.regression_data import (
    DataValidationError, FEATURES, LockedTestFeatures, TARGET,
    load_regression_data, make_grouped_folds, verify_prepared_hashes,
)

ROOT = Path(__file__).resolve().parents[1]
EYE = "datasets/final/eyenalyzer"
FILES = ("eyenalyzer_train.csv", "eyenalyzer_test.csv", "eyenalyzer_split_metadata.csv", "all_task_features.csv")


@pytest.fixture(scope="module")
def real_data():
    return load_regression_data()


@pytest.fixture
def project(tmp_path):
    """Copy the small input tables and their manifest entries to a temporary root."""
    folder = tmp_path / EYE
    folder.mkdir(parents=True)
    original = json.loads((ROOT / "datasets/source_manifest.json").read_text(encoding="utf8"))
    manifest = {}
    for name in FILES:
        shutil.copy2(ROOT / EYE / name, folder / name)
        manifest[f"{EYE}/{name}"] = original[f"{EYE}/{name}"]
    (tmp_path / "datasets/source_manifest.json").write_text(json.dumps(manifest), encoding="utf8")
    return tmp_path


def edit_csv(project, name, change):
    """Change only a temporary fixture and update its fixture manifest digest."""
    path = project / EYE / name
    with path.open(newline="", encoding="utf8") as stream:
        reader = csv.DictReader(stream)
        names, rows = list(reader.fieldnames), list(reader)
    change(names, rows)
    with path.open("w", newline="", encoding="utf8") as stream:
        writer = csv.DictWriter(stream, fieldnames=names)
        writer.writeheader()
        writer.writerows(rows)
    manifest_path = project / "datasets/source_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf8"))
    manifest[f"{EYE}/{name}"] = hashlib.sha256(path.read_bytes()).hexdigest()
    manifest_path.write_text(json.dumps(manifest), encoding="utf8")


def test_real_shapes_schema_and_target_boundary(real_data):
    data = real_data
    assert data.train.X.shape == (429, 3)
    assert data.train.y.shape == data.train.groups.shape == data.train.attempt_ids.shape == (429,)
    assert data.test.X.shape == (104, 3)
    assert data.test.groups.shape == data.test.attempt_ids.shape == (104,)
    assert list(data.train.X.columns) == list(data.test.X.columns) == list(FEATURES)
    assert data.train.y.name == TARGET
    assert set(data.train.y) == set(range(1, 8))
    assert {f.name for f in fields(LockedTestFeatures)} == {"X", "groups", "attempt_ids"}
    assert not hasattr(data.test, "y")
    assert data.train.groups.nunique() == 33 and data.test.groups.nunique() == 8
    assert set(data.train.groups).isdisjoint(set(data.test.groups))
    assert set(data.train.attempt_ids).isdisjoint(set(data.test.attempt_ids))


def test_each_training_target_and_feature_matches_its_attempt(real_data):
    training_ids = set(real_data.train.attempt_ids)
    records = []
    with (ROOT / EYE / "all_task_features.csv").open(newline="", encoding="utf8") as stream:
        for row in csv.DictReader(stream):
            if row["task_attempt_id"] in training_ids:
                records.append({"task_attempt_id": row["task_attempt_id"],
                                **{col: int(row[col]) for col in (*FEATURES, TARGET)}})
    aligned = pd.DataFrame(records).set_index("task_attempt_id").loc[real_data.train.attempt_ids]
    assert aligned[TARGET].tolist() == real_data.train.y.tolist()
    assert aligned[list(FEATURES)].reset_index(drop=True).equals(real_data.train.X)


def test_folds_are_grouped_reproducible_and_exclude_test(real_data):
    first, second = make_grouped_folds(real_data), make_grouped_folds(real_data)
    assert len(first) == 5
    assert [(len(f.train_indices), len(f.validation_indices)) for f in first] == [
        (338, 91), (338, 91), (338, 91), (351, 78), (351, 78)
    ]
    coverage = np.zeros(429, dtype=int)
    for a, b in zip(first, second):
        assert np.array_equal(a.train_indices, b.train_indices)
        assert np.array_equal(a.validation_indices, b.validation_indices)
        assert set(real_data.train.groups.iloc[a.train_indices]).isdisjoint(
            set(real_data.train.groups.iloc[a.validation_indices])
        )
        assert set(real_data.train.attempt_ids.iloc[a.validation_indices]).isdisjoint(set(real_data.test.attempt_ids))
        assert set(real_data.train.attempt_ids.iloc[a.train_indices]).isdisjoint(set(real_data.test.attempt_ids))
        coverage[a.validation_indices] += 1
    assert (coverage == 1).all()


def test_training_only_mode_never_parses_test_features(monkeypatch, real_data):
    original = regression._read_features
    calls = []

    def check(path):
        calls.append(path.name)
        assert path.name != "eyenalyzer_test.csv"
        return original(path)

    monkeypatch.setattr(regression, "_read_features", check)
    data = load_regression_data(training_only=True)
    assert calls == ["eyenalyzer_train.csv"]
    assert not hasattr(data.test, "X") and not hasattr(data.test, "y")
    assert data.train.X.equals(real_data.train.X)
    assert data.train.y.equals(real_data.train.y)
    assert len(make_grouped_folds(data)) == 5


def test_manifest_and_existing_binary_loader_compatibility():
    assert verify_prepared_hashes() == 34
    command = [sys.executable, "-B", "-c", (
        "from load_datasets import load_eyenalyzer; "
        "x,y,g,m=load_eyenalyzer('train'); "
        "assert x.shape==(429,3) and set(y)=={0,1} and g.nunique()==33; print('binary loader PASS')"
    )]
    result = subprocess.run(command, cwd=ROOT / "handoff/zainab/scripts", capture_output=True, text=True, check=True)
    assert "binary loader PASS" in result.stdout


def test_verifier_command_passes_without_test_target():
    result = subprocess.run([sys.executable, "-B", "-m", "scripts.regression_data"],
                            cwd=ROOT, capture_output=True, text=True, check=True)
    assert "Step 8 verification: PASS" in result.stdout
    assert "Locked test targets not returned or used" in result.stdout


@pytest.mark.parametrize("column,value,message", [
    ("difficulty_ordinal_7", "", "missing training target"),
    ("difficulty_ordinal_7", "9", "invalid difficulty_ordinal_7"),
    ("difficulty_ordinal_7", "1.5", "invalid difficulty_ordinal_7"),
    ("difficulty_raw", "unrecognized", "invalid difficulty rating"),
    ("participant_id", "", "missing participant_id"),
])
def test_invalid_training_metadata_is_rejected(project, column, value, message):
    edit_csv(project, "eyenalyzer_split_metadata.csv", lambda names, rows: rows[0].update({column: value}))
    with pytest.raises(DataValidationError, match=message):
        load_regression_data(project)


def test_missing_predictor_is_rejected(project):
    def remove(names, rows):
        names.remove("click_count")
        for row in rows:
            del row["click_count"]
    edit_csv(project, "eyenalyzer_train.csv", remove)
    with pytest.raises(DataValidationError, match="missing predictor"):
        load_regression_data(project)


def test_duplicate_attempt_id_is_rejected(project):
    def duplicate(names, rows):
        for col in ("participant_id", "task_id", "task_attempt_id"):
            rows[1][col] = rows[0][col]
    edit_csv(project, "eyenalyzer_split_metadata.csv", duplicate)
    with pytest.raises(DataValidationError, match="duplicate task_attempt_id"):
        load_regression_data(project)


def test_inconsistent_metadata_row_order_is_rejected(project):
    def swap(names, rows):
        rows[0], rows[1] = rows[1], rows[0]
    edit_csv(project, "eyenalyzer_split_metadata.csv", swap)
    with pytest.raises(DataValidationError, match="metadata row order"):
        load_regression_data(project)


def test_shuffled_metadata_with_renumbering_is_rejected(project):
    def swap(names, rows):
        rows[0], rows[1] = rows[1], rows[0]
        rows[0]['split_data_row'], rows[1]['split_data_row'] = '1', '2'
    edit_csv(project, "eyenalyzer_split_metadata.csv", swap)
    with pytest.raises(DataValidationError, match="alignment mismatch"):
        load_regression_data(project)


def test_target_changed_for_attempt_is_rejected(project):
    def change(names, rows):
        rows[0]['difficulty_raw'] = 'very easy' if rows[0]['difficulty_raw'] != 'very easy' else 'easy'
        rows[0][TARGET] = '1' if rows[0]['difficulty_raw'] == 'very easy' else '2'
    edit_csv(project, "eyenalyzer_split_metadata.csv", change)
    with pytest.raises(DataValidationError, match="target/attempt identity mismatch"):
        load_regression_data(project)


def test_unmatched_attempt_identity_is_rejected(project):
    def change(names, rows):
        rows[0]['task_id'] = 'unmatched_task'
        rows[0]['task_attempt_id'] = rows[0]['participant_id'] + '_unmatched_task'
    edit_csv(project, "eyenalyzer_split_metadata.csv", change)
    with pytest.raises(DataValidationError, match="identity mismatch"):
        load_regression_data(project)


def test_participant_overlap_is_rejected(project):
    def change(names, rows):
        person = rows[0]['participant_id']
        row = next(row for row in rows if row['split'] == 'test')
        row.update(participant_id=person, task_id='unmatched_task', task_attempt_id=person+'_unmatched_task')
    edit_csv(project, "eyenalyzer_split_metadata.csv", change)
    with pytest.raises(DataValidationError, match="participant overlap"):
        load_regression_data(project)


@pytest.mark.parametrize("column,value,message", [
    ("click_count", "hello", "must be numeric"),
    ("duration_ms", "inf", "missing or non-finite"),
    ("keypress_count", "", "missing or non-finite"),
    ("click_count", "-1", "must be nonnegative"),
    ("keypress_count", "0.5", "must be an integer"),
    ("duration_ms", "0", "must be positive"),
])
def test_bad_features_are_rejected(project, column, value, message):
    edit_csv(project, "eyenalyzer_train.csv", lambda names, rows: rows[0].update({column: value}))
    with pytest.raises(DataValidationError, match=message):
        load_regression_data(project)


def test_hash_change_is_rejected_even_if_numeric_values_match(project):
    path = project / EYE / 'eyenalyzer_train.csv'
    with path.open('a', encoding='utf8') as stream:
        stream.write('\n')
    with pytest.raises(DataValidationError, match="SHA-256 mismatch"):
        load_regression_data(project)


def test_cv_rejects_test_identity_in_training(real_data):
    ids = real_data.train.attempt_ids.copy()
    ids.iloc[0] = real_data.test.attempt_ids.iloc[0]
    corrupted = replace(real_data, train=replace(real_data.train, attempt_ids=ids))
    with pytest.raises(DataValidationError, match="Locked test attempt"):
        make_grouped_folds(corrupted)


def test_test_targets_are_not_used(project):
    """A broken test target in a fixture cannot enter the training-side interface."""
    def corrupt_metadata(names, rows):
        next(row for row in rows if row['split'] == 'test')[TARGET] = ''
    edit_csv(project, "eyenalyzer_split_metadata.csv", corrupt_metadata)
    def corrupt_full(names, rows):
        with (project / EYE / 'eyenalyzer_split_metadata.csv').open(newline='', encoding='utf8') as stream:
            test_id = next(row['task_attempt_id'] for row in csv.DictReader(stream) if row['split'] == 'test')
        next(row for row in rows if row['task_attempt_id'] == test_id)[TARGET] = ''
    edit_csv(project, "all_task_features.csv", corrupt_full)
    data = load_regression_data(project)
    assert data.train.y.between(1, 7).all() and not hasattr(data.test, 'y')
