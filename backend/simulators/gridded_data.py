"""Gridded temperature data generator for synthetic IMD data."""
import numpy as np
import pandas as pd
from datetime import datetime, timedelta
from typing import List, Tuple
from app.utils import get_imd_region


class GriddedDataGenerator:
    """Generate realistic gridded Tmax data for India."""
    
    def __init__(self, seed: int = 42, years: int = 10):
        """Initialize generator with seed for reproducibility."""
        self.seed = seed
        self.years = years
        np.random.seed(seed)
        
        # India grid parameters
        self.lat_min, self.lat_max = 8.0, 35.5
        self.lon_min, self.lon_max = 68.0, 97.5
        self.lat_step, self.lon_step = 1.0, 1.0
        
        # Create grid
        self.lats = np.arange(self.lat_min, self.lat_max + self.lat_step, self.lat_step)
        self.lons = np.arange(self.lon_min, self.lon_max + self.lon_step, self.lon_step)
        
    def generate_climatology(self) -> np.ndarray:
        """Generate realistic monthly climatology for India."""
        months = 12
        climatology = np.zeros((len(self.lats), len(self.lons), months))
        
        # Realistic temperature zones
        for i, lat in enumerate(self.lats):
            for j, lon in enumerate(self.lons):
                # Base temperature influenced by latitude (higher in south)
                base_temp = 35 - (lat - 8) * 0.8
                
                # Longitude effect (western India tends to be warmer)
                lon_effect = (lon - 68) * 0.2
                
                # Monthly variation
                for month in range(months):
                    # Hotter in pre-monsoon (Apr-May), cooler in Jan
                    if month in [3, 4]:  # Apr, May
                        seasonal_var = 2.5
                    elif month in [0, 1]:  # Jan, Feb
                        seasonal_var = -3.0
                    elif month in [6, 7, 8]:  # Jul, Aug, Sep - monsoon cooling
                        seasonal_var = -2.0
                    else:
                        seasonal_var = 0.5
                    
                    climatology[i, j, month] = base_temp + lon_effect + seasonal_var
        
        return climatology
    
    def generate_time_series(self) -> Tuple[pd.DataFrame, float]:
        """Generate 10 years of daily gridded Tmax data."""
        """Returns df and warming_trend."""
        climatology = self.generate_climatology()
        
        data_list = []
        start_date = datetime(2014, 1, 1)
        end_date = start_date + timedelta(days=365 * self.years)
        
        warming_trend = 0.3 / 365 / self.years  # 0.3°C per decade
        
        for day_offset in range((end_date - start_date).days):
            current_date = start_date + timedelta(days=day_offset)
            day_of_year = current_date.timetuple().tm_yday
            month = current_date.month - 1
            year_fraction = day_offset / (365 * self.years)
            
            for i, lat in enumerate(self.lats):
                for j, lon in enumerate(self.lons):
                    # Base from climatology
                    base = climatology[i, j, month]
                    
                    # Add year-to-year weather variability
                    weather_noise = np.random.normal(0, 1.5)
                    
                    # Add warming trend
                    trend = warming_trend * day_offset
                    
                    # Heatwave injection (occasional 5-14 day events in Apr-Jun)
                    heatwave_boost = 0.0
                    if current_date.month in [4, 5, 6]:  # Apr-Jun
                        # Random heatwaves: ~5% chance of starting, lasts 5-10 days
                        if np.random.random() < 0.001:  # ~3 per season
                            duration = np.random.randint(5, 15)
                            intensity = np.random.uniform(1.5, 3.5)
                            if day_offset % duration < duration:
                                heatwave_boost = intensity * np.exp(-(day_offset % duration) / 3)
                    
                    tmax = base + weather_noise + trend + heatwave_boost
                    tmin = tmax - np.random.uniform(8, 12)
                    
                    imd_region = get_imd_region(lat, lon)
                    
                    data_list.append({
                        'timestamp': current_date,
                        'latitude': lat,
                        'longitude': lon,
                        'tmax': max(15, min(52, tmax)),  # Clamp to realistic range
                        'tmin': max(10, min(45, tmin)),
                        'departure_from_normal': weather_noise + trend,
                        'imd_region': imd_region,
                    })
        
        return pd.DataFrame(data_list), warming_trend
    
    def get_grid_for_date(self, date: datetime) -> np.ndarray:
        """Get gridded data for a specific date."""
        data_points = []
        # Would need to regenerate or cache... for now return empty
        return np.zeros((len(self.lats), len(self.lons)))
