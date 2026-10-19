"""Validate IMD RF25 NetCDF files and export Maharashtra grid-cell centers."""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
import math
import os
import re
import sys
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
from scipy.io import netcdf_file

BACKEND_ROOT = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_ROOT.parent
DEFAULT_BOUNDARY = PROJECT_ROOT / "frontend" / "public" / "geo" / "maharashtra.geojson"
DEFAULT_OUTPUT = PROJECT_ROOT / "data" / "drought" / "processed" / "maharashtra_rf25_grid.csv.gz"
FILE_PATTERN = "RF25_ind{year}_rfp25.nc"
YEARS = (2023, 2024, 2025)
PROCESSING_VERSION = "imd-rf25-grid-v1"
CSV_COLUMNS = (
    "observation_date",
    "latitude",
    "longitude",
    "rainfall_mm",
    "source_file",
    "source_variable",
    "units",
    "processing_version",
)


@dataclass
class RainfallGrid:
    path: Path
    year: int
    dates: list[date]
    latitude: np.ndarray
    longitude: np.ndarray
    rainfall: np.ndarray
    missing_mask: np.ndarray
    missing_values: list[float]
    metadata: dict[str, Any]


def _text(value: Any) -> str:
    if isinstance(value, bytes):
        return value.decode("ascii").strip()
    return str(value).strip()


def _attribute(variable: Any, name: str) -> Any | None:
    return getattr(variable, name, None)


def _coordinate(values: np.ndarray, name: str) -> np.ndarray:
    result = np.asarray(values, dtype=np.float64).copy()
    if result.ndim != 1 or result.size < 2 or not np.isfinite(result).all():
        raise ValueError(f"{name} must be a finite one-dimensional coordinate with at least two points")
    differences = np.diff(result)
    if not (np.all(differences > 0) or np.all(differences < 0)):
        raise ValueError(f"{name} must be strictly monotonic without duplicates")
    if not np.allclose(np.abs(differences), 0.25, rtol=0, atol=1e-7):
        raise ValueError(f"{name} must have a regular 0.25-degree grid spacing")
    return result


def load_rainfall_grid(path: str | Path, expected_year: int) -> RainfallGrid:
    """Load and validate one full calendar year from a classic NetCDF file."""
    source = Path(path)
    if not source.is_file():
        raise FileNotFoundError(f"Rainfall input file does not exist: {source}")

    try:
        dataset = netcdf_file(source, mode="r", mmap=False)
    except (OSError, ValueError) as error:
        raise ValueError(f"Unable to read NetCDF file {source}: {error}") from error

    with dataset:
        variables = dataset.variables
        required = {"TIME", "LATITUDE", "LONGITUDE", "RAINFALL"}
        missing_variables = required - variables.keys()
        if missing_variables:
            raise ValueError(f"{source.name} is missing NetCDF variables: {sorted(missing_variables)}")

        rainfall_variable = variables["RAINFALL"]
        dimensions = tuple(rainfall_variable.dimensions)
        if dimensions != ("TIME", "LATITUDE", "LONGITUDE"):
            raise ValueError(f"{source.name} RAINFALL dimensions must be TIME, LATITUDE, LONGITUDE; got {dimensions}")
        units = _text(_attribute(rainfall_variable, "units") or "")
        if units.casefold() != "mm":
            raise ValueError(f"{source.name} RAINFALL units must be declared as mm; got {units!r}")

        latitude_variable = variables["LATITUDE"]
        longitude_variable = variables["LONGITUDE"]
        if _text(_attribute(latitude_variable, "units") or "").casefold() != "degrees_north":
            raise ValueError(f"{source.name} LATITUDE units must be degrees_north")
        if _text(_attribute(longitude_variable, "units") or "").casefold() != "degrees_east":
            raise ValueError(f"{source.name} LONGITUDE units must be degrees_east")
        latitude = _coordinate(latitude_variable.data, "LATITUDE")
        longitude = _coordinate(longitude_variable.data, "LONGITUDE")

        time_variable = variables["TIME"]
        time_units = _text(_attribute(time_variable, "units") or "")
        match = re.fullmatch(r"days since (.+)", time_units, flags=re.IGNORECASE)
        if not match:
            raise ValueError(f"{source.name} TIME units must use 'days since <origin>'; got {time_units!r}")
        try:
            origin = datetime.fromisoformat(match.group(1).strip())
        except ValueError as error:
            raise ValueError(f"{source.name} has an invalid TIME origin: {time_units!r}") from error
        calendar = _text(_attribute(time_variable, "calendar") or "standard").casefold()
        if calendar not in {"standard", "gregorian", "proleptic_gregorian"}:
            raise ValueError(f"{source.name} uses unsupported TIME calendar {calendar!r}")
        time_values = np.asarray(time_variable.data, dtype=np.float64).copy()
        if time_values.ndim != 1 or not np.isfinite(time_values).all():
            raise ValueError(f"{source.name} TIME must be a finite one-dimensional coordinate")
        if not np.allclose(time_values, np.round(time_values), rtol=0, atol=1e-8):
            raise ValueError(f"{source.name} TIME must represent whole daily steps")
        time_steps = np.round(time_values).astype(np.int64)
        if time_steps.size == 0 or not np.all(np.diff(time_steps) == 1):
            raise ValueError(f"{source.name} TIME contains duplicate dates or gaps")
        if origin.time() != datetime.min.time():
            raise ValueError(f"{source.name} TIME origin must be midnight for daily rainfall")
        dates = [origin.date() + timedelta(days=int(step)) for step in time_steps]
        expected_start = date(expected_year, 1, 1)
        expected_end = date(expected_year, 12, 31)
        expected_days = (expected_end - expected_start).days + 1
        if dates[0] != expected_start or dates[-1] != expected_end or len(dates) != expected_days:
            raise ValueError(
                f"{source.name} must cover {expected_start} through {expected_end} without gaps; "
                f"found {dates[0]} through {dates[-1]} ({len(dates)} days)"
            )

        rainfall = np.asarray(rainfall_variable.data, dtype=np.float32).copy()
        expected_shape = (len(dates), len(latitude), len(longitude))
        if rainfall.shape != expected_shape:
            raise ValueError(f"{source.name} RAINFALL shape {rainfall.shape} does not match coordinates {expected_shape}")
        if np.isinf(rainfall).any():
            raise ValueError(f"{source.name} RAINFALL contains infinite values")

        missing_values: list[float] = []
        for name in ("_FillValue", "missing_value"):
            value = _attribute(rainfall_variable, name)
            if value is not None:
                missing_values.extend(float(item) for item in np.asarray(value).reshape(-1))
        if not missing_values:
            raise ValueError(f"{source.name} RAINFALL has no declared _FillValue or missing_value")
        missing_mask = np.isnan(rainfall)
        for missing_value in missing_values:
            missing_mask |= rainfall == missing_value
        invalid_negative = (rainfall < 0) & ~missing_mask
        if invalid_negative.any():
            sample = float(rainfall[invalid_negative][0])
            raise ValueError(f"{source.name} RAINFALL contains negative non-missing value {sample}")

        metadata = {
            "dimensions": {name: int(size) if size is not None else None for name, size in dataset.dimensions.items()},
            "rainfall_shape": list(rainfall.shape),
            "time_units": time_units,
            "calendar": calendar,
            "units": units,
            "latitude_bounds": [float(latitude.min()), float(latitude.max())],
            "longitude_bounds": [float(longitude.min()), float(longitude.max())],
            "fill_values": sorted(set(missing_values)),
            "missing_grid_values": int(missing_mask.sum()),
            "valid_rainfall_min_mm": float(rainfall[~missing_mask].min()),
            "valid_rainfall_max_mm": float(rainfall[~missing_mask].max()),
        }

    return RainfallGrid(source, expected_year, dates, latitude, longitude, rainfall, missing_mask, sorted(set(missing_values)), metadata)


def _point_on_segment(longitude: float, latitude: float, first: list[float], second: list[float]) -> bool:
    cross = (longitude - first[0]) * (second[1] - first[1]) - (latitude - first[1]) * (second[0] - first[0])
    if not math.isclose(cross, 0.0, abs_tol=1e-10):
        return False
    return (
        min(first[0], second[0]) - 1e-10 <= longitude <= max(first[0], second[0]) + 1e-10
        and min(first[1], second[1]) - 1e-10 <= latitude <= max(first[1], second[1]) + 1e-10
    )


def _inside_ring(longitude: float, latitude: float, ring: list[list[float]]) -> bool:
    inside = False
    previous = ring[-1]
    for current in ring:
        if _point_on_segment(longitude, latitude, previous, current):
            return True
        if (current[1] > latitude) != (previous[1] > latitude):
            crossing = (previous[0] - current[0]) * (latitude - current[1]) / (previous[1] - current[1]) + current[0]
            if longitude < crossing:
                inside = not inside
        previous = current
    return inside


def _validate_ring(ring: Any) -> list[list[float]]:
    if not isinstance(ring, list) or len(ring) < 4:
        raise ValueError("Maharashtra boundary contains an invalid polygon ring")
    points: list[list[float]] = []
    for point in ring:
        if not isinstance(point, list) or len(point) < 2:
            raise ValueError("Maharashtra boundary contains an invalid coordinate")
        longitude, latitude = float(point[0]), float(point[1])
        if not math.isfinite(longitude) or not math.isfinite(latitude):
            raise ValueError("Maharashtra boundary contains non-finite coordinates")
        if not -180 <= longitude <= 180 or not -90 <= latitude <= 90:
            raise ValueError("Maharashtra boundary coordinates must be longitude/latitude degrees")
        points.append([longitude, latitude])
    if points[0] != points[-1]:
        raise ValueError("Maharashtra boundary polygon rings must be closed")
    return points


def load_maharashtra_boundary(path: str | Path) -> list[list[list[list[float]]]]:
    """Load the attributed ADM1 state boundary; district polygons are not used."""
    source = Path(path)
    if not source.is_file():
        raise FileNotFoundError(f"Maharashtra state boundary does not exist: {source}")
    data = json.loads(source.read_text(encoding="utf-8"))
    if data.get("type") != "FeatureCollection":
        raise ValueError("Maharashtra boundary must be a GeoJSON FeatureCollection")
    coordinate_reference_system = data.get("crs")
    if coordinate_reference_system is not None:
        crs_name = str((coordinate_reference_system.get("properties") or {}).get("name", "")).casefold()
        supported_crs = {"epsg:4326", "ogc:crs84", "urn:ogc:def:crs:ogc:1.3:crs84"}
        if crs_name not in supported_crs:
            raise ValueError(f"Unsupported Maharashtra boundary CRS: {crs_name or 'unnamed'}")
    features = [
        feature
        for feature in data.get("features", [])
        if feature.get("properties", {}).get("shapeISO") == "IN-MH"
        and feature.get("properties", {}).get("shapeType") == "ADM1"
    ]
    if len(features) != 1:
        raise ValueError("Expected exactly one Maharashtra (IN-MH) ADM1 feature in the boundary file")
    geometry = features[0].get("geometry") or {}
    if geometry.get("type") != "MultiPolygon":
        raise ValueError("Maharashtra ADM1 boundary must have MultiPolygon geometry")
    polygons: list[list[list[list[float]]]] = []
    for polygon in geometry.get("coordinates", []):
        if not polygon:
            raise ValueError("Maharashtra boundary contains an empty polygon")
        polygons.append([_validate_ring(ring) for ring in polygon])
    if not polygons:
        raise ValueError("Maharashtra boundary contains no polygon coordinates")
    return polygons


def grid_centers_in_boundary(
    latitude: np.ndarray,
    longitude: np.ndarray,
    polygons: list[list[list[list[float]]]],
) -> tuple[np.ndarray, np.ndarray]:
    """Select grid centers inside the state polygon, respecting interior holes."""
    selected: list[tuple[int, int]] = []
    polygon_bounds = []
    for polygon in polygons:
        outer = polygon[0]
        polygon_bounds.append((
            min(point[0] for point in outer),
            min(point[1] for point in outer),
            max(point[0] for point in outer),
            max(point[1] for point in outer),
        ))

    for latitude_index, latitude_value in enumerate(latitude):
        for longitude_index, longitude_value in enumerate(longitude):
            for polygon, bounds in zip(polygons, polygon_bounds):
                min_lon, min_lat, max_lon, max_lat = bounds
                if not (min_lon <= longitude_value <= max_lon and min_lat <= latitude_value <= max_lat):
                    continue
                if not _inside_ring(float(longitude_value), float(latitude_value), polygon[0]):
                    continue
                if any(_inside_ring(float(longitude_value), float(latitude_value), hole) for hole in polygon[1:]):
                    continue
                selected.append((latitude_index, longitude_index))
                break
    if not selected:
        raise ValueError("No rainfall grid-cell centers intersect the Maharashtra state boundary")
    indexes = np.asarray(selected, dtype=np.int64)
    return indexes[:, 0], indexes[:, 1]


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _write_grid_csv(
    output_path: Path,
    grids: list[RainfallGrid],
    latitude_indexes: np.ndarray,
    longitude_indexes: np.ndarray,
) -> tuple[int, int]:
    temporary = output_path.with_name(output_path.name + ".tmp")
    rows_written = 0
    missing_written = 0
    output_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with temporary.open("wb") as binary_output:
            with gzip.GzipFile(filename="", fileobj=binary_output, mode="wb", mtime=0) as compressed:
                with io.TextIOWrapper(compressed, encoding="utf-8", newline="") as text_output:
                    writer = csv.writer(text_output, lineterminator="\n")
                    writer.writerow(CSV_COLUMNS)
                    for grid in grids:
                        if not np.array_equal(grid.latitude, grids[0].latitude) or not np.array_equal(grid.longitude, grids[0].longitude):
                            raise ValueError(f"{grid.path.name} grid coordinates differ from {grids[0].path.name}")
                        for time_index, observation_date in enumerate(grid.dates):
                            values = grid.rainfall[time_index, latitude_indexes, longitude_indexes]
                            missing = grid.missing_mask[time_index, latitude_indexes, longitude_indexes]
                            rows = []
                            for index, rainfall_value in enumerate(values):
                                is_missing = bool(missing[index])
                                rows.append((
                                    observation_date.isoformat(),
                                    f"{grid.latitude[latitude_indexes[index]]:.8f}",
                                    f"{grid.longitude[longitude_indexes[index]]:.8f}",
                                    "" if is_missing else f"{float(rainfall_value):.8g}",
                                    grid.path.name,
                                    "RAINFALL",
                                    "mm",
                                    PROCESSING_VERSION,
                                ))
                                missing_written += int(is_missing)
                            writer.writerows(rows)
                            rows_written += len(rows)
        os.replace(temporary, output_path)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise
    return rows_written, missing_written


def import_dataset(input_dir: str | Path, output_path: str | Path, boundary_path: str | Path = DEFAULT_BOUNDARY) -> dict[str, Any]:
    """Validate all three annual files and atomically write a gridded extract."""
    source_directory = Path(input_dir)
    input_paths = [source_directory / FILE_PATTERN.format(year=year) for year in YEARS]
    absent = [str(path) for path in input_paths if not path.is_file()]
    if absent:
        raise FileNotFoundError("Missing required rainfall input file(s): " + ", ".join(absent))

    grids = [load_rainfall_grid(path, year) for path, year in zip(input_paths, YEARS)]
    for previous, current in zip(grids, grids[1:]):
        if current.dates[0] != previous.dates[-1] + timedelta(days=1):
            raise ValueError(f"Annual rainfall files are not continuous between {previous.path.name} and {current.path.name}")

    polygons = load_maharashtra_boundary(boundary_path)
    latitude_indexes, longitude_indexes = grid_centers_in_boundary(grids[0].latitude, grids[0].longitude, polygons)
    destination = Path(output_path)
    rows_written, missing_written = _write_grid_csv(destination, grids, latitude_indexes, longitude_indexes)
    manifest = {
        "processing_version": PROCESSING_VERSION,
        "representation": "grid_cell_centers_inside_state_boundary",
        "aggregation": "none; no district observations are inferred",
        "boundary_file": Path(boundary_path).name,
        "boundary_feature": "geoBoundaries ADM1 Maharashtra (IN-MH)",
        "boundary_crs": "WGS 84 longitude/latitude; GeoJSON default under RFC 7946 (no legacy crs member)",
        "spatial_method": "grid-center point-in-polygon; boundary-intersecting cells whose centers fall outside are excluded",
        "missing_data_method": "declared fill values and NaN are written as blank rainfall_mm; never converted to zero",
        "input_files": [
            {
                "file": grid.path.name,
                "sha256": _sha256(grid.path),
                "start_date": grid.dates[0].isoformat(),
                "end_date": grid.dates[-1].isoformat(),
                **grid.metadata,
            }
            for grid in grids
        ],
        "grid_cells_selected": int(len(latitude_indexes)),
        "rows_written_including_missing": rows_written,
        "missing_rainfall_rows": missing_written,
        "output_file": destination.name,
        "output_sha256": _sha256(destination),
    }
    manifest_path = destination.with_suffix(destination.suffix + ".manifest.json")
    manifest_temporary = manifest_path.with_name(manifest_path.name + ".tmp")
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_temporary.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(manifest_temporary, manifest_path)
    return {
        "output": str(destination),
        "manifest": str(manifest_path),
        "grid_cells": int(len(latitude_indexes)),
        "rows": rows_written,
        "missing_rainfall_rows": missing_written,
        "start_date": grids[0].dates[0].isoformat(),
        "end_date": grids[-1].dates[-1].isoformat(),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", required=True, type=Path, help="Directory containing the three RF25 NetCDF files")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--boundary", type=Path, default=DEFAULT_BOUNDARY)
    arguments = parser.parse_args()
    print(json.dumps(import_dataset(arguments.input_dir, arguments.output, arguments.boundary), indent=2))


if __name__ == "__main__":
    main()