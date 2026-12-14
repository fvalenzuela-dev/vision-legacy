import re

import pytest
from jinja2 import Environment

from radar_equipo.web import navigation, routes_settings

ICON_IMPORT = '{% import "components/icons.html" as icons %}'
EXPECTED_MENU_ICONS = ["list", "pencil", "alert", "book", "chart", "dashboard", "gear"]
LOGO_ICON = "radar"


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("/stats", "/stats"),
        ("/stats/export.csv", "/stats"),
        ("/records", "/records"),
        ("/records/7/edit", "/records"),
        ("/records/new", "/records/new"),
        ("/settings/people", "/settings"),
        ("/incidents", "/incidents"),
        ("/", None),
        ("/recordsx", None),
        ("", None),
    ],
)
def test_current_menu_path_picks_longest_matching_segment_prefix(path, expected):
    result = navigation.current_menu_path(path)

    assert result == expected


def test_current_menu_path_uses_given_items():
    items = (
        navigation.NavItem(path="/a", label="A", icon="list"),
        navigation.NavItem(path="/a/b", label="B", icon="list"),
    )

    assert navigation.current_menu_path("/a/b/c", items) == "/a/b"
    assert navigation.current_menu_path("/a/x", items) == "/a"


def test_menu_items_keep_the_order_of_the_menu():
    paths = [item.path for item in navigation.MENU_ITEMS]

    assert paths == [
        "/records",
        "/records/new",
        "/incidents",
        "/history",
        "/stats",
        "/dashboard",
        "/settings",
    ]


def test_menu_items_declare_their_icons_in_order():
    icons = [item.icon for item in navigation.MENU_ITEMS]

    assert icons == EXPECTED_MENU_ICONS


def test_app_icon_is_the_radar_logo():
    assert navigation.APP_ICON == LOGO_ICON


@pytest.mark.parametrize("name", [*EXPECTED_MENU_ICONS, LOGO_ICON])
def test_every_menu_icon_name_is_drawn_by_the_icons_macro(name):
    template = routes_settings.templates.env.from_string(ICON_IMPORT + "{{ icons.icon(name) }}")

    html = template.render(name=name)

    assert html.count("<svg") == 1
    assert re.search(rf'data-icon="{name}"', html)


def test_menu_icon_names_come_from_the_navigation_constants():
    items_icons = [item.icon for item in navigation.MENU_ITEMS]

    assert items_icons == [
        navigation.RECORDS_ICON,
        navigation.RECORD_FORM_ICON,
        navigation.INCIDENTS_ICON,
        navigation.HISTORY_ICON,
        navigation.STATS_ICON,
        navigation.DASHBOARD_ICON,
        navigation.SETTINGS_ICON,
    ]


def test_install_publishes_app_icon_and_menu_globals():
    jinja_env = Environment()

    navigation.install(jinja_env)

    assert jinja_env.globals["app_icon"] == LOGO_ICON
    assert jinja_env.globals["menu_items"] == navigation.MENU_ITEMS
    assert jinja_env.globals["current_menu_path"] is navigation.current_menu_path


def test_nav_item_requires_an_icon():
    with pytest.raises(TypeError, match="icon"):
        navigation.NavItem(path="/a", label="A")


@pytest.mark.parametrize(
    ("path", "expected"),
    [("/history", "/history"), ("/history/x", "/history"), ("/historyx", None)],
)
def test_current_menu_path_matches_history_by_full_segment(path, expected):
    assert navigation.current_menu_path(path) == expected
