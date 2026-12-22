from fastapi.testclient import TestClient

from coffee import api, db
from coffee.config import HORIZONS


def test_health_reports_a_missing_database(monkeypatch):
    def broken():
        raise RuntimeError("DATABASE_URL이 없습니다")
    monkeypatch.setattr(db, "connect", broken)
    response = TestClient(api.app).get("/health")
    assert response.status_code == 503 and response.json() == {"status": "db_unavailable"}


def test_unknown_horizon_and_region_are_rejected_before_the_database(monkeypatch):
    monkeypatch.setattr(db, "connect", lambda: (_ for _ in ()).throw(AssertionError("DB를 열면 안 된다")))
    client = TestClient(api.app)
    assert api.HORIZONS == HORIZONS  # API는 설정 파일을 읽지 않으므로 두 곳의 값이 같은지 확인한다
    assert client.get("/api/forecasts/history", params={"horizon": 5}).status_code == 422
    assert client.get("/api/weather", params={"region": "br_sul_minas' OR 1=1 --"}).status_code == 422
