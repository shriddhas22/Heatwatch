"""Generate a 30-year (1991-2020) provisional daily Tmax baseline from Open-Meteo Archive."""
from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from collections import defaultdict
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import urlopen

from app.services.heatwave.baseline import DEFAULT_BASELINE_PATH, validate_baseline_records
from app.services.heatwave.schemas import BaselineRecord
from app.services.weather_service import MAHARASHTRA_DISTRICTS, OPEN_METEO_ARCHIVE_URL

REFERENCE_START = "1991-01-01"
REFERENCE_END = "2020-12-31"
REFERENCE_CHUNKS = (
    ("1991-01-01", "2000-12-31"),
    ("2001-01-01", "2010-12-31"),
    ("2011-01-01", "2020-12-31"),
)
BASELINE_SOURCE = "open_meteo_archive_provisional"


def build_district_baseline_records(
    district_name: str,
    daily_rows: list[dict[str, Any]],
) -> list[BaselineRecord]:
    """Compute calendar-day (month, day) mean Tmax records, preserving leap-day Feb 29."""
    buckets: dict[tuple[int, int], list[float]] = defaultdict(list)
    for row in daily_rows:
        tmax = row.get("temperature_max")
        if tmax is None:
            continue
        obs_date = date.fromisoformat(row["date"])
        buckets[(obs_date.month, obs_date.day)].append(float(tmax))

    records: list[BaselineRecord] = []
    for (month, day) in sorted(buckets):
        values = buckets[(month, day)]
        records.append(
            BaselineRecord(
                district=district_name,
                month=month,
                day=day,
                normal_tmax_c=round(sum(values) / len(values), 2),
                baseline_source=BASELINE_SOURCE,
                years_covered=len(values),
                is_provisional=True,
            )
        )
    return records


def _fetch_batch_chunk(
    districts_slice: tuple[dict[str, Any], ...],
    start: str,
    end: str,
    retries: int = 4,
) -> list[dict[str, Any]]:
    """Fetch daily temperature_2m_max for a slice of districts from Open-Meteo Archive."""
    params = {
        "latitude": ",".join(str(d["latitude"]) for d in districts_slice),
        "longitude": ",".join(str(d["longitude"]) for d in districts_slice),
        "start_date": start,
        "end_date": end,
        "daily": "temperature_2m_max",
        "temperature_unit": "celsius",
        "timezone": "Asia/Kolkata",
    }
    url = f"{OPEN_METEO_ARCHIVE_URL}?{urlencode(params)}"
    for attempt in range(retries):
        try:
            with urlopen(url, timeout=90) as response:
                payload = json.loads(response.read().decode("utf-8"))
                return payload if isinstance(payload, list) else [payload]
        except HTTPError as err:
            if attempt == retries - 1:
                raise
            wait_s = int(err.headers.get("Retry-After", "65")) if err.code == 429 else 15
            time.sleep(max(wait_s, 10))
        except Exception:
            if attempt == retries - 1:
                raise
            time.sleep(20 * (attempt + 1))
    return []


def generate_baseline(
    output_csv: Path = DEFAULT_BASELINE_PATH,
    *,
    start_date: str = REFERENCE_START,
    end_date: str = REFERENCE_END,
) -> dict[str, Any]:
    """Fetch 1991-2020 Open-Meteo Archive daily Tmax for 36 Maharashtra districts and save."""
    per_district_rows: dict[str, list[dict[str, Any]]] = {
        d["district"]: [] for d in MAHARASHTRA_DISTRICTS
    }
    batch_size = 6
    for offset in range(0, len(MAHARASHTRA_DISTRICTS), batch_size):
        slice_districts = MAHARASHTRA_DISTRICTS[offset : offset + batch_size]
        for idx, (chunk_start, chunk_end) in enumerate(REFERENCE_CHUNKS):
            batch = _fetch_batch_chunk(slice_districts, chunk_start, chunk_end)
            if len(batch) != len(slice_districts):
                raise RuntimeError(f"Expected {len(slice_districts)} district series, got {len(batch)}")
            for district_meta, item in zip(slice_districts, batch):
                daily = item.get("daily", {})
                dates = daily.get("time", [])
                tmax_list = daily.get("temperature_2m_max", [])
                per_district_rows[district_meta["district"]].extend(
                    {"date": d_str, "temperature_max": t_val}
                    for d_str, t_val in zip(dates, tmax_list)
                )
            time.sleep(2.0)

    all_records: list[BaselineRecord] = []
    for district_meta in MAHARASHTRA_DISTRICTS:
        all_records.extend(
            build_district_baseline_records(
                district_meta["district"],
                per_district_rows[district_meta["district"]],
            )
        )

    validate_baseline_records(all_records)
    output_csv.parent.mkdir(parents=True, exist_ok=True)
    with output_csv.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "district",
                "month",
                "day",
                "normal_tmax_c",
                "baseline_source",
                "years_covered",
                "is_provisional",
            ]
        )
        for rec in all_records:
            writer.writerow(
                [
                    rec.district,
                    rec.month,
                    rec.day,
                    f"{rec.normal_tmax_c:.2f}",
                    rec.baseline_source,
                    rec.years_covered if rec.years_covered is not None else "",
                    "true" if rec.is_provisional else "false",
                ]
            )

    metadata = {
        "baseline_source": BASELINE_SOURCE,
        "is_provisional": True,
        "official_imd_normal": False,
        "reanalysis_product": "Open-Meteo Historical Weather API (ERA5 / ERA5-Land)",
        "spatial_resolution": "0.25 deg ERA5 / 0.1 deg ERA5-Land interpolated to representative district coordinates",
        "reference_period": {"start": start_date, "end": end_date},
        "leap_year_handling": "Calendar-day (month, day) mean across all valid years in 1991-2020, including Feb 29 across 8 leap years",
        "districts": len(MAHARASHTRA_DISTRICTS),
        "rows_written": len(all_records),
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "limitations": [
            "Derived from numerical reanalysis interpolated to a single representative coordinate per district.",
            "Not an official IMD station or gridded observational normal.",
        ],
    }
    metadata_path = output_csv.with_suffix(".metadata.json")
    metadata_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    return metadata


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_BASELINE_PATH)
    args = parser.parse_args()
    print(json.dumps(generate_baseline(args.output), indent=2))


if __name__ == "__main__":
    main()
