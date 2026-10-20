"""Seed database with synthetic data."""
import sys
import os
from datetime import datetime, timedelta

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
import numpy as np
import pandas as pd

from app.base import Base
from app.models import (
    User, Station, Observation, GriddedData, Forecast, 
    Advisory, Approval, Dissemination, AuditLog, ModelRun, MisinformationClaim
)
from app.auth import get_password_hash
from simulators.gridded_data import GriddedDataGenerator
from simulators.aws_simulator import AWSStation

# Database setup
DATABASE_URL = 'sqlite:///./backend/data/heatwatch.db'
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(bind=engine)

"""Create a deterministic, local-only HeatWatch demo database.

Run from either the repository root or ``backend`` with:
    python -m simulators.seed_db
"""
import os
import sys
from datetime import datetime, timedelta

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from app.auth import get_password_hash
from app.db import Base, SessionLocal, engine
from app.models import (Advisory, Approval, AuditLog, Forecast, GriddedData,
                        MisinformationClaim, ModelRun, Observation,
                        SocialPost, Station, User)
from app.utils import calculate_heat_index, classify_heatwave_severity, get_imd_region
from simulators.aws_simulator import AWSStation


SEED_DATE = datetime(2026, 9, 29, 8, 0, 0)
REGIONS = ["Northwest India", "West & Central", "East & Northeast", "South Peninsular", "Himalayas"]


def seed() -> None:
    np.random.seed(42)
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    session = SessionLocal()
    try:
        users = [
            User(email="meteorologist@heatwatch.demo", username="meteorologist", password_hash=get_password_hash("password123"), role="Meteorologist"),
            User(email="admin@heatwatch.demo", username="admin", password_hash=get_password_hash("admin123"), role="Admin"),
            User(email="viewer@heatwatch.demo", username="viewer", password_hash=get_password_hash("viewer123"), role="Viewer"),
        ]
        session.add_all(users)

        stations = []
        for source in AWSStation.get_fake_stations():
            station = Station(name=source.name, latitude=source.latitude, longitude=source.longitude,
                              region=source.region, install_date=source.install_date, status="active")
            stations.append(station)
        session.add_all(stations)
        session.flush()

        rng = np.random.RandomState(42)
        for station in stations:
            for day in range(14):
                timestamp = SEED_DATE - timedelta(days=day)
                temperature = round(31 + (28 - station.latitude) * 0.25 + rng.normal(0, 1.2), 1)
                humidity = round(float(np.clip(58 + rng.normal(0, 10), 25, 90)), 1)
                session.add(Observation(station_id=station.id, timestamp=timestamp,
                    temperature=temperature, humidity=humidity, heat_index=round(calculate_heat_index(temperature, humidity), 1),
                    wind_speed=round(float(np.clip(rng.normal(7, 2), 0, 20)), 1), pressure=round(float(rng.normal(1011, 3)), 1),
                    battery_pct=round(float(rng.uniform(72, 99)), 1), signal_strength=round(float(rng.uniform(68, 99)), 1),
                    is_anomaly=bool(rng.random() < 0.04)))

        for day in range(7):
            forecast_date = SEED_DATE + timedelta(days=day)
            for index, region in enumerate(REGIONS):
                mean = round(37 + index * 0.8 + 2.2 * np.sin(day / 2), 1)
                departure = mean - 34
                probability = round(float(np.clip((mean - 36) / 12, 0.05, 0.88)), 2)
                severity = classify_heatwave_severity(mean, departure)
                session.add(Forecast(timestamp=forecast_date, region=region, day_ahead=day + 1,
                    tmax_mean=mean, tmax_lower=round(mean - 1.8, 1), tmax_upper=round(mean + 1.8, 1),
                    heatwave_prob=probability, severity_class=severity, model_version="synthetic-v1"))

        for day in range(7):
            for point in range(12):
                lat = round(10 + point * 2.1, 1)
                lon = round(70 + (point % 6) * 4.4, 1)
                tmax = round(30 + (point % 5) * 2 + np.sin(day) * 1.5, 1)
                session.add(GriddedData(timestamp=SEED_DATE.date() - timedelta(days=day), latitude=lat, longitude=lon,
                    tmax=tmax, tmin=round(tmax - 10, 1), departure_from_normal=round(tmax - 33, 1),
                    imd_region=get_imd_region(lat, lon)))

        advisory = Advisory(timestamp=SEED_DATE, region="Northwest India", target_stakeholder="Citizens", language="en",
            severity="High", date_from=SEED_DATE, date_to=SEED_DATE + timedelta(days=1),
            actions="Hydrate, avoid peak afternoon heat, and check on vulnerable neighbours.", status="Approved",
            created_by=users[0].id, updated_by=users[1].id,
            full_text="High heat alert for Northwest India. Stay hydrated and avoid prolonged outdoor activity.",
            sms_variant="High heat alert: hydrate and avoid peak afternoon outdoor activity.",
            social_variant="HeatWatch: Northwest India has a high heat alert. Hydrate and look after vulnerable people.")
        session.add(advisory)
        session.flush()
        session.add(Approval(advisory_id=advisory.id, reviewer_id=users[1].id, action="Approved", comment="Synthetic demo approval"))
        session.add(ModelRun(model_type="Forecast", version="synthetic-v1", metrics_json={"rmse": 1.8, "mae": 1.2, "f1": 0.84}, status="Success"))
        session.add(MisinformationClaim(claim_text="Extreme heat can be cured instantly with an unverified tonic.", severity="Medium", confidence=0.91, region="Delhi", spread_velocity=18.0))
        session.add(AuditLog(user_id=users[1].id, action="Approved advisory", table_name="advisories", record_id=advisory.id, reason="Synthetic seed record"))

        sample_posts_data = [
            ("Unprecedented heatwave across Maharashtra and Vidarbha, temperatures crossing 44 degrees in Nagpur today. Stay hydrated!", "negative", "Nagpur", "health", 42, 12, datetime(2026, 5, 12, 14, 30)),
            ("Heat stroke advisory issued by local health department. Avoid stepping out between 12 PM and 4 PM.", "negative", "Pune", "health", 65, 34, datetime(2026, 5, 13, 11, 0)),
            ("Water tankers deployed in affected rural areas providing emergency relief to farmers amidst soaring temperatures.", "positive", "Nashik", "water", 29, 8, datetime(2026, 5, 14, 16, 20)),
            ("IMD heatwave alert extended for northern and central districts. High humidity making apparent temperatures dangerous.", "negative", "Mumbai", "weather", 51, 19, datetime(2026, 5, 15, 9, 45)),
            ("Community cool zones and hydration centers opened at railway stations. Great initiative by municipal authorities!", "positive", "Mumbai", "health", 88, 41, datetime(2026, 5, 16, 13, 15)),
            ("Power grid holding steady despite record AC loads during afternoon peak heat.", "neutral", "Maharashtra", "power", 14, 3, datetime(2026, 5, 17, 15, 0)),
            ("Pre-monsoon showers bring much needed relief to drought-prone regions in Marathwada! Temperature drops by 5 degrees.", "positive", "Aurangabad", "weather", 112, 53, datetime(2026, 6, 2, 18, 30)),
            ("Farmers advised to protect livestock with shaded shelters and adequate hydration during peak sunshine hours.", "neutral", "Ahmednagar", "farming", 33, 15, datetime(2026, 6, 5, 10, 10)),
            ("Schools adjust morning timings in response to municipal heat action plan.", "neutral", "Solapur", "school", 47, 21, datetime(2026, 6, 8, 8, 0)),
            ("Heavy heat stress reported in agricultural fields. Seeking government compensation for early crop withering.", "negative", "Amravati", "farming", 76, 38, datetime(2026, 6, 10, 17, 45)),
            ("Cool breeze and cloudy skies today, feels like early monsoon might arrive on schedule.", "positive", "Kolhapur", "weather", 58, 22, datetime(2026, 6, 12, 16, 0)),
            ("Hospital emergency wards set up dedicated heat stroke stabilization beds with ice baths and ORS.", "neutral", "Nagpur", "health", 94, 27, datetime(2026, 6, 15, 12, 30)),
            ("Severe heatwave conditions predicted for Vidarbha over the next 48 hours. Red alert issued.", "negative", "Vidarbha", "weather", 130, 84, datetime(2026, 6, 18, 7, 30)),
            ("Tree plantation drive launched across urban heat islands in Pune to reduce surface temperatures.", "positive", "Pune", "environment", 71, 30, datetime(2026, 7, 1, 11, 20)),
            ("Drought monitoring bulletin: Soil moisture deficits observed in eastern districts.", "negative", "Beed", "drought", 40, 19, datetime(2026, 7, 15, 14, 10)),
            ("Good rain recorded across Western Ghats, reservoirs showing initial inflows.", "positive", "Ratnagiri", "water", 105, 44, datetime(2026, 8, 1, 19, 0)),
            ("Weather update: Normal temperatures observed across Maharashtra meteorological subdivisions today.", "neutral", "Maharashtra", "weather", 22, 6, datetime(2026, 9, 20, 10, 0)),
            ("HeatWatch alert: Thermal comfort index elevated due to post-monsoon humidity spikes.", "negative", "Thane", "health", 39, 14, datetime(2026, 9, 25, 13, 40)),
            ("Automated weather station network operating normally, real-time data feeding municipal dashboards.", "positive", "Maharashtra", "technology", 19, 5, datetime(2026, 9, 28, 16, 50)),
            ("Solar power generation touches record peak as clear skies prevail across central plains.", "positive", "Dhule", "power", 62, 17, datetime(2026, 9, 29, 12, 10)),
        ]

        social_posts = []
        for idx, (text, sentiment, reg, topic, likes, shares, ts) in enumerate(sample_posts_data):
            score = 0.55 if sentiment == "positive" else (-0.62 if sentiment == "negative" else 0.0)
            social_posts.append(SocialPost(
                timestamp=ts,
                platform="Twitter",
                account_handle=f"@heatwatch_user_{idx+1}",
                text=text,
                region=reg,
                language="en",
                sentiment=sentiment,
                emotion="concern" if sentiment == "negative" else ("hope" if sentiment == "positive" else "neutral"),
                topic=topic,
                likes=likes,
                shares=shares,
                replies=likes // 3,
                hashtags=["#Heatwave", "#Maharashtra", "#WeatherUpdate", f"#{topic.title()}"],
                source_id=f"seed-{idx+1:03d}",
                source_dataset="heatwave-twitter-search",
                source_version="local-seed",
                source_files=["seed_db.py"],
                sentiment_score=score,
            ))
        session.add_all(social_posts)

        session.commit()
        print(f"Seeded {len(stations)} stations, {len(stations) * 14} observations, {len(social_posts)} social posts, 35 forecasts and demo workflow data.")
        print("Demo logins: meteorologist@heatwatch.demo / password123 | admin@heatwatch.demo / admin123 | viewer@heatwatch.demo / viewer123")
    finally:
        session.close()


if __name__ == "__main__":
    seed()

def seed_users(session):
    """Create demo users."""
    print("Creating demo users...")
    
    users_data = [
        {
            'email': 'meteorologist@heatwatch.demo',
            'username': 'meteorologist',
            'password_hash': get_password_hash('password123'),
            'role': 'Meteorologist',
        },
        {
            'email': 'admin@heatwatch.demo',
            'username': 'admin',
            'password_hash': get_password_hash('admin123'),
            'role': 'Admin',
        },
        {
            'email': 'viewer@heatwatch.demo',
            'username': 'viewer',
            'password_hash': get_password_hash('viewer123'),
            'role': 'Viewer',
        },
    ]
    
    for user_data in users_data:
        user = User(**user_data)
        session.add(user)
    
    session.commit()
    print(f"✓ Created {len(users_data)} users")


def seed_stations(session):
    """Create AWS stations."""
    print("Creating AWS stations...")
    
    stations = AWSStation.get_fake_stations()
    
    for station in stations:
        db_station = Station(
            name=station.name,
            latitude=station.latitude,
            longitude=station.longitude,
            region=station.region,
            install_date=station.install_date,
            status='active',
        )
        session.add(db_station)
    
    session.commit()
    print(f"✓ Created {len(stations)} AWS stations")


def seed_gridded_data(session):
    """Generate and seed gridded temperature data."""
    print("Generating gridded temperature data (10 years)...")
    
    generator = GriddedDataGenerator(seed=42, years=10)
    df, trend = generator.generate_time_series()
    
    print(f"  Generated {len(df)} gridded data points with warming trend {trend:.6f}°C/day...")
    
    # Insert in batches to prevent memory issues
    batch_size = 1000
    for i in range(0, len(df), batch_size):
        batch = df.iloc[i:i+batch_size]
        for _, row in batch.iterrows():
            data = GriddedData(
                timestamp=row['timestamp'],
                latitude=row['latitude'],
                longitude=row['longitude'],
                tmax=row['tmax'],
                tmin=row['tmin'],
                departure_from_normal=row['departure_from_normal'],
                imd_region=row['imd_region'],
            )
            session.add(data)
        
        session.commit()
        print(f"  ✓ Inserted {i + len(batch)} / {len(df)} gridded data points")
    
    print(f"✓ Seeded gridded temperature data")


def seed_observations(session):
    """Generate fake AWS observations."""
    print("Generating AWS observations (1 year)...")
    
    stations = session.query(Station).all()
    start_date = datetime.now() - timedelta(days=365)
    
    # Generate ~10 observations per station per month (realistic)
    observations = []
    for station in stations:
        rng = np.random.RandomState(hash(station.name) % 2**31)
        
        for day_offset in range(365):
            current_date = start_date + timedelta(days=day_offset)
            
            # Not every day has data (simulates real world)
            if rng.random() > 0.7:
                continue
            
            num_readings = rng.randint(1, 4)  # 1-3 readings per day
            
            for _ in range(num_readings):
                timestamp = current_date + timedelta(
                    hours=rng.randint(0, 24)
                )
                
                # Base temp influenced by latitude
                base_temp = 30 - (station.latitude - 10) * 1.5
                temp = base_temp + rng.normal(0, 2)
                
                humidity = 50 + rng.normal(0, 15)
                humidity = np.clip(humidity, 10, 95)
                
                from app.utils import calculate_heat_index
                heat_index = calculate_heat_index(temp, humidity)
                
                obs = Observation(
                    station_id=station.id,
                    timestamp=timestamp,
                    temperature=round(temp, 1),
                    humidity=round(humidity, 1),
                    heat_index=round(heat_index, 1),
                    wind_speed=max(0, rng.normal(5, 2)),
                    pressure=1013 + rng.normal(0, 1),
                    battery_pct=80 + rng.normal(0, 10),
                    signal_strength=85 + rng.normal(0, 5),
                    is_anomaly=rng.random() < 0.05,
                )
                observations.append(obs)
                session.add(obs)
        
        # Batch commit
        session.commit()
    
    print(f"✓ Seeded AWS observations")


def seed_forecasts(session):
    """Generate sample forecasts."""
    print("Creating sample forecasts...")
    
    regions = [
        'Northwest India', 'Northeast India', 'West & Central', 
        'East & Northeast', 'South Peninsular', 'Himalayas'
    ]
    
    # Create 7-day forecast for today + 1 year history for validation
    now = datetime.now()
    
    for region in regions:
        # Historical forecasts for validation
        for days_back in range(365, 0, -7):
            forecast_date = now - timedelta(days=days_back)
            
            for lead_day in range(1, 8):
                # Realistic forecast values
                base_tmax = 32 - (np.sin(forecast_date.timetuple().tm_yday / 365 * 2 * np.pi) * 5)
                
                forecast = Forecast(
                    timestamp=forecast_date,
                    region=region,
                    day_ahead=lead_day,
                    tmax_mean=base_tmax + np.random.normal(0, 1),
                    tmax_lower=base_tmax - 2 + np.random.normal(0, 0.5),
                    tmax_upper=base_tmax + 2 + np.random.normal(0, 0.5),
                    heatwave_prob=np.random.uniform(0, 0.3),
                    severity_class='Normal',
                    model_version='v1.0',
                )
                session.add(forecast)
        
        session.commit()
    
    print(f"✓ Created forecasts for {len(regions)} regions")


def main():
    """Main seeding function."""
    print("\n" + "="*60)
    print("HeatWatch India - Database Seeding Script")
    print("="*60 + "\n")
    
    # Create tables
    print("Creating database schema...\n")
    Base.metadata.drop_all(bind=engine)  # Clean slate
    Base.metadata.create_all(bind=engine)
    print("✓ Database schema created\n")
    
    session = SessionLocal()
    
    try:
        seed_users(session)
        print()
        seed_stations(session)
        print()
        seed_gridded_data(session)
        print()
        seed_observations(session)
        print()
        seed_forecasts(session)
        
        print("\n" + "="*60)
        print("✓ Database seeding completed successfully!")
        print("="*60)
        print("\nDemo Users:")
        print("  - meteorologist@heatwatch.demo / password123")
        print("  - admin@heatwatch.demo / admin123")
        print("  - viewer@heatwatch.demo / viewer123")
        print("\nDatabase location: backend/data/heatwatch.db")
        print()
        
    except Exception as e:
        print(f"\n✗ Error during seeding: {e}")
        import traceback
        traceback.print_exc()
        session.rollback()
    finally:
        session.close()


if __name__ == '__main__':
    pass
