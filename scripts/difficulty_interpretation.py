"""Experimental Step 12 interpretation; no model fitting or website integration.

The score is an estimated ordinal rating, not a probability or observed rating.
Only trusted locally generated Step 11 joblib artifacts may be loaded.
"""
from __future__ import annotations

import argparse
import json
import math
from numbers import Integral, Real
import sys
from typing import TypedDict

POLICY_VERSION = "frictionmap-difficulty-display-v1.0"
SCALE_MIN, SCALE_MAX = 1.0, 7.0
LOW_END, HIGH_START = 3.5, 4.5


class Interpretation(TypedDict):
    raw_prediction: float
    bounded_score: float
    display_score: str
    difficulty_level: str
    was_bounded: bool
    scale_min: float
    scale_max: float
    thresholds: dict[str, float]
    policy_version: str
    interpretation_note: str


def interpret_score(raw_prediction: Real) -> Interpretation:
    """Interpret a finite real scalar; preserve raw output for scientific use.

    A display immediately below a category boundary uses '<3.50' or '<4.50'
    if normal two-decimal rounding would make the category appear wrong.
    """
    if isinstance(raw_prediction, bool) or not isinstance(raw_prediction, Real):
        raise ValueError("Prediction must be a finite real numeric scalar, not a boolean or other type")
    try:
        raw = float(raw_prediction)
    except (OverflowError, ValueError) as exc:
        raise ValueError("Prediction must be a finite real numeric scalar") from exc
    if not math.isfinite(raw):
        raise ValueError("Prediction must be finite; NaN and infinity are invalid")

    level = "Low" if raw < LOW_END else "Moderate" if raw < HIGH_START else "High"
    bounded = min(SCALE_MAX, max(SCALE_MIN, raw))
    display = f"{bounded:.2f}"
    borderline = False
    if level == "Low" and float(display) >= LOW_END:
        display, borderline = "<3.50", True
    elif level == "Moderate" and float(display) >= HIGH_START:
        display, borderline = "<4.50", True

    note = ("Experimental estimate, not a probability or observed rating. Project-defined "
            "levels are not scientifically validated; a low estimate does not rule out difficulty.")
    if raw != bounded:
        note += " Display score was bounded to the 1–7 rating scale; raw prediction is unchanged."
    if borderline:
        note += " The estimate is immediately below a level boundary; threshold notation avoids misleading rounding."
    return {
        "raw_prediction": int(raw_prediction) if isinstance(raw_prediction, Integral) else raw,
        "bounded_score": bounded, "display_score": display,
        "difficulty_level": level, "was_bounded": raw != bounded,
        "scale_min": SCALE_MIN, "scale_max": SCALE_MAX,
        "thresholds": {"moderate_inclusive": LOW_END, "high_inclusive": HIGH_START},
        "policy_version": POLICY_VERSION, "interpretation_note": note,
    }


def interpret_features(features: dict) -> Interpretation:
    """Reuse Step 11 validation, provenance checks and trusted model inference.

    Keys must appear in the Step 11 feature order. No datasets are parsed and
    no model is fitted; Step 11's lock hashes protected files for integrity.
    """
    from scripts.regression_final import infer_json

    if not isinstance(features, dict):
        raise ValueError("Features must be an ordered dictionary of the three approved features")
    try:
        encoded = json.dumps(features, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise ValueError("Feature values must be finite JSON numbers") from exc
    return interpret_score(infer_json(encoded))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    score = commands.add_parser("score", help="Interpret a raw numerical score without loading a model")
    score.add_argument("--score", type=float, required=True)
    predict = commands.add_parser("predict", help="Run the trusted local Step 11 model and interpret its result")
    predict.add_argument("--duration-ms", type=float, required=True)
    predict.add_argument("--click-count", type=float, required=True)
    predict.add_argument("--keypress-count", type=float, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "score":
            result = interpret_score(args.score)
        else:
            result = interpret_features({"duration_ms": args.duration_ms, "click_count": args.click_count,
                                         "keypress_count": args.keypress_count})
        print(json.dumps(result, ensure_ascii=True, allow_nan=False, indent=2))
    except (ValueError, TypeError, OSError, KeyError) as exc:
        print(f"Step 12: FAIL: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
