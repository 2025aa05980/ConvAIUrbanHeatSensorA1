"""API surface and unit tests for the analysis modules."""
from datetime import datetime, timedelta

from src.calibration import expected_drift
from src.neighbors import find_neighbors, haversine_km, peak_period
from src.repository import Repository


def test_health_sensors_and_pages(client):
    assert client.get("/api/health").get_json()["synthetic_data"] is True
    assert client.get("/api/sensors").get_json()["count"] == 16
    assert client.get("/api/sensors?zone=Z-RIVER").get_json()["count"] == 4
    assert client.get("/api/sensors?zone=nope").status_code == 404
    for url in ("/", "/chat"):
        assert client.get(url).status_code == 200
    assert client.post("/chat", json={"message": "help"}).status_code == 200
    assert client.get("/api/unknown").get_json()["status"] == "FAILED"


def test_expected_drift_curve():
    assert expected_drift(60, 0.02, 90) == 0.0
    assert expected_drift(310, 0.02, 90) == 4.4


def test_haversine_and_neighbor_radius():
    assert haversine_km({"lat": 10, "lon": -30}, {"lat": 10, "lon": -30}) == 0
    repo = Repository()
    assert len(find_neighbors(repo, "HS-101")) == 3
    assert find_neighbors(repo, "HS-401") == []


def test_peak_period_rejects_gaps():
    start = datetime(2026, 7, 15)
    gapped = [(start + timedelta(hours=h), 5.0) for h in (0, 2, 4)]
    assert peak_period(gapped) is None
