"""SQLAlchemy ORM models."""
from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, DateTime, Boolean, ForeignKey, Text, JSON
from sqlalchemy.orm import relationship
from app.base import Base


class User(Base):
    """User model with role-based access."""
    __tablename__ = "users"
    
    id = Column(Integer, primary_key=True)
    email = Column(String(255), unique=True, index=True)
    username = Column(String(255), unique=True, index=True)
    password_hash = Column(String(255))
    role = Column(String(50))  # Meteorologist, Admin, Viewer
    created_at = Column(DateTime, default=datetime.utcnow)
    last_login = Column(DateTime, nullable=True)


class Station(Base):
    """AWS/IoT monitoring stations."""
    __tablename__ = "stations"
    
    id = Column(Integer, primary_key=True)
    name = Column(String(255), unique=True, index=True)
    latitude = Column(Float)
    longitude = Column(Float)
    region = Column(String(100))  # IMD region
    install_date = Column(DateTime)
    status = Column(String(50), default="active")  # active, inactive, maintenance
    
    observations = relationship("Observation", back_populates="station")


class Observation(Base):
    """Live readings from AWS stations."""
    __tablename__ = "observations"
    
    id = Column(Integer, primary_key=True)
    station_id = Column(Integer, ForeignKey("stations.id"))
    timestamp = Column(DateTime, index=True)
    temperature = Column(Float)
    humidity = Column(Float)
    heat_index = Column(Float)
    wind_speed = Column(Float)
    pressure = Column(Float)
    battery_pct = Column(Float)
    signal_strength = Column(Float)
    is_anomaly = Column(Boolean, default=False)
    
    station = relationship("Station", back_populates="observations")


class GriddedData(Base):
    """IMD-style gridded temperature data."""
    __tablename__ = "gridded_data"
    
    id = Column(Integer, primary_key=True)
    timestamp = Column(DateTime, index=True)
    latitude = Column(Float)
    longitude = Column(Float)
    tmax = Column(Float)
    tmin = Column(Float)
    departure_from_normal = Column(Float)
    imd_region = Column(String(100), index=True)


class Forecast(Base):
    """Model forecasts (day+1 to day+7)."""
    __tablename__ = "forecasts"
    
    id = Column(Integer, primary_key=True)
    timestamp = Column(DateTime, index=True)  # when forecast was made
    region = Column(String(100), index=True)
    day_ahead = Column(Integer)  # 1=day+1, 2=day+2, ..., 7=day+7
    tmax_mean = Column(Float)
    tmax_lower = Column(Float)  # 2.5th percentile
    tmax_upper = Column(Float)  # 97.5th percentile
    heatwave_prob = Column(Float)  # 0-1
    severity_class = Column(String(50))  # Normal, Heatwave, Severe Heatwave
    model_version = Column(String(50))


class SocialPost(Base):
    """Social media posts corpus."""
    __tablename__ = "social_posts"
    
    id = Column(Integer, primary_key=True)
    timestamp = Column(DateTime, index=True)
    platform = Column(String(100))  # Platform A, Platform B, Forum, etc.
    account_handle = Column(String(255))
    text = Column(Text)
    region = Column(String(100), index=True)
    language = Column(String(10))  # en, hi, mr
    sentiment = Column(String(20))  # positive, neutral, negative
    emotion = Column(String(50))  # anger, fear, joy, etc.
    topic = Column(String(100))  # health, water, power, transport, farming, school/work
    likes = Column(Integer, default=0)
    shares = Column(Integer, default=0)
    replies = Column(Integer, default=0)
    hashtags = Column(JSON)  # list of hashtags
    is_misinformation = Column(Boolean, default=False)
    flagged_reason = Column(String(255), nullable=True)
    source_id = Column(String(100), nullable=True)
    source_dataset = Column(String(100), nullable=True, index=True)
    source_version = Column(String(100), nullable=True)
    source_files = Column(JSON, nullable=True)
    subreddit = Column(String(100), nullable=True, index=True)
    source_labels = Column(JSON, nullable=True)
    annotation_votes = Column(JSON, nullable=True)
    annotation_count = Column(Integer, nullable=True)
    unclear_annotation_count = Column(Integer, nullable=True)
    sentiment_score = Column(Float, nullable=True)


class Advisory(Base):
    """Generated advisories for stakeholders."""
    __tablename__ = "advisories"
    
    id = Column(Integer, primary_key=True)
    timestamp = Column(DateTime, default=datetime.utcnow, index=True)
    region = Column(String(100), index=True)
    target_stakeholder = Column(String(100))  # Citizens, Farmers, Health, Municipal, DMA
    language = Column(String(10))  # en, hi, mr
    severity = Column(String(50))  # Low, Moderate, High, Severe
    date_from = Column(DateTime)
    date_to = Column(DateTime)
    actions = Column(Text)
    status = Column(String(50), default="Draft")  # Draft, UnderReview, Approved, Rejected, Disseminated
    created_by = Column(Integer, ForeignKey("users.id"))
    updated_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    full_text = Column(Text)
    sms_variant = Column(String(160), nullable=True)  # SMS-length
    social_variant = Column(String(280), nullable=True)  # Social post length
    structured_report = Column(JSON, nullable=True)  # Persisted 9-section structured report


class Approval(Base):
    """Advisory approval workflow."""
    __tablename__ = "approvals"
    
    id = Column(Integer, primary_key=True)
    advisory_id = Column(Integer, ForeignKey("advisories.id"))
    reviewer_id = Column(Integer, ForeignKey("users.id"))
    timestamp = Column(DateTime, default=datetime.utcnow)
    action = Column(String(50))  # Approved, Rejected
    comment = Column(Text, nullable=True)
    reason = Column(String(255), nullable=True)


class Dissemination(Base):
    """Advisory dissemination tracking."""
    __tablename__ = "disseminations"
    
    id = Column(Integer, primary_key=True)
    advisory_id = Column(Integer, ForeignKey("advisories.id"))
    channel = Column(String(50))  # SMS, Email, Social, Dashboard
    sent_at = Column(DateTime, default=datetime.utcnow)
    delivery_status = Column(String(50))  # Sent, Delivered, Failed
    impressions = Column(Integer, default=0)
    reach = Column(Integer, default=0)
    engagement = Column(Integer, default=0)


class AuditLog(Base):
    """Audit trail of all changes."""
    __tablename__ = "audit_log"
    
    id = Column(Integer, primary_key=True)
    timestamp = Column(DateTime, default=datetime.utcnow, index=True)
    user_id = Column(Integer, ForeignKey("users.id"))
    action = Column(String(255))
    table_name = Column(String(100))
    record_id = Column(Integer)
    old_value = Column(Text, nullable=True)
    new_value = Column(Text, nullable=True)
    reason = Column(Text, nullable=True)


class ModelRun(Base):
    """ML model training and inference logs."""
    __tablename__ = "model_runs"
    
    id = Column(Integer, primary_key=True)
    timestamp = Column(DateTime, default=datetime.utcnow, index=True)
    model_type = Column(String(100))  # Forecast, HeatwaveClassifier, Hotspot
    version = Column(String(50))
    metrics_json = Column(JSON)
    feature_importance_json = Column(JSON, nullable=True)
    status = Column(String(50))  # Success, Failed
    error_message = Column(Text, nullable=True)


class MisinformationClaim(Base):
    """Tracked misinformation and rumors."""
    __tablename__ = "misinformation_claims"
    
    id = Column(Integer, primary_key=True)
    timestamp = Column(DateTime, default=datetime.utcnow, index=True)
    claim_text = Column(Text)
    severity = Column(String(50))  # Low, Medium, High
    confidence = Column(Float)  # 0-1
    region = Column(String(100), nullable=True)
    spread_velocity = Column(Float, nullable=True)  # posts per day
    corrected_by_advisory_id = Column(Integer, ForeignKey("advisories.id"), nullable=True)
    injected_at = Column(DateTime, nullable=True)  # for simulated rumors
