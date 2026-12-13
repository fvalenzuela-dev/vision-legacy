import pytest

from radar_equipo import security

HOST = "127.0.0.1:50949"
LAN_HOSTS = ("192.168.1.50", "radar-pc")


@pytest.mark.parametrize(
    "host",
    [
        "127.0.0.1:50949",
        "localhost:1",
        "localhost:65535",
        "127.0.0.1",
        "localhost",
        "LOCALHOST:9000",
        "LocalHost",
    ],
)
def test_is_allowed_host_accepts_loopback_names_with_any_port_or_none(host: str):
    assert security.is_allowed_host(host, ()) is True


@pytest.mark.parametrize(
    "host", ["192.168.1.50:4321", "192.168.1.50", "RADAR-PC:8000", "localhost:8000"]
)
def test_is_allowed_host_accepts_extra_names_with_any_port(host: str):
    assert security.is_allowed_host(host, LAN_HOSTS) is True


@pytest.mark.parametrize(
    "host",
    [
        None,
        "",
        "malo.com",
        "malo.com:8000",
        "127.0.0.1.malo.com:8000",
        "127.0.0.1:abc",
        "127.0.0.1:",
        "127.0.0.1:0",
        "127.0.0.1:65536",
        "127.0.0.1:-1",
        "127.0.0.1:+80",
        ":8000",
        ":",
        "127.0.0.1:８０",
        " 127.0.0.1:8000",
        "127.0.0.1 :8000",
        "127.0.0.1:80 80",
        "127.0.0.1:8000:8000",
        "user@127.0.0.1:8000",
        "[::1]:8000",
    ],
)
def test_is_allowed_host_rejects_foreign_names_and_invalid_ports(host: str | None):
    assert security.is_allowed_host(host, ()) is False


@pytest.mark.parametrize("host", ["192.168.1.51:8000", "192.168.1.51", "evil.radar-pc:8000"])
def test_is_allowed_host_rejects_names_not_in_the_extra_list(host: str):
    assert security.is_allowed_host(host, LAN_HOSTS) is False


def test_is_allowed_origin_accepts_origin_equal_to_the_host():
    assert security.is_allowed_origin("http://127.0.0.1:50949", None, HOST) is True


def test_is_allowed_origin_is_case_insensitive():
    assert security.is_allowed_origin("http://localhost:9000", None, "LOCALHOST:9000") is True
    assert security.is_allowed_origin("HTTP://LOCALHOST:9000", None, "localhost:9000") is True


@pytest.mark.parametrize(
    "origin",
    [
        "http://127.0.0.1:8000",
        "http://localhost:50949",
        "http://malo.com:50949",
        "https://127.0.0.1:50949",
        "http://127.0.0.1",
        "http://127.0.0.1:50949/",
        "null",
        "",
    ],
)
def test_is_allowed_origin_rejects_origins_different_from_the_host(origin: str):
    assert security.is_allowed_origin(origin, None, HOST) is False


def test_is_allowed_origin_works_with_a_host_without_port():
    assert security.is_allowed_origin("http://127.0.0.1", None, "127.0.0.1") is True
    assert security.is_allowed_origin("http://127.0.0.1:8000", None, "127.0.0.1") is False


def test_is_allowed_origin_uses_the_referer_when_origin_is_missing():
    referer = "http://127.0.0.1:50949/incidents"

    assert security.is_allowed_origin(None, referer, HOST) is True


@pytest.mark.parametrize(
    "referer",
    [
        "http://127.0.0.1:8000/incidents",
        "http://malo.com:50949/x",
        "https://127.0.0.1:50949/x",
        "/incidents",
        "",
        "http://[",
        None,
    ],
)
def test_is_allowed_origin_rejects_missing_origin_without_matching_referer(referer: str | None):
    assert security.is_allowed_origin(None, referer, HOST) is False


def test_is_allowed_origin_lets_a_foreign_origin_win_over_a_valid_referer():
    result = security.is_allowed_origin("http://malo.com:50949", "http://127.0.0.1:50949/", HOST)

    assert result is False
