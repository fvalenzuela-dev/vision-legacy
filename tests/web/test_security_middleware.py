import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from radar_equipo import app as app_module

PORT = 8000
APP_URL = "http://127.0.0.1:8000"
OK_STATUS = 200
BAD_REQUEST_STATUS = 400
FORBIDDEN_STATUS = 403
NOT_FOUND_STATUS = 404
HOST_ERROR_BODY = {"detail": "Invalid Host header"}
ORIGIN_ERROR_BODY = {"detail": "Cross-origin request rejected"}
UNSAFE_METHODS = ["POST", "PUT", "PATCH", "DELETE"]


def build_app() -> FastAPI:
    """Create the app with extra handlers for every state-changing method."""
    app = app_module.create_app(port=PORT)

    @app.api_route("/probe", methods=[*UNSAFE_METHODS, "GET"])
    def probe() -> dict[str, str]:
        return {"reached": "handler"}

    return app


def make_client() -> TestClient:
    return TestClient(build_app(), base_url=APP_URL)


@pytest.mark.parametrize("host", ["127.0.0.1:8000", "localhost:8000", "LOCALHOST:8000"])
def test_get_health_accepts_loopback_hosts(host: str):
    client = make_client()

    response = client.get("/health", headers={"Host": host})

    assert response.status_code == OK_STATUS
    assert response.json() == {"status": "ok"}


@pytest.mark.parametrize(
    "host",
    ["evil.com", "127.0.0.1.evil.com", "127.0.0.1:9999", ""],
)
def test_get_health_rejects_foreign_hosts_with_400(host: str):
    client = make_client()

    response = client.get("/health", headers={"Host": host})

    assert response.status_code == BAD_REQUEST_STATUS
    assert response.json() == HOST_ERROR_BODY


def test_host_check_covers_unknown_routes():
    client = make_client()

    response = client.get("/does-not-exist", headers={"Host": "evil.com"})

    assert response.status_code == BAD_REQUEST_STATUS


def test_host_check_runs_before_the_origin_check():
    client = make_client()

    response = client.post("/probe", headers={"Host": "evil.com", "Origin": "http://evil.com"})

    assert response.status_code == BAD_REQUEST_STATUS


def test_unknown_route_with_valid_host_still_returns_404():
    client = make_client()

    response = client.get("/does-not-exist")

    assert response.status_code == NOT_FOUND_STATUS


def test_post_with_app_origin_reaches_the_handler():
    client = make_client()

    response = client.post("/probe", headers={"Origin": APP_URL})

    assert response.status_code == OK_STATUS
    assert response.json() == {"reached": "handler"}


@pytest.mark.parametrize(
    "origin",
    ["http://evil.com", "null", "https://127.0.0.1:8000"],
)
def test_post_with_foreign_origin_is_rejected_with_403(origin: str):
    client = make_client()

    response = client.post("/probe", headers={"Origin": origin})

    assert response.status_code == FORBIDDEN_STATUS
    assert response.json() == ORIGIN_ERROR_BODY


def test_post_without_origin_accepts_a_same_app_referer():
    client = make_client()

    response = client.post("/probe", headers={"Referer": "http://localhost:8000/records"})

    assert response.status_code == OK_STATUS


def test_post_without_origin_rejects_a_foreign_referer():
    client = make_client()

    response = client.post("/probe", headers={"Referer": "http://evil.com/x"})

    assert response.status_code == FORBIDDEN_STATUS


def test_post_without_origin_or_referer_is_rejected():
    client = make_client()

    response = client.post("/probe")

    assert response.status_code == FORBIDDEN_STATUS
    assert response.json() == ORIGIN_ERROR_BODY


@pytest.mark.parametrize("method", UNSAFE_METHODS)
def test_unsafe_methods_with_foreign_origin_are_rejected(method: str):
    client = make_client()

    response = client.request(method, "/probe", headers={"Origin": "http://evil.com"})

    assert response.status_code == FORBIDDEN_STATUS


@pytest.mark.parametrize("method", UNSAFE_METHODS)
def test_unsafe_methods_with_app_origin_reach_the_handler(method: str):
    client = make_client()

    response = client.request(method, "/probe", headers={"Origin": APP_URL})

    assert response.status_code == OK_STATUS


def test_post_to_unknown_route_with_foreign_origin_is_rejected_before_routing():
    client = make_client()

    response = client.post("/does-not-exist", headers={"Origin": "http://evil.com"})

    assert response.status_code == FORBIDDEN_STATUS


def test_get_with_foreign_origin_and_valid_host_is_allowed():
    client = make_client()

    response = client.get("/health", headers={"Origin": "http://evil.com"})

    assert response.status_code == OK_STATUS


def test_middleware_uses_the_port_given_to_create_app():
    other_port = 9999
    client = TestClient(
        app_module.create_app(port=other_port), base_url=f"http://127.0.0.1:{other_port}"
    )

    accepted = client.get("/health")
    rejected = client.get("/health", headers={"Host": "127.0.0.1:8000"})

    assert accepted.status_code == OK_STATUS
    assert rejected.status_code == BAD_REQUEST_STATUS
