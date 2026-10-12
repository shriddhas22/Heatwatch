from datetime import datetime
import os
import sys

import pandas as pd
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))
from app.base import Base
from app.db import get_db
from app.main import app
from app.models import SocialPost
from scripts.import_heatwave_twitter import DATASET_ID, load_tweets


def _workbook(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows, columns=["Unnamed: 0", 0, 1]).to_excel(path, index=False)


def test_twitter_workbook_import_normalizes_deduplicates_and_keeps_provenance(tmp_path):
    data_root = tmp_path / "Twitter"
    row = (0, datetime(2015, 5, 1, 23, 1, 59), "  A   wonderful heatwave! ")
    _workbook(
        data_root / "List" / "heat wave india" / "list_heat wave india 2015-05.xlsx",
        [row, row, (2, datetime(2015, 5, 2), None)],
    )
    _workbook(
        data_root / "List" / "heatwave india" / "list_heatwave india 2015-05.xlsx",
        [(0, datetime(2015, 5, 1, 23, 1, 59), "A wonderful heatwave!"),
         (1, datetime(2015, 5, 2), "A difficult day")],
    )

    posts, stats = load_tweets(data_root)

    assert stats == {
        "files": 2,
        "source_rows": 5,
        "missing_text": 1,
        "invalid_timestamp": 0,
        "duplicates": 2,
        "imported": 2,
    }
    first = next(post for post in posts if post["timestamp"] == datetime(2015, 5, 1, 23, 1, 59))
    assert first["text"] == "A wonderful heatwave!"
    assert first["source_dataset"] == DATASET_ID
    assert first["source_id"].startswith("sha256:")
    assert len(first["source_files"]) == 2
    assert first["region"] is None
    assert first["language"] is None
    assert first["likes"] is None
    assert first["sentiment"] == "positive"


def _test_database():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    test_session = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    return engine, test_session


def _override_database(test_session):
    def override_get_db():
        session = test_session()
        try:
            yield session
        finally:
            session.close()

    previous = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = override_get_db
    return previous


def _restore_database(engine, previous):
    if previous is None:
        app.dependency_overrides.pop(get_db, None)
    else:
        app.dependency_overrides[get_db] = previous
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def test_social_api_filters_redacts_text_and_returns_aggregates():
    engine, test_session = _test_database()
    session = test_session()
    session.add_all([
        SocialPost(
            timestamp=datetime(2015, 5, 1), platform="Twitter",
            text="A wonderful sunny day at https://example.com #bright",
            sentiment="positive", sentiment_score=0.8,
            source_id="sha256:private-key-1", source_files=["List/heat wave india/2015-05.xlsx"],
            source_dataset=DATASET_ID,
        ),
        SocialPost(
            timestamp=datetime(2015, 5, 2), platform="Twitter",
            text="A difficult and sad day",
            sentiment="negative", sentiment_score=-0.7,
            source_id="sha256:private-key-2", source_dataset=DATASET_ID,
        ),
        SocialPost(
            timestamp=datetime(2015, 5, 3), platform="Twitter",
            text="Just sharing a note",
            sentiment="neutral", sentiment_score=0.0,
            source_id="sha256:private-key-3", source_dataset=DATASET_ID,
        ),
    ])
    session.commit()
    session.close()

    previous = _override_database(test_session)
    try:
        client = TestClient(app)
        page_one = client.get("/social/posts?limit=2&offset=0")
        page_two = client.get("/social/posts?limit=2&offset=2")
        assert page_one.status_code == 200
        assert isinstance(page_one.json(), list)
        assert len(page_one.json()) == 2
        assert page_one.headers["X-Total-Count"] == "3"
        assert len(page_two.json()) == 1
        assert all(item["text"] is None for item in page_one.json())
        assert all(item["source_id"] is None for item in page_one.json())
        assert all(item["source_files"] is None for item in page_one.json())

        filtered = client.get("/social/posts?sentiment=positive")
        assert len(filtered.json()) == 1
        dated = client.get("/social/posts?start_date=2015-05-02&end_date=2015-05-02")
        assert len(dated.json()) == 1
        assert client.get("/social/posts?q=secret").status_code == 403
        assert client.get("/social/posts?start_date=2015-05-03&end_date=2015-05-01").status_code == 422
        assert client.get("/social/posts?region=Maharashtra").json() == []

        overview = client.get("/social/overview").json()
        assert overview["total"] == 3
        assert overview["sentiment_counts"] == {"positive": 1, "neutral": 1, "negative": 1}
        assert overview["date_range"] == {"start": "2015-05-01", "end": "2015-05-03"}
        assert overview["monthly_counts"] == [{"month": "2015-05", "count": 3}]
        assert overview["yearly_counts"] == [{"year": 2015, "count": 3}]
        terms = {term["term"] for term in overview["top_terms"]}
        assert "sunny" in terms
        assert not terms.intersection({"heatwave", "india"})
        assert "bright" in terms
    finally:
        _restore_database(engine, previous)


def test_social_api_empty_dataset_returns_explicit_empty_values():
    engine, test_session = _test_database()
    previous = _override_database(test_session)
    try:
        client = TestClient(app)
        posts = client.get("/social/posts")
        overview = client.get("/social/overview").json()
        assert posts.status_code == 200
        assert posts.json() == []
        assert posts.headers["X-Total-Count"] == "0"
        assert overview["total"] == 0
        assert overview["sentiment_counts"] == {"positive": 0, "neutral": 0, "negative": 0}
        assert overview["date_range"] == {"start": None, "end": None}
        assert overview["monthly_counts"] == []
        assert overview["yearly_counts"] == []
        assert overview["top_terms"] == []
    finally:
        _restore_database(engine, previous)
