from fastapi.testclient import TestClient

from app.db import SessionLocal, init_db
from app.main import app
from app import models
from app.services.drought.district_analytics import CANONICAL_DISTRICTS

init_db()
client = TestClient(app)

REQUIRED_REPORT_KEYS = {
    "title_and_reference",
    "advisory_type",
    "target_region_and_stakeholder",
    "severity_and_validity",
    "situation_overview",
    "supporting_observations",
    "relevant_evidence",
    "potential_implications",
    "recommended_actions",
    "data_sources_and_limitations",
}


def test_advisory_generation_supports_all_36_canonical_districts():
    assert len(CANONICAL_DISTRICTS) == 36
    assert "Mumbai City" in CANONICAL_DISTRICTS
    assert "Mumbai Suburban" in CANONICAL_DISTRICTS

    for district in CANONICAL_DISTRICTS:
        res = client.post(
            "/advisories/generate",
            json={
                "region": district,
                "target_stakeholder": "Citizens",
                "language": "en",
                "severity": "Moderate",
                "advisory_type": "rainfall",
            },
        )
        assert res.status_code == 200, f"Failed for {district}: {res.text}"
        data = res.json()
        assert data["region"] == district
        assert "No verified district rainfall observations" not in data["structured_report"]["supporting_observations"]
        assert REQUIRED_REPORT_KEYS.issubset(data["structured_report"].keys())


def test_advisory_alias_resolution_and_mumbai_ambiguity():
    aur = client.post(
        "/advisories/generate",
        json={
            "region": "Aurangabad",
            "target_stakeholder": "Farmers",
            "language": "en",
            "severity": "Low",
            "advisory_type": "rainfall",
        },
    )
    assert aur.status_code == 200
    assert aur.json()["region"] == "Chhatrapati Sambhajinagar"

    amb = client.post(
        "/advisories/generate",
        json={
            "region": "Mumbai",
            "target_stakeholder": "Citizens",
            "language": "en",
            "severity": "Low",
            "advisory_type": "heatwave",
        },
    )
    assert amb.status_code == 400
    assert "Mumbai City" in amb.json()["detail"]
    assert "Mumbai Suburban" in amb.json()["detail"]


def test_structured_report_persists_across_review_and_archive():
    gen = client.post(
        "/advisories/generate",
        json={
            "region": "Pune",
            "target_stakeholder": "Health",
            "language": "en",
            "severity": "High",
            "advisory_type": "rainfall",
        },
    )
    assert gen.status_code == 200
    created = gen.json()
    adv_id = created["id"]
    original_report = created["structured_report"]
    assert REQUIRED_REPORT_KEYS.issubset(original_report.keys())

    rev = client.post(
        f"/advisories/{adv_id}/review",
        json={"action": "Approved", "comment": "Checked", "reason": "Audit"},
    )
    assert rev.status_code == 200
    assert rev.json()["structured_report"] == original_report

    archive = client.get("/advisories")
    assert archive.status_code == 200
    matched = next(item for item in archive.json() if item["id"] == adv_id)
    assert matched["structured_report"] == original_report


def test_advisory_approval_and_dissemination_state_machine(monkeypatch):
    from datetime import date as dt_date
    from app.services.prediction_service import prediction_service

    orig_get_latest = prediction_service.get_latest_observation

    def fake_fresh_latest(district: str):
        rec = orig_get_latest(district)
        if rec:
            rec = dict(rec)
            rec["observation_date"] = dt_date.today().isoformat()
        return rec

    monkeypatch.setattr(prediction_service, "get_latest_observation", fake_fresh_latest)

    gen = client.post(
        "/advisories/generate",
        json={
            "region": "Nagpur",
            "target_stakeholder": "Municipal",
            "language": "en",
            "severity": "High",
            "advisory_type": "rainfall",
        },
    )
    assert gen.status_code == 200
    adv_id = gen.json()["id"]

    # Cannot disseminate directly from Draft
    early_dissem = client.post(
        f"/advisories/{adv_id}/review",
        json={"action": "Disseminated", "comment": "Skip", "reason": "Invalid"},
    )
    assert early_dissem.status_code == 400

    # Approve first
    approved = client.post(
        f"/advisories/{adv_id}/review",
        json={"action": "Approved", "comment": "OK", "reason": "Valid"},
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "Approved"

    # Disseminate after Approved
    dissem = client.post(
        f"/advisories/{adv_id}/review",
        json={"action": "Disseminated", "comment": "Publish", "reason": "Valid"},
    )
    assert dissem.status_code == 200
    assert dissem.json()["status"] == "Disseminated"

    # Verify Dissemination row created
    db = SessionLocal()
    try:
        rows = db.query(models.Dissemination).filter(models.Dissemination.advisory_id == adv_id).all()
        assert len(rows) == 1
        assert rows[0].delivery_status == "Sent"
    finally:
        db.close()

    # Prevent duplicate dissemination
    dup = client.post(
        f"/advisories/{adv_id}/review",
        json={"action": "Disseminated", "comment": "Again", "reason": "Duplicate"},
    )
    assert dup.status_code == 409

    # Prevent arbitrary reversal from Disseminated
    rev = client.post(
        f"/advisories/{adv_id}/review",
        json={"action": "Approved", "comment": "Revert", "reason": "Invalid"},
    )
    assert rev.status_code == 400


def test_advisory_freshness_stale_observation():
    res = client.post(
        "/advisories/generate",
        json={
            "region": "Pune",
            "target_stakeholder": "Farmers",
            "language": "en",
            "severity": "High",
            "advisory_type": "rainfall",
        },
    )
    assert res.status_code == 200
    report = res.json()["structured_report"]
    freshness = report["data_freshness"]
    assert freshness["status"] == "stale"
    assert freshness["observation_date"] == "2026-10-13"
    assert freshness["age_days"] > freshness["max_age_days"]
    assert "Historical Analysis Only" in report["severity_and_validity"]
    assert "No current operational validity" in report["severity_and_validity"]
    assert "Historical Rainfall Analysis" in report["situation_overview"]
    assert "STALE" in report["supporting_observations"]
    assert "status=stale" in report["data_sources_and_limitations"]


def test_advisory_freshness_fresh_observation(monkeypatch):
    from datetime import date as dt_date
    from app.services.prediction_service import prediction_service

    orig_get_latest = prediction_service.get_latest_observation

    def fake_latest(district: str):
        rec = orig_get_latest(district)
        if rec:
            rec = dict(rec)
            rec["observation_date"] = dt_date.today().isoformat()
        return rec

    monkeypatch.setattr(prediction_service, "get_latest_observation", fake_latest)
    res = client.post(
        "/advisories/generate",
        json={
            "region": "Pune",
            "target_stakeholder": "Citizens",
            "language": "en",
            "severity": "Moderate",
            "advisory_type": "rainfall",
        },
    )
    assert res.status_code == 200
    report = res.json()["structured_report"]
    assert report["data_freshness"]["status"] == "fresh"
    assert report["data_freshness"]["age_days"] == 0
    assert report["title_and_reference"].startswith("Rainfall Anomaly Advisory")
    assert "Valid " in report["severity_and_validity"]
    assert "age: 0d" in report["severity_and_validity"]


def test_advisory_freshness_missing_observation():
    res = client.post(
        "/advisories/generate",
        json={
            "region": "Northwest India",
            "target_stakeholder": "Citizens",
            "language": "en",
            "severity": "Low",
            "advisory_type": "rainfall",
        },
    )
    assert res.status_code == 200
    report = res.json()["structured_report"]
    assert report["data_freshness"]["status"] == "missing"
    assert "Insufficient Current Data" in report["severity_and_validity"]
    assert "No current operational validity" in report["severity_and_validity"]
    assert "Insufficient-Current-Data Draft" in report["situation_overview"]


def _assert_dissemination_blocked(adv_id: int) -> None:
    approved = client.post(
        f"/advisories/{adv_id}/review",
        json={"action": "Approved", "comment": "Internal archival", "reason": "Audit"},
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "Approved"

    dissem = client.post(
        f"/advisories/{adv_id}/review",
        json={"action": "Disseminated", "comment": "Attempt public", "reason": "Should fail"},
    )
    assert dissem.status_code == 400
    assert "fresh" in dissem.json()["detail"].lower()

    db = SessionLocal()
    try:
        rows = db.query(models.Dissemination).filter(models.Dissemination.advisory_id == adv_id).all()
        assert len(rows) == 0
    finally:
        db.close()


def test_stale_rainfall_advisory_cannot_be_disseminated():
    gen = client.post(
        "/advisories/generate",
        json={
            "region": "Mumbai City",
            "target_stakeholder": "Citizens",
            "language": "en",
            "severity": "High",
            "advisory_type": "rainfall",
        },
    )
    assert gen.status_code == 200
    assert gen.json()["structured_report"]["data_freshness"]["status"] == "stale"
    _assert_dissemination_blocked(gen.json()["id"])


def test_stale_heatwave_advisory_cannot_be_disseminated(monkeypatch):
    from datetime import date as dt_date, timedelta
    from app.services import weather_service

    stale_day = (dt_date.today() - timedelta(days=10)).isoformat()
    monkeypatch.setattr(
        weather_service,
        "get_maharashtra_district_daily_tmax",
        lambda: {
            "districts": [
                {
                    "district": "Pune",
                    "is_fallback": False,
                    "source": "open_meteo_forecast_daily",
                    "daily": [{"date": stale_day, "tmax_c": 41.2}],
                }
            ]
        },
    )
    gen = client.post(
        "/advisories/generate",
        json={
            "region": "Pune",
            "target_stakeholder": "Citizens",
            "language": "en",
            "severity": "High",
            "advisory_type": "heatwave",
        },
    )
    assert gen.status_code == 200
    assert gen.json()["structured_report"]["data_freshness"]["status"] == "stale"
    _assert_dissemination_blocked(gen.json()["id"])


def test_missing_and_legacy_advisories_cannot_be_disseminated():
    missing_gen = client.post(
        "/advisories/generate",
        json={
            "region": "Northwest India",
            "target_stakeholder": "Citizens",
            "language": "en",
            "severity": "Low",
            "advisory_type": "heatwave",
        },
    )
    assert missing_gen.status_code == 200
    assert missing_gen.json()["structured_report"]["data_freshness"]["status"] == "missing"
    _assert_dissemination_blocked(missing_gen.json()["id"])

    # Legacy advisory without structured_report / data_freshness metadata
    db = SessionLocal()
    try:
        legacy = models.Advisory(
            region="Pune",
            target_stakeholder="Citizens",
            language="en",
            severity="Moderate",
            actions="Legacy action",
            full_text="Legacy advisory text",
            status="Draft",
            structured_report=None,
        )
        db.add(legacy)
        db.commit()
        db.refresh(legacy)
        legacy_id = legacy.id
    finally:
        db.close()

    _assert_dissemination_blocked(legacy_id)

