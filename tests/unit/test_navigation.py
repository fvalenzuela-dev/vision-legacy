import pytest

from radar_equipo.web import navigation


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
    items = (navigation.NavItem(path="/a", label="A"), navigation.NavItem(path="/a/b", label="B"))

    assert navigation.current_menu_path("/a/b/c", items) == "/a/b"
    assert navigation.current_menu_path("/a/x", items) == "/a"


def test_menu_items_keep_the_order_of_the_menu():
    paths = [item.path for item in navigation.MENU_ITEMS]

    assert paths == ["/records", "/records/new", "/incidents", "/stats", "/settings"]
