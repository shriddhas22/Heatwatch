"""Pydantic schemas for API requests and responses."""
from pydantic import BaseModel
from datetime import datetime
from typing import Optional, List, Dict, Any


# Auth schemas
class LoginRequest(BaseModel):
    """Login request."""
    email: str
    password: str


class TokenResponse(BaseModel):
    """Token response."""
    access_token: str
    token_type: str
    user: Dict[str, Any]


# Station schemas
class StationResponse(BaseModel):
    """Station response."""
    id: int
    name: str
    latitude: float
    longitude: float
    region: str
    install_date: datetime
    status: str
    
    class Config:
        from_attributes = True


class ObservationResponse(BaseModel):
    """Observation response."""
    id: int
    station_id: int
    timestamp: datetime
    temperature: float
    humidity: float
    heat_index: float
    wind_speed: float
    pressure: float
    battery_pct: float
    signal_strength: float
    is_anomaly: bool
    
    class Config:
        from_attributes = True


# Forecast schemas
class ForecastResponse(BaseModel):
    """Forecast response."""
    id: int
    timestamp: datetime
    region: str
    day_ahead: int
    tmax_mean: float
    tmax_lower: float
    tmax_upper: float
    heatwave_prob: float
    severity_class: str
    model_version: str
    
    class Config:
        from_attributes = True


# Social schemas
class SocialPostResponse(BaseModel):
    """Social media post response."""
    id: int
    timestamp: datetime
    platform: str
    account_handle: str
    text: str
    region: str
    language: str
    sentiment: str
    emotion: str
    topic: str
    likes: int
    shares: int
    replies: int
    hashtags: List[str]
    is_misinformation: bool
    flagged_reason: Optional[str]
    
    class Config:
        from_attributes = True


# Advisory schemas
class AdvisoryGenerateRequest(BaseModel):
    """Request to generate advisory."""
    region: str
    target_stakeholder: str  # Citizens, Farmers, Health, Municipal, DMA
    language: str = "en"  # en, hi, mr
    reading_level: Optional[str] = "normal"  # normal, simple
    severity: str  # Low, Moderate, High, Severe
    advisory_type: str = "heatwave"  # heatwave or rainfall


class AdvisoryResponse(BaseModel):
    """Advisory response."""
    id: int
    timestamp: datetime
    region: str
    target_stakeholder: str
    language: str
    severity: str
    status: str
    full_text: str
    sms_variant: Optional[str]
    social_variant: Optional[str]
    structured_report: Optional[Dict[str, Any]] = None
    
    class Config:
        from_attributes = True


class AdvisoryApprovalRequest(BaseModel):
    """Request to approve advisory."""
    action: str  # Approved, Rejected
    comment: Optional[str]
    reason: Optional[str]


# Prediction schemas
class PredictionRequest(BaseModel):
    """Request for model prediction."""
    region: str
    lead_days: int = 7


class PredictionResponse(BaseModel):
    """Prediction response."""
    region: str
    timestamp: datetime
    forecasts: List[Dict[str, Any]]
    model_version: str
    uncertainty_explanation: str
    heatwave_probability: float
