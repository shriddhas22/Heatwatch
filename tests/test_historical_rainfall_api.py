"""Tests for Historical IMD RF25 Rainfall Analytics service and API endpoints."""
from __future__ import annotations

import gzip
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.drought.historical_rainfall import (
    HistoricalRainfallDataError,
    HistoricalRainfallInputError,
    HistoricalRainfallNotFoundError,
    HistoricalRainfallService,
    HistoricalRainfallUnavailableError,
)

client = TestClient(app)


def _write_synthetic_dataset(
    tmp_path: Path,
    rows: list[dict],
    *,
    write_manifest: bool = True,
) -> tuple[Path, Path]:
    ds_path = tmp_path / "rf25_district.csv.gz"
    df = pd.DataFrame(rows)
    with gzip.open(ds_path, "wt", encoding="utf-8") as handle:
        df.to_csv(handle, index=False)

    manifest_path = Path(str(ds_path) + ".manifest.json")
    if write_manifest:
        manifest = {
            "processing_version": "imd-rf25-district-area-v1",
            "date_coverage": {"start": "2023-01-01", "end": "2024-12-31", "days": len(df["date"].unique())},
            "crs_definition": "WGS 84 Albers Equal-Area Conic",
            "district_boundary_provenance_status": "unverified_external_source_and_license",
        }
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    return ds_path, manifest_path


def _hand_calculated_rows() -> list[dict]:
    # Pune: 2023 has 0.0 mm across 4 days (testing zero-previous-year YoY!),
    # 2024 has 1.0 (dry), 2.5 (neither wet nor dry), 3.0 (wet), 64.5 (heavy), 115.6 (very heavy), NaN (missing)
    # Total 2024 = 186.6 mm across 5 valid observations (mean = 37.32 mm), missing = 1
    pune_meta = {
        "grid_cells_intersected": 38,
        "spatial_coverage_pct": 100.0,
        "aggregation_method": "area_weighted_intersection",
        "spatial_quality_flag": "full",
    }
    mumbai_meta = {
        "grid_cells_intersected": 1,
        "spatial_coverage_pct": 19.01,
        "aggregation_method": "area_weighted_coastal_proxy",
        "spatial_quality_flag": "coastal_grid_proxy",
    }
    rows = [
        {"date": "2023-01-10", "district": "Pune", "rainfall_mm": 0.0, **pune_meta},
        {"date": "2023-06-15", "district": "Pune", "rainfall_mm": 0.0, **pune_meta},
        {"date": "2024-01-15", "district": "Pune", "rainfall_mm": 1.0, **pune_meta},
        {"date": "2024-03-10", "district": "Pune", "rainfall_mm": 2.5, **pune_meta},
        {"date": "2024-06-10", "district": "Pune", "rainfall_mm": 3.0, **pune_meta},
        {"date": "2024-07-20", "district": "Pune", "rainfall_mm": 64.5, **pune_meta},
        {"date": "2024-10-05", "district": "Pune", "rainfall_mm": 115.6, **pune_meta},
        {"date": "2024-10-06", "district": "Pune", "rainfall_mm": np.nan, **pune_meta},
        {"date": "2024-07-20", "district": "Mumbai City", "rainfall_mm": 100.0, **mumbai_meta},
    ]
    return rows


def test_service_missing_and_corrupted_datasets(tmp_path: Path):
    missing_svc = HistoricalRainfallService(tmp_path / "does_not_exist.csv.gz")
    with pytest.raises(HistoricalRainfallUnavailableError):
        missing_svc.list_districts()

    bad_file = tmp_path / "corrupt.csv.gz"
    bad_file.write_bytes(b"not-gzip-data")
    with pytest.raises(HistoricalRainfallUnavailableError):
        HistoricalRainfallService(bad_file).list_districts()

    # Missing required columns
    ds_path, _ = _write_synthetic_dataset(tmp_path, [{"date": "2024-01-01", "district": "Pune"}])
    with pytest.raises(HistoricalRainfallDataError):
        HistoricalRainfallService(ds_path).list_districts()

    # Invalid dates
    rows = _hand_calculated_rows()
    rows[0]["date"] = "not-a-date"
    ds_bad_date, _ = _write_synthetic_dataset(tmp_path / "d1" if False else tmp_path, rows)
    with pytest.raises(HistoricalRainfallDataError):
        HistoricalRainfallService(ds_bad_date).list_districts()

    # Duplicate (date, district)
    dup_rows = _hand_calculated_rows()
    dup_rows.append(dict(dup_rows[0]))
    ds_dup, _ = _write_synthetic_dataset(tmp_path, dup_rows)
    with pytest.raises(HistoricalRainfallDataError):
        HistoricalRainfallService(ds_dup).list_districts()

    # Negative rainfall
    neg_rows = _hand_calculated_rows()
    neg_rows[0]["rainfall_mm"] = -1.0
    ds_neg, _ = _write_synthetic_dataset(tmp_path, neg_rows)
    with pytest.raises(HistoricalRainfallDataError):
        HistoricalRainfallService(ds_neg).list_districts()


def test_service_hand_calculated_analytics_and_missing_handling(tmp_path: Path):
    ds_path, manifest_path = _write_synthetic_dataset(tmp_path, _hand_calculated_rows())
    svc = HistoricalRainfallService(ds_path, manifest_path)

    # Summary for Pune 2024: 5 valid obs, 1 missing (not treated as zero!)
    summary = svc.get_summary("Pune", start_date=pd.Timestamp("2024-01-01").date(), end_date=pd.Timestamp("2024-12-31").date())
    assert summary["observation_count"] == 5
    assert summary["missing_count"] == 1
    assert summary["total_rainfall_mm"] == pytest.approx(186.6, abs=1e-3)
    assert summary["mean_daily_rainfall_mm"] == pytest.approx(37.32, abs=1e-3)
    assert summary["min_daily_rainfall_mm"] == pytest.approx(1.0, abs=1e-3)
    assert summary["max_daily_rainfall_mm"] == pytest.approx(115.6, abs=1e-3)
    assert summary["dry_days"] == 1  # 1.0 <= 1.0 (2.5 is not <= 1.0 and not > 2.5)
    assert summary["wet_days"] == 3  # 3.0, 64.5, 115.6 > 2.5
    assert summary["heavy_rainfall_days"] == 2  # 64.5, 115.6 >= 64.5
    assert summary["very_heavy_rainfall_days"] == 1  # 115.6 >= 115.6

    # Daily preserves NaN as None
    daily = svc.get_daily("Pune", start_date=pd.Timestamp("2024-10-05").date(), end_date=pd.Timestamp("2024-10-06").date())
    assert daily["observation_count"] == 1
    assert daily["missing_count"] == 1
    assert daily["observations"][0]["rainfall_mm"] == pytest.approx(115.6)
    assert daily["observations"][1]["rainfall_mm"] is None

    # Monthly chronological order
    monthly = svc.get_monthly("Pune")
    assert [m["year_month"] for m in monthly["months"]] == [
        "2023-01", "2023-06", "2024-01", "2024-03", "2024-06", "2024-07", "2024-10"
    ]
    oct_m = monthly["months"][-1]
    assert oct_m["observation_count"] == 1
    assert oct_m["missing_count"] == 1
    assert oct_m["total_rainfall_mm"] == pytest.approx(115.6)

    # Seasonal IMD boundaries
    seasonal = svc.get_seasonal("Pune", start_date=pd.Timestamp("2024-01-01").date(), end_date=pd.Timestamp("2024-12-31").date())
    assert [(s["season"], s["months"]) for s in seasonal["seasons"]] == [
        ("Winter", "January-February"),
        ("Pre-Monsoon", "March-May"),
        ("Southwest Monsoon", "June-September"),
        ("Post-Monsoon", "October-December"),
    ]
    sw = seasonal["seasons"][2]
    assert sw["total_rainfall_mm"] == pytest.approx(67.5)
    assert sw["wet_days"] == 2
    assert sw["heavy_rainfall_days"] == 1

    # Annual YoY with 0.0 previous year -> yoy_pct_change is None
    annual = svc.get_annual("Pune")
    assert annual["years"][0]["year"] == 2023
    assert annual["years"][0]["yoy_absolute_change_mm"] is None
    assert annual["years"][0]["yoy_pct_change"] is None
    assert annual["years"][1]["year"] == 2024
    assert annual["years"][1]["yoy_absolute_change_mm"] == pytest.approx(186.6)
    assert annual["years"][1]["yoy_pct_change"] is None
    assert "0.0 mm" in annual["years"][1]["yoy_note"]

    # Comparison + Mumbai City coastal proxy metadata
    comp = svc.compare_districts(["Pune", "Mumbai City"], start_date=pd.Timestamp("2024-07-20").date(), end_date=pd.Timestamp("2024-07-20").date())
    assert comp["district_count"] == 2
    mc = next(item for item in comp["districts"] if item["district"] == "Mumbai City")
    assert mc["spatial_coverage_pct"] == pytest.approx(19.01)
    assert mc["spatial_quality_flag"] == "coastal_grid_proxy"
    assert "coastal-grid proxy" in mc["spatial_note"].lower()

    # Input validation errors
    with pytest.raises(HistoricalRainfallInputError):
        svc.get_summary("Pune", start_date=pd.Timestamp("2024-05-01").date(), end_date=pd.Timestamp("2024-01-01").date())
    with pytest.raises(HistoricalRainfallInputError):
        svc.get_summary("Mumbai")  # ambiguous
    with pytest.raises(HistoricalRainfallNotFoundError):
        svc.get_summary("Atlantis")


def test_api_endpoints_against_real_rf25_dataset():
    r_list = client.get("/api/rainfall/historical/districts")
    assert r_list.status_code == 200
    d_list = r_list.json()
    assert d_list["count"] == 36
    assert d_list["source"]["date_start"] == "2023-01-01"
    assert d_list["source"]["date_end"] == "2025-12-31"
    assert d_list["source"]["total_days"] == 1096

    # Alias resolution: Aurangabad -> Chhatrapati Sambhajinagar
    r_sum = client.get("/api/rainfall/historical/summary?district=Aurangabad&start_date=2024-06-01&end_date=2024-09-30")
    assert r_sum.status_code == 200
    s_data = r_sum.json()
    assert s_data["district"] == "Chhatrapati Sambhajinagar"
    assert s_data["observation_count"] == 122
    assert s_data["spatial_quality"]["spatial_quality_flag"] == "full"

    # Daily, monthly, seasonal, annual
    r_daily = client.get("/api/rainfall/historical/daily?district=Mumbai%20City&start_date=2025-08-20&end_date=2025-08-20")
    assert r_daily.status_code == 200
    daily_json = r_daily.json()
    assert daily_json["spatial_quality"]["spatial_quality_flag"] == "coastal_grid_proxy"
    assert daily_json["spatial_quality"]["spatial_coverage_pct"] == pytest.approx(19.01, abs=0.01)
    assert daily_json["observations"][0]["rainfall_mm"] == pytest.approx(232.3034, abs=1e-3)

    r_monthly = client.get("/api/rainfall/historical/monthly?district=Pune")
    assert r_monthly.status_code == 200
    assert len(r_monthly.json()["months"]) == 36

    r_seasonal = client.get("/api/rainfall/historical/seasonal?district=Ratnagiri")
    assert r_seasonal.status_code == 200
    assert len(r_seasonal.json()["seasons"]) == 12

    r_annual = client.get("/api/rainfall/historical/annual?district=Nandurbar")
    assert r_annual.status_code == 200
    ann_json = r_annual.json()
    assert len(ann_json["years"]) == 3
    assert ann_json["years"][0]["yoy_absolute_change_mm"] is None
    assert ann_json["years"][1]["yoy_pct_change"] is not None
    assert ann_json["spatial_quality"]["spatial_quality_flag"] == "border_partial"

    # Compare endpoint
    r_comp = client.get("/api/rainfall/historical/compare?districts=Pune,Mumbai%20City,Nandurbar&start_date=2023-06-01&end_date=2023-09-30")
    assert r_comp.status_code == 200
    comp_json = r_comp.json()
    assert comp_json["district_count"] == 3
    assert comp_json["date_start"] == "2023-06-01"
    assert comp_json["date_end"] == "2023-09-30"

    # Error status codes
    assert client.get("/api/rainfall/historical/summary?district=Mumbai").status_code == 400
    assert client.get("/api/rainfall/historical/summary?district=Pune&start_date=2025-05-01&end_date=2025-01-01").status_code == 400
    assert client.get("/api/rainfall/historical/summary?district=UnknownCity").status_code == 404
    assert client.get("/api/rainfall/historical/summary?district=Pune&start_date=2020-01-01&end_date=2020-01-31").status_code == 404
    assert client.get("/api/rainfall/historical/summary?district=Pune&start_date=invalid-date").status_code == 422

