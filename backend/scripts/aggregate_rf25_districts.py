"""Area-weighted spatial aggregation of IMD RF25 gridded rainfall to Maharashtra districts."""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
import math
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

BACKEND_ROOT = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_ROOT.parent
DEFAULT_GRID_INPUT = PROJECT_ROOT / "data" / "drought" / "processed" / "maharashtra_rf25_grid.csv.gz"
DEFAULT_BOUNDARY = PROJECT_ROOT / "frontend" / "public" / "geo" / "maharashtra-districts.geojson"
DEFAULT_OUTPUT = PROJECT_ROOT / "data" / "drought" / "processed" / "maharashtra_rf25_district_daily.csv.gz"
PROCESSING_VERSION = "imd-rf25-district-area-v1"
GRID_HALF_STEP_DEG = 0.125
AREA_EPSILON_KM2 = 1e-6

OUTPUT_COLUMNS = (
    "date",
    "district",
    "rainfall_mm",
    "grid_cells_intersected",
    "spatial_coverage_pct",
    "aggregation_method",
    "spatial_quality_flag",
)

# Explicit GeoJSON dtname -> canonical district mapping (36 districts).
# Do NOT use natural-language alias resolution here because "Mumbai" in
# maharashtra-districts.geojson specifically denotes Mumbai City.
GEOJSON_DISTRICT_MAP: dict[str, str] = {
    "Ahmadnagar": "Ahmednagar",
    "Akola": "Akola",
    "Amravati": "Amaravati",
    "Aurangabad": "Chhatrapati Sambhajinagar",
    "Bhandara": "Bhandara",
    "Bid": "Beed",
    "Buldana": "Buldhana",
    "Chandrapur": "Chandrapur",
    "Dhule": "Dhule",
    "Gadchiroli": "Gadchiroli",
    "Gondiya": "Gondiya",
    "Hingoli": "Hingoli",
    "Jalgaon": "Jalgaon",
    "Jalna": "Jalna",
    "Kolhapur": "Kolhapur",
    "Latur": "Latur",
    "Mumbai": "Mumbai City",
    "Mumbai Suburban": "Mumbai Suburban",
    "Nagpur": "Nagpur",
    "Nanded": "Nanded",
    "Nandurbar": "Nandurbar",
    "Nashik": "Nashik",
    "Osmanabad": "Dharashiv",
    "Palghar": "Palghar",
    "Parbhani": "Parbhani",
    "Pune": "Pune",
    "Raigarh": "Raigad",
    "Ratnagiri": "Ratnagiri",
    "Sangli": "Sangli",
    "Satara": "Satara",
    "Sindhudurg": "Sindhudurg",
    "Solapur": "Solapur",
    "Thane": "Thane",
    "Wardha": "Wardha",
    "Washim": "Washim",
    "Yavatmal": "Yavatmal",
}

# WGS 84 Albers Equal-Area Conic parameters centered on Maharashtra (Snyder, 1987).
WGS84_A = 6378137.0
WGS84_F = 1.0 / 298.257223563
WGS84_E2 = 2.0 * WGS84_F - WGS84_F * WGS84_F
WGS84_E = math.sqrt(WGS84_E2)
ALBERS_PHI1 = math.radians(17.0)
ALBERS_PHI2 = math.radians(20.5)
ALBERS_PHI0 = math.radians(18.8)
ALBERS_LAM0 = math.radians(76.75)


def _albers_q(phi: float) -> float:
    sin_phi = math.sin(phi)
    return (1.0 - WGS84_E2) * (
        sin_phi / (1.0 - WGS84_E2 * sin_phi * sin_phi)
        - (1.0 / (2.0 * WGS84_E)) * math.log((1.0 - WGS84_E * sin_phi) / (1.0 + WGS84_E * sin_phi))
    )


def _albers_m(phi: float) -> float:
    sin_phi = math.sin(phi)
    return math.cos(phi) / math.sqrt(1.0 - WGS84_E2 * sin_phi * sin_phi)


_M1 = _albers_m(ALBERS_PHI1)
_M2 = _albers_m(ALBERS_PHI2)
_Q1 = _albers_q(ALBERS_PHI1)
_Q2 = _albers_q(ALBERS_PHI2)
_Q0 = _albers_q(ALBERS_PHI0)
_ALBERS_N = (_M1 * _M1 - _M2 * _M2) / (_Q2 - _Q1)
_ALBERS_C = _M1 * _M1 + _ALBERS_N * _Q1
_ALBERS_RHO0 = WGS84_A * math.sqrt(_ALBERS_C - _ALBERS_N * _Q0) / _ALBERS_N


def project_albers(lon_deg: float, lat_deg: float) -> tuple[float, float]:
    """Project WGS 84 (lon, lat) degrees to Albers Equal-Area Conic meters."""
    phi = math.radians(lat_deg)
    lam = math.radians(lon_deg)
    rho = WGS84_A * math.sqrt(_ALBERS_C - _ALBERS_N * _albers_q(phi)) / _ALBERS_N
    theta = _ALBERS_N * (lam - ALBERS_LAM0)
    return rho * math.sin(theta), _ALBERS_RHO0 - rho * math.cos(theta)


def ring_area_km2(ring_lonlat: list[list[float]] | list[tuple[float, float]]) -> float:
    """Compute true ellipsoidal area in km^2 via Albers Equal-Area Conic shoelace."""
    if len(ring_lonlat) < 3:
        return 0.0
    pts = [project_albers(float(pt[0]), float(pt[1])) for pt in ring_lonlat]
    area_m2 = 0.0
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        area_m2 += x1 * y2 - x2 * y1
    return abs(area_m2) * 0.5 / 1_000_000.0


def reconstruct_cell_bounds(lat: float, lon: float, half_step: float = GRID_HALF_STEP_DEG) -> tuple[float, float, float, float]:
    """Return (xmin, xmax, ymin, ymax) in degrees for a 0.25-deg RF25 grid-cell center."""
    return (lon - half_step, lon + half_step, lat - half_step, lat + half_step)


def _clip_ring_box(
    ring: list[list[float]],
    xmin: float,
    xmax: float,
    ymin: float,
    ymax: float,
) -> list[list[float]]:
    """Clip a polygon ring against an axis-aligned bounding box (Sutherland-Hodgman)."""
    def clip_edge(pts: list[list[float]], inside_fn: Any, intersect_fn: Any) -> list[list[float]]:
        if not pts:
            return []
        out: list[list[float]] = []
        prev = pts[-1]
        prev_in = inside_fn(prev)
        for curr in pts:
            curr_in = inside_fn(curr)
            if curr_in:
                if not prev_in:
                    out.append(intersect_fn(prev, curr))
                out.append(curr)
            elif prev_in:
                out.append(intersect_fn(prev, curr))
            prev = curr
            prev_in = curr_in
        return out

    pts = [list(pt[:2]) for pt in ring]
    if len(pts) > 1 and pts[0] == pts[-1]:
        pts = pts[:-1]
    pts = clip_edge(pts, lambda p: p[0] >= xmin, lambda a, b: [xmin, a[1] + (b[1] - a[1]) * (xmin - a[0]) / (b[0] - a[0])])
    pts = clip_edge(pts, lambda p: p[0] <= xmax, lambda a, b: [xmax, a[1] + (b[1] - a[1]) * (xmax - a[0]) / (b[0] - a[0])])
    pts = clip_edge(pts, lambda p: p[1] >= ymin, lambda a, b: [a[0] + (b[0] - a[0]) * (ymin - a[1]) / (b[1] - a[1]), ymin])
    pts = clip_edge(pts, lambda p: p[1] <= ymax, lambda a, b: [a[0] + (b[0] - a[0]) * (ymax - a[1]) / (b[1] - a[1]), ymax])
    return pts


def geometry_area_km2(geometry: dict[str, Any]) -> float:
    """Compute GeoJSON Polygon or MultiPolygon area in km^2."""
    geom_type = geometry.get("type")
    coords = geometry.get("coordinates", [])
    polys = [coords] if geom_type == "Polygon" else coords
    total = 0.0
    for rings in polys:
        total += ring_area_km2(rings[0])
        for hole in rings[1:]:
            total -= ring_area_km2(hole)
    return max(0.0, total)


def geometry_box_intersection_km2(
    geometry: dict[str, Any],
    xmin: float,
    xmax: float,
    ymin: float,
    ymax: float,
) -> float:
    """Compute intersection area in km^2 between a GeoJSON geometry and a grid-cell box."""
    geom_type = geometry.get("type")
    coords = geometry.get("coordinates", [])
    polys = [coords] if geom_type == "Polygon" else coords
    total = 0.0
    for rings in polys:
        clipped_outer = _clip_ring_box(rings[0], xmin, xmax, ymin, ymax)
        if len(clipped_outer) >= 3:
            total += ring_area_km2(clipped_outer)
            for hole in rings[1:]:
                clipped_hole = _clip_ring_box(hole, xmin, xmax, ymin, ymax)
                if len(clipped_hole) >= 3:
                    total -= ring_area_km2(clipped_hole)
    return max(0.0, total)


def _geometry_bounds(geometry: dict[str, Any]) -> tuple[float, float, float, float]:
    geom_type = geometry.get("type")
    coords = geometry.get("coordinates", [])
    polys = [coords] if geom_type == "Polygon" else coords
    xs = [pt[0] for rings in polys for ring in rings for pt in ring]
    ys = [pt[1] for rings in polys for ring in rings for pt in ring]
    return min(xs), min(ys), max(xs), max(ys)


def classify_spatial_quality(coverage_pct: float) -> tuple[str, str]:
    """Return (spatial_quality_flag, aggregation_method) from coverage percentage."""
    if coverage_pct >= 95.0:
        return "full", "area_weighted_intersection"
    if coverage_pct >= 80.0:
        return "high_partial", "area_weighted_intersection"
    if coverage_pct >= 50.0:
        return "border_partial", "area_weighted_intersection"
    return "coastal_grid_proxy", "area_weighted_coastal_proxy"


def map_geojson_district(dtname: str) -> str:
    """Map GeoJSON dtname to canonical district name without ambiguity."""
    if dtname not in GEOJSON_DISTRICT_MAP:
        raise ValueError(f"Unmapped GeoJSON district name: {dtname!r}")
    return GEOJSON_DISTRICT_MAP[dtname]


@dataclass(frozen=True)
class DistrictWeights:
    canonical_name: str
    geo_dtname: str
    district_area_km2: float
    covered_area_km2: float
    spatial_coverage_pct: float
    spatial_quality_flag: str
    aggregation_method: str
    cell_indices: np.ndarray
    cell_areas_km2: np.ndarray


def load_district_boundaries(boundary_path: str | Path) -> list[dict[str, Any]]:
    """Load and validate the 36 Maharashtra district GeoJSON features."""
    source = Path(boundary_path)
    if not source.is_file():
        raise FileNotFoundError(f"District boundary file not found: {source}")
    data = json.loads(source.read_text(encoding="utf-8"))
    if data.get("type") != "FeatureCollection":
        raise ValueError("District boundary GeoJSON must be a FeatureCollection")
    features = data.get("features", [])
    if len(features) != 36:
        raise ValueError(f"Expected 36 district features, found {len(features)}")

    mapped_seen: set[str] = set()
    validated: list[dict[str, Any]] = []
    for feature in features:
        props = feature.get("properties") or {}
        dtname = str(props.get("dtname", "")).strip()
        canonical = map_geojson_district(dtname)
        if canonical in mapped_seen:
            raise ValueError(f"Duplicate canonical district mapping for {canonical!r}")
        mapped_seen.add(canonical)
        geom = feature.get("geometry") or {}
        if geom.get("type") not in {"Polygon", "MultiPolygon"}:
            raise ValueError(f"Unsupported geometry type for {dtname!r}: {geom.get('type')!r}")
        validated.append({"canonical": canonical, "dtname": dtname, "geometry": geom})
    return sorted(validated, key=lambda item: item["canonical"])


def compute_district_weights(
    districts: list[dict[str, Any]],
    cell_coords: list[tuple[float, float]],
) -> list[DistrictWeights]:
    """Compute exact Albers Equal-Area Conic intersection weights for all districts."""
    results: list[DistrictWeights] = []
    for dist in districts:
        geom = dist["geometry"]
        d_area = geometry_area_km2(geom)
        minx, miny, maxx, maxy = _geometry_bounds(geom)
        indices: list[int] = []
        areas: list[float] = []
        for idx, (lat, lon) in enumerate(cell_coords):
            xmin, xmax, ymin, ymax = reconstruct_cell_bounds(lat, lon)
            if xmax < minx or xmin > maxx or ymax < miny or ymin > maxy:
                continue
            inter_km2 = geometry_box_intersection_km2(geom, xmin, xmax, ymin, ymax)
            if inter_km2 > AREA_EPSILON_KM2:
                indices.append(idx)
                areas.append(inter_km2)
        if not indices:
            raise ValueError(f"District {dist['canonical']!r} has zero intersecting RF25 grid cells")

        covered = float(sum(areas))
        raw_pct = min(100.0, (covered / d_area) * 100.0) if d_area > 0 else 0.0
        flag, method = classify_spatial_quality(raw_pct)
        results.append(
            DistrictWeights(
                canonical_name=dist["canonical"],
                geo_dtname=dist["dtname"],
                district_area_km2=d_area,
                covered_area_km2=covered,
                spatial_coverage_pct=round(raw_pct, 2),
                spatial_quality_flag=flag,
                aggregation_method=method,
                cell_indices=np.asarray(indices, dtype=np.int64),
                cell_areas_km2=np.asarray(areas, dtype=np.float64),
            )
        )
    return results


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def aggregate_rf25_to_districts(
    grid_path: str | Path = DEFAULT_GRID_INPUT,
    boundary_path: str | Path = DEFAULT_BOUNDARY,
    output_path: str | Path = DEFAULT_OUTPUT,
) -> dict[str, Any]:
    """Run deterministic area-weighted aggregation and write CSV.GZ + manifest."""
    grid_source = Path(grid_path)
    boundary_source = Path(boundary_path)
    destination = Path(output_path)

    if not grid_source.is_file():
        raise FileNotFoundError(f"RF25 grid dataset not found: {grid_source}")

    df = pd.read_csv(
        grid_source,
        usecols=["observation_date", "latitude", "longitude", "rainfall_mm"],
    )
    if df.empty:
        raise ValueError("RF25 grid dataset is empty")

    df["observation_date"] = pd.to_datetime(df["observation_date"], errors="raise").dt.strftime("%Y-%m-%d")
    df["latitude"] = pd.to_numeric(df["latitude"], errors="raise").astype(float)
    df["longitude"] = pd.to_numeric(df["longitude"], errors="raise").astype(float)
    df["rainfall_mm"] = pd.to_numeric(df["rainfall_mm"], errors="coerce").astype(float)

    observed = df["rainfall_mm"].dropna().to_numpy()
    if not np.isfinite(observed).all() or (observed < 0).any():
        raise ValueError("RF25 grid dataset contains invalid or negative rainfall values")

    pivot = df.pivot(index="observation_date", columns=["latitude", "longitude"], values="rainfall_mm")
    pivot = pivot.sort_index(axis=0).sort_index(axis=1)
    dates = pivot.index.tolist()
    cell_coords = [(float(lat), float(lon)) for lat, lon in pivot.columns.tolist()]
    rain_matrix = pivot.to_numpy(dtype=np.float64)

    districts = load_district_boundaries(boundary_source)
    weights = compute_district_weights(districts, cell_coords)

    # Compute district-date matrix and write deterministically sorted by (date, district)
    district_series: dict[str, np.ndarray] = {}
    for w in weights:
        sub_rain = rain_matrix[:, w.cell_indices]
        valid_mask = np.isfinite(sub_rain)
        area_matrix = valid_mask * w.cell_areas_km2[None, :]
        denom = area_matrix.sum(axis=1)
        numer = np.where(valid_mask, sub_rain, 0.0) @ w.cell_areas_km2
        with np.errstate(divide="ignore", invalid="ignore"):
            district_rain = np.where(denom > 0.0, numer / denom, np.nan)
        district_series[w.canonical_name] = district_rain

    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(destination.name + ".tmp")
    rows_written = 0
    missing_written = 0
    try:
        with temporary.open("wb") as binary_out:
            with gzip.GzipFile(filename="", fileobj=binary_out, mode="wb", mtime=0) as compressed:
                with io.TextIOWrapper(compressed, encoding="utf-8", newline="") as text_out:
                    writer = csv.writer(text_out, lineterminator="\n")
                    writer.writerow(OUTPUT_COLUMNS)
                    for date_idx, obs_date in enumerate(dates):
                        batch_rows = []
                        for w in weights:
                            val = float(district_series[w.canonical_name][date_idx])
                            is_missing = not math.isfinite(val)
                            if is_missing:
                                missing_written += 1
                            batch_rows.append((
                                obs_date,
                                w.canonical_name,
                                "" if is_missing else f"{val:.6f}",
                                int(len(w.cell_indices)),
                                f"{w.spatial_coverage_pct:.2f}",
                                w.aggregation_method,
                                w.spatial_quality_flag,
                            ))
                        writer.writerows(batch_rows)
                        rows_written += len(batch_rows)
        os.replace(temporary, destination)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise

    manifest = {
        "processing_version": PROCESSING_VERSION,
        "source_dataset": str(grid_source),
        "source_sha256": _sha256(grid_source),
        "district_boundary_file": str(boundary_source),
        "district_boundary_sha256": _sha256(boundary_source),
        "district_boundary_provenance_status": (
            "unverified_external_source_and_license; local GeoJSON lacks attribution record"
        ),
        "crs_definition": (
            "WGS 84 Albers Equal-Area Conic "
            "(standard_parallel_1=17.0N, standard_parallel_2=20.5N, "
            "latitude_of_origin=18.8N, central_meridian=76.75E)"
        ),
        "grid_cell_reconstruction_method": (
            "0.25-degree grid-cell polygons reconstructed as [longitude - 0.125, longitude + 0.125] "
            "x [latitude - 0.125, latitude + 0.125] around cell centers"
        ),
        "aggregation_formula": (
            "district_rainfall_mm = sum(grid_rainfall_mm * intersection_area_km2) / "
            "sum(intersection_area_km2) over available intersecting cells; uncovered area is never treated as zero"
        ),
        "date_coverage": {"start": dates[0], "end": dates[-1], "days": len(dates)},
        "district_count": len(weights),
        "output_file": str(destination),
        "output_row_count": rows_written,
        "missing_rainfall_rows": missing_written,
        "output_sha256": _sha256(destination),
        "special_limitations": {
            "Mumbai City": (
                "19.01% spatial coverage (1 intersecting cell at 19.00N, 73.00E); "
                "explicitly flagged as coastal_grid_proxy (coarse 0.25-degree coastal-grid proxy, "
                "not a district-wide urban gauge average)."
            ),
            "Mumbai Suburban": (
                "58.22% spatial coverage (2 intersecting cells at 19.00N, 73.00E and 19.25N, 73.00E); "
                "retains border_partial limitation due to missing western coastal 72.75E cells."
            ),
            "Nandurbar": (
                "68.26% spatial coverage (9 intersecting cells); retains border_partial limitation "
                "due to excluded out-of-state border cells in maharashtra_rf25_grid.csv.gz."
            ),
        },
        "districts": {
            w.canonical_name: {
                "geo_dtname": w.geo_dtname,
                "district_area_km2": round(w.district_area_km2, 2),
                "covered_area_km2": round(w.covered_area_km2, 2),
                "spatial_coverage_pct": w.spatial_coverage_pct,
                "grid_cells_intersected": int(len(w.cell_indices)),
                "spatial_quality_flag": w.spatial_quality_flag,
                "aggregation_method": w.aggregation_method,
            }
            for w in weights
        },
    }
    manifest_path = destination.with_suffix(destination.suffix + ".manifest.json")
    manifest_tmp = manifest_path.with_name(manifest_path.name + ".tmp")
    manifest_tmp.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(manifest_tmp, manifest_path)

    return {
        "output": str(destination),
        "manifest": str(manifest_path),
        "districts": len(weights),
        "dates": len(dates),
        "rows": rows_written,
        "missing_rainfall_rows": missing_written,
        "output_sha256": manifest["output_sha256"],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--grid", type=Path, default=DEFAULT_GRID_INPUT)
    parser.add_argument("--boundary", type=Path, default=DEFAULT_BOUNDARY)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    print(json.dumps(aggregate_rf25_to_districts(args.grid, args.boundary, args.output), indent=2))


if __name__ == "__main__":
    main()

