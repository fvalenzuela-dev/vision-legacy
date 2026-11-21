from fastapi.testclient import TestClient

from radar_equipo import app as app_module


def test_get_health_returns_ok_status():
    client = TestClient(app_module.create_app())

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_post_health_returns_method_not_allowed():
    client = TestClient(app_module.create_app())

    response = client.post("/health")

    assert response.status_code == 405
