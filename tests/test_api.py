"""DB 없이 확인하는 API 입력 계약."""
from fastapi.testclient import TestClient

from coffee import api, db
from coffee.config import SETTINGS


def test_api_weather_regions_match_configured_sources():
    assert list(api.REGIONS) == [region["id"] for region in SETTINGS["weather"]["regions"]]
    assert list(api.HORIZONS) == list(SETTINGS["horizons"]) == [20, 60, 120]


def test_latest_forecasts_passes_serving_horizons_and_history_rejects_legacy_5d(monkeypatch):
    seen = []

    class DummyConn:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    monkeypatch.setattr(db, "connect", lambda: DummyConn())
    monkeypatch.setattr(db, "read_latest_forecasts", lambda conn, horizons=None: seen.append(horizons) or [])

    client = TestClient(api.app)
    response = client.get("/api/forecasts/latest")
    assert response.status_code == 200 and response.json() == []
    assert seen == [api.HORIZONS]
    assert client.get("/api/forecasts/history", params={"horizon": 5}).status_code == 422
