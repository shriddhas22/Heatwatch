import os
import sys
import csv
import gzip
import json
from datetime import date

import numpy as np
import pandas as pd
from fastapi.testclient import TestClient
import pytest
from scipy.io import netcdf_file

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))
from app.main import app
from app.api import drought as drought_api
from app.services.drought.feature_engineering import add_features
from app.services.drought.preprocessing import validate_observations
from app.services.drought.risk_assessment import assess
from scripts.import_imd_rainfall import transform
from scripts.import_imd_gridded_rainfall import import_dataset, load_maharashtra_boundary, load_rainfall_grid


def test_validation_and_feature_engineering():
    frame = validate_observations(pd.DataFrame([{
        "region_id": "Pune",
        "observation_date": "2025-06-01",
        "rainfall_mm": 20,
        "rainfall_normal_mm": 100,
    }]))
    enriched = add_features(frame)
    assert enriched.loc[0, "rainfall_deficit_pct"] == -80
    assert enriched.loc[0, "observation_date"] == date(2025, 6, 1)


def test_invalid_input_is_rejected():
    with pytest.raises(ValueError, match="Missing required columns"):
        validate_observations(pd.DataFrame([{"region_id": "Pune"}]))
    with pytest.raises(ValueError, match="invalid values"):
        validate_observations(pd.DataFrame([{"region_id": "Pune", "observation_date": "not-a-date"}]))


def test_rule_assessment_is_explicit_and_missing_data_is_not_classified():
    empty = assess({"region_id": "Pune", "observation_date": date(2025, 6, 1)})
    assert empty["category"] == "No assessment"
    result = assess({"region_id": "Pune", "observation_date": date(2025, 6, 1), "rainfall_deficit_pct": -60})
    assert result["category"] == "Watch"
    assert result["method"] == "transparent-rule-baseline"


def test_drought_api_empty_state_and_assessment(monkeypatch):
    monkeypatch.setattr(drought_api, "_observations", [])
    client = TestClient(app)
    assert client.get("/api/drought/health").status_code == 200
    overview = client.get("/api/drought/overview").json()
    assert overview == {
        "regions": 0,
        "observations": 0,
        "assessed": 0,
        "category_counts": {},
        "latest_observation_date": None,
        "data_status": "no_verified_observations_loaded",
    }
    assert client.get("/api/drought/regions").json() == {"regions": [], "count": 0}
    assert client.get("/api/drought/regions/Pune").status_code == 404
    assert client.get("/api/drought/sources").json()["datasets"][0]["status"] == "not_loaded"
    response = client.post("/api/drought/assess", json={"region_id": "Pune", "observation_date": "2025-06-01", "rainfall_mm": 20, "rainfall_normal_mm": 100})
    assert response.status_code == 200
    assert response.json()["method"] == "transparent-rule-baseline"
    assert client.post("/api/drought/explain", json={"assessment": response.json(), "question": "Why?"}).json()["sources"] == []


def _write_rf25_file(path, year, *, units="mm", duplicate_date=False, longitude_offset=0.0, invalid_negative=False):
    days = 366 if year == 2024 else 365
    origin = date(1900, 12, 31)
    with netcdf_file(path, mode="w", version=1) as dataset:
        dataset.createDimension("TIME", days)
        dataset.createDimension("LATITUDE", 2)
        dataset.createDimension("LONGITUDE", 2)
        latitude = dataset.createVariable("LATITUDE", "d", ("LATITUDE",))
        latitude.units = b"degrees_north"
        latitude[:] = [15.75, 16.0]
        longitude = dataset.createVariable("LONGITUDE", "d", ("LONGITUDE",))
        longitude.units = b"degrees_east"
        longitude[:] = [72.75 + longitude_offset, 73.0 + longitude_offset]
        time = dataset.createVariable("TIME", "d", ("TIME",))
        time.units = b"days since 1900-12-31 00:00:00"
        time.calendar = b"GREGORIAN"
        start_offset = (date(year, 1, 1) - origin).days
        time_values = np.arange(start_offset, start_offset + days, dtype=np.float64)
        if duplicate_date:
            time_values[1] = time_values[0]
        time[:] = time_values
        rainfall = dataset.createVariable("RAINFALL", "f", ("TIME", "LATITUDE", "LONGITUDE"))
        rainfall.units = units.encode("ascii")
        rainfall._FillValue = np.float32(-999.0)
        rainfall.missing_value = np.float32(-999.0)
        values = np.ones((days, 2, 2), dtype=np.float32)
        values[0, 0, 0] = -999.0
        values[0, 0, 1] = np.nan
        if invalid_negative:
            values[0, 1, 0] = -1.0
        rainfall[:] = values


def _write_test_boundary(path):
    ring = [[72.5, 15.5], [73.25, 15.5], [73.25, 16.25], [72.5, 16.25], [72.5, 15.5]]
    path.write_text(json.dumps({
        "type": "FeatureCollection",
        "features": [{
            "type": "Feature",
            "properties": {"shapeISO": "IN-MH", "shapeType": "ADM1"},
            "geometry": {"type": "MultiPolygon", "coordinates": [[ring]]},
        }],
    }), encoding="utf-8")


def test_rf25_metadata_and_leap_year_coverage(tmp_path):
    source = tmp_path / "RF25_ind2024_rfp25.nc"
    _write_rf25_file(source, 2024)
    grid = load_rainfall_grid(source, 2024)
    assert len(grid.dates) == 366
    assert grid.dates[0] == date(2024, 1, 1)
    assert grid.dates[-1] == date(2024, 12, 31)
    assert grid.metadata["units"] == "mm"
    assert grid.metadata["rainfall_shape"] == [366, 2, 2]
    assert grid.missing_values == [-999.0]


def test_rf25_rejects_wrong_units_negative_values_and_duplicate_dates(tmp_path):
    wrong_units = tmp_path / "wrong-units.nc"
    _write_rf25_file(wrong_units, 2023, units="cm")
    with pytest.raises(ValueError, match="units must be declared as mm"):
        load_rainfall_grid(wrong_units, 2023)

    negative = tmp_path / "negative.nc"
    _write_rf25_file(negative, 2023, invalid_negative=True)
    with pytest.raises(ValueError, match="negative non-missing"):
        load_rainfall_grid(negative, 2023)

    duplicate = tmp_path / "duplicate.nc"
    _write_rf25_file(duplicate, 2023, duplicate_date=True)
    with pytest.raises(ValueError, match="duplicate dates or gaps"):
        load_rainfall_grid(duplicate, 2023)


def test_rf25_import_preserves_missing_values_and_is_repeatable(tmp_path):
    input_dir = tmp_path / "raw"
    input_dir.mkdir()
    for year in (2023, 2024, 2025):
        _write_rf25_file(input_dir / f"RF25_ind{year}_rfp25.nc", year)
    boundary = tmp_path / "boundary.geojson"
    _write_test_boundary(boundary)
    output = tmp_path / "processed" / "rainfall.csv.gz"

    first = import_dataset(input_dir, output, boundary)
    output_bytes = output.read_bytes()
    manifest_path = output.with_suffix(output.suffix + ".manifest.json")
    manifest_bytes = manifest_path.read_bytes()
    second = import_dataset(input_dir, output, boundary)

    assert first == second
    assert output.read_bytes() == output_bytes
    assert manifest_path.read_bytes() == manifest_bytes
    assert first["grid_cells"] == 4
    assert first["rows"] == 4 * (365 + 366 + 365)
    assert first["missing_rainfall_rows"] == 6
    with gzip.open(output, "rt", newline="", encoding="utf-8") as compressed:
        rows = list(csv.DictReader(compressed))
    assert len(rows) == first["rows"]
    assert rows[0]["rainfall_mm"] == ""
    assert rows[1]["rainfall_mm"] == ""
    assert rows[0]["source_file"] == "RF25_ind2023_rfp25.nc"
    assert rows[0]["processing_version"] == "imd-rf25-grid-v1"


def test_rf25_import_rejects_missing_files_and_inconsistent_grid(tmp_path):
    with pytest.raises(FileNotFoundError, match="Missing required rainfall input"):
        import_dataset(tmp_path / "missing", tmp_path / "output.csv.gz")

    input_dir = tmp_path / "raw"
    input_dir.mkdir()
    for year in (2023, 2024, 2025):
        _write_rf25_file(
            input_dir / f"RF25_ind{year}_rfp25.nc",
            year,
            longitude_offset=0.25 if year == 2024 else 0.0,
        )
    boundary = tmp_path / "boundary.geojson"
    _write_test_boundary(boundary)
    with pytest.raises(ValueError, match="grid coordinates differ"):
        import_dataset(input_dir, tmp_path / "output.csv.gz", boundary)


def test_rf25_boundary_rejects_unsupported_crs(tmp_path):
    boundary = tmp_path / "boundary.geojson"
    _write_test_boundary(boundary)
    data = json.loads(boundary.read_text(encoding="utf-8"))
    data["crs"] = {"type": "name", "properties": {"name": "EPSG:3857"}}
    boundary.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="Unsupported Maharashtra boundary CRS"):
        load_maharashtra_boundary(boundary)


def test_imd_import_filters_maharashtra_and_normalizes_daily_fields(tmp_path):
    source = tmp_path / "rainfall.csv"
    pd.DataFrame([
        {"State": "MAHARASHTRA", "District": "PUNE", "Date": "2026-10-01", "Daily Actual": 2.5, "Daily Normal": 8.0, "Daily Departure Per": "-69%", "Daily Category": "LD"},
        {"State": "GUJARAT", "District": "SURAT", "Date": "2026-10-01", "Daily Actual": 1, "Daily Normal": 2, "Daily Departure Per": "-50%", "Daily Category": "D"},
    ]).to_csv(source, index=False)
    result = transform(source)
    assert len(result) == 1
    assert result.iloc[0]["region_id"] == "Pune"
    assert result.iloc[0]["rainfall_deficit_pct"] == -69
