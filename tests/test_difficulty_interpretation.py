"""Step 12 tests use hypothetical scores and features, never held-out outcomes."""
import json
import math

import numpy as np
import pytest

from scripts import difficulty_interpretation as interpretation


@pytest.mark.parametrize(("score", "level", "display"), [
    (1.0, "Low", "1.00"), (2.0, "Low", "2.00"), (3.49, "Low", "3.49"),
    (math.nextafter(3.5, -math.inf), "Low", "<3.50"),
    (3.5, "Moderate", "3.50"), (math.nextafter(3.5, math.inf), "Moderate", "3.50"),
    (4.0, "Moderate", "4.00"), (4.49, "Moderate", "4.49"),
    (math.nextafter(4.5, -math.inf), "Moderate", "<4.50"),
    (4.5, "High", "4.50"), (math.nextafter(4.5, math.inf), "High", "4.50"),
    (5.0, "High", "5.00"), (7.0, "High", "7.00"),
    (0.8, "Low", "1.00"), (7.4, "High", "7.00"),
])
def test_classification_and_display(score, level, display):
    result = interpretation.interpret_score(score)
    assert result["difficulty_level"] == level
    assert result["display_score"] == display
    assert result["raw_prediction"] == score
    assert result["was_bounded"] == (score < 1 or score > 7)


@pytest.mark.parametrize(("score", "expected"), [(3.499, "<3.50"), (4.499, "<4.50"),
                                                 (3.495, "<3.50"), (4.495, "<4.50")])
def test_no_misleading_rounding(score, expected):
    result = interpretation.interpret_score(score)
    assert result["display_score"] == expected
    assert "boundary" in result["interpretation_note"]


@pytest.mark.parametrize("score", [float("nan"), float("inf"), -float("inf"), None,
                                  "3.5", True, False, [], {}, np.array([3.5]), np.bool_(True), 10**400])
def test_invalid_scores_rejected(score):
    with pytest.raises(ValueError, match="finite real|finite;"):
        interpretation.interpret_score(score)


def test_result_contract_precision_determinism_and_json():
    score = 3.8123456789012345
    result = interpretation.interpret_score(score)
    assert result == interpretation.interpret_score(score)
    assert set(result) == {"raw_prediction", "bounded_score", "display_score", "difficulty_level", "was_bounded",
                           "scale_min", "scale_max", "thresholds", "policy_version", "interpretation_note"}
    assert result["raw_prediction"] == score
    assert result["display_score"] == "3.81"
    assert result["thresholds"] == {"moderate_inclusive": 3.5, "high_inclusive": 4.5}
    assert result["policy_version"] == "frictionmap-difficulty-display-v1.0"
    assert json.loads(json.dumps(result, allow_nan=False)) == result


def test_large_integer_input_is_preserved_without_float_precision_loss():
    score = 9007199254740993
    result = interpretation.interpret_score(score)
    assert result["raw_prediction"] == score
    assert result["was_bounded"] and result["difficulty_level"] == "High"
    assert json.loads(json.dumps(result))["raw_prediction"] == score


@pytest.mark.parametrize(("score", "bounded", "level"), [(0.8, 1.0, "Low"), (7.4, 7.0, "High")])
def test_out_of_range_preserved_and_explained(score, bounded, level):
    result = interpretation.interpret_score(score)
    assert result["raw_prediction"] == score and result["bounded_score"] == bounded
    assert result["difficulty_level"] == level and result["was_bounded"] is True
    assert "bounded" in result["interpretation_note"]


def test_pure_interpretation_does_not_load_model(monkeypatch):
    from scripts import regression_final
    monkeypatch.setattr(regression_final, "load_trusted_model", lambda: pytest.fail("unexpected model load"))
    assert interpretation.interpret_score(4)["difficulty_level"] == "Moderate"


def test_mocked_model_inference_reuses_existing_validation_without_fit(monkeypatch):
    from scripts import regression_final

    class Stub:
        def predict(self, frame):
            assert list(frame.columns) == ["duration_ms", "click_count", "keypress_count"]
            return np.array([3.4999999999999996])
        def fit(self, *args, **kwargs):
            pytest.fail("fit must not be called")

    monkeypatch.setattr(regression_final, "load_trusted_model", lambda: Stub())
    features = {"duration_ms": 60000, "click_count": 10, "keypress_count": 4}
    result = interpretation.interpret_features(features)
    assert result["raw_prediction"] == 3.4999999999999996
    assert result["display_score"] == "<3.50" and result["difficulty_level"] == "Low"
    assert result == interpretation.interpret_features(features)


@pytest.mark.parametrize("features", [
    {"duration_ms": 1, "click_count": 0},
    {"duration_ms": 1, "click_count": 0, "keypress_count": 0, "other": 1},
    {"click_count": 0, "duration_ms": 1, "keypress_count": 0},
    {"duration_ms": 1, "click_count": -1, "keypress_count": 0},
    {"duration_ms": 1, "click_count": 0.5, "keypress_count": 0},
    {"duration_ms": 0, "click_count": 0, "keypress_count": 0},
    {"duration_ms": 1, "click_count": True, "keypress_count": 0},
    {"duration_ms": float("nan"), "click_count": 0, "keypress_count": 0},
    {"duration_ms": 1, "click_count": "1", "keypress_count": 0},
    [1, 2, 3],
])
def test_invalid_features_are_rejected(features, monkeypatch):
    from scripts import regression_final

    class Stub:
        def predict(self, frame): return np.array([2.0])
    monkeypatch.setattr(regression_final, "load_trusted_model", lambda: Stub())
    with pytest.raises(ValueError):
        interpretation.interpret_features(features)


def test_local_saved_model_matches_step11_and_no_fitting(monkeypatch):
    from sklearn.pipeline import Pipeline
    from scripts import regression_final
    if not regression_final.MODEL.exists() or not regression_final.MANIFEST.exists():
        pytest.skip("The trusted local Step 11 artifact and manifest are not distributed in Git")
    monkeypatch.setattr(Pipeline, "fit", lambda *args, **kwargs: pytest.fail("model fitting is forbidden"))
    features = {"duration_ms": 60000, "click_count": 10, "keypress_count": 4}
    original = regression_final.infer_json(json.dumps(features))
    result = interpretation.interpret_features(features)
    assert result["raw_prediction"] == original
    assert math.isfinite(original)
    assert result == interpretation.interpret_features(features)


def test_local_model_manifest_hash_is_enforced(monkeypatch, tmp_path):
    from scripts import regression_final
    if not regression_final.MODEL.exists() or not regression_final.MANIFEST.exists():
        pytest.skip("The trusted local Step 11 artifact and manifest are not distributed in Git")
    manifest = json.loads(regression_final.MANIFEST.read_text(encoding="utf8"))
    manifest["artifact_sha256"] = "0" * 64
    altered_manifest = tmp_path / "manifest.json"
    altered_manifest.write_text(json.dumps(manifest), encoding="utf8")
    monkeypatch.setattr(regression_final, "MANIFEST", altered_manifest)
    with pytest.raises(ValueError, match="artifact SHA-256 mismatch"):
        interpretation.interpret_features({"duration_ms": 60000, "click_count": 10, "keypress_count": 4})
