"""Rebuild the FrictionMap handoff from the local research snapshot."""

import argparse
import hashlib
import itertools
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd

WORKSPACE = Path(__file__).resolve().parents[2]
PREPARATION = Path(__file__).resolve().parent
RESEARCH = WORKSPACE / "datasets" / "research"
sys.dont_write_bytecode = True
sys.path.insert(0, str(WORKSPACE / "scripts"))

from research_common import digest_file, write_json
from feature_engineering.feature_extraction import CORE_EYE_FEATURES, clean_eyenalyzer
from dataset_inspection.inspect_dux import inspect

LABEL = "difficulty_binary"
MODEL_COLUMNS = [*CORE_EYE_FEATURES, LABEL]
METADATA_COLUMNS = [
    "split", "split_data_row", "task_attempt_id", "participant_id", "task_id",
    "difficulty_raw", "difficulty_ordinal_7",
]
SEED = 42
TEST_GROUPS_PER_STRATUM = 4
EYE_SOURCE = WORKSPACE / "datasets/original/eyenalyzer/performance.xlsx"
DUX_SOURCE = WORKSPACE / "datasets/original/dux/v1.csv"
DUX_TABLES = [
    "dux_session_features.csv", "dux_session_element_features.csv",
    "dux_event_type_transitions.csv",
]
UNAVAILABLE_DUX = dict.fromkeys([
    "task_duration_ms", "task_completion", "task_difficulty", "participant_identity",
    "actual_field_revisit_count", "page_backtrack_count", "validation_error_count",
    "submit_attempt_count", "failed_submit_count", "scroll_direction_change_count",
    "corrected_character_count", "defective_element_ground_truth",
])


def require(condition, message):
    if not condition:
        raise ValueError(message)


def test_participants(data):
    """Use labels only to stratify the holdout, before any future fitting."""
    positives = data.groupby("participant_id")[LABEL].sum()
    def rank(participant):
        return hashlib.sha256(f"{SEED}:{participant}".encode()).hexdigest()

    with_positives = sorted(positives[positives > 0].index, key=rank)
    all_negative = sorted(positives[positives == 0].index, key=rank)
    count = TEST_GROUPS_PER_STRATUM
    require(min(len(with_positives), len(all_negative)) > count, "Too few groups for the documented split")
    target_numerator = int(positives.sum()) * (2 * count)
    # Minimize deviation from the holdout's proportional positive count.
    # All groups have the same row count in this validated snapshot.
    selected = min(
        itertools.combinations(with_positives, count),
        key=lambda subset: abs(int(positives.loc[list(subset)].sum()) * len(positives) - target_numerator),
    )
    return set(selected) | set(all_negative[:count])


def prepare_eyenalyzer(output):
    raw = pd.read_excel(EYE_SOURCE, keep_default_na=False)
    data = clean_eyenalyzer(raw.drop_duplicates())
    require(data[["participant_id", "task_id", "difficulty_raw", "outcome_score"]].ne("").all().all(),
            "Blank Eyenalyzer identity, rating or outcome")
    require(data[LABEL].notna().all(), "Missing Eyenalyzer rating")
    require((data.duration_ms > 0).all(), "Duration must be positive for this snapshot")
    require((data[CORE_EYE_FEATURES] % 1 == 0).all().all(), "Expected integral milliseconds and counts")
    require(data.task_attempt_id.is_unique, "Duplicate Eyenalyzer attempt ID")
    require(data.participant_id.nunique() == 41 and data.task_id.nunique() == 13 and len(data) == 533,
            "Eyenalyzer participant/task grid changed")
    require(data[LABEL].value_counts().to_dict() == {0: 493, 1: 40}, "Eyenalyzer class totals changed")
    # The original spelling is preserved independently of label normalization.
    data["difficulty_raw"] = raw.loc[data.index, "difficulty"]
    data = data.sort_values(["participant_id", "task_id"])
    in_test = data.participant_id.isin(test_participants(data))
    metadata = []
    for split, rows in [("train", data.loc[~in_test]), ("test", data.loc[in_test])]:
        rows[MODEL_COLUMNS].astype("int64").to_csv(output / f"eyenalyzer_{split}.csv", index=False)
        meta = rows.assign(split=split, split_data_row=np.arange(1, len(rows) + 1))
        metadata.append(meta[METADATA_COLUMNS])
    pd.concat(metadata, ignore_index=True).to_csv(output / "eyenalyzer_split_metadata.csv", index=False)
    return {"source_rows": len(raw), "identical_records_removed": len(raw) - len(data)}


def prepare_dux(output, chunksize):
    # The original pipeline also generates exploratory profiles. Keep those and
    # its safe event staging temporary, and export only the handoff tables.
    with TemporaryDirectory(prefix="dux_work_", dir=output) as scratch:
        scratch = Path(scratch)
        quality = inspect(WORKSPACE, scratch, chunksize)
        for name in DUX_TABLES:
            (scratch / "processed" / name).replace(output / name)
        return quality


def protected_fingerprints():
    originals = sorted(EYE_SOURCE.parent.glob("*.xlsx")) + [DUX_SOURCE]
    reports = sorted((RESEARCH / "reports").glob("*.md"))
    return {path.relative_to(WORKSPACE).as_posix(): digest_file(path) for path in originals + reports}


def main():
    from verify_prepared import verify

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="New scratch output; never the locked final datasets")
    parser.add_argument("--chunksize", type=int, default=50000)
    parser.add_argument("--recheck-chunksize", type=int, help="Regenerate in isolation and compare CSV bytes")
    args = parser.parse_args()
    output = args.output.resolve()
    require(not output.exists(), "Output must be a new directory")
    output.mkdir(parents=True)
    before = protected_fingerprints()
    with TemporaryDirectory(prefix="prepare_", dir=PREPARATION) as scratch:
        scratch = Path(scratch)
        eye_quality = prepare_eyenalyzer(scratch)
        dux_quality = prepare_dux(scratch, args.chunksize)
        require(dux_quality["sha256"] == before[DUX_SOURCE.relative_to(WORKSPACE).as_posix()], "DUX source changed during extraction")
        checks = verify(scratch, eye_quality, dux_quality)
        csv_hashes = {path.name: digest_file(path) for path in sorted(scratch.glob("*.csv"))}
        if args.recheck_chunksize is not None:
            with TemporaryDirectory(prefix="recheck_", dir=scratch) as repeat:
                repeat = Path(repeat)
                prepare_eyenalyzer(repeat)
                prepare_dux(repeat, args.recheck_chunksize)
                repeated_hashes = {path.name: digest_file(path) for path in sorted(repeat.glob("*.csv"))}
                require(repeated_hashes == csv_hashes, "Regenerated CSVs differ")
            checks["reproducibility"] = {
                "csvs_byte_identical": True, "dux_chunk_sizes": [args.chunksize, args.recheck_chunksize],
            }
        require(before == protected_fingerprints(), "An original dataset or existing report changed during the run")
        checks["protected_sha256"] = before
        checks["output_sha256"] = csv_hashes
        write_json(scratch / "data_quality_validation.json", checks)
        for path in sorted(scratch.glob("*.csv")):
            path.replace(output / path.name)
        path = scratch / "data_quality_validation.json"
        path.replace(output / path.name)
    print("PASS: source, output, split, ordering, count and missingness checks")


if __name__ == "__main__":
    main()
