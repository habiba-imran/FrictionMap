"""Reusable source-specific cleaning and behavioral aggregation. No model training."""
from __future__ import annotations
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from research_common import SENSITIVE, arguments, folders, locate, numeric_summary, write_json

DIFFICULTY_ORDER = {
    "very easy": 1, "easy": 2, "rather easy": 3, "indecisive": 4,
    "rather difficult": 5, "difficult": 6, "very difficult": 7,
}
CORE_EYE_FEATURES = ["duration_ms", "click_count", "keypress_count"]
INTERACTION_TYPES = {"MouseClick", "MouseDoubleClick", "KeyPressed", "TextInput", "ValueSelection", "Scroll"}
ELEMENT_TYPES = {"MouseClick", "KeyPressed", "TextInput", "ValueSelection"}


def clean_eyenalyzer(d):
    """Validate native grain; map named ratings to an explicit higher=harder ordinal."""
    expected = {"participant", "task", "score", "time", "clicks", "keys", "difficulty"}
    if set(d.columns) != expected:
        raise ValueError(f"Unexpected Eyenalyzer schema: {list(d.columns)}")
    d = d.copy()
    for c in ["participant", "task", "score", "difficulty"]:
        d[c] = d[c].astype("string").str.strip()
    if d[["participant", "task"]].isna().any().any() or d.duplicated(["participant", "task"]).any():
        raise ValueError("Missing or duplicate participant/task key; resolve explicitly")
    for c in ["time", "clicks", "keys"]:
        d[c] = pd.to_numeric(d[c], errors="raise")
        if d[c].isna().any() or (d[c] < 0).any() or not np.isfinite(d[c]).all():
            raise ValueError(f"Invalid {c}; no implicit imputation")
    if not set(d.difficulty.dropna()).issubset(DIFFICULTY_ORDER):
        raise ValueError("Unrecognized difficulty text")
    d = d.rename(columns={"participant": "participant_id", "task": "task_id", "time": "duration_ms",
                          "clicks": "click_count", "keys": "keypress_count", "score": "outcome_score",
                          "difficulty": "difficulty_raw"})
    d["difficulty_ordinal_7"] = d.difficulty_raw.map(DIFFICULTY_ORDER).astype("Int64")
    d["difficulty_binary"] = (d.difficulty_ordinal_7 >= 5).astype("Int64").where(d.difficulty_ordinal_7.notna())
    # Stricter optional sensitivity target; never optimize the threshold against predictive results.
    d["difficulty_binary_strict"] = (d.difficulty_ordinal_7 >= 6).astype("Int64").where(d.difficulty_ordinal_7.notna())
    d["source"] = "eyenalyzer_usability"
    d["task_attempt_id"] = d.participant_id + "_" + d.task_id
    return d


def extract_eyenalyzer_features(input_root, output_root):
    folders(output_root)
    d = clean_eyenalyzer(pd.read_excel(locate(input_root, "performance.xlsx")))
    # A small, transparent exploratory set. Rates are optional, not the baseline.
    positive = d.duration_ms.where(d.duration_ms > 0)
    d["clicks_per_second"] = d.click_count / (positive / 1000)
    d["keypresses_per_second"] = d.keypress_count / (positive / 1000)
    d.to_csv(output_root / "processed" / "eyenalyzer_task_features.csv", index=False)
    train = d[["source", "participant_id", "task_id", "task_attempt_id", *CORE_EYE_FEATURES, "difficulty_binary"]]
    train.to_csv(output_root / "processed" / "eyenalyzer_baseline.csv", index=False)
    ordinal = d.difficulty_ordinal_7.astype(float)
    # Average ranks + Pearson is Spearman without adding scipy as a dependency.
    corr = [{"feature": c, "spearman_with_harder_rating": d[c].rank().corr(ordinal.rank())}
            for c in CORE_EYE_FEATURES]
    pd.DataFrame(corr).to_csv(output_root / "processed" / "eyenalyzer_exploratory_correlations.csv", index=False)
    summaries = [{"difficulty_binary": int(label), "feature": c, **numeric_summary(g[c])}
                 for label, g in d.groupby("difficulty_binary") for c in CORE_EYE_FEATURES]
    pd.DataFrame(summaries).to_csv(output_root / "processed" / "eyenalyzer_features_by_label.csv", index=False)
    bytask = d.groupby("task_id").agg(rows=("difficulty_binary", "size"), high=("difficulty_binary", "sum"),
                                       duration_median_ms=("duration_ms", "median"), clicks_median=("click_count", "median"))
    bytask["high_pct"] = bytask.high / bytask.rows * 100
    bytask.to_csv(output_root / "processed" / "eyenalyzer_labels_by_task.csv")
    byperson = d.groupby("participant_id").agg(rows=("difficulty_binary", "size"), high=("difficulty_binary", "sum"))
    byperson.to_csv(output_root / "processed" / "eyenalyzer_labels_by_participant.csv")
    write_json(output_root / "processed" / "eyenalyzer_feature_manifest.json", {
        "prediction_time": "after task attempt, before collecting its difficulty rating",
        "baseline_predictors": CORE_EYE_FEATURES,
        "optional_predictors": ["clicks_per_second", "keypresses_per_second"],
        "label": "difficulty_binary", "positive_categories": list(DIFFICULTY_ORDER)[4:],
        "exclude_predictors": ["source", "participant_id", "task_id", "task_attempt_id", "outcome_score",
                               "difficulty_raw", "difficulty_ordinal_7", "difficulty_binary_strict"],
        "participants_with_high": int((byperson.high > 0).sum()),
        "threshold_sensitivity": {str(k): int((d.difficulty_ordinal_7 >= k).sum()) for k in [4, 5, 6, 7]},
        "zero_duration_rows": int((d.duration_ms == 0).sum()),
    })
    print(f"Eyenalyzer features: {len(d)} rows; positives {int(d.difficulty_binary.sum())}")
    return d


def clean_dux_chunk(d):
    """Discard sensitive fields before any feature calculation; exact target equality only."""
    d = d.drop(columns=list(SENSITIVE), errors="ignore").copy()
    needed = {"session", "timestamp", "type", "target", "repeat", "xPosition", "yPosition", "button"}
    if not needed.issubset(d.columns):
        raise ValueError(f"Missing DUX columns: {needed - set(d.columns)}")
    d["target_key"] = d.target.map(lambda x: hashlib.sha256(str(x).encode("utf-8")).hexdigest() if pd.notna(x) else None)
    d = d.drop(columns="target")
    d["repeat"] = d["repeat"].astype("string").str.lower()
    for c in ["session", "timestamp", "xPosition", "yPosition"]:
        d[c] = pd.to_numeric(d[c], errors="coerce")
    if d[["session", "timestamp", "type"]].isna().any().any():
        raise ValueError("Missing/invalid session, timestamp, or event type; no implicit row deletion")
    if (d.timestamp % 1 != 0).any() or (d.session % 1 != 0).any():
        raise ValueError("Nonintegral session or timestamp")
    d["session"] = d.session.astype("int64")
    d["timestamp"] = d.timestamp.astype("int64")
    return d


def rapid_bursts(clicks, window_ms=1000, minimum_clicks=3):
    """Count episodes of overlapping qualifying windows within consecutive same-target click runs.

    A run of three clicks must have last-first <= window_ms. Adjacent qualifying
    windows that share clicks form one episode. Native doubleclick events are excluded.
    """
    if minimum_clicks < 2 or window_ms <= 0:
        raise ValueError("Invalid burst parameters")
    count, members, previous_end = 0, set(), -1
    times = clicks.timestamp.to_numpy()
    targets = clicks.target_key.tolist()
    for i in range(minimum_clicks - 1, len(clicks)):
        start = i - minimum_clicks + 1
        target = targets[i]
        if target is not None and pd.notna(target) and all(t == target for t in targets[start:i+1]) and times[i] - times[start] <= window_ms:
            if start > previous_end:
                count += 1
            previous_end = i
            members.update(range(start, i+1))
    return count, len(members)


def revisit_count(targets):
    seen, previous, count = set(), None, 0
    for t in targets:
        if pd.isna(t):
            previous = None
            continue
        if t != previous:
            count += int(t in seen)
            seen.add(t)
        previous = t
    return count


def scroll_reversals(scroll, column):
    """PROXY ONLY: sign reversals of successive reported positions per exact target.

    Does not assert that DUX positions are offsets rather than deltas. Missing
    coordinates break the trajectory. Zero changes do not change direction.
    """
    changes = 0
    for _, group in scroll.groupby("target_key", dropna=True, sort=False):
        previous, sign = None, 0
        for x in group[column]:
            if pd.isna(x):
                previous, sign = None, 0
                continue
            if previous is not None:
                new = int(np.sign(x - previous))
                if new:
                    changes += int(sign != 0 and new != sign)
                    sign = new
            previous = x
    return changes


def aggregate_dux_session(d, burst_window_ms=1000, idle_threshold_ms=5000):
    """A row describes the observed session window, never a labeled task attempt."""
    d = d.sort_values(["timestamp", "source_order"], kind="stable")
    clicks = d[d.type == "MouseClick"]
    active = d[d.type.isin(INTERACTION_TYPES)]
    elements = d[d.type.isin(ELEMENT_TYPES)]
    scroll = d[d.type == "Scroll"]
    counts = d.type.value_counts()
    known_clicks = clicks.target_key.dropna()
    gaps = np.diff(active.timestamp.to_numpy(dtype=np.int64))
    bursts, members = rapid_bursts(clicks, burst_window_ms)
    span = int(d.timestamp.max() - d.timestamp.min())
    row = {
        "source": "dux_v1", "session_id": int(d.session.iloc[0]), "event_count": len(d),
        "observed_span_ms": span, "interaction_event_count": len(active),
        "click_count": len(clicks), "left_click_count": int((clicks.button == "LEFT").sum()),
        "doubleclick_event_count": int(counts.get("MouseDoubleClick", 0)),
        "repeat_target_click_count": len(known_clicks) - known_clicks.nunique(),
        "consecutive_same_target_click_count": int((clicks.target_key.notna() & clicks.target_key.eq(clicks.target_key.shift())).sum()),
        "rapid_click_burst_count": bursts, "rapid_click_burst_member_count": members,
        "unique_interacted_elements": elements.target_key.nunique(),
        "element_revisit_proxy_count": revisit_count(elements.target_key),
        "keypress_count": int(counts.get("KeyPressed", 0)), "keyrelease_count": int(counts.get("KeyReleased", 0)),
        "repeat_keypress_count": int(((d.type == "KeyPressed") & d.repeat.eq("true")).sum()),
        "textinput_event_count": int(counts.get("TextInput", 0)),
        "selection_event_count": int(counts.get("ValueSelection", 0)), "scroll_event_count": len(scroll),
        "scroll_y_position_reversal_proxy_count": scroll_reversals(scroll, "yPosition"),
        "mousemove_event_count": int(counts.get("MouseMovement", 0)),
        "event_type_switch_count": int((d.type != d.type.shift()).sum()) - 1,
        "interaction_gap_median_ms": float(np.median(gaps)) if len(gaps) else None,
        "interaction_gap_p95_ms": float(np.quantile(gaps, .95)) if len(gaps) else None,
        "interaction_gap_max_ms": int(gaps.max()) if len(gaps) else None,
        "idle_gap_proxy_count": int((gaps > idle_threshold_ms).sum()),
        "idle_gap_proxy_total_ms": int(gaps[gaps > idle_threshold_ms].sum()),
        "clicks_per_observed_second": len(clicks) / (span / 1000) if span > 0 else None,
        "tied_timestamp_rows": int(d.timestamp.duplicated().sum()),
        "missing_target_rows": int(d.target_key.isna().sum()),
    }
    return row


def extract_dux_features(connection, output_root, burst_window_ms=1000, idle_threshold_ms=5000):
    sessions = [r[0] for r in connection.execute("SELECT DISTINCT session FROM events ORDER BY session")]
    rows, element_rows, transitions = [], [], []
    for session in sessions:
        # Bounded to one session; SQLite performs the source-order-preserving sort.
        d = pd.read_sql_query("SELECT * FROM events WHERE session=? ORDER BY timestamp,source_order", connection, params=[session])
        rows.append(aggregate_dux_session(d, burst_window_ms, idle_threshold_ms))
        for target, g in d[d.type.isin(ELEMENT_TYPES)].groupby("target_key", sort=True):
            c = g[g.type == "MouseClick"]
            bursts, _ = rapid_bursts(c, burst_window_ms)
            # This is per-target click stream, unlike the consecutive-target session burst definition.
            element_rows.append({"source": "dux_v1", "session_id": session, "element_key_sha256": target,
                                 "interaction_event_count": len(g), "click_count": len(c),
                                 "keypress_count": int((g.type == "KeyPressed").sum()),
                                 "repeat_click_count": max(len(c)-1, 0),
                                 "within_element_rapid_burst_count": bursts})
        pairs = pd.DataFrame({"from_type": d.type.shift(), "to_type": d.type}).dropna()
        for (a,b), n in pairs.value_counts().items():
            transitions.append({"source": "dux_v1", "session_id": session, "from_type": a, "to_type": b, "count": n})
    out = output_root / "processed"
    features = pd.DataFrame(rows)
    features.to_csv(out / "dux_session_features.csv", index=False)
    pd.DataFrame(element_rows).to_csv(out / "dux_session_element_features.csv", index=False)
    pd.DataFrame(transitions).to_csv(out / "dux_event_type_transitions.csv", index=False)
    pd.DataFrame([{"column": c, **numeric_summary(features[c])} for c in features if c != "source"]).to_csv(out / "dux_feature_summary.csv", index=False)
    write_json(out / "dux_feature_parameters.json", {
        "burst_window_ms": burst_window_ms, "burst_minimum_clicks": 3,
        "idle_threshold_ms_exclusive": idle_threshold_ms,
        "interaction_types": sorted(INTERACTION_TYPES), "element_interaction_types": sorted(ELEMENT_TYPES),
        "task_boundaries": "unavailable", "difficulty_labels": "unavailable",
        "sorting": "session, timestamp, original source order for ties", "duplicates": "retained and reported",
        "target_identity": "SHA256 of full exact target hierarchy; no semantic parsing",
        "typed_content": "key, enteredText and selectedValue excluded from feature reads",
    })
    return features


if __name__ == "__main__":
    p = arguments(__doc__)
    p.add_argument("--source", choices=["eyenalyzer", "dux", "all"], default="all")
    p.add_argument("--chunksize", type=int, default=50000)
    args = p.parse_args()
    if args.source in ["eyenalyzer", "all"]:
        extract_eyenalyzer_features(args.input_root.resolve(), args.output_root.resolve())
    if args.source in ["dux", "all"]:
        from dataset_inspection.inspect_dux import inspect
        inspect(args.input_root.resolve(), args.output_root.resolve(), args.chunksize)
