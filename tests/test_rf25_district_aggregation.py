"""Tests for area-weighted RF25 grid-to-district aggregation pipeline."""
from __future__ import annotations

import gzip
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from backend.scripts.aggregate_rf25_districts import (
    GEOJSON_DISTRICT_MAP,
    OUTPUT_COLUMNS,
    aggregate_rf25_to_districts,
    classify_spatial_quality,
    compute_district_weights,
    geometry_area_km2,
    geometry_box_intersection_km2,
    map_geojson_district,
    reconstruct_cell_bounds,
)


def _square_geom(xmin: float, xmax: float, ymin: float, ymax: float) -> dict:
    return {
        "type": "Polygon",
        "coordinates": [[[xmin, ymin], [xmax, ymin], [xmax, ymax], [xmin, ymax], [xmin, ymin]]],
    }


def test_reconstruct_cell_bounds():
    assert reconstruct_cell_bounds(19.0, 73.0) == (72.875, 73.125, 18.875, 19.125)


def test_polygon_intersection_and_albers_area():
    # Full 0.25 x 0.25 cell around (19.0, 73.0)
    full_cell = _square_geom(72.875, 73.125, 18.875, 19.125)
    full_area = geometry_area_km2(full_cell)
    assert 720.0 < full_area < 740.0

    # Half-cell clip on longitude [73.0, 73.125]
    half_inter = geometry_box_intersection_km2(full_cell, 73.0, 73.125, 18.875, 19.125)
    assert half_inter == pytest.approx(full_area * 0.5, rel=1e-4)


def test_district_alias_mapping_and_mumbai_city():
    assert len(GEOJSON_DISTRICT_MAP) == 36
    assert len(set(GEOJSON_DISTRICT_MAP.values())) == 36
    assert map_geojson_district("Ahmadnagar") == "Ahmednagar"
    assert map_geojson_district("Amravati") == "Amaravati"
    assert map_geojson_district("Aurangabad") == "Chhatrapati Sambhajinagar"
    assert map_geojson_district("Bid") == "Beed"
    assert map_geojson_district("Buldana") == "Buldhana"
    assert map_geojson_district("Mumbai") == "Mumbai City"
    assert map_geojson_district("Mumbai Suburban") == "Mumbai Suburban"
    assert map_geojson_district("Osmanabad") == "Dharashiv"
    assert map_geojson_district("Raigarh") == "Raigad"
    with pytest.raises(ValueError):
        map_geojson_district("UnknownDistrict")


def test_spatial_quality_classification():
    assert classify_spatial_quality(95.0) == ("full", "area_weighted_intersection")
    assert classify_spatial_quality(87.78) == ("high_partial", "area_weighted_intersection")
    assert classify_spatial_quality(58.22) == ("border_partial", "area_weighted_intersection")
    assert classify_spatial_quality(19.01) == ("coastal_grid_proxy", "area_weighted_coastal_proxy")


def test_area_weighted_rainfall_partial_coverage_and_missing_data(tmp_path: Path):
    # Synthetic district covering 75% in cell A (0.25x0.25) and 25% in cell B,
    # plus uncovered area outside both cells (0.125 deg) to verify uncovered area != 0.
    # District: lon [73.0, 73.375], lat [18.875, 19.125]
    # Cell A center (19.0, 73.0): box [72.875, 73.125] -> overlap lon [73.0, 73.125] (width 0.125)
    # Cell B center (19.0, 73.25): box [73.125, 73.375] -> overlap lon [73.125, 73.375] (width 0.25)
    # Uncovered: none here; add extra uncovered wing [73.375, 73.5] so coverage ~ 75%
    geojson = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {"dtname": "Pune"},
                "geometry": _square_geom(73.0, 73.5, 18.875, 19.125),
            }
        ]
        + [
            {
                "type": "Feature",
                "properties": {"dtname": dt},
                "geometry": _square_geom(73.0, 73.25, 18.875, 19.125),
            }
            for dt in GEOJSON_DISTRICT_MAP
            if dt != "Pune"
        ],
    }
    boundary_path = tmp_path / "districts.geojson"
    boundary_path.write_text(json.dumps(geojson), encoding="utf-8")

    grid_df = pd.DataFrame(
        [
            # Day 1: Cell A = 10 mm (weight 1/3), Cell B = 40 mm (weight 2/3) -> 30 mm (NOT 22.5 with 0 for uncovered)
            {"observation_date": "2024-01-01", "latitude": 19.0, "longitude": 73.0, "rainfall_mm": 10.0},
            {"observation_date": "2024-01-01", "latitude": 19.0, "longitude": 73.25, "rainfall_mm": 40.0},
            # Day 2: Cell A missing (NaN), Cell B = 12 mm -> 12 mm (missing cell excluded from denominator)
            {"observation_date": "2024-01-02", "latitude": 19.0, "longitude": 73.0, "rainfall_mm": np.nan},
            {"observation_date": "2024-01-02", "latitude": 19.0, "longitude": 73.25, "rainfall_mm": 12.0},
            # Day 3: Both missing -> NaN (never 0)
            {"observation_date": "2024-01-03", "latitude": 19.0, "longitude": 73.0, "rainfall_mm": np.nan},
            {"observation_date": "2024-01-03", "latitude": 19.0, "longitude": 73.25, "rainfall_mm": np.nan},
        ]
    )
    grid_path = tmp_path / "grid.csv.gz"
    with gzip.open(grid_path, "wt", encoding="utf-8") as f:
        grid_df.to_csv(f, index=False)

    out_path = tmp_path / "out.csv.gz"
    res1 = aggregate_rf25_to_districts(grid_path, boundary_path, out_path)
    out_df = pd.read_csv(out_path)
    assert tuple(out_df.columns) == OUTPUT_COLUMNS

    pune = out_df[out_df["district"] == "Pune"].sort_values("date").reset_index(drop=True)
    assert pune.loc[0, "rainfall_mm"] == pytest.approx(30.0, abs=0.05)
    assert pune.loc[1, "rainfall_mm"] == pytest.approx(12.0, abs=1e-5)
    assert pd.isna(pune.loc[2, "rainfall_mm"])
    assert pune.loc[0, "spatial_coverage_pct"] == pytest.approx(75.0, abs=0.2)
    assert pune.loc[0, "spatial_quality_flag"] == "border_partial"

    # Deterministic re-run produces identical SHA256
    out_path2 = tmp_path / "out2.csv.gz"
    res2 = aggregate_rf25_to_districts(grid_path, boundary_path, out_path2)
    assert res1["output_sha256"] == res2["output_sha256"]


def test_real_generated_output_and_manifest_if_present():
    out_path = Path("data/drought/processed/maharashtra_rf25_district_daily.csv.gz")
    manifest_path = Path("data/drought/processed/maharashtra_rf25_district_daily.csv.gz.manifest.json")
    if not out_path.is_file() or not manifest_path.is_file():
        pytest.skip("Generated district daily dataset not present")

    df = pd.read_csv(out_path)
    assert tuple(df.columns) == OUTPUT_COLUMNS
    assert len(df) == 39456
    assert df["district"].nunique() == 36
    assert (df.groupby("district")["date"].nunique() == 1096).all()
    assert df.duplicated(subset=["date", "district"]).sum() == 0
    assert df["rainfall_mm"].isna().sum() == 0
    assert (df["rainfall_mm"] >= 0).all()

    mumbai_city = df[df["district"] == "Mumbai City"].iloc[0]
    assert mumbai_city["spatial_coverage_pct"] == pytest.approx(19.01, abs=0.01)
    assert mumbai_city["spatial_quality_flag"] == "coastal_grid_proxy"
    assert mumbai_city["aggregation_method"] == "area_weighted_coastal_proxy"

    mumbai_sub = df[df["district"] == "Mumbai Suburban"].iloc[0]
    assert mumbai_sub["spatial_coverage_pct"] == pytest.approx(58.22, abs=0.01)
    assert mumbai_sub["spatial_quality_flag"] == "border_partial"

    nandurbar = df[df["district"] == "Nandurbar"].iloc[0]
    assert nandurbar["spatial_coverage_pct"] == pytest.approx(68.26, abs=0.01)
    assert nandurbar["spatial_quality_flag"] == "border_partial"

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["district_count"] == 36
    assert manifest["output_row_count"] == 39456
    assert "unverified" in manifest["district_boundary_provenance_status"].lower()

