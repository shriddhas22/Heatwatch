"""Import the official NWIC/IMD district rainfall CSV for Maharashtra.

The raw file is never modified. The importer writes a normalized processed CSV
under data/drought/processed for the Drought Intelligence API.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import re
import sys

import pandas as pd

BACKEND_ROOT = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_ROOT.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

SOURCE_URL = "https://nwdp.nwic.gov.in/dataset/9380580f-9bf0-4708-9773-0cea3cbc595a/resource/8752174f-1d17-4aaf-8058-2eb396f50157/download/rainfall_districtwise_daily_imd.csv"
REQUIRED_COLUMNS = {"State", "District", "Date", "Daily Actual", "Daily Normal", "Daily Departure Per", "Daily Category"}
DEFAULT_INPUT = PROJECT_ROOT / "data" / "drought" / "raw" / "rainfall_districtwise_daily_imd.csv"
DEFAULT_OUTPUT = PROJECT_ROOT / "data" / "drought" / "processed" / "maharashtra_rainfall.csv"


def _region_id(value: object) -> str:
    value = re.sub(r"\s+", " ", str(value).strip().upper())
    return {"AHMADNAGAR": "Ahmednagar", "BID": "Beed", "NASIK": "Nashik", "MUMBAI CITY": "Mumbai City", "SUBURBAN MUMBAI": "Mumbai Suburban", "CHHATRAPATI SAMBHAJINAGAR": "Chhatrapati Sambhajinagar", "DHARASHIV": "Dharashiv"}.get(value, value.title())


def transform(input_path: Path) -> pd.DataFrame:
    frame = pd.read_csv(input_path)
    missing = REQUIRED_COLUMNS - set(frame.columns)
    if missing:
        raise ValueError(f"IMD file is missing columns: {sorted(missing)}")
    maharashtra = frame[frame["State"].astype(str).str.strip().str.casefold() == "maharashtra"].copy()
    if maharashtra.empty:
        raise ValueError("The IMD file contains no Maharashtra records")
    result = pd.DataFrame({
        "region_id": maharashtra["District"].map(_region_id),
        "observation_date": pd.to_datetime(maharashtra["Date"], errors="coerce"),
        "rainfall_mm": pd.to_numeric(maharashtra["Daily Actual"], errors="coerce"),
        "rainfall_normal_mm": pd.to_numeric(maharashtra["Daily Normal"], errors="coerce"),
        "rainfall_deficit_pct": pd.to_numeric(maharashtra["Daily Departure Per"].astype(str).str.replace("%", "", regex=False), errors="coerce"),
        "imd_daily_category": maharashtra["Daily Category"].astype(str).str.strip(),
        "source_dataset": "imd-daily-district-rainfall",
        "source_url": SOURCE_URL,
    })
    if result["observation_date"].isna().any():
        raise ValueError("The IMD file contains invalid dates")
    if result[["rainfall_mm", "rainfall_normal_mm"]].isna().any().any():
        raise ValueError("The IMD file contains missing or invalid daily rainfall values")
    if (result[["rainfall_mm", "rainfall_normal_mm"]] < 0).any().any():
        raise ValueError("The IMD file contains negative rainfall values")
    if result.duplicated(["region_id", "observation_date"]).any():
        raise ValueError("Duplicate district/date records found in the IMD file")
    result["observation_date"] = result["observation_date"].dt.date.astype(str)
    return result.sort_values(["region_id", "observation_date"]).reset_index(drop=True)


def import_dataset(input_path: Path, output_path: Path) -> dict[str, object]:
    result = transform(input_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    result.to_csv(output_path, index=False)
    return {"rows": len(result), "regions": int(result["region_id"].nunique()), "start_date": result["observation_date"].min(), "end_date": result["observation_date"].max(), "output": str(output_path)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    print(import_dataset(args.input, args.output))


if __name__ == "__main__":
    main()
