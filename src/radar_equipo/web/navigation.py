"""Main menu: its items and the rule that picks the entry of the current page.

The module imports the route constants of the screens; no screen imports it. ``create_app``
registers it in the Jinja environments through ``install``, so there is no import cycle.
"""

from dataclasses import dataclass

from jinja2 import Environment

from radar_equipo.web import ui_messages
from radar_equipo.web.routes_dashboard import DASHBOARD_PATH
from radar_equipo.web.routes_history import HISTORY_PATH
from radar_equipo.web.routes_incidents import INCIDENTS_PATH
from radar_equipo.web.routes_records import NEW_RECORD_PATH, RECORDS_PATH
from radar_equipo.web.routes_settings import SETTINGS_PATH
from radar_equipo.web.routes_stats import STATS_PATH

PATH_SEPARATOR = "/"

RECORDS_ICON = "list"
RECORD_FORM_ICON = "pencil"
INCIDENTS_ICON = "alert"
HISTORY_ICON = "book"
STATS_ICON = "chart"
DASHBOARD_ICON = "dashboard"
SETTINGS_ICON = "gear"
APP_ICON = "radar"


@dataclass(frozen=True)
class NavItem:
    """One entry of the main menu.

    Attributes:
        path: Route of the screen.
        label: Text shown in the menu.
        icon: Name of an icon of ``components/icons.html`` drawn before the label.
    """

    path: str
    label: str
    icon: str


MENU_ITEMS: tuple[NavItem, ...] = (
    NavItem(path=RECORDS_PATH, label=ui_messages.MENU_RECORDS, icon=RECORDS_ICON),
    NavItem(path=NEW_RECORD_PATH, label=ui_messages.MENU_RECORD_FORM, icon=RECORD_FORM_ICON),
    NavItem(path=INCIDENTS_PATH, label=ui_messages.MENU_INCIDENTS, icon=INCIDENTS_ICON),
    NavItem(path=HISTORY_PATH, label=ui_messages.MENU_HISTORY, icon=HISTORY_ICON),
    NavItem(path=STATS_PATH, label=ui_messages.MENU_STATS, icon=STATS_ICON),
    NavItem(path=DASHBOARD_PATH, label=ui_messages.MENU_DASHBOARD, icon=DASHBOARD_ICON),
    NavItem(path=SETTINGS_PATH, label=ui_messages.MENU_SETTINGS, icon=SETTINGS_ICON),
)


def current_menu_path(path: str, items: tuple[NavItem, ...] = MENU_ITEMS) -> str | None:
    """Return the path of the menu item that matches a request path.

    An item matches when the request path equals it or continues it after a full segment
    (``/records/7/edit`` matches ``/records``; ``/recordsx`` does not). The longest match wins.

    Args:
        path: Path of the request, without the query string.
        items: Menu items to search.

    Returns:
        The path of the matching item, or ``None`` when no item matches.
    """
    matches = [
        item.path
        for item in items
        if path == item.path or path.startswith(item.path + PATH_SEPARATOR)
    ]
    return max(matches, key=len, default=None)


def install(jinja_env: Environment) -> None:
    """Expose the menu and the logo icon name to the templates of an environment.

    Registers ``menu_items``, ``current_menu_path`` and ``app_icon`` (``APP_ICON``).

    Args:
        jinja_env: Jinja environment to register the menu in.
    """
    jinja_env.globals["menu_items"] = MENU_ITEMS
    jinja_env.globals["current_menu_path"] = current_menu_path
    jinja_env.globals["app_icon"] = APP_ICON
