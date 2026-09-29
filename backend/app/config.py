"""FastAPI configuration and settings."""
import os
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings."""
    app_name: str = "HeatWatch India"
    debug: bool = True
    database_url: str = "sqlite:///./backend/data/heatwatch.db"
    secret_key: str = "your-secret-key-change-in-production"
    jwt_algorithm: str = "HS256"
    jwt_expiration_hours: int = 24
    
    class Config:
        env_file = ".env"


settings = Settings()
