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
    SocialPost, Advisory, Approval, Dissemination, AuditLog, ModelRun, MisinformationClaim
)
from app.auth import get_password_hash
from simulators.gridded_data import GriddedDataGenerator
from simulators.aws_simulator import AWSStation
from simulators.social_generator import SocialPostsGenerator

# Database setup
DATABASE_URL = 'sqlite:///./backend/data/heatwatch.db'
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(bind=engine)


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


def seed_social_posts(session):
    """Generate and seed social media posts."""
    print("Generating social media posts (~50,000)...")
    
    generator = SocialPostsGenerator(seed=42, years=5)
    start_date = datetime.now() - timedelta(days=365*5)
    
    df = generator.generate_full_corpus(start_date)
    print(f"  Generated {len(df)} posts")
    
    # Insert in batches
    batch_size = 500
    for i in range(0, len(df), batch_size):
        batch = df.iloc[i:i+batch_size]
        for _, row in batch.iterrows():
            post = SocialPost(
                timestamp=row['timestamp'],
                platform=row['platform'],
                account_handle=row['account_handle'],
                text=row['text'],
                region=row['region'],
                language=row['language'],
                sentiment=row['sentiment'],
                emotion=row['emotion'],
                topic=row['topic'],
                likes=row['likes'],
                shares=row['shares'],
                replies=row['replies'],
                hashtags=row['hashtags'],
                is_misinformation=row['is_misinformation'],
                flagged_reason=row['flagged_reason'],
            )
            session.add(post)
        
        session.commit()
        print(f"  ✓ Inserted {i + len(batch)} / {len(df)} social posts")
    
    print(f"✓ Seeded social posts")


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
        seed_social_posts(session)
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
    main()
