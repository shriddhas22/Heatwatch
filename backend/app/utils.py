"""Utility functions."""
import json
from datetime import datetime, timedelta
from typing import List
import numpy as np


def generate_seeded_random_data(seed: int = 42):
    """Generate reproducible synthetic data with a seed."""
    np.random.seed(seed)
    return np.random


def format_datetime(dt: datetime) -> str:
    """Format datetime for API responses."""
    if dt:
        return dt.isoformat()
    return None


def calculate_heat_index(temp_c: float, humidity: float) -> float:
    """Calculate heat index from temperature and humidity."""
    # Simplified heat index calculation
    # This is a basic approximation
    if temp_c < 26.7:
        return temp_c
    
    T = (temp_c * 9/5) + 32  # Convert to Fahrenheit
    RH = humidity
    
    # Heat index formula (Robinson)
    c1 = -42.379
    c2 = 2.04901523
    c3 = 10.14333127
    c4 = -0.22475541
    c5 = -0.00683783
    c6 = -0.05481717
    c7 = 0.00122874
    c8 = 0.00085282
    c9 = -0.00000199
    
    HI = (c1 + c2*T + c3*RH + c4*T*RH + c5*T*T + c6*RH*RH + 
          c7*T*T*RH + c8*T*RH*RH + c9*T*T*RH*RH)
    
    # Convert back to Celsius
    return (HI - 32) * 5/9


def calculate_departure_from_normal(tmax: float, climatology: float) -> float:
    """Calculate departure from normal temperature."""
    return tmax - climatology


def get_imd_region(latitude: float, longitude: float) -> str:
    """Determine IMD region from coordinates."""
    # Simplified IMD region assignment based on lat/lon
    # 7 IMD regions of India
    if latitude >= 32:
        return "Himalayas"
    elif latitude >= 25 and longitude < 75:
        return "Northwest India"
    elif latitude >= 25 and longitude >= 75:
        return "Northeast India"
    elif latitude >= 18 and latitude < 25 and longitude < 75:
        return "West & Central India"
    elif latitude >= 18 and latitude < 25 and longitude >= 75:
        return "East & Northeast India"
    elif latitude < 18 and longitude < 78:
        return "South Peninsular India"
    else:
        return "East & Northeast India"


def classify_heatwave_severity(tmax: float, departure: float, duration_days: int = 1) -> str:
    """Classify heatwave severity based on IMD criteria."""
    # Simplified IMD heatwave classification
    if tmax >= 42 and departure >= 2.5:
        if duration_days >= 3:
            return "Severe Heatwave"
        return "Heatwave"
    elif tmax >= 40 and departure >= 1.5:
        return "Heatwave"
    elif tmax >= 35:
        return "Heat Alert"
    return "Normal"
