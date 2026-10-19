import pandas as pd

from scripts.train_anomaly_models import FEATURE_COLUMNS, build_features, train_models


def _rainfall_frame() -> pd.DataFrame:
    rows = []
    for region in ("A", "B"):
        for day in pd.date_range("2023-01-01", periods=45):
            rows.append({"region_id": region, "observation_date": day, "rainfall_mm": 2.0})
    return pd.DataFrame(rows)


def test_build_features_uses_complete_rolling_windows_and_expected_columns():
    result = build_features(_rainfall_frame())

    assert list(result[FEATURE_COLUMNS].columns) == FEATURE_COLUMNS
    assert len(result) == 32
    assert result["consecutive_dry_days"].max() == 0
    assert result["annual_rainfall_anomaly_mm"].eq(0).all()


def test_train_models_writes_both_artifacts_and_scores(tmp_path):
    source = tmp_path / "rainfall.csv"
    _rainfall_frame().to_csv(source, index=False)

    metadata = train_models(source, tmp_path / "models")

    assert metadata["rows_used"] == 32
    assert (tmp_path / "models" / "isolation_forest.joblib").is_file()
    assert (tmp_path / "models" / "autoencoder.joblib").is_file()
    assert len(pd.read_csv(tmp_path / "models" / "training_scores.csv")) == 32