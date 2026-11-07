"""Small, source-preserving utilities shared by the research scripts."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

WORKSPACE = Path(__file__).resolve().parents[1]
ROOT = WORKSPACE / "datasets" / "research"
SENSITIVE = {"key", "enteredText", "selectedValue"}


def arguments(description):
    p = argparse.ArgumentParser(description=description)
    p.add_argument("--input-root", type=Path, default=WORKSPACE / "datasets" / "original")
    p.add_argument("--output-root", type=Path, default=ROOT)
    return p


def locate(root, name):
    hits = sorted(p for p in root.rglob(name) if "processed" not in p.parts)
    if len(hits) != 1:
        raise ValueError(f"Expected one {name} below {root}; found {len(hits)}. Narrow --input-root.")
    return hits[0]


def folders(root):
    for part in ("processed", "reports", "datasets"):
        (root / part).mkdir(parents=True, exist_ok=True)


def digest_file(path, algorithm="sha256"):
    h = hashlib.new(algorithm)
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def write_json(path, obj):
    def convert(v):
        if isinstance(v, np.generic):
            return v.item()
        if isinstance(v, Path):
            return str(v)
        raise TypeError(type(v).__name__)
    path.write_text(json.dumps(obj, indent=2, default=convert, allow_nan=False), encoding="utf-8")


def numeric_summary(values):
    a = pd.to_numeric(pd.Series(values), errors="coerce").dropna().to_numpy(dtype=float)
    a = a[np.isfinite(a)]
    if not len(a):
        return {"count": 0}
    q = np.quantile(a, [0, .01, .25, .5, .75, .95, .99, 1])
    iqr = q[4] - q[2]
    return {
        "count": len(a), "unique": len(np.unique(a)), "mean": float(a.mean()),
        "std": float(a.std(ddof=1)) if len(a) > 1 else None,
        "min": q[0], "p01": q[1], "p25": q[2], "median": q[3], "p75": q[4],
        "p95": q[5], "p99": q[6], "max": q[7],
        "zeros": int((a == 0).sum()), "negative": int((a < 0).sum()),
        "iqr_outliers": int(((a < q[2] - 1.5 * iqr) | (a > q[4] + 1.5 * iqr)).sum()),
        "skew": float(pd.Series(a).skew()) if len(a) > 2 and np.ptp(a) > 0 else None,
    }


def table(rows):
    """Markdown without optional tabulate dependency."""
    d = rows if isinstance(rows, pd.DataFrame) else pd.DataFrame(rows)
    if d.empty:
        return "(none)"
    def cell(v):
        if pd.isna(v):
            return "unavailable"
        if isinstance(v, (float, np.floating)):
            return f"{v:.4g}"
        return str(v).replace("|", "\\|").replace("\n", " ")
    return "\n".join([
        "| " + " | ".join(map(str, d.columns)) + " |",
        "| " + " | ".join(["---"] * len(d.columns)) + " |",
        *["| " + " | ".join(cell(v) for v in row) + " |" for row in d.itertuples(index=False, name=None)],
    ])
