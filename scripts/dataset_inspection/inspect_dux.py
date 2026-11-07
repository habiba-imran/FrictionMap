"""Memory-bounded, privacy-conscious inspection of the supplied DUX TSV."""
from __future__ import annotations
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

from collections import Counter, defaultdict
from contextlib import closing
import csv
import hashlib
import json
import sqlite3
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

from research_common import SENSITIVE, arguments, digest_file, folders, locate, numeric_summary, table, write_json
from feature_engineering.feature_extraction import clean_dux_chunk, extract_dux_features

NUMERIC_BASE = {"session", "timestamp", "x", "y", "xPosition", "yPosition"}
BOOLS = {"alt", "control", "shift", "meta", "repeat"}
NA_TOKENS = {"", "NA", "N/A", "NaN", "nan", "NULL", "null", "None", "<NA>", "#N/A", "#NA", "-NaN", "-nan", "n/a", "#N/A N/A", "1.#IND", "-1.#IND", "1.#QNAN", "-1.#QNAN"}


def structural_pass(path, connection):
    """Only structural missingness and opaque full-record equality touch restricted fields.

    No typed values are inspected, logged, categorized, or persisted. The temporary
    SQLite table stores only full-record SHA256 digests. It is deleted after use.
    """
    missing = Counter()
    total = 0
    batch = []
    connection.execute("CREATE TABLE record_hashes (digest BLOB PRIMARY KEY, occurrences INTEGER NOT NULL)")
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f, delimiter="\t")
        header = next(reader)
        if len(header) != len(set(header)):
            raise ValueError("Duplicate column name")
        for row in reader:
            if len(row) != len(header):
                raise ValueError(f"Malformed record at logical row {total + 2}; values suppressed")
            for c, value in zip(header, row):
                missing[c] += value in NA_TOKENS
            opaque = hashlib.sha256(json.dumps(row, ensure_ascii=False, separators=(",", ":")).encode("utf-8")).digest()
            batch.append((opaque,))
            total += 1
            if len(batch) == 10000:
                connection.executemany("INSERT INTO record_hashes VALUES (?,1) ON CONFLICT(digest) DO UPDATE SET occurrences=occurrences+1", batch)
                batch.clear()
        if batch:
            connection.executemany("INSERT INTO record_hashes VALUES (?,1) ON CONFLICT(digest) DO UPDATE SET occurrences=occurrences+1", batch)
    connection.commit()
    duplicate_rows = connection.execute("SELECT COALESCE(SUM(occurrences-1),0) FROM record_hashes").fetchone()[0]
    duplicate_groups = connection.execute("SELECT COUNT(*) FROM record_hashes WHERE occurrences>1").fetchone()[0]
    connection.execute("DROP TABLE record_hashes")
    return header, total, missing, duplicate_rows, duplicate_groups


def inspect(input_root, output_root, chunksize=50000, burst_window_ms=1000, idle_threshold_ms=5000):
    if chunksize < 1 or burst_window_ms <= 0 or idle_threshold_ms <= 0:
        raise ValueError("chunksize, burst_window_ms and idle_threshold_ms must be positive")
    folders(output_root)
    path = locate(input_root, "v1.csv")
    out = output_root / "processed"
    with tempfile.TemporaryDirectory(prefix="dux_", dir=out) as tmp, closing(sqlite3.connect(Path(tmp) / "safe_stage.sqlite")) as connection:
        tmp = Path(tmp)
        connection.execute("PRAGMA temp_store=FILE")
        connection.execute("PRAGMA cache_size=-16000")
        header, n, missing, duplicates, duplicate_groups = structural_pass(path, connection)
        print(f"DUX structural scan: {n:,} records; {duplicates} exact repeats", flush=True)
        numeric_cols = [c for c in header if c in NUMERIC_BASE or c.startswith("emotion_")]
        numeric_files = {c: (tmp / (c + ".bin")).open("wb") for c in numeric_cols}
        categories, target_set, session_counts, bytype_missing = defaultdict(Counter), set(), Counter(), Counter()
        invalid_numeric = Counter()
        nonfinite_numeric = Counter()
        event_counts = Counter()
        source_regressions, session_blocks, last_timestamp = Counter(), Counter(), {}
        previous_session, source_offset = None, 0
        columns = "source_order INTEGER, session INTEGER, timestamp INTEGER, type TEXT, target_key TEXT, repeat TEXT, button TEXT, xPosition REAL, yPosition REAL"
        connection.execute("CREATE TABLE events (" + columns + ")")
        try:
            # Crucially excludes key/text/selection values at parse time.
            reader = pd.read_csv(path, sep="\t", dtype="string", chunksize=chunksize,
                                 usecols=lambda c: c not in SENSITIVE, keep_default_na=True)
            for chunk in reader:
                for c in numeric_cols:
                    values = pd.to_numeric(chunk[c], errors="coerce")
                    invalid_numeric[c] += int((chunk[c].notna() & values.isna()).sum())
                    a = values.dropna().to_numpy(dtype=float)
                    nonfinite_numeric[c] += int((~np.isfinite(a)).sum())
                    a[np.isfinite(a)].tofile(numeric_files[c])
                for c in ["type", "button", *sorted(BOOLS)]:
                    categories[c].update(chunk[c].dropna().astype(str).value_counts().to_dict())
                for typ, group in chunk.groupby("type", dropna=False):
                    event_counts[str(typ)] += len(group)
                    for c in chunk:
                        bytype_missing[(str(typ), c)] += int(group[c].isna().sum())
                d = clean_dux_chunk(chunk)
                target_set.update(d.target_key.dropna())
                for session, timestamp in zip(d.session, d.timestamp):
                    session = int(session)
                    timestamp = int(timestamp)
                    session_counts[session] += 1
                    if session != previous_session:
                        session_blocks[session] += 1
                    if session in last_timestamp and timestamp < last_timestamp[session]:
                        source_regressions[session] += 1
                    last_timestamp[session] = timestamp
                    previous_session = session
                safe = d[["session", "timestamp", "type", "target_key", "repeat", "button", "xPosition", "yPosition"]].copy()
                safe.insert(0, "source_order", range(source_offset, source_offset + len(safe)))
                records = [tuple(None if pd.isna(v) else v for v in r) for r in safe.itertuples(index=False, name=None)]
                connection.executemany("INSERT INTO events VALUES (?,?,?,?,?,?,?,?,?)", records)
                connection.commit()
                source_offset += len(chunk)
        finally:
            for f in numeric_files.values():
                f.close()
        if source_offset != n:
            raise ValueError("Structural and pandas parse row counts disagree")
        connection.execute("CREATE INDEX event_session_time ON events(session,timestamp,source_order)")
        nums, histograms = [], []
        for c in numeric_cols:
            # One column at a time, not an all-events x all-columns numeric matrix.
            a = np.fromfile(tmp / (c + ".bin"), dtype=float)
            nums.append({"column": c, **numeric_summary(a)})
            if len(a):
                counts, edges = np.histogram(a, bins=10)
                histograms.extend({"column": c, "left": edges[i], "right": edges[i+1], "count": int(v)} for i,v in enumerate(counts))
            if c.startswith("emotion_manual_"):
                values, counts = np.unique(a, return_counts=True)
                categories[c].update({str(v): int(count) for v,count in zip(values, counts)})
        profile = []
        for c in header:
            logical = "restricted string; values excluded" if c in SENSITIVE else "string"
            if c in numeric_cols:
                logical = "integer-valued numeric" if c in {"session", "timestamp"} else "numeric"
            if c in BOOLS:
                logical = "boolean token (nullable)"
            unique = (len(target_set) if c == "target" else len(session_counts) if c == "session"
                      else len(categories[c]) if c in categories else None)
            profile.append({"column": c, "file_storage": "TSV text", "analysis_parse_dtype": "string -> " + logical,
                            "missing": missing[c], "missing_pct": missing[c]/n*100,
                            "unique_nonmissing_if_measured": unique,
                            "invalid_numeric": invalid_numeric[c] if c in numeric_cols else None,
                            "nonfinite_numeric": nonfinite_numeric[c] if c in numeric_cols else None})
        pd.DataFrame(profile).to_csv(out / "dux_column_profile.csv", index=False)
        pd.DataFrame(nums).to_csv(out / "dux_numeric_summary.csv", index=False)
        pd.DataFrame(histograms).to_csv(out / "dux_numeric_histograms.csv", index=False)
        categorical_rows = [{"column": c, "value": v, "count": count} for c, counter in categories.items() for v,count in sorted(counter.items())]
        pd.DataFrame(categorical_rows).to_csv(out / "dux_categorical_counts.csv", index=False)
        pd.DataFrame([{"event_type": typ, "column": c, "missing": m, "event_rows": event_counts[typ],
                       "missing_pct": m/event_counts[typ]*100} for (typ,c),m in sorted(bytype_missing.items())]).to_csv(out / "dux_missing_by_event_type.csv", index=False)
        proxy_duplicate_rows = connection.execute("SELECT COALESCE(SUM(n-1),0) FROM (SELECT COUNT(*) n FROM events GROUP BY session,timestamp,type,target_key HAVING COUNT(*)>1)").fetchone()[0]
        quality = {
            "file": str(path.relative_to(input_root)), "bytes": path.stat().st_size,
            "sha256": digest_file(path), "md5": digest_file(path, "md5"), "delimiter": "tab",
            "rows": n, "columns": len(header), "sessions": len(session_counts),
            "participants": "not independently identifiable; session is a proxy only",
            "tasks": "not identifiable; no task ID or boundaries",
            "event_type_counts": dict(event_counts), "session_event_counts": dict(sorted(session_counts.items())),
            "exact_duplicate_rows_after_first": duplicates, "exact_duplicate_groups": duplicate_groups,
            "duplicate_session_timestamp_type_target_rows_after_first": proxy_duplicate_rows,
            "target_hierarchies_unique": len(target_set), "source_order_timestamp_regressions": dict(source_regressions),
            "session_contiguous_blocks": dict(sorted(session_blocks.items())),
            "invalid_numeric": dict(invalid_numeric), "nonfinite_numeric": dict(nonfinite_numeric),
            "sensitive_values": "Only structural missingness and opaque full-row equality; no content inspection or output",
            "chunksize": chunksize,
        }
        write_json(out / "dux_quality.json", quality)
        features = extract_dux_features(connection, output_root, burst_window_ms, idle_threshold_ms)
    body = "# DUX: observed file inspection\n\nGenerated by `analysis/inspect_dux.py`. Exact counts cover the entire file. All percentiles and histogram bins are exact over nonmissing finite values. No typed content, key values, selection values or raw target strings are displayed.\n\n"
    body += f"Rows: **{n:,}**; columns: **{len(header)}**; sessions: **{len(session_counts)}**; exact duplicate rows after first: **{duplicates}**.\n\n"
    body += "## Actual schema, missingness and parsing\n\n" + table(profile)
    body += "\n\n## Numerical distributions\n\n" + table(nums)
    body += "\n\nMissingness is frequently structural: see `processed/dux_missing_by_event_type.csv`. IQR flags are descriptive, not deleted anomalies.\n\n## Safe categorical values and counts\n\n" + table(categorical_rows)
    body += "\n\n## Session-level feature distributions\n\n" + table(pd.read_csv(out / "dux_feature_summary.csv"))
    body += "\n\n## Full quality checks\n\n```json\n" + json.dumps(quality, indent=2) + "\n```\n"
    (output_root / "reports" / "dux_file_inspection.md").write_text(body, encoding="utf-8")
    print(f"DUX: {n:,} events; {len(header)} columns; {len(features)} session feature rows; {duplicates} exact duplicate rows")
    return quality


if __name__ == "__main__":
    p = arguments(__doc__)
    p.add_argument("--chunksize", type=int, default=50000)
    p.add_argument("--burst-window-ms", type=int, default=1000)
    p.add_argument("--idle-threshold-ms", type=int, default=5000)
    a = p.parse_args()
    inspect(a.input_root.resolve(), a.output_root.resolve(), a.chunksize, a.burst_window_ms, a.idle_threshold_ms)
