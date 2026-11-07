"""Meaningful boundary checks, count reconciliations, privacy checks and source hashes."""
from __future__ import annotations
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

import json
import platform
from importlib.metadata import version
from pathlib import Path
import numpy as np
import pandas as pd

from research_common import ROOT, WORKSPACE, SENSITIVE, digest_file, locate, write_json
from feature_engineering.feature_extraction import aggregate_dux_session, clean_eyenalyzer, rapid_bursts, revisit_count, scroll_reversals


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def main():
    out = ROOT / "processed"
    results = []
    def passed(name):
        results.append(name)

    # Temporal and identity boundaries that commonly produce plausible but wrong features.
    clicks = pd.DataFrame({"timestamp": [0, 500, 1000, 1500, 2000, 2501, 2600, 2700],
                           "target_key": ["a", "a", "a", "a", "a", "b", "b", "b"]})
    check(rapid_bursts(clicks) == (2, 8), "Inclusive 1000ms windows or overlapping burst merging is wrong")
    check(rapid_bursts(pd.DataFrame({"timestamp": [0,500,1001], "target_key": ["a"]*3})) == (0,0), "1001ms burst must fail")
    check(rapid_bursts(pd.DataFrame({"timestamp": [0,10,20], "target_key": ["a","b","a"]})) == (0,0), "Different-target clicks must break session burst")
    check(revisit_count(["a","a","b","a","b"]) == 2, "Revisit must be a return after leaving")
    scroll = pd.DataFrame({"target_key": ["a"]*7, "yPosition": [0,10,10,5,np.nan,1,2]})
    check(scroll_reversals(scroll, "yPosition") == 1, "Zero steps and missing positions must not create reversals")
    passed("synthetic burst boundaries, overlap merging, element changes, revisits, scroll missingness")

    raw = pd.DataFrame({"participant": ["p"], "task": ["t"], "score": ["correct"], "time": [1],
                        "clicks": [0], "keys": [0], "difficulty": ["very difficult"]})
    check(clean_eyenalyzer(raw).difficulty_binary.iloc[0] == 1, "Label direction reversed")
    raw.loc[0, "difficulty"] = "very easy"
    check(clean_eyenalyzer(raw).difficulty_binary.iloc[0] == 0, "Easy label reversed")
    raw.loc[0, "difficulty"] = "unknown"
    try:
        clean_eyenalyzer(raw)
    except ValueError:
        pass
    else:
        raise AssertionError("Unknown rating must fail")
    passed("named label direction and unknown-label rejection")

    synthetic = pd.DataFrame({"session": [1]*4, "timestamp": [6001,0,1000,1000],
                              "source_order": [3,0,1,2], "type": ["KeyPressed","MouseClick","MouseClick","MouseDoubleClick"],
                              "target_key": ["a"]*4, "repeat": ["true",None,None,None],
                              "button": [None,"LEFT","LEFT","LEFT"], "xPosition": [None]*4, "yPosition": [None]*4})
    r = aggregate_dux_session(synthetic)
    check(r["click_count"] == 2 and r["doubleclick_event_count"] == 1, "Doubleclick must not inflate click count")
    check(r["repeat_keypress_count"] == 1 and r["idle_gap_proxy_count"] == 1, "Repeat or strictly >5000ms idle threshold wrong")
    check(r["observed_span_ms"] == 6001, "Source-order reversal must be sorted")
    check(aggregate_dux_session(synthetic.iloc[[0]])["interaction_gap_median_ms"] is None, "No interval must stay unavailable")
    passed("stable sorting, doubleclick separation, keyboard repeat, idle and singleton boundaries")

    q = json.loads((out / "dux_quality.json").read_text())
    inv = pd.read_csv(out / "eyenalyzer_inventory.csv")
    for row in inv.to_dict("records"):
        check(digest_file(WORKSPACE / "datasets/original/eyenalyzer" / Path(row["file"]).name) == row["sha256"], f"Changed original {row['file']}")
    check(digest_file(locate(WORKSPACE, "v1.csv")) == q["sha256"], "Changed DUX original")
    passed("all six original source SHA256 fingerprints unchanged")

    eye = pd.read_csv(out / "eyenalyzer_baseline.csv")
    raw_eye = pd.read_excel(locate(WORKSPACE, "performance.xlsx"))
    check(len(eye) == len(raw_eye) == 533, "Eyenalyzer row loss or duplication")
    check(eye.participant_id.nunique() == 41 and eye.task_id.nunique() == 13, "Eyenalyzer grain mismatch")
    check(not eye.duplicated(["participant_id","task_id"]).any(), "Repeated Eyenalyzer attempt")
    check(eye.difficulty_binary.sum() == raw_eye.difficulty.isin(["rather difficult","difficult","very difficult"]).sum() == 40, "Label count mismatch")
    for feature, original in [("duration_ms","time"),("click_count","clicks"),("keypress_count","keys")]:
        check(np.array_equal(eye[feature], raw_eye[original]), f"Changed raw {original}")
    check(not eye.isna().any().any(), "Baseline contains missing values")
    check(pd.read_csv(WORKSPACE / "datasets/final/eyenalyzer/all_task_features.csv").shape == (533,14), "Full Eyenalyzer schema changed")
    passed("Eyenalyzer rows, grouping keys, three raw predictors and binary labels reconcile")

    d = pd.read_csv(WORKSPACE / "datasets/final/dux/dux_session_features.csv")
    e = pd.read_csv(WORKSPACE / "datasets/final/dux/dux_session_element_features.csv")
    seq = pd.read_csv(WORKSPACE / "datasets/final/dux/dux_event_type_transitions.csv")
    check(len(d) == q["sessions"] == 36 and d.session_id.is_unique, "DUX session grain mismatch")
    check(d.event_count.sum() == q["rows"] == sum(q["event_type_counts"].values()), "DUX event totals mismatch")
    for feature, typ in [("click_count","MouseClick"),("keypress_count","KeyPressed"),("scroll_event_count","Scroll"),
                         ("mousemove_event_count","MouseMovement"),("textinput_event_count","TextInput"),("selection_event_count","ValueSelection")]:
        check(d[feature].sum() == q["event_type_counts"][typ], f"Lost or doubled {typ}")
    check(e.click_count.sum() == d.click_count.sum() and e.keypress_count.sum() == d.keypress_count.sum(), "Element aggregation mismatch")
    check(seq["count"].sum() == q["rows"] - q["sessions"], "Cross-session sequence boundary error")
    check(d.tied_timestamp_rows.sum() == 5351, "Tie handling changed")
    check(q["exact_duplicate_rows_after_first"] == 5, "Full-record duplicate count changed")
    check(not d.isna().any().any(), "Unexpected DUX feature missingness in this supplied file")
    check(e.element_key_sha256.str.fullmatch(r"[0-9a-f]{64}").all(), "Raw target escaped pseudonymization")
    for filename in ["dux_session_features.csv", "dux_session_element_features.csv", "dux_event_type_transitions.csv"]:
        columns = set(pd.read_csv(WORKSPACE / "datasets/final/dux" / filename, nrows=0).columns)
        check(not columns.intersection(SENSITIVE | {"target", "difficulty_binary"}), f"Restricted fields or fabricated labels in {filename}")
    passed("DUX event/element/sequence totals reconcile; no fabricated labels or raw typed fields")

    # Independent reread of only safe schema columns, using another chunk size.
    counts = {}
    sessions = set()
    for c in pd.read_csv(locate(WORKSPACE,"v1.csv"), sep="\t", usecols=["session","type"], chunksize=7777):
        sessions.update(c.session.unique())
        for k,v in c.type.value_counts().items():
            counts[k] = counts.get(k,0) + int(v)
    check(counts == q["event_type_counts"] and len(sessions) == len(d), "Independent chunked reread disagrees")
    passed("independent safe-column reread at chunksize 7777 agrees with full scan")
    check(not list(out.glob("dux_*/")), "Temporary event staging was not cleaned")
    passed("temporary SQLite, row digests and numeric staging removed")
    schema = pd.read_csv(out / "frictionmap_training_schema.csv")
    check(schema.empty and len(schema.columns) == 34, "Custom training schema must be header-only, with no invented data")
    passed("custom training schema contains zero fabricated observations")
    write_json(WORKSPACE / "docs/cleanup/research_verification.json", {
        "status": "passed", "checks": results, "models_trained": 0,
        "environment": {"python": platform.python_version(), "pandas": version("pandas"),
                        "numpy": version("numpy"), "openpyxl": version("openpyxl")},
    })
    print("PASS: " + "; ".join(results))


if __name__ == "__main__":
    main()
