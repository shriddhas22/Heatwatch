"""Main FastAPI application and local demo API."""
import asyncio
import json
import re
from collections import Counter
from datetime import date, datetime, timedelta
from typing import Optional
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


oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login", auto_error=False)
SOCIAL_DATASET_ID = "heatwave-twitter-search"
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
    query = db.query(models.SocialPost).filter(
        models.SocialPost.source_dataset == SOCIAL_DATASET_ID
    ).order_by(models.SocialPost.timestamp.desc(), models.SocialPost.id.desc())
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
    posts = db.query(models.SocialPost).filter(
        models.SocialPost.source_dataset == SOCIAL_DATASET_ID
    )
    total = posts.count()
    sentiment_counts = dict(
        db.query(models.SocialPost.sentiment, func.count(models.SocialPost.id))
        .filter(models.SocialPost.source_dataset == SOCIAL_DATASET_ID)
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
    return {
        "dataset": {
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
        },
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


@app.post("/advisories/generate")
def generate_advisory(request: AdvisoryGenerateRequest, token: Optional[str] = Depends(oauth2_scheme), db: Session = Depends(get_db)):
    user = current_user(token, db)
    forecast = db.query(models.Forecast).filter(models.Forecast.region == request.region).order_by(models.Forecast.timestamp.desc()).first()
    high_temp = round(forecast.tmax_mean if forecast else 40.0, 1)
    actions = "Drink water regularly; avoid peak afternoon heat; check on older adults and children."
    if request.target_stakeholder == "Farmers":
        actions = "Irrigate before sunrise or after sunset; protect livestock; monitor crop stress."
    prefix = {"hi": "वर्षा विसंगती इशारा", "mr": "पाऊस विसंगती इशारा"}.get(request.language, "Rainfall anomaly advisory")
    full_text = f"{prefix}: {request.region} is under a {request.severity.lower()} heat alert. Maximum temperature may reach {high_temp} C. {actions}"
    advisory = models.Advisory(region=request.region, target_stakeholder=request.target_stakeholder, language=request.language,
        severity=request.severity, date_from=datetime.utcnow(), date_to=datetime.utcnow() + timedelta(days=1),
        actions=actions, full_text=full_text, sms_variant=full_text[:160], social_variant=full_text[:280],
        created_by=user.id if user else None, status="Draft")
    db.add(advisory)
    db.commit()
    db.refresh(advisory)
    return serialize(advisory)


@app.post("/advisories/{advisory_id}/review")
def review_advisory(advisory_id: int, request: AdvisoryApprovalRequest, token: Optional[str] = Depends(oauth2_scheme), db: Session = Depends(get_db)):
    advisory = db.query(models.Advisory).filter(models.Advisory.id == advisory_id).first()
    user = current_user(token, db)
    if not advisory:
        raise HTTPException(status_code=404, detail="Advisory not found")
    if request.action not in {"Approved", "Rejected", "UnderReview", "Disseminated"}:
        raise HTTPException(status_code=400, detail="Unsupported workflow action")
    advisory.status = request.action
    advisory.updated_by = user.id if user else None
    db.add(models.Approval(advisory_id=advisory.id, reviewer_id=user.id if user else None, action=request.action, comment=request.comment, reason=request.reason))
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
