import pytest

from radar_equipo import security

PORT = 8000
OTHER_PORT = 9999


@pytest.mark.parametrize(
    "host",
    ["127.0.0.1:8000", "localhost:8000", "LOCALHOST:8000", "LocalHost:8000"],
)
def test_is_allowed_host_accepts_loopback_names_with_the_app_port(host: str):
    assert security.is_allowed_host(host, PORT) is True


@pytest.mark.parametrize(
    "host",
    [
        None,
        "",
        "evil.com",
        "evil.com:8000",
        "127.0.0.1.evil.com",
        "127.0.0.1.evil.com:8000",
        "127.0.0.1:9999",
        "localhost:9999",
        "127.0.0.1",
        "localhost",
        "127.0.0.1:8000.evil.com",
        "127.0.0.1:8000:8000",
        " 127.0.0.1:8000",
        "user@127.0.0.1:8000",
    ],
)
def test_is_allowed_host_rejects_everything_else(host: str | None):
    assert security.is_allowed_host(host, PORT) is False


def test_is_allowed_host_follows_the_configured_port():
    assert security.is_allowed_host("127.0.0.1:9999", OTHER_PORT) is True
    assert security.is_allowed_host("127.0.0.1:8000", OTHER_PORT) is False


@pytest.mark.parametrize(
    "origin",
    ["http://127.0.0.1:8000", "http://localhost:8000", "HTTP://LOCALHOST:8000"],
)
def test_is_allowed_origin_accepts_the_app_origin(origin: str):
    assert security.is_allowed_origin(origin, None, PORT) is True


@pytest.mark.parametrize(
    "origin",
    [
        "http://evil.com",
        "null",
        "",
        "https://127.0.0.1:8000",
        "http://127.0.0.1:9999",
        "http://127.0.0.1",
        "http://127.0.0.1:8000.evil.com",
        "http://127.0.0.1:8000/",
        "http://127.0.0.1:8000@evil.com",
        "127.0.0.1:8000",
    ],
)
def test_is_allowed_origin_rejects_foreign_origins(origin: str):
    assert security.is_allowed_origin(origin, None, PORT) is False


def test_is_allowed_origin_rejects_foreign_origin_even_with_valid_referer():
    result = security.is_allowed_origin("http://evil.com", "http://localhost:8000/records", PORT)

    assert result is False


def test_is_allowed_origin_ignores_referer_when_origin_is_valid():
    result = security.is_allowed_origin("http://localhost:8000", "http://evil.com/x", PORT)

    assert result is True


@pytest.mark.parametrize(
    "referer",
    [
        "http://localhost:8000/records",
        "http://127.0.0.1:8000/",
        "http://127.0.0.1:8000",
        "http://LOCALHOST:8000/a?b=c",
    ],
)
def test_is_allowed_origin_falls_back_to_referer_when_origin_is_missing(referer: str):
    assert security.is_allowed_origin(None, referer, PORT) is True


@pytest.mark.parametrize(
    "referer",
    [
        None,
        "",
        "http://evil.com/x",
        "https://localhost:8000/records",
        "http://localhost:9999/records",
        "http://localhost:8000.evil.com/x",
        "http://localhost:8000@evil.com/x",
        "/records",
        "localhost:8000/records",
        "http://[::1/records",
    ],
)
def test_is_allowed_origin_rejects_missing_origin_without_valid_referer(referer: str | None):
    assert security.is_allowed_origin(None, referer, PORT) is False


LAN_HOSTS = ("192.168.1.24", "radar-pc")


@pytest.mark.parametrize("host", ["192.168.1.24:8000", "RADAR-PC:8000", "localhost:8000"])
def test_is_allowed_host_accepts_extra_names_and_keeps_loopback(host: str):
    assert security.is_allowed_host(host, PORT, LAN_HOSTS) is True


@pytest.mark.parametrize(
    "host", ["192.168.1.24:9999", "192.168.1.24", "192.168.1.25:8000", "evil.radar-pc:8000"]
)
def test_is_allowed_host_rejects_extra_names_with_another_port_or_name(host: str):
    assert security.is_allowed_host(host, PORT, LAN_HOSTS) is False


def test_is_allowed_origin_accepts_extra_names_with_the_app_port():
    assert security.is_allowed_origin("http://192.168.1.24:8000", None, PORT, LAN_HOSTS) is True
    assert security.is_allowed_origin(None, "http://radar-pc:8000/records", PORT, LAN_HOSTS) is True


@pytest.mark.parametrize(
    "origin", ["http://192.168.1.24:9999", "https://192.168.1.24:8000", "http://192.168.1.25:8000"]
)
def test_is_allowed_origin_rejects_extra_names_with_another_port_scheme_or_name(origin: str):
    assert security.is_allowed_origin(origin, None, PORT, LAN_HOSTS) is False
