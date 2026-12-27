import pandas as pd
import pytest

from app.services.prediction_service import ANOMALY_FEATURES, prediction_service
from scripts.train_anomaly_models import (
    COMPLETENESS_COLUMNS,
    FEATURE_COLUMNS,
    build_features,
    eligible_feature_rows,
    train_models,
)


def _rainfall_frame() -> pd.DataFrame:
    rows = []
    for region in ("A", "B"):
        for day in pd.date_range("2023-01-01", periods=45):
            rows.append({"region_id": region, "observation_date": day, "rainfall_mm": 2.0})
    return pd.DataFrame(rows)


def test_feature_order_and_six_feature_contract_preserved():
    expected = [
        "rainfall_mm",
        "rainfall_7d_mm",
        "rainfall_14d_mm",
        "rainfall_30d_mm",
        "consecutive_dry_days",
        "annual_rainfall_anomaly_mm",
    ]
    assert FEATURE_COLUMNS == expected
    assert ANOMALY_FEATURES == expected


def test_first_observation_per_district_has_nan_baseline_and_complete_rolling_flags():
    result = build_features(_rainfall_frame())

    assert len(result) == 90
    assert list(result[FEATURE_COLUMNS].columns) == FEATURE_COLUMNS
    for col in COMPLETENESS_COLUMNS:
        assert col in result.columns
        assert result[col].dtype == bool

    for region in ("A", "B"):
        region_rows = result[result["region_id"] == region].reset_index(drop=True)
        # First observation has NaN baseline-derived anomaly (not silently filled with 0.0)
        assert pd.isna(region_rows.loc[0, "annual_rainfall_anomaly_mm"])
        # Subsequent constant-2.0 observations match prior expanding mean -> 0.0
        assert region_rows.loc[1:, "annual_rainfall_anomaly_mm"].eq(0.0).all()

        # Rolling completeness thresholds at days 7, 14, and 30 (0-indexed: 6, 13, 29)
        assert not region_rows.loc[:5, "has_complete_7d_window"].any()
        assert region_rows.loc[6:, "has_complete_7d_window"].all()

        assert not region_rows.loc[:12, "has_complete_14d_window"].any()
        assert region_rows.loc[13:, "has_complete_14d_window"].all()

        assert not region_rows.loc[:28, "has_complete_30d_window"].any()
        assert region_rows.loc[29:, "has_complete_30d_window"].all()


def test_completeness_indicators_reset_across_date_gaps():
    dates = list(pd.date_range("2026-09-01", periods=8)) + list(pd.date_range("2026-09-10", periods=7))
    frame = pd.DataFrame(
        {"region_id": "Pune", "observation_date": dates, "rainfall_mm": [5.0] * len(dates)}
    )
    result = build_features(frame)
    # Day 8 (index 7) completes a 7d window; Sep 10 (index 8) has a 1-day gap so streak resets
    assert bool(result.loc[7, "has_complete_7d_window"]) is True
    assert bool(result.loc[8, "has_complete_7d_window"]) is False
    assert bool(result.loc[13, "has_complete_7d_window"]) is False
    assert bool(result.loc[14, "has_complete_7d_window"]) is True


def test_expanding_baseline_excludes_current_and_future_and_isolates_districts():
    base = pd.DataFrame(
        [
            {"region_id": "Pune", "observation_date": "2026-09-17", "rainfall_mm": 10.0},
            {"region_id": "Pune", "observation_date": "2026-09-18", "rainfall_mm": 20.0},
            {"region_id": "Pune", "observation_date": "2026-09-19", "rainfall_mm": 0.0},
            {"region_id": "Nagpur", "observation_date": "2026-09-17", "rainfall_mm": 100.0},
            {"region_id": "Nagpur", "observation_date": "2026-09-18", "rainfall_mm": 100.0},
        ]
    )
    mutated_future = base.copy()
    mutated_future.loc[mutated_future["observation_date"] == "2026-09-19", "rainfall_mm"] = 500.0

    feat_base = build_features(base)
    feat_mut = build_features(mutated_future)

    pune_base = feat_base[feat_base["region_id"] == "Pune"].reset_index(drop=True)
    pune_mut = feat_mut[feat_mut["region_id"] == "Pune"].reset_index(drop=True)

    # Day 1 is NaN; Day 2 = 20 - 10 = 10.0 (not affected by Nagpur=100 or Pune Day 3=500)
    assert pd.isna(pune_base.loc[0, "annual_rainfall_anomaly_mm"])
    assert pune_base.loc[1, "annual_rainfall_anomaly_mm"] == pytest.approx(10.0)
    assert pune_mut.loc[1, "annual_rainfall_anomaly_mm"] == pytest.approx(10.0)
    # Day 3 base = 0 - mean(10, 20) = -15.0
    assert pune_base.loc[2, "annual_rainfall_anomaly_mm"] == pytest.approx(-15.0)


def test_missing_values_handled_consistently_in_training_and_inference():
    feat = build_features(_rainfall_frame())
    eligible = eligible_feature_rows(feat)
    # 90 total rows - 2 Day-1 NaN rows = 88 eligible rows
    assert len(eligible) == 88

    # Inference rejects missing/NaN baseline consistently instead of coercing to 0.0
    res = prediction_service.detect_anomalies(
        custom_features={
            "rainfall_mm": 10.0,
            "rainfall_7d_mm": 10.0,
            "rainfall_14d_mm": 10.0,
            "rainfall_30d_mm": 10.0,
            "consecutive_dry_days": 0.0,
            "annual_rainfall_anomaly_mm": None,  # type: ignore[dict-item]
        }
    )
    assert res["status"] == "insufficient_history"


def test_train_models_writes_both_artifacts_and_scores(tmp_path):
    source = tmp_path / "rainfall.csv"
    _rainfall_frame().to_csv(source, index=False)

    metadata = train_models(source, tmp_path / "models")

    assert metadata["rows_total_after_feature_build"] == 90
    assert metadata["rows_excluded_missing_baseline"] == 2
    assert metadata["rows_used"] == 88
    assert metadata["feature_columns"] == FEATURE_COLUMNS
    assert (tmp_path / "models" / "isolation_forest.joblib").is_file()
    assert (tmp_path / "models" / "autoencoder.joblib").is_file()
    assert len(pd.read_csv(tmp_path / "models" / "training_scores.csv")) == 88
