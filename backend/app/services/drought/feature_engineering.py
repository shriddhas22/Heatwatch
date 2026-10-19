"""Transparent drought indicators derived from supplied observations."""
from __future__ import annotations

import pandas as pd


def add_features(frame: pd.DataFrame) -> pd.DataFrame:
    result = frame.copy()
    if {"rainfall_mm", "rainfall_normal_mm"}.issubset(result.columns):
        normal = result["rainfall_normal_mm"].replace(0, pd.NA)
        result["rainfall_deficit_pct"] = ((result["rainfall_mm"] - normal) / normal) * 100
    if "rainfall_mm" in result.columns:
        result["rainfall_30d_mm"] = result.groupby("region_id")["rainfall_mm"].transform(
            lambda values: values.rolling(30, min_periods=1).sum()
        )
    return result
