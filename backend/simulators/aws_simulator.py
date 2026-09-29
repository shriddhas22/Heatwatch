"""AWS station simulator for live temperature readings."""
import numpy as np
import pandas as pd
from datetime import datetime, timedelta
from typing import List, Dict
import json


class AWSStation:
    """Simulated AWS monitoring station."""
    
    def __init__(self, name: str, latitude: float, longitude: float, 
                 region: str, install_date: datetime, seed: int = 42):
        """Initialize a station."""
        self.name = name
        self.latitude = latitude
        self.longitude = longitude
        self.region = region
        self.install_date = install_date
        self.seed = seed
        self.status = "active"
        self.rng = np.random.RandomState(seed)
        
        # State for simulation
        self.current_temp = 25 + self.rng.normal(0, 2)
        self.current_humidity = 50 + self.rng.normal(0, 10)
        self.battery_health = 100
        self.signal_strength = 85 + self.rng.normal(0, 5)
        self.fault_status = None  # offline, spike, low_battery, comm_gap
        self.fault_end_time = None
    
    @staticmethod
    def get_fake_stations() -> List['AWSStation']:
        """Return a list of 30 fake AWS stations across India."""
        stations_config = [
            ("Delhi North", 28.7, 77.1, "Northwest India", datetime(2020, 3, 15)),
            ("Delhi South", 28.5, 77.2, "Northwest India", datetime(2020, 5, 20)),
            ("Jaipur Central", 26.9, 75.8, "Northwest India", datetime(2021, 1, 10)),
            ("Lucknow", 26.8, 80.9, "Northeast India", datetime(2020, 8, 5)),
            ("Mumbai Marine", 19.1, 72.9, "West & Central", datetime(2019, 11, 1)),
            ("Pune", 18.5, 73.8, "West & Central", datetime(2020, 6, 15)),
            ("Nagpur City", 21.1, 79.1, "West & Central", datetime(2021, 2, 20)),
            ("Kolkata", 22.6, 88.4, "East & Northeast", datetime(2020, 4, 10)),
            ("Guwahati", 26.2, 91.7, "East & Northeast", datetime(2021, 3, 5)),
            ("Ranchi", 23.3, 85.3, "East & Northeast", datetime(2020, 9, 1)),
            ("Bangalore", 12.9, 77.6, "South Peninsular", datetime(2020, 2, 14)),
            ("Chennai Port", 13.0, 80.2, "South Peninsular", datetime(2020, 7, 22)),
            ("Hyderabad", 17.4, 78.4, "South Peninsular", datetime(2019, 10, 30)),
            ("Kochi", 9.9, 76.3, "South Peninsular", datetime(2021, 1, 8)),
            ("Ahmedabad", 23.0, 72.6, "Northwest India", datetime(2020, 5, 12)),
            ("Vadodara", 22.3, 73.2, "West & Central", datetime(2020, 11, 19)),
            ("Indore", 22.7, 75.8, "West & Central", datetime(2021, 4, 3)),
            ("Bhopal", 23.2, 77.4, "West & Central", datetime(2020, 3, 22)),
            ("Raipur", 21.3, 81.6, "West & Central", datetime(2020, 12, 8)),
            ("Srinagar", 34.1, 77.6, "Himalayas", datetime(2021, 5, 1)),
            ("Chandigarh", 30.7, 76.8, "Northwest India", datetime(2020, 7, 14)),
            ("Shimla", 31.8, 77.1, "Himalayas", datetime(2021, 2, 28)),
            ("Meerut", 28.9, 77.7, "Northwest India", datetime(2020, 10, 5)),
            ("Agra", 27.2, 78.0, "Northwest India", datetime(2020, 6, 18)),
            ("Kanpur", 26.4, 80.3, "Northeast India", datetime(2019, 12, 12)),
            ("Patna", 25.6, 85.1, "East & Northeast", datetime(2020, 8, 25)),
            ("Varanasi", 25.3, 83.0, "East & Northeast", datetime(2021, 1, 17)),
            ("Nashik", 19.9, 73.8, "West & Central", datetime(2020, 9, 9)),
            ("Saugor", 23.8, 78.7, "West & Central", datetime(2021, 3, 11)),
            ("Guwahati Rural", 25.8, 91.5, "East & Northeast", datetime(2021, 6, 2)),
        ]
        
        stations = []
        for i, (name, lat, lon, region, install_date) in enumerate(stations_config):
            station = AWSStation(name, lat, lon, region, install_date, seed=100 + i)
            stations.append(station)
        
        return stations
    
    def get_current_reading(self, reference_temp: float = None) -> Dict:
        """Get a simulated AWS reading."""
        # Simulate diurnal cycle (hour of day effect)
        hour = datetime.now().hour
        diurnal_effect = 7 * np.sin(2 * np.pi * (hour - 6) / 24)  # Peak at 2 PM
        
        # Random walk with diurnal component
        temp_change = self.rng.normal(0, 0.3) + diurnal_effect * 0.01
        self.current_temp += temp_change
        
        # Reference temp influences local reading (with noise)
        if reference_temp:
            self.current_temp = 0.7 * self.current_temp + 0.3 * reference_temp
            self.current_temp += self.rng.normal(0, 0.5)
        
        # Humidity correlated with temp (inverse)
        humidity_change = self.rng.normal(0, 1.0)
        self.current_humidity += humidity_change
        self.current_humidity = np.clip(self.current_humidity, 10, 95)
        
        # Heat index
        from app.utils import calculate_heat_index
        heat_index = calculate_heat_index(self.current_temp, self.current_humidity)
        
        # Wind speed
        wind_speed = max(0, self.rng.normal(5, 2))
        
        # Pressure
        pressure = 1013 + self.rng.normal(0, 1)
        
        # Battery degrades slowly
        self.battery_health = max(0, self.battery_health - 0.01)
        battery_display = self.battery_health + self.rng.normal(0, 0.5)
        
        # Signal fluctuates
        self.signal_strength = np.clip(
            self.signal_strength + self.rng.normal(0, 2),
            30, 100
        )
        
        # Randomly inject faults (1% chance per reading)
        if self.rng.random() < 0.01 and not self.fault_status:
            fault_types = ['offline', 'spike', 'low_battery', 'comm_gap']
            self.fault_status = self.rng.choice(fault_types)
            self.fault_end_time = datetime.now() + timedelta(minutes=self.rng.randint(10, 60))
        
        # Clear fault if expired
        if self.fault_end_time and datetime.now() > self.fault_end_time:
            self.fault_status = None
            self.fault_end_time = None
        
        # Apply faults to readings
        reading_temp = self.current_temp
        reading_humidity = self.current_humidity
        reading_heat_index = heat_index
        is_anomaly = False
        
        if self.fault_status == 'offline':
            return None  # Station offline, no reading
        elif self.fault_status == 'spike':
            reading_temp += self.rng.uniform(5, 10)  # Temperature spike
            is_anomaly = True
        elif self.fault_status == 'low_battery':
            battery_display = max(0, battery_display - 20)
        elif self.fault_status == 'comm_gap':
            # Data sent less frequently
            if self.rng.random() < 0.5:
                return None
        
        return {
            'timestamp': datetime.now().isoformat(),
            'temperature': round(reading_temp, 2),
            'humidity': round(reading_humidity, 1),
            'heat_index': round(reading_heat_index, 2),
            'wind_speed': round(wind_speed, 1),
            'pressure': round(pressure, 1),
            'battery_pct': round(battery_display, 1),
            'signal_strength': round(self.signal_strength, 1),
            'fault_status': self.fault_status,
            'is_anomaly': is_anomaly,
        }
