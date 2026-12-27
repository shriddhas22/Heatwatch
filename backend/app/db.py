"""Database configuration and SQLAlchemy setup."""
import os
from pathlib import Path
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.base import Base
from app.config import settings

# SQLite database path
default_database_path = Path(__file__).resolve().parents[1] / "data" / "heatwatch.db"
default_database_path.parent.mkdir(parents=True, exist_ok=True)
DATABASE_URL = os.getenv('DATABASE_URL', settings.database_url)

# Create engine
engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False} if "sqlite" in DATABASE_URL else {},
    echo=False,
)

# Create session factory
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db():
    """Dependency for FastAPI to get DB session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db():
    """Initialize database tables."""
    Base.metadata.create_all(bind=engine)
    with engine.begin() as connection:
        columns = {
            row["name"]
            for row in connection.exec_driver_sql("PRAGMA table_info(social_posts)").mappings()
        }
        additions = {
            "source_id": "VARCHAR(100)",
            "source_dataset": "VARCHAR(100)",
            "source_version": "VARCHAR(100)",
            "source_files": "JSON",
            "subreddit": "VARCHAR(100)",
            "source_labels": "JSON",
            "annotation_votes": "JSON",
            "annotation_count": "INTEGER",
            "unclear_annotation_count": "INTEGER",
            "sentiment_score": "FLOAT",
        }
        for name, column_type in additions.items():
            if name not in columns:
                connection.exec_driver_sql(
                    f"ALTER TABLE social_posts ADD COLUMN {name} {column_type}"
                )
        connection.exec_driver_sql(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_social_posts_source_id "
            "ON social_posts (source_id) WHERE source_id IS NOT NULL"
        )
        advisory_columns = {
            row["name"]
            for row in connection.exec_driver_sql("PRAGMA table_info(advisories)").mappings()
        }
        if "structured_report" not in advisory_columns:
            connection.exec_driver_sql(
                "ALTER TABLE advisories ADD COLUMN structured_report JSON"
            )
