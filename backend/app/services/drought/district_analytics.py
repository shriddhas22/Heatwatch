"""Dedicated district-level rainfall analytics, rankings, comparisons, and alias resolution."""
from __future__ import annotations

import math
import re
from typing import Any, Iterable, Optional

import numpy as np
import pandas as pd

from app.services.prediction_service import prediction_service

CANONICAL_DISTRICTS: tuple[str, ...] = (
    "Ahmednagar",
    "Akola",
    "Amaravati",
    "Beed",
    "Bhandara",
    "Buldhana",
    "Chandrapur",
    "Chhatrapati Sambhajinagar",
    "Dharashiv",
    "Dhule",
    "Gadchiroli",
    "Gondiya",
    "Hingoli",
    "Jalgaon",
    "Jalna",
    "Kolhapur",
    "Latur",
    "Mumbai City",
    "Mumbai Suburban",
    "Nagpur",
    "Nanded",
    "Nandurbar",
    "Nashik",
    "Palghar",
    "Parbhani",
    "Pune",
    "Raigad",
    "Ratnagiri",
    "Sangli",
    "Satara",
    "Sindhudurg",
    "Solapur",
    "Thane",
    "Wardha",
    "Washim",
    "Yavatmal",
)

DISTRICT_ALIASES: dict[str, str] = {
    **{name.casefold(): name for name in CANONICAL_DISTRICTS},
    "aurangabad": "Chhatrapati Sambhajinagar",
    "osmanabad": "Dharashiv",
    "raigarh": "Raigad",
    "raigiri": "Raigad",
    "amravati": "Amaravati",
    "gondia": "Gondiya",
    "bid": "Beed",
    "buldana": "Buldhana",
    "ahmadnagar": "Ahmednagar",
}

AMBIGUOUS_ALIASES: dict[str, tuple[str, ...]] = {
    "mumbai": ("Mumbai City", "Mumbai Suburban"),
}

REGION_GROUPS: dict[str, tuple[str, ...]] = {
    "vidarbha": (
        "Akola", "Amaravati", "Bhandara", "Buldhana", "Chandrapur",
        "Gadchiroli", "Gondiya", "Nagpur", "Wardha", "Washim", "Yavatmal",
    ),
    "marathwada": (
        "Beed", "Chhatrapati Sambhajinagar", "Dharashiv", "Hingoli",
        "Jalna", "Latur", "Nanded", "Parbhani",
    ),
}

RANKING_METRICS: tuple[str, ...] = (
    "consecutive_dry_days",
    "rainfall_mm",
    "rainfall_7d_mm",
    "rainfall_14d_mm",
    "rainfall_30d_mm",
    "isolation_forest_score",
    "autoencoder_score",
)


class DistrictAnalytics:
    """Provides deterministic district rainfall rankings, comparisons, and anomaly summaries."""

    def __init__(self, scores_frame: Optional[pd.DataFrame] = None) -> None:
        self._override_frame = scores_frame

    def _get_scores_frame(self) -> pd.DataFrame:
        frame = self._override_frame if self._override_frame is not None else prediction_service._training_scores
        if frame is None or frame.empty:
            return pd.DataFrame()
        df = frame.copy()
        df["observation_date"] = pd.to_datetime(df["observation_date"], errors="coerce")
        df = df.dropna(subset=["region_id", "observation_date"])
        return df

    @staticmethod
    def resolve_district_name(name: str) -> dict[str, Any]:
        """Resolve a district name or alias without substring collisions."""
        cleaned = re.sub(r"\s+", " ", (name or "").strip()).casefold()
        if not cleaned:
            return {"status": "not_found", "input": name, "message": "Empty district name."}
        if cleaned in AMBIGUOUS_ALIASES:
            return {
                "status": "ambiguous",
                "input": name,
                "candidates": list(AMBIGUOUS_ALIASES[cleaned]),
                "message": f"'{name}' is ambiguous and matches both {', '.join(AMBIGUOUS_ALIASES[cleaned])}.",
            }
        canonical = DISTRICT_ALIASES.get(cleaned)
        if canonical:
            return {"status": "resolved", "input": name, "canonical": canonical}
        return {"status": "not_found", "input": name, "message": f"Unknown district '{name}'."}

    @staticmethod
    def extract_districts_from_query(query: str) -> dict[str, Any]:
        """Extract canonical districts from natural-language text using longest-match-first word boundaries."""
        text = query or ""
        all_terms = sorted(
            [*DISTRICT_ALIASES.keys(), *AMBIGUOUS_ALIASES.keys()],
            key=len,
            reverse=True,
        )
        matched_spans: list[tuple[int, int]] = []
        events: list[tuple[int, list[str], Optional[dict[str, Any]]]] = []

        for term in all_terms:
            pattern = re.compile(rf"\b{re.escape(term)}\b", flags=re.IGNORECASE)
            for m in pattern.finditer(text):
                span = (m.start(), m.end())
                if any(not (span[1] <= s or span[0] >= e) for s, e in matched_spans):
                    continue
                matched_spans.append(span)
                key = term.casefold()
                if key in AMBIGUOUS_ALIASES:
                    candidates = list(AMBIGUOUS_ALIASES[key])
                    events.append((span[0], candidates, {"term": m.group(0), "candidates": candidates}))
                else:
                    events.append((span[0], [DISTRICT_ALIASES[key]], None))

        events.sort(key=lambda item: item[0])
        resolved: list[str] = []
        ambiguous: list[dict[str, Any]] = []
        for _, names, amb in events:
            if amb is not None:
                ambiguous.append(amb)
            for name in names:
                if name not in resolved:
                    resolved.append(name)

        return {"districts": resolved, "ambiguous": ambiguous}

    def get_overview(self) -> dict[str, Any]:
        df = self._get_scores_frame()
        if df.empty:
            return {
                "status": "no_data",
                "total_districts": 0,
                "total_scored_rows": 0,
                "date_range": None,
                "latest_observation_date": None,
                "date_aligned": False,
            }

        latest_per_dist = df.sort_values("observation_date").groupby("region_id", as_index=False).tail(1)
        latest_dates = sorted(latest_per_dist["observation_date"].dt.date.astype(str).unique().tolist())
        max_date = latest_dates[-1]

        comp_7d = int(latest_per_dist["has_complete_7d_window"].astype(bool).sum()) if "has_complete_7d_window" in latest_per_dist else None
        comp_14d = int(latest_per_dist["has_complete_14d_window"].astype(bool).sum()) if "has_complete_14d_window" in latest_per_dist else None
        comp_30d = int(latest_per_dist["has_complete_30d_window"].astype(bool).sum()) if "has_complete_30d_window" in latest_per_dist else None

        return {
            "status": "ok",
            "total_districts": int(df["region_id"].nunique()),
            "total_scored_rows": int(len(df)),
            "date_range": {
                "start": df["observation_date"].min().date().isoformat(),
                "end": df["observation_date"].max().date().isoformat(),
            },
            "latest_observation_date": max_date,
            "date_aligned": len(latest_dates) == 1,
            "latest_dates_present": latest_dates,
            "completeness_on_latest": {
                "has_complete_7d_window": comp_7d,
                "has_complete_14d_window": comp_14d,
                "has_complete_30d_window": comp_30d,
            },
            "limitations": [
                "District dataset covers 27 daily observations per district (26 scored after excluding Day-1 past-only baseline).",
                "30-day rolling totals are partial accumulations (has_complete_30d_window is False).",
            ],
        }

    def get_rankings(
        self,
        metric: str = "consecutive_dry_days",
        order: str = "desc",
        limit: int = 10,
    ) -> dict[str, Any]:
        if metric not in RANKING_METRICS:
            raise ValueError(f"Unsupported metric '{metric}'. Allowed: {', '.join(RANKING_METRICS)}")
        order_norm = order.strip().lower()
        if order_norm not in {"asc", "desc"}:
            raise ValueError("order must be 'asc' or 'desc'")
        if limit < 1 or limit > 36:
            raise ValueError("limit must be between 1 and 36")

        df = self._get_scores_frame()
        if df.empty:
            return {"status": "no_data", "metric": metric, "order": order_norm, "rankings": [], "excluded_districts": []}

        latest = df.sort_values("observation_date").groupby("region_id", as_index=False).tail(1).copy()
        reference_date = latest["observation_date"].max()

        excluded: list[dict[str, str]] = []
        eligible_rows: list[pd.Series] = []
        for _, row in latest.iterrows():
            if row["observation_date"] != reference_date:
                excluded.append(
                    {
                        "district": str(row["region_id"]),
                        "observation_date": row["observation_date"].date().isoformat(),
                        "reason": f"stale_observation_date (expected {reference_date.date().isoformat()})",
                    }
                )
                continue
            val = row.get(metric)
            if val is None or pd.isna(val) or not math.isfinite(float(val)):
                excluded.append({"district": str(row["region_id"]), "reason": f"missing_{metric}"})
                continue
            eligible_rows.append(row)

        if not eligible_rows:
            return {
                "status": "no_eligible_districts",
                "metric": metric,
                "order": order_norm,
                "observation_date": reference_date.date().isoformat(),
                "eligible_districts": 0,
                "rankings": [],
                "excluded_districts": excluded,
            }

        elig_df = pd.DataFrame(eligible_rows).copy()
        elig_df["_metric_val"] = elig_df[metric].astype(float)
        ascending = order_norm == "asc"
        elig_df["rank"] = elig_df["_metric_val"].rank(method="min", ascending=ascending).astype(int)
        elig_df = elig_df.sort_values(["rank", "region_id"], ascending=[True, True]).head(limit)

        rankings: list[dict[str, Any]] = []
        for _, r in elig_df.iterrows():
            rankings.append(
                {
                    "rank": int(r["rank"]),
                    "district": str(r["region_id"]),
                    "observation_date": r["observation_date"].date().isoformat(),
                    "value": round(float(r["_metric_val"]), 4),
                    "rainfall_mm": round(float(r["rainfall_mm"]), 2),
                    "rainfall_7d_mm": round(float(r["rainfall_7d_mm"]), 2),
                    "rainfall_30d_mm": round(float(r["rainfall_30d_mm"]), 2),
                    "consecutive_dry_days": int(r["consecutive_dry_days"]),
                    "completeness": {
                        "has_complete_7d_window": bool(r.get("has_complete_7d_window", False)),
                        "has_complete_14d_window": bool(r.get("has_complete_14d_window", False)),
                        "has_complete_30d_window": bool(r.get("has_complete_30d_window", False)),
                    },
                }
            )

        note = (
            "30-day totals are partial (<30 days available in current 27-day dataset)."
            if metric == "rainfall_30d_mm"
            else None
        )
        return {
            "status": "ok",
            "metric": metric,
            "order": order_norm,
            "observation_date": reference_date.date().isoformat(),
            "eligible_districts": int(len(eligible_rows)),
            "rankings": rankings,
            "excluded_districts": excluded,
            "note": note,
        }

    def compare_districts(self, districts: Iterable[str]) -> dict[str, Any]:
        df = self._get_scores_frame()
        results: list[dict[str, Any]] = []
        resolved_dates: set[str] = set()

        for raw_name in districts:
            res = self.resolve_district_name(raw_name)
            if res["status"] != "resolved":
                results.append(res)
                continue
            canonical = res["canonical"]
            if df.empty:
                results.append({"status": "no_data", "district": canonical})
                continue
            matched = df[df["region_id"].astype(str).str.casefold() == canonical.casefold()]
            if matched.empty:
                results.append({"status": "no_data", "district": canonical})
                continue
            latest = matched.sort_values("observation_date").iloc[-1]
            obs_date_str = latest["observation_date"].date().isoformat()
            resolved_dates.add(obs_date_str)

            # Use PredictionService for live model scoring & rule assessment when using default dataset
            if self._override_frame is None:
                anomaly_diag = prediction_service.detect_anomalies(district=canonical)
                drought_eval = prediction_service.assess_drought(district=canonical)
                if_info = anomaly_diag.get("isolation_forest", {})
                ae_info = anomaly_diag.get("autoencoder", {})
            else:
                if_info = {
                    "score": round(float(latest["isolation_forest_score"]), 4),
                    "is_anomaly": bool(latest["isolation_forest_is_anomaly"]),
                }
                ae_info = {
                    "reconstruction_error": round(float(latest["autoencoder_score"]), 4),
                    "is_anomaly": bool(latest["autoencoder_is_anomaly"]),
                }
                drought_eval = {"category": "Not evaluated on override frame"}

            results.append(
                {
                    "status": "ok",
                    "district": canonical,
                    "observation_date": obs_date_str,
                    "rainfall_mm": round(float(latest["rainfall_mm"]), 2),
                    "rainfall_7d_mm": round(float(latest["rainfall_7d_mm"]), 2),
                    "rainfall_14d_mm": round(float(latest["rainfall_14d_mm"]), 2),
                    "rainfall_30d_mm": round(float(latest["rainfall_30d_mm"]), 2),
                    "consecutive_dry_days": int(latest["consecutive_dry_days"]),
                    "annual_rainfall_anomaly_mm": round(float(latest["annual_rainfall_anomaly_mm"]), 2),
                    "isolation_forest": if_info,
                    "autoencoder": ae_info,
                    "drought_assessment": drought_eval,
                    "completeness": {
                        "has_complete_7d_window": bool(latest.get("has_complete_7d_window", False)),
                        "has_complete_14d_window": bool(latest.get("has_complete_14d_window", False)),
                        "has_complete_30d_window": bool(latest.get("has_complete_30d_window", False)),
                    },
                }
            )

        return {
            "status": "ok",
            "dates_aligned": len(resolved_dates) <= 1,
            "unique_observation_dates": sorted(resolved_dates),
            "districts": results,
        }

    def get_region_summary(self, region_name: str) -> dict[str, Any]:
        """Return canonical regional summary aligned with statewide analytics and 1.0 mm dry-day threshold."""
        key = (region_name or "").strip().casefold()
        if key not in REGION_GROUPS:
            return {"status": "not_found", "region": region_name}

        members = list(REGION_GROUPS[key])
        comp = self.compare_districts(members)
        ok_items = [d for d in comp["districts"] if d.get("status") == "ok"]
        if not ok_items:
            return {"status": "no_data", "region": key.title(), "districts": []}

        if_flagged = sorted(
            d["district"] for d in ok_items if bool(d.get("isolation_forest", {}).get("is_anomaly"))
        )
        ae_flagged = sorted(
            d["district"] for d in ok_items if bool(d.get("autoencoder", {}).get("is_anomaly"))
        )
        both_flagged = sorted(set(if_flagged) & set(ae_flagged))
        either_flagged = sorted(set(if_flagged) | set(ae_flagged))
        max_dry = max(int(d["consecutive_dry_days"]) for d in ok_items)
        max_dry_districts = sorted(
            d["district"] for d in ok_items if int(d["consecutive_dry_days"]) == max_dry
        )
        mean_7d = round(sum(float(d["rainfall_7d_mm"]) for d in ok_items) / len(ok_items), 2)

        return {
            "status": "ok",
            "region": key.title(),
            "district_count": len(ok_items),
            "expected_district_count": len(members),
            "dates_aligned": comp["dates_aligned"],
            "observation_date": comp["unique_observation_dates"][0] if comp["unique_observation_dates"] else None,
            "dry_day_threshold_mm": 1.0,
            "mean_7d_rainfall_mm": mean_7d,
            "max_consecutive_dry_days": max_dry,
            "max_dry_days_districts": max_dry_districts,
            "districts_ge_14_dry_days": sum(1 for d in ok_items if int(d["consecutive_dry_days"]) >= 14),
            "if_flagged_count": len(if_flagged),
            "ae_flagged_count": len(ae_flagged),
            "both_flagged_count": len(both_flagged),
            "if_flagged_districts": if_flagged,
            "ae_flagged_districts": ae_flagged,
            "both_flagged_districts": both_flagged,
            "either_flagged_districts": either_flagged,
            "districts": ok_items,
        }

    def get_anomaly_summary(self) -> dict[str, Any]:
        df = self._get_scores_frame()
        if df.empty:
            return {"status": "no_data"}

        latest = df.sort_values("observation_date").groupby("region_id", as_index=False).tail(1)
        latest_date = latest["observation_date"].max().date().isoformat()
        l_if = latest["isolation_forest_is_anomaly"].astype(bool)
        l_ae = latest["autoencoder_is_anomaly"].astype(bool)

        f_if = df["isolation_forest_is_anomaly"].astype(bool)
        f_ae = df["autoencoder_is_anomaly"].astype(bool)

        per_district_counts = (
            df.assign(
                if_flag=f_if.astype(int),
                ae_flag=f_ae.astype(int),
                either_flag=(f_if | f_ae).astype(int),
                both_flag=(f_if & f_ae).astype(int),
            )
            .groupby("region_id", as_index=False)[["if_flag", "ae_flag", "either_flag", "both_flag"]]
            .sum()
            .sort_values(["either_flag", "both_flag", "region_id"], ascending=[False, False, True])
        )

        return {
            "status": "ok",
            "eligible_districts": int(latest["region_id"].nunique()),
            "latest_observation": {
                "date": latest_date,
                "isolation_forest_flagged": int(l_if.sum()),
                "autoencoder_flagged": int(l_ae.sum()),
                "both_flagged": int((l_if & l_ae).sum()),
                "if_only": int((l_if & ~l_ae).sum()),
                "ae_only": int((~l_if & l_ae).sum()),
                "neither_flagged": int((~l_if & ~l_ae).sum()),
                "agreement_percentage": round(float((l_if == l_ae).mean() * 100), 2),
                "flagged_districts": {
                    "isolation_forest": sorted(latest.loc[l_if, "region_id"].astype(str).tolist()),
                    "autoencoder": sorted(latest.loc[l_ae, "region_id"].astype(str).tolist()),
                    "both": sorted(latest.loc[l_if & l_ae, "region_id"].astype(str).tolist()),
                    "either": sorted(latest.loc[l_if | l_ae, "region_id"].astype(str).tolist()),
                },
            },
            "full_period": {
                "date_start": df["observation_date"].min().date().isoformat(),
                "date_end": df["observation_date"].max().date().isoformat(),
                "total_observations": int(len(df)),
                "isolation_forest_flagged": int(f_if.sum()),
                "autoencoder_flagged": int(f_ae.sum()),
                "both_flagged": int((f_if & f_ae).sum()),
                "if_only": int((f_if & ~f_ae).sum()),
                "ae_only": int((~f_if & f_ae).sum()),
                "neither_flagged": int((~f_if & ~f_ae).sum()),
                "agreement_percentage": round(float((f_if == f_ae).mean() * 100), 2),
                "top_flagged_districts": per_district_counts.head(10).to_dict(orient="records"),
            },
        }


district_analytics = DistrictAnalytics()

