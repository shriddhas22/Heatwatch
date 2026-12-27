"""Main FastAPI application and local demo API."""
import asyncio
import json
import re
from collections import Counter
from datetime import date, datetime, timedelta
from typing import Any, Optional
from fastapi import FastAPI, Depends, HTTPException, Query, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import func
from sqlalchemy.orm import Session
from app.config import settings
from app.db import init_db, get_db
from app import models
from app.auth import create_access_token, verify_password, decode_token
from app.schemas import AdvisoryGenerateRequest, AdvisoryApprovalRequest, LoginRequest
from app.utils import calculate_heat_index
from app.services.weather_service import (
    WeatherServiceError,
    get_current_weather,
    get_historical_weather,
    get_maharashtra_district_weather,
    get_maharashtra_weather,
)
from app.api.drought import router as drought_router
from app.api.heatwave import router as heatwave_router
from app.api.historical_rainfall import router as historical_rainfall_router

# Initialize FastAPI app
app = FastAPI(
    title=settings.app_name,
    description="Rainfall Anomaly Detection and Pattern Analysis Platform",
    version="1.0.0",
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Allow all origins for local development
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(drought_router)
app.include_router(heatwave_router)
app.include_router(historical_rainfall_router)


oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login", auto_error=False)
SOCIAL_DATASET_ID = "heatwave-twitter-search"
SYNTHETIC_SOCIAL_DATASET_ID = "synthetic-social-demo"
SOCIAL_STOP_WORDS = {
    "about", "after", "again", "against", "also", "because", "been", "before",
    "being", "between", "could", "does", "doing", "down", "each", "from",
    "have", "having", "here", "hers", "him", "into", "its", "just", "more",
    "most", "other", "over", "same", "some", "such", "than", "that", "them",
    "then", "there", "these", "they", "this", "those", "through", "under",
    "very", "what", "when", "where", "which", "while", "will", "with", "would",
    "your", "you", "are", "and", "but", "for", "not", "the", "was", "were",
    "who", "why", "how", "our", "out", "too", "has", "had", "his", "her",
    "she", "him", "you", "all", "can", "did", "don", "got", "let", "may",
    "one", "two", "use", "get", "now", "off", "any", "its", "via", "www",
    "com", "http", "https", "twitter", "t", "co", "rt", "heat", "wave",
    "heatwave", "india", "amp", "bit", "ly", "pic", "dlvr",
}


@app.on_event("startup")
async def startup_event():
    """Initialize database on app startup."""
    init_db()
    print("Database initialized")


def serialize(model):
    """Return a JSON-safe representation without exposing ORM internals."""
    return {column.name: getattr(model, column.name) for column in model.__table__.columns}


def current_user(token: Optional[str], db: Session):
    if not token:
        return None
    payload = decode_token(token)
    return db.query(models.User).filter(models.User.id == (payload or {}).get("user_id")).first()


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {
        "status": "ok",
        "app": settings.app_name,
        "version": "1.0.0",
        "timestamp": datetime.utcnow().isoformat(),
        "demo_mode": True,
        "simulated_data": True,
    }


@app.get("/")
async def root():
    """Root endpoint."""
    return {
        "message": "Rainfall Anomaly Detection and Pattern Analysis API",
        "docs": "/docs",
        "openapi": "/openapi.json",
    }

@app.get("/weather/current")
def current_weather(
    latitude: float = Query(...),
    longitude: float = Query(...)
):
    """Get model-based near-real-time weather from Open-Meteo."""
    try:
        return get_current_weather(latitude, longitude)
    except WeatherServiceError as exc:
        raise HTTPException(
            status_code=502,
            detail="Unable to fetch current weather from Open-Meteo.",
        ) from exc


@app.get("/weather/maharashtra")
def maharashtra_weather():
    """Get model-based near-real-time weather for predefined Maharashtra locations."""
    result = get_maharashtra_weather()
    if not result["locations"]:
        raise HTTPException(
            status_code=502,
            detail={
                "message": "Weather data unavailable for all Maharashtra locations.",
                "failed_locations": result["failed_locations"],
            },
        )
    return result


@app.get("/weather/districts")
def maharashtra_district_weather():
    """Get current model-based weather for Maharashtra's 36 districts using representative coordinates."""
    result = get_maharashtra_district_weather()
    if not result["districts"]:
        raise HTTPException(
            status_code=502,
            detail={
                "message": "Weather data unavailable for all Maharashtra districts.",
                "failed_districts": result["failed_districts"],
            },
        )
    return result


@app.get("/weather/historical")
def historical_weather(
    latitude: float = Query(...),
    longitude: float = Query(...),
    start_date: str = Query(..., description="YYYY-MM-DD"),
    end_date: str = Query(..., description="YYYY-MM-DD"),
):
    """Get historical weather data from Open-Meteo for a date range."""
    try:
        return get_historical_weather(latitude, longitude, start_date, end_date)
    except WeatherServiceError as exc:
        raise HTTPException(
            status_code=502,
            detail="Unable to fetch historical weather from Open-Meteo.",
        ) from exc


@app.post("/auth/login")
def login(request: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(models.User).filter(models.User.email == request.email).first()
    if not user or not verify_password(request.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid demo credentials")
    return {"access_token": create_access_token({"user_id": user.id, "email": user.email, "role": user.role}),
            "token_type": "bearer", "user": {"id": user.id, "email": user.email, "role": user.role}}


@app.get("/stations")
def stations(db: Session = Depends(get_db)):
    return [serialize(item) for item in db.query(models.Station).order_by(models.Station.name).all()]


@app.get("/observations")
def observations(station_id: Optional[int] = None, limit: int = Query(100, le=500), db: Session = Depends(get_db)):
    query = db.query(models.Observation).order_by(models.Observation.timestamp.desc())
    if station_id:
        query = query.filter(models.Observation.station_id == station_id)
    return [serialize(item) for item in query.limit(limit).all()]


@app.get("/forecasts")
def forecasts(region: Optional[str] = None, db: Session = Depends(get_db)):
    query = db.query(models.Forecast).order_by(models.Forecast.timestamp.desc(), models.Forecast.day_ahead)
    if region:
        query = query.filter(models.Forecast.region == region)
    return [serialize(item) for item in query.limit(100).all()]


@app.get("/social/posts")
def social_posts(
    response: Response,
    region: Optional[str] = None,
    sentiment: Optional[str] = None,
    language: Optional[str] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    q: Optional[str] = Query(None, min_length=1, max_length=200),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    if q:
        raise HTTPException(
            status_code=403,
            detail="Tweet text search is disabled because the archive's redistribution terms are undocumented.",
        )
    archive_exists = (
        db.query(models.SocialPost.id)
        .filter(
            models.SocialPost.source_dataset == SOCIAL_DATASET_ID,
            models.SocialPost.source_version != "local-seed",
        )
        .first()
        is not None
    )
    if archive_exists:
        query = db.query(models.SocialPost).filter(
            models.SocialPost.source_dataset == SOCIAL_DATASET_ID,
            models.SocialPost.source_version != "local-seed",
        )
    else:
        query = db.query(models.SocialPost).filter(
            models.SocialPost.source_dataset.in_([SOCIAL_DATASET_ID, SYNTHETIC_SOCIAL_DATASET_ID])
        )
    query = query.order_by(models.SocialPost.timestamp.desc(), models.SocialPost.id.desc())
    if region:
        query = query.filter(models.SocialPost.region == region)
    if sentiment:
        query = query.filter(models.SocialPost.sentiment == sentiment.lower())
    if language:
        query = query.filter(models.SocialPost.language == language.lower())
    if start_date:
        query = query.filter(models.SocialPost.timestamp >= datetime.combine(start_date, datetime.min.time()))
    if end_date:
        query = query.filter(models.SocialPost.timestamp < datetime.combine(end_date + timedelta(days=1), datetime.min.time()))
    if start_date and end_date and start_date > end_date:
        raise HTTPException(status_code=422, detail="start_date must be on or before end_date")
    response.headers["X-Total-Count"] = str(query.count())
    response.headers["X-Offset"] = str(offset)
    response.headers["X-Limit"] = str(limit)
    items = query.offset(offset).limit(limit).all()
    records = []
    for item in items:
        record = serialize(item)
        record["text"] = None
        record["source_id"] = None
        record["source_files"] = None
        records.append(record)
    return records


@app.get("/social/overview")
def social_overview(db: Session = Depends(get_db)):
    archive_posts = db.query(models.SocialPost).filter(
        models.SocialPost.source_dataset == SOCIAL_DATASET_ID,
        models.SocialPost.source_version != "local-seed",
    )
    archive_total = archive_posts.count()
    is_synthetic_demo = archive_total == 0
    if is_synthetic_demo:
        posts = db.query(models.SocialPost).filter(
            models.SocialPost.source_dataset.in_([SOCIAL_DATASET_ID, SYNTHETIC_SOCIAL_DATASET_ID])
        )
        total = posts.count()
        sentiment_counts = dict(
            db.query(models.SocialPost.sentiment, func.count(models.SocialPost.id))
            .filter(models.SocialPost.source_dataset.in_([SOCIAL_DATASET_ID, SYNTHETIC_SOCIAL_DATASET_ID]))
            .group_by(models.SocialPost.sentiment)
            .all()
        )
    else:
        posts = archive_posts
        total = archive_total
        sentiment_counts = dict(
            db.query(models.SocialPost.sentiment, func.count(models.SocialPost.id))
            .filter(
                models.SocialPost.source_dataset == SOCIAL_DATASET_ID,
                models.SocialPost.source_version != "local-seed",
            )
            .group_by(models.SocialPost.sentiment)
            .all()
        )
    term_counts: Counter[str] = Counter()
    month_counts: Counter[str] = Counter()
    year_counts: Counter[int] = Counter()
    timestamps: list[datetime] = []
    for post in posts.with_entities(
        models.SocialPost.text,
        models.SocialPost.sentiment,
        models.SocialPost.timestamp,
    ).yield_per(1000):
        text = re.sub(r"https?://\S+|www\.\S+", " ", post.text or "", flags=re.IGNORECASE)
        term_counts.update(
            term.lower()
            for term in re.findall(r"[A-Za-z]{3,}", text)
            if term.lower() not in SOCIAL_STOP_WORDS
        )
        if post.timestamp:
            timestamps.append(post.timestamp)
            month_counts[post.timestamp.strftime("%Y-%m")] += 1
            year_counts[post.timestamp.year] += 1
    monthly_counts = []
    if timestamps:
        current_month = min(timestamps).replace(day=1)
        end_month = max(timestamps).replace(day=1)
        while current_month <= end_month:
            month_key = current_month.strftime("%Y-%m")
            monthly_counts.append({"month": month_key, "count": month_counts[month_key]})
            current_month = (
                current_month.replace(year=current_month.year + 1, month=1)
                if current_month.month == 12
                else current_month.replace(month=current_month.month + 1)
            )
    yearly_counts = [
        {"year": year, "count": year_counts[year]}
        for year in range(min(year_counts), max(year_counts) + 1)
    ] if year_counts else []
    dataset_meta = (
        {
            "id": SYNTHETIC_SOCIAL_DATASET_ID,
            "name": "Synthetic demonstration social posts",
            "source_revision": "backend/simulators/seed_db.py (local-seed)",
            "platform": "Synthetic Demo",
            "language": "en",
            "source_path": "backend/simulators/seed_db.py",
            "license": "Local demonstration seed only",
            "description": "Locally seeded demonstration posts for UI preview; not the historical 2010–2017 Twitter archive.",
            "limitations": [
                "These records are synthetic demonstration posts generated by seed_db.py.",
                "To load the 2010–2017 Twitter archive, run scripts.import_heatwave_twitter with the workbook archive.",
            ],
        }
        if is_synthetic_demo and total > 0
        else {
            "id": SOCIAL_DATASET_ID,
            "name": "Heatwave-related Twitter search archive",
            "source_revision": "locally provided Excel workbooks; source release not documented",
            "platform": "Twitter",
            "language": "not provided",
            "source_path": "data/social/Twitter/List/",
            "license": "not provided with the extracted archive",
            "description": "Tweets collected in monthly workbooks for the search phrases “heat wave india” and “heatwave india”.",
            "limitations": [
                "The provided files include no tweet IDs, author handles, post-level location, or engagement fields.",
                "The original collector, collection method, timestamp timezone, citation, and dataset license are not documented in the archive.",
                "Tweet text is retained locally for analysis but removed from API responses; text search and examples are disabled.",
                "Keyword relevance to India does not establish that a tweet originated in India or Maharashtra.",
                "Keyword-search results are not a representative sample of public opinion and may include duplicates or query bias.",
            ],
        }
    )
    return {
        "dataset": dataset_meta,
        "total": total,
        "source_record_count": total,
        "sentiment_method": {
            "name": "VADER",
            "version": "3.3.2",
            "thresholds": "compound >= 0.05 positive; <= -0.05 negative; otherwise neutral",
            "note": "Application-calculated exploratory scores; English-oriented, not language-verified, and not validated on this archive.",
        },
        "sentiment_counts": {
            key: sentiment_counts.get(key, 0)
            for key in ("positive", "neutral", "negative")
        },
        "date_range": {
            "start": min(timestamps).date().isoformat() if timestamps else None,
            "end": max(timestamps).date().isoformat() if timestamps else None,
        },
        "monthly_counts": monthly_counts,
        "yearly_counts": yearly_counts,
        "top_terms": [
            {"term": term, "count": count}
            for term, count in term_counts.most_common(15)
        ],
    }


@app.get("/advisories")
def advisories(db: Session = Depends(get_db)):
    return [serialize(item) for item in db.query(models.Advisory).order_by(models.Advisory.timestamp.desc()).limit(100).all()]


def _evaluate_observation_freshness(
    obs_date_val: Any,
    reference_dt: datetime,
    max_age_days: int,
) -> dict[str, Any]:
    """Classify observation freshness relative to advisory generation time."""
    if not obs_date_val:
        return {"status": "missing", "observation_date": None, "age_days": None, "max_age_days": max_age_days}
    try:
        if isinstance(obs_date_val, date) and not isinstance(obs_date_val, datetime):
            parsed = obs_date_val
        elif isinstance(obs_date_val, datetime):
            parsed = obs_date_val.date()
        else:
            parsed = date.fromisoformat(str(obs_date_val)[:10])
    except ValueError:
        return {"status": "missing", "observation_date": None, "age_days": None, "max_age_days": max_age_days}

    age_days = (reference_dt.date() - parsed).days
    status = "fresh" if age_days <= max_age_days else "stale"
    return {
        "status": status,
        "observation_date": parsed.isoformat(),
        "age_days": age_days,
        "max_age_days": max_age_days,
    }


@app.post("/advisories/generate")
def generate_advisory(request: AdvisoryGenerateRequest, token: Optional[str] = Depends(oauth2_scheme), db: Session = Depends(get_db)):
    from app.services.drought.district_analytics import district_analytics

    user = current_user(token, db)
    advisory_type = (request.advisory_type or "heatwave").strip().lower()
    if advisory_type not in {"heatwave", "rainfall"}:
        advisory_type = "heatwave"

    resolved_region = district_analytics.resolve_district_name(request.region)
    if resolved_region["status"] == "ambiguous":
        raise HTTPException(
            status_code=400,
            detail=f"{resolved_region['message']} Please select Mumbai City or Mumbai Suburban.",
        )
    target_region = resolved_region["canonical"] if resolved_region["status"] == "resolved" else request.region.strip()

    now_utc = datetime.utcnow()
    valid_to = now_utc + timedelta(days=1)

    stakeholder_actions = {
        "heatwave": {
            "Citizens": "Stay hydrated; avoid direct sun between 12:00 PM and 4:00 PM; check on older adults, children, and outdoor workers.",
            "Farmers": "Schedule field work and irrigation before sunrise or after sunset; provide shaded water for livestock.",
            "Health": "Prepare ORS hydration corners and heat-stress triage protocols; monitor vulnerable admissions.",
            "Municipal": "Activate shaded cooling shelters, public drinking water points, and daytime outdoor-work advisories.",
        },
        "rainfall": {
            "Citizens": "Monitor local water-supply bulletins; conserve household water during extended dry spells or avoid waterlogged routes during heavy rain.",
            "Farmers": "Adopt moisture-conservation mulching during dry spells; align sowing/irrigation with verified IMD district advisories.",
            "Health": "Monitor water quality and vector-borne risk following sudden precipitation anomalies.",
            "Municipal": "Inspect drainage/reservoir levels and coordinate water-tanker contingency plans if dry streaks persist.",
        },
    }
    actions = stakeholder_actions[advisory_type].get(
        request.target_stakeholder,
        stakeholder_actions[advisory_type]["Citizens"],
    )

    supporting_observations = ""
    relevant_evidence = ""
    potential_implications = ""
    data_sources_and_limitations = ""
    situation_overview = ""

    if advisory_type == "rainfall":
        from app.services.prediction_service import prediction_service

        latest_obs = prediction_service.get_latest_observation(target_region)
        anomaly_diag = prediction_service.detect_anomalies(district=target_region)
        drought_eval = prediction_service.assess_drought(district=target_region)
        freshness = _evaluate_observation_freshness(
            latest_obs.get("observation_date") if latest_obs else None,
            now_utc,
            settings.advisory_max_observation_age_days,
        )

        if latest_obs and anomaly_diag.get("status") == "success" and freshness["status"] == "fresh":
            obs_date = freshness["observation_date"]
            age_days = freshness["age_days"]
            rain_mm = latest_obs.get("rainfall_mm")
            rain_7d = latest_obs.get("rainfall_7d_mm")
            rain_30d = latest_obs.get("rainfall_30d_mm")
            dry_days = latest_obs.get("consecutive_dry_days")
            if_info = anomaly_diag.get("isolation_forest", {})
            ae_info = anomaly_diag.get("autoencoder", {})
            consensus = anomaly_diag.get("consensus", {})

            supporting_observations = (
                f"Latest verified record ({obs_date}, {age_days} day(s) old): daily rainfall {rain_mm} mm, "
                f"7-day total {rain_7d} mm, 30-day partial accumulation {rain_30d} mm, "
                f"consecutive dry days (<=1 mm/day): {dry_days}."
            )
            relevant_evidence = (
                f"Dual-model anomaly diagnostic ({obs_date}): {consensus.get('verdict')} "
                f"(Isolation Forest score={if_info.get('score')}, flagged={if_info.get('is_anomaly')}; "
                f"Autoencoder MSE={ae_info.get('reconstruction_error')} vs threshold={ae_info.get('threshold')}, "
                f"flagged={ae_info.get('is_anomaly')}). Rule-based baseline category: {drought_eval.get('category')}."
            )
            situation_overview = (
                f"Rainfall anomaly advisory for {target_region} ({request.severity} level) "
                f"based on current IMD district rainfall records through {obs_date} (data age: {age_days} day(s))."
            )
            domain_title = "Rainfall Anomaly Advisory"
            prefix = {"hi": "वर्षा विसंगती इशारा", "mr": "पाऊस विसंगती इशारा"}.get(request.language, domain_title)
        elif latest_obs and anomaly_diag.get("status") == "success" and freshness["status"] == "stale":
            obs_date = freshness["observation_date"]
            age_days = freshness["age_days"]
            rain_mm = latest_obs.get("rainfall_mm")
            rain_7d = latest_obs.get("rainfall_7d_mm")
            rain_30d = latest_obs.get("rainfall_30d_mm")
            dry_days = latest_obs.get("consecutive_dry_days")
            if_info = anomaly_diag.get("isolation_forest", {})
            ae_info = anomaly_diag.get("autoencoder", {})
            consensus = anomaly_diag.get("consensus", {})

            supporting_observations = (
                f"Historical observation ({obs_date}, {age_days} days old — STALE relative to {now_utc.date().isoformat()}): "
                f"daily rainfall {rain_mm} mm, 7-day total {rain_7d} mm, 30-day partial accumulation {rain_30d} mm, "
                f"consecutive dry days (<=1 mm/day): {dry_days}."
            )
            relevant_evidence = (
                f"Historical dual-model diagnostic ({obs_date}, {age_days} days old; does NOT justify current operational severity): "
                f"{consensus.get('verdict')} (Isolation Forest score={if_info.get('score')}, flagged={if_info.get('is_anomaly')}; "
                f"Autoencoder MSE={ae_info.get('reconstruction_error')} vs threshold={ae_info.get('threshold')}, "
                f"flagged={ae_info.get('is_anomaly')}). Historical rule-based category: {drought_eval.get('category')}."
            )
            situation_overview = (
                f"Historical Rainfall Analysis / Insufficient-Current-Data Draft for {target_region} "
                f"(requested {request.severity} level). Latest verified observation is from {obs_date} "
                f"({age_days} days old, exceeding the {settings.advisory_max_observation_age_days}-day freshness threshold); "
                "this draft does NOT represent current rainfall conditions or a current operational alert."
            )
            domain_title = "Historical Rainfall Analysis (Stale Observation)"
            prefix = f"Historical Rainfall Analysis (Observation {obs_date}, {age_days}d old — Insufficient Current Data)"
        else:
            supporting_observations = (
                f"No verified district rainfall observations are currently loaded for '{target_region}'."
            )
            relevant_evidence = (
                "Dual-model rainfall anomaly scores are unavailable for this region; no observations were invented."
            )
            situation_overview = (
                f"Insufficient-Current-Data Draft for {target_region} (requested {request.severity} level) "
                "prepared without verified district rainfall observations."
            )
            domain_title = "Rainfall Draft (Insufficient Current Data)"
            prefix = "Insufficient-Current-Data Rainfall Draft"

        potential_implications = (
            "Sustained dry spells or sharp precipitation deviations may affect soil moisture, sowing schedules, "
            "and local water availability for the target stakeholder group."
        )
        data_sources_and_limitations = (
            "Source: IMD district daily rainfall dataset (maharashtra_rainfall.csv) and unsupervised Isolation Forest / "
            f"Autoencoder models. Freshness: status={freshness['status']} (observation_date={freshness['observation_date']}, "
            f"age_days={freshness['age_days']}, threshold={freshness['max_age_days']} days). "
            "Limitation: Unsupervised anomaly flags indicate statistical rainfall deviations, not confirmed drought events, "
            "and stale or missing observations cannot justify current operational severity or official IMD declarations."
        )
    else:
        from app.api.heatwave import get_baseline_index
        from app.services.heatwave import DailyTemperatureObservation, evaluate_district_series
        from app.services.weather_service import get_maharashtra_district_daily_tmax

        baseline = get_baseline_index()
        screened_note = None
        try:
            daily_payload = get_maharashtra_district_daily_tmax()
            matched = next(
                (d for d in daily_payload.get("districts", []) if d.get("district", "").casefold() == target_region.casefold()),
                None,
            )
        except Exception:
            matched = None

        if matched and not matched.get("is_fallback") and baseline:
            series = [
                DailyTemperatureObservation(
                    district=matched["district"],
                    observation_date=date.fromisoformat(item["date"][:10]),
                    tmax_c=item.get("tmax_c"),
                    source=matched.get("source", "open_meteo_forecast_daily"),
                    is_fallback=False,
                )
                for item in matched.get("daily", [])
                if isinstance(item.get("date"), str)
            ]
            if series:
                latest_hw = evaluate_district_series(series, baseline)[-1]
                screened_note = latest_hw

        freshness = _evaluate_observation_freshness(
            screened_note.observation_date if screened_note and screened_note.tmax_c is not None else None,
            now_utc,
            settings.advisory_max_observation_age_days,
        )

        if screened_note and screened_note.tmax_c is not None and freshness["status"] == "fresh":
            dep_str = (
                f"{screened_note.departure_c:+.1f} C"
                if screened_note.departure_c is not None
                else "Unavailable"
            )
            norm_str = (
                f"{screened_note.normal_tmax_c:.1f} C"
                if screened_note.normal_tmax_c is not None
                else "Unavailable"
            )
            supporting_observations = (
                f"Open-Meteo daily Tmax ({screened_note.observation_date.isoformat()}, {freshness['age_days']} day(s) old): "
                f"{screened_note.tmax_c:.1f} C at representative coordinate; "
                f"provisional 1991-2020 normal Tmax: {norm_str}; departure: {dep_str}."
            )
            relevant_evidence = (
                f"District Heatwave Screening Indicator (IMD-criteria-based): {screened_note.classification} "
                f"({screened_note.region_type} threshold, consecutive qualifying days: {screened_note.consecutive_days})."
            )
            situation_overview = (
                f"Heatwave screening advisory for {target_region} ({request.severity} level) "
                f"grounded in current Open-Meteo daily Tmax ({freshness['observation_date']}) and provisional 1991-2020 baseline."
            )
            domain_title = "Heatwave Screening Advisory"
            prefix = {"hi": "उष्णतेची लाट तपासणी इशारा", "mr": "उष्णतेच्या लाटेचा इशारा"}.get(request.language, domain_title)
        elif screened_note and screened_note.tmax_c is not None and freshness["status"] == "stale":
            dep_str = (
                f"{screened_note.departure_c:+.1f} C"
                if screened_note.departure_c is not None
                else "Unavailable"
            )
            supporting_observations = (
                f"Historical Open-Meteo daily Tmax ({screened_note.observation_date.isoformat()}, {freshness['age_days']} days old — STALE): "
                f"{screened_note.tmax_c:.1f} C; departure: {dep_str}."
            )
            relevant_evidence = (
                f"Historical Heatwave Screening Indicator ({screened_note.observation_date.isoformat()}, {freshness['age_days']} days old; "
                f"does NOT justify current operational severity): {screened_note.classification}."
            )
            situation_overview = (
                f"Historical Heatwave Screening Analysis / Insufficient-Current-Data Draft for {target_region} "
                f"(requested {request.severity} level). Latest observation ({freshness['observation_date']}) is {freshness['age_days']} days old."
            )
            domain_title = "Historical Heatwave Screening Analysis (Stale Observation)"
            prefix = f"Historical Heatwave Analysis (Observation {freshness['observation_date']}, {freshness['age_days']}d old)"
        else:
            supporting_observations = (
                f"Live Open-Meteo daily Tmax screening data is unavailable or excluded (fallback) for '{target_region}'; "
                "no synthetic temperature readings are used."
            )
            relevant_evidence = (
                "No live district heatwave screening classification is available for this region; "
                "verify current IMD regional bulletins before operational release."
            )
            situation_overview = (
                f"Insufficient-Current-Data Draft for {target_region} (requested {request.severity} level) "
                "pending verified local temperature observations."
            )
            domain_title = "Heatwave Draft (Insufficient Current Data)"
            prefix = "Insufficient-Current-Data Heatwave Draft"

        potential_implications = (
            "Elevated daytime maximum temperatures and consecutive warm days increase thermal stress risks "
            "for outdoor labor, vulnerable populations, and local water/power demand."
        )
        data_sources_and_limitations = (
            "Source: Open-Meteo daily temperature_2m_max and provisional 1991-2020 Open-Meteo Archive baseline. "
            f"Freshness: status={freshness['status']} (observation_date={freshness['observation_date']}, "
            f"age_days={freshness['age_days']}, threshold={freshness['max_age_days']} days). "
            "Limitation: Single-coordinate screening indicator only; not an official IMD subdivision heatwave declaration "
            "(which requires >=2 stations for >=2 consecutive days)."
        )

    full_text = f"{prefix}: {target_region} ({request.target_stakeholder}, {request.severity} level). {supporting_observations} {actions}"
    advisory = models.Advisory(
        region=target_region,
        target_stakeholder=request.target_stakeholder,
        language=request.language,
        severity=request.severity,
        date_from=now_utc,
        date_to=valid_to,
        actions=actions,
        full_text=full_text,
        sms_variant=full_text[:160],
        social_variant=full_text[:280],
        created_by=user.id if user else None,
        status="Draft",
    )
    db.add(advisory)
    db.flush()

    if freshness["status"] == "fresh":
        severity_and_validity = (
            f"{advisory.severity} · Valid {now_utc.strftime('%Y-%m-%d %H:%M UTC')} to "
            f"{valid_to.strftime('%Y-%m-%d %H:%M UTC')} "
            f"(Observation: {freshness['observation_date']}, age: {freshness['age_days']}d)"
        )
    elif freshness["status"] == "stale":
        severity_and_validity = (
            f"Historical Analysis Only (Requested: {advisory.severity}) · "
            f"Generated {now_utc.strftime('%Y-%m-%d %H:%M UTC')} · No current operational validity "
            f"(latest observation {freshness['observation_date']}, {freshness['age_days']} days old)"
        )
    else:
        severity_and_validity = (
            f"Insufficient Current Data (Requested: {advisory.severity}) · "
            f"Generated {now_utc.strftime('%Y-%m-%d %H:%M UTC')} · No current operational validity"
        )

    structured_report = {
        "title_and_reference": f"{domain_title} — Ref #ADV-{advisory.id:04d}",
        "advisory_type": advisory_type,
        "target_region_and_stakeholder": f"{advisory.region} · {advisory.target_stakeholder} ({advisory.language.upper()})",
        "severity_and_validity": severity_and_validity,
        "situation_overview": situation_overview,
        "supporting_observations": supporting_observations,
        "relevant_evidence": relevant_evidence,
        "potential_implications": potential_implications,
        "recommended_actions": actions,
        "data_sources_and_limitations": data_sources_and_limitations,
        "data_freshness": {
            **freshness,
            "generated_at": now_utc.strftime("%Y-%m-%d %H:%M UTC"),
        },
    }
    advisory.structured_report = structured_report
    db.commit()
    db.refresh(advisory)
    return serialize(advisory)


ALLOWED_ADVISORY_TRANSITIONS: dict[str, set[str]] = {
    "Draft": {"UnderReview", "Approved", "Rejected"},
    "UnderReview": {"Approved", "Rejected"},
    "Approved": {"Disseminated", "Rejected"},
    "Rejected": set(),
    "Disseminated": set(),
}


@app.post("/advisories/{advisory_id}/review")
def review_advisory(advisory_id: int, request: AdvisoryApprovalRequest, token: Optional[str] = Depends(oauth2_scheme), db: Session = Depends(get_db)):
    advisory = db.query(models.Advisory).filter(models.Advisory.id == advisory_id).first()
    user = current_user(token, db)
    if not advisory:
        raise HTTPException(status_code=404, detail="Advisory not found")
    if request.action not in {"Approved", "Rejected", "UnderReview", "Disseminated"}:
        raise HTTPException(status_code=400, detail="Unsupported workflow action")
    if advisory.status == "Disseminated" and request.action == "Disseminated":
        raise HTTPException(status_code=409, detail="Advisory has already been disseminated; duplicate dissemination is not allowed.")
    allowed_next = ALLOWED_ADVISORY_TRANSITIONS.get(advisory.status, set())
    if request.action not in allowed_next:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid status transition from '{advisory.status}' to '{request.action}'.",
        )
    if request.action == "Disseminated":
        report = advisory.structured_report if isinstance(advisory.structured_report, dict) else {}
        freshness = report.get("data_freshness") if isinstance(report.get("data_freshness"), dict) else {}
        freshness_status = freshness.get("status")
        if freshness_status != "fresh":
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Cannot publicly disseminate advisory #{advisory.id}: observation freshness status is "
                    f"'{freshness_status or 'unknown'}'. Only advisories backed by verified 'fresh' observations "
                    "may be disseminated; historical or insufficient-current-data advisories are restricted to internal review."
                ),
            )
    advisory.status = request.action
    advisory.updated_by = user.id if user else None
    db.add(models.Approval(advisory_id=advisory.id, reviewer_id=user.id if user else None, action=request.action, comment=request.comment, reason=request.reason))
    if request.action == "Disseminated":
        db.add(models.Dissemination(advisory_id=advisory.id, channel="Dashboard", delivery_status="Sent", impressions=0))
    db.commit()
    db.refresh(advisory)
    return serialize(advisory)


@app.get("/analytics/summary")
def analytics_summary(db: Session = Depends(get_db)):
    forecasts = db.query(models.Forecast).order_by(models.Forecast.timestamp.desc()).all()
    posts = db.query(models.SocialPost).filter(
        models.SocialPost.source_dataset == SOCIAL_DATASET_ID
    ).all()
    latest = forecasts[:len({item.region for item in forecasts})] if forecasts else []
    return {"region_count": len({item.region for item in forecasts}), "station_count": db.query(models.Station).count(),
            "post_count": len(posts), "advisory_count": db.query(models.Advisory).count(),
            "severity_counts": {severity: sum(item.severity_class == severity for item in latest) for severity in ["Normal", "Heat Alert", "Heatwave", "Severe Heatwave"]},
            "average_sentiment": {sentiment: sum(item.sentiment == sentiment for item in posts) for sentiment in ["positive", "neutral", "negative"]},
            "latest_forecasts": [serialize(item) for item in latest]}


async def station_weather_stream(station: models.Station):
    station_name = station.name
    latitude = station.latitude
    longitude = station.longitude
    while True:
        try:
            weather = await asyncio.to_thread(get_current_weather, latitude, longitude)
            temperature = float(weather["temperature"])
            humidity = float(weather["humidity"])
            payload = {
                "type": "station",
                "status": "available",
                "source": "Open-Meteo",
                "timestamp": weather["timestamp"],
                "station": station_name,
                "temperature": round(temperature, 1),
                "heat_index": round(calculate_heat_index(temperature, humidity), 1),
            }
        except WeatherServiceError as exc:
            payload = {
                "type": "station",
                "status": "unavailable",
                "source": "Open-Meteo",
                "timestamp": datetime.utcnow().isoformat(),
                "station": station_name,
                "message": str(exc),
            }
        yield f"event: reading\ndata: {json.dumps(payload)}\n\n"
        await asyncio.sleep(60)


async def event_stream(kind: str, db: Session):
    station = db.query(models.Station).first()
    while True:
        temperature = round(35 + ((datetime.utcnow().minute % 10) / 3), 1)
        payload = {"type": kind, "timestamp": datetime.utcnow().isoformat(), "station": station.name if station else "Demo Station", "temperature": temperature, "heat_index": round(calculate_heat_index(temperature, 55), 1)}
        yield f"event: reading\ndata: {json.dumps(payload)}\n\n"
        await asyncio.sleep(5)


@app.get("/stream/stations")
async def station_stream(station_id: Optional[int] = Query(None, ge=1), db: Session = Depends(get_db)):
    station_query = db.query(models.Station)
    if station_id is not None:
        station_query = station_query.filter(models.Station.id == station_id)
    station = station_query.first()
    if station is None and station_id is not None:
        raise HTTPException(status_code=404, detail="Station not found")
    if station is None:
        raise HTTPException(status_code=503, detail="No weather stations are configured")
    return StreamingResponse(
        station_weather_stream(station),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/stream/social")
async def social_stream(db: Session = Depends(get_db)):
    return StreamingResponse(event_stream("social", db), media_type="text/event-stream")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        app,
        host="127.0.0.1",
        port=8000,
        reload=True,
    )
