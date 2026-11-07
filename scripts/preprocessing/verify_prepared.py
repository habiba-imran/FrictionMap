"""Verify serialized handoff CSVs against source rows and the research exports."""

from collections import Counter
import hashlib
from importlib.metadata import version
from pathlib import Path
import platform

import numpy as np
import pandas as pd

from prepare_datasets import (
    DUX_SOURCE, DUX_TABLES, EYE_SOURCE, LABEL, METADATA_COLUMNS, MODEL_COLUMNS,
    RESEARCH, WORKSPACE, SEED, UNAVAILABLE_DUX, require, test_participants,
)

POSITIVE_RATINGS = {"rather difficult", "difficult", "very difficult"}
ORDINAL_RATINGS = [
    "very easy", "easy", "rather easy", "indecisive", "rather difficult",
    "difficult", "very difficult",
]
COUNT_BY_TYPE = {
    "click_count": "MouseClick", "doubleclick_event_count": "MouseDoubleClick",
    "keypress_count": "KeyPressed", "keyrelease_count": "KeyReleased",
    "textinput_event_count": "TextInput", "selection_event_count": "ValueSelection",
    "scroll_event_count": "Scroll", "mousemove_event_count": "MouseMovement",
}
ELEMENT_TYPES = {"MouseClick", "KeyPressed", "TextInput", "ValueSelection"}
ACTIVE_TYPES = ELEMENT_TYPES | {"MouseDoubleClick", "Scroll"}


def verify_eyenalyzer(output, quality):
    raw = pd.read_excel(EYE_SOURCE, keep_default_na=False)
    source = raw.drop_duplicates().rename(columns={
        "participant": "participant_id", "task": "task_id", "difficulty": "difficulty_raw",
        "time": "duration_ms", "clicks": "click_count", "keys": "keypress_count",
    }).set_index(["participant_id", "task_id"]).sort_index()
    meta = pd.read_csv(output / "eyenalyzer_split_metadata.csv", keep_default_na=False)
    require(meta.columns.tolist() == METADATA_COLUMNS, "Unexpected metadata columns")
    require(set(meta.split) == {"train", "test"} and meta.task_attempt_id.is_unique,
            "Bad split or attempt IDs in metadata")
    require(meta.task_attempt_id.eq(meta.participant_id + "_" + meta.task_id).all(),
            "Attempt IDs do not match the participant/task keys")
    require(meta.groupby("participant_id").split.nunique().eq(1).all(), "Participant leakage across splits")
    ordinal = {rating: i for i, rating in enumerate(ORDINAL_RATINGS, start=1)}
    stats, pieces = {}, []
    for split in ["train", "test"]:
        rows = pd.read_csv(output / f"eyenalyzer_{split}.csv")
        aligned = meta[meta.split.eq(split)].sort_values("split_data_row").reset_index(drop=True)
        require(rows.columns.tolist() == MODEL_COLUMNS and not rows.isna().any().any(),
                f"{split}: extra columns or missing model inputs")
        require(len(rows) == len(aligned) and aligned.split_data_row.tolist() == list(range(1, len(rows) + 1)),
                f"{split}: metadata row alignment failed")
        rating = aligned.difficulty_raw.str.strip().str.lower()
        require(aligned.difficulty_ordinal_7.eq(rating.map(ordinal)).all(), "Wrong ordinal mapping")
        require(rows[LABEL].eq(rating.isin(POSITIVE_RATINGS).astype(int)).all(), "Wrong binary mapping")
        positives = int(rows[LABEL].sum())
        require(0 < positives < len(rows), f"{split}: both classes must be present")
        stats[split] = {
            "rows": len(rows), "participants": aligned.participant_id.nunique(),
            "participants_with_positive": aligned.loc[rows[LABEL].eq(1), "participant_id"].nunique(),
            "negative": len(rows) - positives, "positive": positives,
            "positive_pct": 100 * positives / len(rows),
        }
        pieces.append(pd.concat([aligned, rows], axis=1))
    data = pd.concat(pieces, ignore_index=True)
    require(set(data.loc[data.split.eq("test"), "participant_id"]) == test_participants(data),
            "Export does not reproduce the documented holdout")
    require(data[LABEL].value_counts().to_dict() == {0: 493, 1: 40}, "Class totals changed after export")
    recovered = data.set_index(["participant_id", "task_id"]).sort_index()
    original_columns = [*MODEL_COLUMNS[:-1], "difficulty_raw"]
    pd.testing.assert_frame_equal(recovered[original_columns], source[original_columns], check_dtype=False)

    # Reconcile the old ID-bearing baseline and full rating export by source key.
    old_root = RESEARCH / "processed"
    for file, cols in [
        ("eyenalyzer_baseline.csv", MODEL_COLUMNS),
        ("eyenalyzer_task_features.csv", ["difficulty_raw", "difficulty_ordinal_7"]),
    ]:
        old = pd.read_csv((WORKSPACE / "datasets/final/eyenalyzer/all_task_features.csv") if file == "eyenalyzer_task_features.csv" else old_root / file).set_index(["participant_id", "task_id"]).sort_index()
        pd.testing.assert_frame_equal(recovered[cols], old[cols], check_dtype=False)

    return {
        **quality, "label_counts": {"0": 493, "1": 40},
        "rating_counts": data.difficulty_raw.value_counts().reindex(ORDINAL_RATINGS).to_dict(),
        "predictors": MODEL_COLUMNS[:-1], "target": LABEL, "missing_model_cells": 0,
        "zero_keypress_rows": int(data.keypress_count.eq(0).sum()),
        "participant_overlap": 0, "split_seed": SEED, "splits": stats,
        "reconciled_with_original_workbook_and_existing_exports": True,
    }


def compare_counts(actual, expected):
    pd.testing.assert_series_equal(actual.sort_index(), expected.sort_index(), check_names=False, check_dtype=False)


def verify_dux(output, quality):
    sessions, elements, transitions = [pd.read_csv(output / name) for name in DUX_TABLES]
    for frame, name in zip([sessions, elements, transitions], DUX_TABLES):
        prior = pd.read_csv(WORKSPACE / "datasets/final/dux" / name)
        pd.testing.assert_frame_equal(frame, prior)
        require(set(frame.source) == {"dux_v1"}, f"{name}: unexpected provenance")
        require(not any(c in {"target", "key", "enteredText", "selectedValue", "condition", "variant"}
                        or c.startswith(("emotion_", "difficulty")) for c in frame),
                f"{name}: restricted field or invented target")
        require(not (set(frame) & UNAVAILABLE_DUX.keys()), f"{name}: unavailable construct populated")

    # Reread only safe inputs. Compare key-level, per-session and transition
    # counts independently of the original SQLite feature pipeline.
    safe = ["session", "timestamp", "type", "target", "button", "repeat", "yPosition"]
    raw = pd.read_csv(DUX_SOURCE, sep="\t", usecols=safe, dtype={"repeat": "string"})
    require(len(raw) == quality["rows"] == 590738, "DUX event row count changed")
    core = ["session", "timestamp", "type", "target"]
    require(not raw[core].isna().any().any() and raw.timestamp.gt(0).all(), "Missing or invalid DUX core fields")
    require(raw.session.gt(0).all() and raw[["session", "timestamp"]].mod(1).eq(0).all().all(),
            "Expected positive integral session IDs and timestamps")
    require(not any(quality["invalid_numeric"].values()) and not any(quality["nonfinite_numeric"].values()),
            "Invalid numeric source values")
    require(raw.loc[raw.type.eq("MouseClick"), "button"].notna().all(), "Unknown click button")
    require(raw.loc[raw.type.eq("KeyPressed"), "repeat"].str.lower().isin(["true", "false"]).all(),
            "Missing or invalid key repeat flag")
    require(raw.loc[raw.type.eq("Scroll"), "yPosition"].notna().all(), "Missing scroll proxy coordinates")
    require(Counter(raw.type) == quality["event_type_counts"], "Event type counts changed")
    collisions = int(raw.duplicated(core).sum())
    require(collisions == quality["duplicate_session_timestamp_type_target_rows_after_first"] == 53,
            "Weak-collision count changed")
    regressions = raw.groupby("session").timestamp.diff().lt(0).groupby(raw.session).sum()
    expected_regressions = {int(k): int(v) for k, v in quality["source_order_timestamp_regressions"].items()}
    require({k: int(v) for k, v in regressions.items() if v} == expected_regressions == {17: 1, 31: 1},
            "Timestamp regression counts disagree")

    s = sessions.set_index("session_id", verify_integrity=True)
    require(len(s) == 36 and len(elements) == 3695, "DUX aggregate grain changed")
    by_session = raw.groupby("session")
    compare_counts(s.event_count, by_session.size())
    compare_counts(s.observed_span_ms, by_session.timestamp.max() - by_session.timestamp.min())
    counts = pd.crosstab(raw.session, raw.type)
    for col, event_type in COUNT_BY_TYPE.items():
        compare_counts(s[col], counts[event_type])
    compare_counts(s.left_click_count, (raw.type.eq("MouseClick") & raw.button.eq("LEFT")).groupby(raw.session).sum())
    compare_counts(s.repeat_keypress_count,
                   (raw.type.eq("KeyPressed") & raw.repeat.str.lower().eq("true")).groupby(raw.session).sum())
    ties = raw.duplicated(["session", "timestamp"]).groupby(raw.session).sum()
    compare_counts(s.tied_timestamp_rows, ties)
    require(ties.sum() == 5351 and quality["exact_duplicate_rows_after_first"] == 5,
            "Repeat or timestamp tie count changed")

    ordered = raw.assign(source_order=np.arange(len(raw))).sort_values(["session", "timestamp", "source_order"])
    active = ordered.loc[ordered.type.isin(ACTIVE_TYPES)]
    compare_counts(s.interaction_event_count, active.groupby("session").size())
    gaps = active.groupby("session").timestamp.diff().dropna()
    require(gaps.ge(0).all(), "Negative time difference after stable ordering")
    by_gap_session = gaps.groupby(active.session)
    for column, expected in [
        ("interaction_gap_median_ms", by_gap_session.median()),
        ("interaction_gap_p95_ms", by_gap_session.quantile(.95)),
        ("interaction_gap_max_ms", by_gap_session.max()),
        ("idle_gap_proxy_count", gaps.gt(5000).groupby(active.session).sum()),
        ("idle_gap_proxy_total_ms", gaps.where(gaps.gt(5000), 0).groupby(active.session).sum()),
    ]:
        compare_counts(s[column], expected)

    element_events = raw.loc[raw.type.isin(ELEMENT_TYPES), ["session", "target", "type"]].copy()
    hashes = {target: hashlib.sha256(target.encode("utf-8")).hexdigest()
              for target in element_events.target.unique()}
    element_events["element_key_sha256"] = element_events.target.map(hashes)
    element_events["click_count"] = element_events.type.eq("MouseClick")
    element_events["keypress_count"] = element_events.type.eq("KeyPressed")
    key = ["session_id", "element_key_sha256"]
    e = elements.set_index(key, verify_integrity=True)
    group = element_events.rename(columns={"session": "session_id"}).groupby(key)
    compare_counts(e.interaction_event_count, group.size())
    for col in ["click_count", "keypress_count"]:
        compare_counts(e[col], group[col].sum())
    compare_counts(e.repeat_click_count, e.click_count.sub(1).clip(lower=0))
    compare_counts(s.unique_interacted_elements, e.groupby(level="session_id").size())
    compare_counts(s.repeat_target_click_count, e.repeat_click_count.groupby(level="session_id").sum())

    previous_type = ordered.groupby("session").type.shift()
    pairs = pd.DataFrame({"session_id": ordered.session, "from_type": previous_type, "to_type": ordered.type})
    pair_key = ["session_id", "from_type", "to_type"]
    t = transitions.set_index(pair_key, verify_integrity=True)["count"]
    compare_counts(t, pairs.groupby(pair_key).size())
    require(t.sum() == len(raw) - len(s), "Transition total crosses session boundaries")
    switches = transitions.loc[transitions.from_type.ne(transitions.to_type)].groupby("session_id")["count"].sum()
    compare_counts(s.event_type_switch_count, switches)

    return {
        "source_sha256": quality["sha256"], "source_events": len(raw), "events_excluded": 0,
        "table_rows": dict(zip(DUX_TABLES, [len(sessions), len(elements), len(transitions)])),
        "exact_repeats_retained": quality["exact_duplicate_rows_after_first"],
        "weak_key_collisions_retained": collisions, "timestamp_ties_after_first": int(ties.sum()),
        "source_order_timestamp_regressions": quality["source_order_timestamp_regressions"],
        "event_type_counts": dict(sorted(quality["event_type_counts"].items())),
        "missing_cells_by_export": {
            name: int(frame.isna().sum().sum())
            for name, frame in zip(DUX_TABLES, [sessions, elements, transitions])
        },
        "unavailable_features": UNAVAILABLE_DUX,
        "unavailable_feature_encoding": "null in this manifest, omitted from CSVs",
        "burst_window_ms": 1000, "burst_minimum_clicks": 3, "idle_threshold_ms_exclusive": 5000,
        "session_rapid_burst_episodes": int(s.rapid_click_burst_count.sum()),
        "idle_gap_proxy_count": int(s.idle_gap_proxy_count.sum()),
        "verified_against_independent_source_aggregations_and_existing_exports": True,
    }


def verify(output: Path, eye_quality, dux_quality):
    return {
        "status": "passed",
        "eyenalyzer": verify_eyenalyzer(output, eye_quality),
        "dux": verify_dux(output, dux_quality),
        "models_trained": 0, "fitted_preprocessing": False,
        "environment": {"python": platform.python_version(), **{
            package: version(package) for package in ["pandas", "numpy", "openpyxl"]
        }},
    }
