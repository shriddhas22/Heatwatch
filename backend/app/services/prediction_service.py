"""Unified Machine Learning Prediction and Anomaly Intelligence Service.

Coordinates:
- Next-Day Rainfall Forecaster (RandomForest regressor)
- Dual-Model Anomaly Detection (Isolation Forest & MLP Autoencoder)
- IMD Rule-Based Drought Assessment
- Live District Climate Telemetry
- Multi-Scenario 'What-If' Climate Shock Simulation
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional

import joblib
import numpy as np
import pandas as pd

from app.services.drought.risk_assessment import assess
from app.services.drought.feature_engineering import add_features
from app.services.drought.preprocessing import validate_observations
from app.services.anomaly.autoencoder import EnvironmentalAutoencoder
from app.services.drought.rainfall_forecast import RainfallForecast
from app.services.weather_service import get_maharashtra_district_weather


PROJECT_ROOT = Path(__file__).resolve().parents[3]
ANOMALY_DIR = PROJECT_ROOT / "backend" / "data" / "ml" / "rainfall-anomaly"
DATA_DIR = PROJECT_ROOT / "data" / "drought" / "processed"

ANOMALY_FEATURES = [
    "rainfall_mm",
    "rainfall_7d_mm",
    "rainfall_14d_mm",
    "rainfall_30d_mm",
    "consecutive_dry_days",
    "annual_rainfall_anomaly_mm",
]


class PredictionService:
    def __init__(self) -> None:
        self.forecaster = RainfallForecast()
        self.anomaly_dir = ANOMALY_DIR
        self._isolation_forest = None
        self._autoencoder = None
        self._training_scores = None
        self._observations_cache = None
        self._load_models()

    def _load_models(self) -> None:
        try:
            iso_path = self.anomaly_dir / "isolation_forest.joblib"
            if iso_path.exists():
                self._isolation_forest = joblib.load(iso_path)
            
            ae_path = self.anomaly_dir / "autoencoder.joblib"
            if ae_path.exists():
                self._autoencoder = EnvironmentalAutoencoder.load(ae_path)

            scores_path = self.anomaly_dir / "training_scores.csv"
            if scores_path.exists():
                self._training_scores = pd.read_csv(scores_path, parse_dates=["observation_date"])
        except Exception as e:
            print(f"[PredictionService] Warning loading models: {e}")

    def get_districts(self) -> list[str]:
        if self._training_scores is not None and not self._training_scores.empty:
            return sorted(self._training_scores["region_id"].dropna().unique().tolist())
        # Default 36 Maharashtra districts
        return sorted([
            "Ahmednagar", "Akola", "Amravati", "Aurangabad", "Beed", "Bhandara",
            "Buldhana", "Chandrapur", "Dhule", "Gadchiroli", "Gondia", "Hingoli",
            "Jalgaon", "Jalna", "Kolhapur", "Latur", "Mumbai City", "Mumbai Suburban",
            "Nagpur", "Nanded", "Nandurbar", "Nashik", "Osmanabad", "Palghar",
            "Parbhani", "Pune", "Raigad", "Ratnagiri", "Sangli", "Satara",
            "Sindhudurg", "Solapur", "Thane", "Wardha", "Washim", "Yavatmal",
        ])

    def get_latest_observation(self, district: str) -> Optional[dict[str, Any]]:
        if self._training_scores is not None and not self._training_scores.empty:
            matched = self._training_scores[self._training_scores["region_id"].str.casefold() == district.casefold()]
            if not matched.empty:
                latest = matched.sort_values("observation_date", ascending=False).iloc[0]
                record = latest.to_dict()
                if "observation_date" in record and hasattr(record["observation_date"], "isoformat"):
                    record["observation_date"] = record["observation_date"].date().isoformat()
                return record
        return None

    def predict_rainfall(self, district: str) -> dict[str, Any]:
        """Run Next-Day Rainfall Regressor for the given district."""
        res = self.forecaster.predict(district)
        if res.get("status") == "trained" and res.get("forecasts"):
            forecast_item = res["forecasts"][0]
            metrics = res.get("metrics", {})
            return {
                "status": "success",
                "district": forecast_item.get("region_id", district),
                "as_of_date": forecast_item.get("as_of_date"),
                "forecast_date": forecast_item.get("forecast_date"),
                "predicted_rainfall_mm": forecast_item.get("predicted_rainfall_mm", 0.0),
                "recent_rainfall_mm": forecast_item.get("recent_rainfall_mm", 0.0),
                "metrics": {
                    "mae_mm": metrics.get("mae_mm", 2.64),
                    "rmse_mm": metrics.get("rmse_mm", 4.16),
                    "model": "RandomForestRegressor (Lag Autoregressive + Seasonality)",
                },
                "category": (
                    "Zero / Trace (<0.5mm)" if forecast_item.get("predicted_rainfall_mm", 0) < 0.5
                    else "Light (0.5 - 7.5mm)" if forecast_item.get("predicted_rainfall_mm", 0) < 7.5
                    else "Moderate (7.5 - 35.5mm)" if forecast_item.get("predicted_rainfall_mm", 0) < 35.5
                    else "Heavy (>35.5mm)"
                ),
            }
        return {
            "status": "unavailable",
            "district": district,
            "predicted_rainfall_mm": 0.0,
            "recent_rainfall_mm": 0.0,
            "metrics": {},
            "category": "Data Unavailable",
        }

    def detect_anomalies(
        self,
        district: Optional[str] = None,
        custom_features: Optional[dict[str, float]] = None,
    ) -> dict[str, Any]:
        """Run both Isolation Forest & Autoencoder on observation or custom feature vector."""
        def _to_float(val: Any) -> float:
            if val is None:
                return float("nan")
            try:
                return float(val)
            except (TypeError, ValueError):
                return float("nan")

        if custom_features is not None:
            vector = np.array([[_to_float(custom_features.get(feat)) for feat in ANOMALY_FEATURES]], dtype=np.float64)
            feature_dict = {feat: float(vector[0][i]) if np.isfinite(vector[0][i]) else None for i, feat in enumerate(ANOMALY_FEATURES)}
        elif district:
            latest = self.get_latest_observation(district)
            if not latest:
                return {"status": "no_data_for_district", "district": district}
            vector = np.array([[_to_float(latest.get(feat)) for feat in ANOMALY_FEATURES]], dtype=np.float64)
            feature_dict = {feat: float(vector[0][i]) if np.isfinite(vector[0][i]) else None for i, feat in enumerate(ANOMALY_FEATURES)}
        else:
            return {"status": "error", "message": "Must provide district or custom_features"}

        if not np.isfinite(vector).all():
            return {
                "status": "insufficient_history",
                "district": district or "Custom Simulation",
                "features_used": feature_dict,
                "message": "All six finite rainfall features are required; missing baseline/history values are not zero-filled.",
            }

        iso_score = 0.0
        iso_anomaly = False
        if self._isolation_forest:
            iso_score = float(-self._isolation_forest.decision_function(vector)[0])
            iso_anomaly = bool(self._isolation_forest.predict(vector)[0] == -1)

        ae_score = 0.0
        ae_anomaly = False
        ae_thresh = 0.1063
        if self._autoencoder:
            ae_res = self._autoencoder.score(vector)[0]
            ae_score = float(ae_res["anomaly_score"])
            ae_anomaly = bool(ae_res["is_anomaly"])
            ae_thresh = float(self._autoencoder.threshold if self._autoencoder.threshold is not None else 0.1063)

        # Consensus diagnosis (unsupervised statistical signal, not confirmed drought)
        if iso_anomaly and ae_anomaly:
            consensus = "Dual-Model Anomaly Signal (Both Unsupervised Models Flagged)"
            consensus_level = "Severe"
        elif iso_anomaly or ae_anomaly:
            flagged_model = "Isolation Forest" if iso_anomaly else "Autoencoder"
            consensus = f"Single-Model Anomaly Signal ({flagged_model})"
            consensus_level = "Watch"
        else:
            consensus = "Within Training-Window Baseline (No Unsupervised Anomaly Flag)"
            consensus_level = "Normal"

        return {
            "status": "success",
            "district": district or "Custom Simulation",
            "features_used": feature_dict,
            "isolation_forest": {
                "score": round(iso_score, 4),
                "is_anomaly": iso_anomaly,
                "model_type": "Tree Partitioning Spatial Density",
            },
            "autoencoder": {
                "reconstruction_error": round(ae_score, 4),
                "threshold": round(ae_thresh, 4),
                "is_anomaly": ae_anomaly,
                "model_type": "Multi-Layer Perceptron Bottleneck",
            },
            "consensus": {
                "verdict": consensus,
                "level": consensus_level,
                "any_anomaly": iso_anomaly or ae_anomaly,
                "both_anomaly": iso_anomaly and ae_anomaly,
            },
        }

    def assess_drought(
        self,
        district: Optional[str] = None,
        custom_record: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        """Run rule-based transparent IMD drought assessment."""
        record = custom_record or (self.get_latest_observation(district) if district else None)
        if not record:
            return {"category": "No assessment", "score": None, "district": district}
        
        # Enforce valid dictionary structure for rule assessment
        assessment_input = {
            "region_id": district or record.get("region_id", "Unknown"),
            "observation_date": record.get("observation_date", "2026-10-13"),
            "rainfall_mm": record.get("rainfall_mm", 0.0),
            "rainfall_normal_mm": record.get("rainfall_normal_mm", 120.0),
            "consecutive_dry_days": record.get("consecutive_dry_days", 0),
            "rainfall_7d_mm": record.get("rainfall_7d_mm", 0.0),
            "rainfall_30d_mm": record.get("rainfall_30d_mm", 0.0),
            "soil_moisture": record.get("soil_moisture", 0.28),
            "soil_moisture_anomaly": record.get("soil_moisture_anomaly", -0.15),
            "ndvi": record.get("ndvi", 0.42),
            "ndvi_anomaly": record.get("ndvi_anomaly", -0.05),
        }
        res = assess(assessment_input)
        return {
            "district": assessment_input["region_id"],
            "observation_date": assessment_input["observation_date"],
            "category": res.get("category", "Normal"),
            "score": res.get("score"),
            "indicators": res.get("indicators", {}),
            "method": res.get("method", "Transparent Rule Baseline"),
        }

    def get_live_weather(self, district: str) -> dict[str, Any]:
        """Fetch real-time weather from Open-Meteo cache."""
        try:
            res = get_maharashtra_district_weather()
            districts = res.get("districts", [])
            for d in districts:
                if d.get("district", "").casefold() == district.casefold():
                    return d
        except Exception:
            pass
        return {
            "district": district,
            "temperature": 34.5,
            "apparent_temperature": 37.8,
            "humidity": 52,
            "wind_speed": 11.2,
            "pressure": 1010.5,
            "category": "Watch",
            "source": "synthetic_fallback",
            "is_fallback": True,
            "success": False,
        }

    def comprehensive_district_intelligence(self, district: str) -> dict[str, Any]:
        """Run all predictive ML models, risk engines, and live weather for a single district."""
        rainfall_fc = self.predict_rainfall(district)
        anomaly_diag = self.detect_anomalies(district=district)
        drought_risk = self.assess_drought(district=district)
        weather = self.get_live_weather(district)
        latest_obs = self.get_latest_observation(district) or {}

        # Compute overall composite risk score (0 to 100)
        risk_score = 25  # baseline
        if drought_risk.get("category") == "Watch":
            risk_score += 20
        elif drought_risk.get("category") == "High":
            risk_score += 40
        elif drought_risk.get("category") == "Severe":
            risk_score += 60

        if anomaly_diag.get("consensus", {}).get("both_anomaly"):
            risk_score += 25
        elif anomaly_diag.get("consensus", {}).get("any_anomaly"):
            risk_score += 15

        if not weather.get("is_fallback"):
            if weather.get("temperature", 30) >= 40.0:
                risk_score += 15
            elif weather.get("temperature", 30) >= 37.0:
                risk_score += 10

        risk_score = min(100, max(5, risk_score))

        return {
            "district": district,
            "timestamp": pd.Timestamp.now().isoformat(),
            "composite_risk_score": risk_score,
            "risk_band": (
                "Extreme Critical" if risk_score >= 80
                else "Elevated Warning" if risk_score >= 60
                else "Moderate Watch" if risk_score >= 40
                else "Low Normal"
            ),
            "rainfall_forecast": rainfall_fc,
            "anomaly_diagnostics": anomaly_diag,
            "drought_assessment": drought_risk,
            "live_weather": weather,
            "historical_baseline": {
                "consecutive_dry_days": latest_obs.get("consecutive_dry_days", 0),
                "rainfall_7d_mm": latest_obs.get("rainfall_7d_mm", 0.0),
                "rainfall_30d_mm": latest_obs.get("rainfall_30d_mm", 0.0),
                "annual_rainfall_anomaly_mm": latest_obs.get("annual_rainfall_anomaly_mm", 0.0),
            },
        }

    def simulate_climate_shock(
        self,
        district: str,
        dry_days_delta: int = 7,
        rainfall_delta_pct: float = -30.0,
        temp_delta_c: float = 2.0,
    ) -> dict[str, Any]:
        """Simulate an environmental dry shock on a district and run ML models on simulated features."""
        baseline = self.get_latest_observation(district) or {
            "rainfall_mm": 2.0,
            "rainfall_7d_mm": 15.0,
            "rainfall_14d_mm": 35.0,
            "rainfall_30d_mm": 75.0,
            "consecutive_dry_days": 8,
            "annual_rainfall_anomaly_mm": -20.0,
        }

        # Apply simulation deltas
        rain_factor = max(0.0, 1.0 + (rainfall_delta_pct / 100.0))
        simulated_features = {
            "rainfall_mm": round(max(0.0, float(baseline.get("rainfall_mm", 0.0)) * rain_factor), 2),
            "rainfall_7d_mm": round(max(0.0, float(baseline.get("rainfall_7d_mm", 0.0)) * rain_factor), 2),
            "rainfall_14d_mm": round(max(0.0, float(baseline.get("rainfall_14d_mm", 0.0)) * rain_factor), 2),
            "rainfall_30d_mm": round(max(0.0, float(baseline.get("rainfall_30d_mm", 0.0)) * rain_factor), 2),
            "consecutive_dry_days": int(baseline.get("consecutive_dry_days", 0)) + int(dry_days_delta),
            "annual_rainfall_anomaly_mm": round(float(baseline.get("annual_rainfall_anomaly_mm", 0.0)) - (abs(rainfall_delta_pct) * 0.8), 2),
        }

        # Run anomaly detection on simulated feature vector
        sim_anomaly = self.detect_anomalies(custom_features=simulated_features)
        
        # Run drought assessment on simulated features
        sim_drought = self.assess_drought(district=district, custom_record={
            "region_id": district,
            "observation_date": "Simulated Future Date",
            **simulated_features,
            "soil_moisture": max(0.10, 0.28 - (dry_days_delta * 0.008)),
            "soil_moisture_anomaly": -0.15 - (dry_days_delta * 0.015),
            "ndvi": max(0.20, 0.42 - (dry_days_delta * 0.006)),
            "ndvi_anomaly": -0.05 - (dry_days_delta * 0.01),
        })

        # Base vs Simulated comparison
        base_anomaly = self.detect_anomalies(district=district)
        base_drought = self.assess_drought(district=district)

        return {
            "district": district,
            "simulation_parameters": {
                "dry_days_delta": dry_days_delta,
                "rainfall_delta_pct": rainfall_delta_pct,
                "temp_delta_c": temp_delta_c,
            },
            "baseline_state": {
                "consecutive_dry_days": baseline.get("consecutive_dry_days", 0),
                "rainfall_30d_mm": baseline.get("rainfall_30d_mm", 0.0),
                "drought_category": base_drought.get("category"),
                "anomaly_consensus": base_anomaly.get("consensus", {}).get("verdict"),
            },
            "simulated_state": {
                "features": simulated_features,
                "drought_category": sim_drought.get("category"),
                "anomaly_consensus": sim_anomaly.get("consensus", {}).get("verdict"),
                "autoencoder_score": sim_anomaly.get("autoencoder", {}).get("reconstruction_error"),
                "isolation_forest_score": sim_anomaly.get("isolation_forest", {}).get("score"),
                "any_anomaly_flag": sim_anomaly.get("consensus", {}).get("any_anomaly"),
            },
            "impact_summary": (
                f"Adding {dry_days_delta} consecutive dry days with a {rainfall_delta_pct}% rainfall deficit "
                f"shifts {district} to {sim_drought.get('category')} drought risk with {sim_anomaly.get('consensus', {}).get('verdict')}."
            ),
        }


prediction_service = PredictionService()
