import pytest
from starlette.requests import Request

from radar_equipo.web import routes_theme

SYSTEM = routes_theme.ThemeChoice.SYSTEM
LIGHT = routes_theme.ThemeChoice.LIGHT
DARK = routes_theme.ThemeChoice.DARK


@pytest.mark.parametrize(
    ("current", "expected"),
    [(SYSTEM, LIGHT), (LIGHT, DARK), (DARK, SYSTEM)],
)
def test_next_theme_cycles_system_light_dark(current, expected):
    result = routes_theme.next_theme(current)

    assert result is expected


def test_theme_choice_values_are_the_cookie_values():
    values = [choice.value for choice in routes_theme.ThemeChoice]

    assert values == ["system", "light", "dark"]


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("light", LIGHT),
        ("dark", DARK),
        ("system", SYSTEM),
        (None, SYSTEM),
        ("", SYSTEM),
        ("LIGHT", SYSTEM),
        ("blue", SYSTEM),
        ('"><script>', SYSTEM),
    ],
)
def test_parse_theme_falls_back_to_system_for_unknown_values(raw, expected):
    result = routes_theme.parse_theme(raw)

    assert result is expected


@pytest.mark.parametrize(
    "path",
    ["/", "/records", "/records?kind=meeting", "/records/7/edit", "/stats?from=2026-01-01#top"],
)
def test_safe_return_path_keeps_local_paths(path):
    result = routes_theme.safe_return_path(path)

    assert result == path


@pytest.mark.parametrize(
    "raw",
    [
        None,
        "",
        "//evil.com",
        "///evil.com",
        "https://evil.com",
        "/\\evil.com",
        "/a\\b",
        "/\t/evil.com",
        "/\n/evil.com",
        "/\r/evil.com",
        "/with space",
        "/\x00x",
        "javascript:alert(1)",
        "evil.com",
        "%2F%2Fevil.com",
        "/%2Fevil.com",
        "/%2f/evil.com",
        "/%5Cevil.com",
        "/%5cevil.com",
    ],
)
def test_safe_return_path_rejects_non_local_values(raw):
    result = routes_theme.safe_return_path(raw)

    assert result == "/"


def build_request(method, path="/settings/jira/sync", query=b"a=1"):
    return Request(
        {
            "type": "http",
            "method": method,
            "path": path,
            "query_string": query,
            "headers": [],
        }
    )


def test_theme_toggle_returns_to_the_current_url_on_get():
    toggle = routes_theme.theme_toggle(build_request("GET", "/records", b"kind=meeting"))

    assert toggle.return_path == "/records?kind=meeting"


@pytest.mark.parametrize("method", ["POST", "PUT", "DELETE"])
def test_theme_toggle_returns_to_root_when_the_page_answers_a_non_get(method):
    toggle = routes_theme.theme_toggle(build_request(method))

    assert toggle.return_path == "/"
