from fastapi.testclient import TestClient

from radar_equipo import app as app_module

APP_URL = "http://127.0.0.1:8000"


def test_get_health_returns_ok_status():
    client = TestClient(app_module.create_app(), base_url=APP_URL)

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_post_health_returns_method_not_allowed():
    client = TestClient(app_module.create_app(), base_url=APP_URL)

    response = client.post("/health", headers={"Origin": APP_URL})

    assert response.status_code == 405
