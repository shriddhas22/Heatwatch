"""FastAPI configuration and settings."""
import os
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings."""
    app_name: str = "Rainfall Anomaly Detection and Pattern Analysis"
    debug: bool = True
    database_url: str = f"sqlite:///{(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'data', 'heatwatch.db'))).replace(os.sep, '/')}"
    secret_key: str = "your-secret-key-change-in-production"
    jwt_algorithm: str = "HS256"
    jwt_expiration_hours: int = 24
    
    class Config:
        env_file = ".env"


settings = Settings()
