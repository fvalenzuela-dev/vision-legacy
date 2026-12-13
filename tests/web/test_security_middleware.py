import inspect

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from radar_equipo import app as app_module
from radar_equipo import security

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
    app = app_module.create_app()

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


def test_neither_create_app_nor_the_middleware_take_a_port():
    assert "port" not in inspect.signature(app_module.create_app).parameters
    assert "port" not in inspect.signature(security.HostOriginMiddleware.__init__).parameters


@pytest.mark.parametrize(
    "host", ["127.0.0.1:50949", "localhost:7777", "127.0.0.1", "LOCALHOST:9000"]
)
def test_get_accepts_loopback_hosts_on_any_port(host: str):
    response = make_client().get("/health", headers={"Host": host})

    assert response.status_code == OK_STATUS


@pytest.mark.parametrize("host", ["malo.com:8000", "malo.com", "127.0.0.1:abc", "127.0.0.1:0"])
def test_get_rejects_foreign_hosts_and_invalid_ports(host: str):
    response = make_client().get("/health", headers={"Host": host})

    assert response.status_code == BAD_REQUEST_STATUS
    assert response.json() == HOST_ERROR_BODY


def test_post_with_origin_equal_to_the_host_on_another_port_reaches_the_handler():
    response = make_client().post(
        "/probe", headers={"Host": "127.0.0.1:50949", "Origin": "http://127.0.0.1:50949"}
    )

    assert response.status_code == OK_STATUS


def test_post_with_a_same_host_referer_on_another_port_reaches_the_handler():
    headers = {"Host": "127.0.0.1:50949", "Referer": "http://127.0.0.1:50949/incidents"}

    response = make_client().post("/probe", headers=headers)

    assert response.status_code == OK_STATUS


@pytest.mark.parametrize(
    "origin",
    ["http://127.0.0.1:8000", "http://localhost:50949", "http://malo.com:50949"],
)
def test_post_with_origin_different_from_the_host_is_rejected(origin: str):
    response = make_client().post("/probe", headers={"Host": "127.0.0.1:50949", "Origin": origin})

    assert response.status_code == FORBIDDEN_STATUS
    assert response.json() == ORIGIN_ERROR_BODY


def test_post_with_a_referer_on_another_port_is_rejected():
    headers = {"Host": "127.0.0.1:50949", "Referer": "http://127.0.0.1:8000/x"}

    response = make_client().post("/probe", headers=headers)

    assert response.status_code == FORBIDDEN_STATUS


def test_origin_comparison_ignores_case():
    response = make_client().post(
        "/probe", headers={"Host": "LOCALHOST:9000", "Origin": "http://localhost:9000"}
    )

    assert response.status_code == OK_STATUS
