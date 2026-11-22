import datetime as dt
import re
from html.parser import HTMLParser
from pathlib import Path

import pytest
from starlette.requests import Request

from css_rules import SM_MEDIA, at_rule_body, compiled_css, one_rule, rule_bodies, strip_at_rule
from html_tree import has_class, parse_elements
from radar_equipo.domain import catalog, records
from radar_equipo.web import navigation, routes_settings, ui_messages

PAGES = ["/records", "/records/new", "/incidents", "/stats", "/settings"]
STYLESHEET_LINK = '<link rel="stylesheet" href="/static/pico.min.css">'
COMPONENTS_LINK = '<link rel="stylesheet" href="/static/components.css">'
APP_LINK = '<link rel="stylesheet" href="/static/app.css">'
MAIN_CONTAINER = '<main class="container c-container">'
TEMPLATES_DIR = Path(routes_settings.__file__).parent / "templates"
REMOVED_LAYOUT_BASE = "base.html"
STYLESHEET_LINK_PREFIX = '<link rel="stylesheet"'
COMPONENTS_CSS = Path(routes_settings.__file__).parent / "static" / "components.css"
FONT_SIZE_PATTERN = re.compile(r"font-size:\s*([\d.]+)rem")
STYLE_SETS = {
    "pico": (STYLESHEET_LINK, COMPONENTS_LINK),
    "tailwind": (APP_LINK,),
}
ALL_STYLE_LINKS = (STYLESHEET_LINK, COMPONENTS_LINK, APP_LINK)
LAYOUT_PROBE = '<p id="probe">layout probe</p>'
LAYOUT_PROBE_TEMPLATE = (
    '{% extends "layout.html" %}{% block content %}' + LAYOUT_PROBE + "{% endblock %}"
)
PROBE_PATH = "/records"
MENU_LINKS = ".c-app-menu a"
MENU_ROW = ".c-app-header .c-app-menu"
BRAND_ROW = ".c-app-header .c-app-brand"
TOOLS_ROW = ".c-app-header .c-app-tools"
ROW_GAP = re.compile(r"(?<![-\w])gap:\s*([\d.]+)rem")
COMMENT_PATTERN = re.compile(r"/\*.*?\*/", re.DOTALL)
NAV_LIST_CLASSES = ["c-app-brand", "c-app-menu", "c-app-tools"]
MENU_LINK_COUNT = 5
FONT_SIZE_PX_PATTERN = re.compile(r"font-size:\s*[\d.]+px")


HTMX_CONFIG_META = '<meta name="htmx-config" content=\'{"historyRestoreAsHxRequest":false}\'>'


GRID_AREA = re.compile(r"grid-area:(\d+)/(\d+)(?:/auto/(-?\d+))?")
GRID_ROW = re.compile(r"grid-row:(\d+)")
GRID_COLUMN = re.compile(r"grid-column:(\d+)(?:\s*/\s*(-?\d+))?")


def grid_cell(body: str) -> tuple[int, int, int | None]:
    """Return (row, first column, last column or None) from ``grid-area`` or its longhands.

    The minifier merges ``grid-row``/``grid-column`` into ``grid-area`` when both are set.
    """
    area = GRID_AREA.search(body)
    if area:
        return int(area[1]), int(area[2]), int(area[3]) if area[3] else None
    row = GRID_ROW.search(body)
    column = GRID_COLUMN.search(body)
    assert column, body
    return (int(row[1]) if row else 0), int(column[1]), int(column[2]) if column[2] else None


class HeadUrls(HTMLParser):
    """Collect every ``href`` and ``src`` attribute found inside ``<head>``."""

    def __init__(self):
        super().__init__()
        self.in_head = False
        self.urls: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag == "head":
            self.in_head = True
        if self.in_head:
            self.urls.extend(v for k, v in attrs if k in ("href", "src") and v)

    def handle_endtag(self, tag):
        if tag == "head":
            self.in_head = False


def test_pico_stylesheet_is_served_with_version_and_license(new_client):
    client = new_client()

    response = client.get("/static/pico.min.css")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/css")
    assert "v2.1.1" in response.text
    assert "MIT" in response.text


@pytest.mark.parametrize("path", PAGES)
def test_page_wraps_content_in_a_container_and_c_container(new_client, path):
    client = new_client()

    response = client.get(path)

    assert response.status_code == 200
    assert MAIN_CONTAINER in response.text


@pytest.mark.parametrize("path", PAGES)
def test_page_links_exactly_one_set_of_styles_and_has_no_style_block(new_client, path):
    client = new_client()

    html = client.get(path).text

    linked = [name for name, links in STYLE_SETS.items() if all(link in html for link in links)]
    assert len(linked) == 1
    present = [link for link in ALL_STYLE_LINKS if link in html]
    assert present == list(STYLE_SETS[linked[0]])
    if linked[0] == "pico":
        assert html.index(COMPONENTS_LINK) > html.index(STYLESHEET_LINK)
    assert "<style" not in html


def render_layout_probe() -> str:
    """Render a page that extends ``layout.html`` with the app's Jinja environment."""
    request = Request(
        {
            "type": "http",
            "method": "GET",
            "path": PROBE_PATH,
            "query_string": b"",
            "headers": [],
        }
    )
    template = routes_settings.templates.env.from_string(LAYOUT_PROBE_TEMPLATE)
    return template.render(request=request, ui=ui_messages)


def test_layout_links_only_app_css_and_keeps_the_shell():
    html = render_layout_probe()

    assert APP_LINK in html
    assert STYLESHEET_LINK not in html
    assert COMPONENTS_LINK not in html
    assert "<style" not in html
    assert HTMX_CONFIG_META in html
    assert LAYOUT_PROBE in html
    assert has_class(parse_elements(html, "main")[0]["attrs"], "c-container")
    menu_links = [a for a in parse_elements(html, "a") if a["parent"][0] == "li"]
    assert len(menu_links) == MENU_LINK_COUNT
    buttons = parse_elements(html, "button")
    assert [has_class(b["attrs"], "c-theme-toggle") for b in buttons] == [True]


def test_base_template_no_longer_exists():
    assert not (TEMPLATES_DIR / REMOVED_LAYOUT_BASE).exists()


def test_no_template_mentions_the_removed_base_template():
    mentions = [
        path.name
        for path in TEMPLATES_DIR.rglob("*.html")
        if REMOVED_LAYOUT_BASE in path.read_text(encoding="utf-8")
    ]

    assert mentions == []


def test_layout_is_the_complete_skeleton_with_one_stylesheet():
    source = (TEMPLATES_DIR / "layout.html").read_text(encoding="utf-8")

    assert source.startswith("<!DOCTYPE html>")
    assert "{% extends" not in source
    assert "{% block styles %}" not in source
    assert source.count(STYLESHEET_LINK_PREFIX) == 1
    assert APP_LINK in source


@pytest.mark.parametrize("path", PAGES)
def test_page_head_loads_nothing_from_the_internet(new_client, path):
    client = new_client()
    parser = HeadUrls()

    parser.feed(client.get(path).text)

    assert parser.urls
    assert not [url for url in parser.urls if url.startswith("http")]


def test_error_page_shows_the_alert_with_only_the_tailwind_bundle(new_client):
    client = new_client()

    response = client.get("/stats?period=all")

    assert response.status_code == 400
    assert re.findall(r'<link rel="stylesheet" href="([^"]+)"', response.text) == [
        "/static/app.css"
    ]
    assert 'class="error"' not in response.text
    assert '<p class="c-alert c-alert--danger" role="alert">' in response.text


class NavParser(HTMLParser):
    """Collect the ``<ul>`` blocks of ``<nav>`` with their links and plain text."""

    def __init__(self):
        super().__init__()
        self.in_nav = False
        self.lists: list[dict] = []
        self.links: list[dict] = []
        self._link: dict | None = None

    def handle_starttag(self, tag, attrs):
        if self.in_nav and self.lists and tag != "ul":
            self.lists[-1]["html"] += " ".join([tag] + [f'{k}="{v}"' for k, v in attrs])
        if tag == "nav":
            self.in_nav = True
        elif self.in_nav and tag == "ul":
            self.lists.append(
                {"classes": dict(attrs).get("class"), "text": "", "html": "", "links": []}
            )
        elif self.in_nav and tag == "a":
            attributes = dict(attrs)
            self._link = {
                "href": attributes.get("href"),
                "current": attributes.get("aria-current"),
                "text": "",
            }
            self.links.append(self._link)
            if self.lists:
                self.lists[-1]["links"].append(self._link)

    def handle_endtag(self, tag):
        if tag == "nav":
            self.in_nav = False
        elif tag == "a":
            self._link = None

    def handle_data(self, data):
        if not self.in_nav or not self.lists:
            return
        self.lists[-1]["text"] += data
        if self._link is not None:
            self._link["text"] += data


def parse_nav(html: str) -> NavParser:
    parser = NavParser()
    parser.feed(html)
    return parser


def current_hrefs(parser: NavParser) -> list[str]:
    return [link["href"] for link in parser.links if link["current"] == "page"]


@pytest.mark.parametrize(
    ("path", "expected_href"),
    [
        ("/stats", "/stats"),
        ("/records", "/records"),
        ("/records/new", "/records/new"),
        ("/settings", "/settings"),
        ("/incidents", "/incidents"),
        ("/stats?from=no-es-fecha", "/stats"),
    ],
)
def test_menu_marks_exactly_the_current_page(new_client, path, expected_href):
    client = new_client()

    parser = parse_nav(client.get(path).text)

    assert current_hrefs(parser) == [expected_href]


def test_menu_marks_records_when_editing_a_record(new_client, session):
    client = new_client()
    ana = catalog.create_person(session, "Ana Pérez")
    record = records.create_record(
        session,
        records.RecordInput(
            kind=records.RecordKind.EMERGENCY,
            date=dt.date(2026, 1, 5),
            duration_min=45,
            person_ids=[ana.id],
            description="Edit me",
        ),
    )

    response = client.get(f"/records/{record.id}/edit")

    assert response.status_code == 200
    assert current_hrefs(parse_nav(response.text)) == ["/records"]


def test_menu_shows_title_without_link_and_five_links_in_order(new_client):
    client = new_client()

    parser = parse_nav(client.get("/stats").text)

    assert [nav_list["classes"] for nav_list in parser.lists] == NAV_LIST_CLASSES
    brand_list, menu_list, _tools_list = parser.lists
    assert "Radar Equipo" in brand_list["text"]
    assert not brand_list["links"]
    assert [link["text"].strip() for link in menu_list["links"]] == [
        "Registros",
        "Registrar",
        "Incidencias Jira",
        "Estadísticas",
        "Configuración",
    ]
    assert [link["href"] for link in menu_list["links"]] == [
        "/records",
        "/records/new",
        "/incidents",
        "/stats",
        "/settings",
    ]


@pytest.mark.parametrize("path", PAGES)
def test_nav_has_three_classed_lists_in_focus_order(new_client, path):
    html = new_client().get(path).text

    navs = [n for n in parse_elements(html, "nav") if n["parent"][0] == "header"]
    lists = [
        u for u in parse_elements(html, "ul") if any(tag == "nav" for tag, _attrs in u["ancestors"])
    ]

    assert len(navs) == 1
    assert [u["attrs"].get("class") for u in lists] == NAV_LIST_CLASSES


@pytest.mark.parametrize("path", PAGES)
def test_theme_form_is_in_tools_list_and_links_only_in_menu_list(new_client, path):
    html = new_client().get(path).text

    parser = parse_nav(html)

    tools_list = parser.lists[NAV_LIST_CLASSES.index("c-app-tools")]
    assert 'action="/theme"' in tools_list["html"]
    for nav_list in parser.lists:
        expected = MENU_LINK_COUNT if "c-app-menu" in nav_list["classes"] else 0
        assert len(nav_list["links"]) == expected


MENU_ICON_NAMES = ("list", "alert", "chart", "gear", "radar")
NAV_BLOCK = re.compile(r"<nav\b.*?</nav>", re.DOTALL)
SVG_OPEN = r'<svg [^>]*data-icon="{icon}"[^>]*aria-hidden="true"[^>]*>.*?</svg>\s*'
TITLE_WITH_LOGO = re.compile(
    r'<strong class="c-app-title">\s*'
    + SVG_OPEN.format(icon="radar")
    + r"Radar Equipo\s*</strong>",
    re.DOTALL,
)


def menu_link_pattern(item: navigation.NavItem) -> re.Pattern[str]:
    """Return a pattern for the link of ``item`` with its icon before the label."""
    return re.compile(
        rf'<a href="{re.escape(item.path)}"[^>]*>\s*'
        + SVG_OPEN.format(icon=item.icon)
        + rf"{re.escape(item.label)}\s*</a>",
        re.DOTALL,
    )


@pytest.mark.parametrize("path", PAGES)
@pytest.mark.parametrize("item", navigation.MENU_ITEMS, ids=lambda item: item.path)
def test_menu_link_draws_its_icon_before_its_text(new_client, path, item):
    html = new_client().get(path).text

    nav = NAV_BLOCK.search(html)

    assert nav is not None
    assert menu_link_pattern(item).search(nav.group(0))


@pytest.mark.parametrize("path", PAGES)
def test_menu_title_draws_the_radar_logo_before_its_text_without_link(new_client, path):
    html = new_client().get(path).text

    nav = NAV_BLOCK.search(html)

    assert nav is not None
    assert TITLE_WITH_LOGO.search(nav.group(0))
    title_list = parse_nav(html).lists[0]
    assert not title_list["links"]


def test_htmx_partial_of_records_has_no_menu_icons(new_client):
    html = new_client().get("/records", headers={"HX-Request": "true"}).text

    icons = {svg["attrs"].get("data-icon") for svg in parse_elements(html, "svg")}
    assert "<nav" not in html
    assert not icons & set(MENU_ICON_NAMES)


TABLE_WRAPPER_CLASSES = ("overflow-auto", "c-table-wrap")
HTMX_HEADERS = {"HX-Request": "true"}
SEEDED_DATE = dt.date(2026, 11, 10)
STATS_PERIOD = {"from": "2026-11-01", "to": "2026-11-30"}
FILTER_HX_ATTRIBUTES = ("hx-get", "hx-target", "hx-trigger")
SHORTCUT_COUNT_MIN = 1


def assert_tables_are_wrapped(html: str) -> None:
    """Check that the page has tables, each a direct child of a table wrapper class."""
    tables = parse_elements(html, "table")
    assert tables
    for table in tables:
        parent_tag, parent_attrs = table["parent"]
        assert parent_tag == "div"
        assert any(has_class(parent_attrs, name) for name in TABLE_WRAPPER_CLASSES)


def seed_catalog_and_record(session) -> int:
    """Create a person and a record; return the person id."""
    ana = catalog.create_person(session, "Ana Pérez")
    records.create_record(
        session,
        records.RecordInput(
            kind=records.RecordKind.MEETING,
            date=SEEDED_DATE,
            duration_min=45,
            person_ids=[ana.id],
            description="Sync",
        ),
    )
    return ana.id


@pytest.mark.parametrize(
    ("path", "params"),
    [
        ("/records", {}),
        ("/stats", STATS_PERIOD),
        ("/settings", {}),
        ("/incidents", {}),
    ],
)
def test_every_table_of_a_page_is_inside_overflow_auto(new_jira_client, session, path, params):
    seed_catalog_and_record(session)

    response = new_jira_client().get(path, params=params)

    assert response.status_code == 200
    assert_tables_are_wrapped(response.text)


def test_records_htmx_partial_table_is_inside_overflow_auto(new_jira_client, session):
    seed_catalog_and_record(session)

    response = new_jira_client().get("/records", headers=HTMX_HEADERS)

    assert response.status_code == 200
    assert_tables_are_wrapped(response.text)


def test_stats_member_partial_table_is_inside_overflow_auto(new_jira_client, session):
    person_id = seed_catalog_and_record(session)

    response = new_jira_client().get(
        "/stats", params={**STATS_PERIOD, "person_id": str(person_id)}, headers=HTMX_HEADERS
    )

    assert response.status_code == 200
    assert_tables_are_wrapped(response.text)


def test_duration_shortcuts_are_inside_a_button_group(new_client):
    client = new_client()

    response = client.get("/records/new")

    shortcuts = [
        button
        for button in parse_elements(response.text, "button")
        if "data-value" in button["attrs"]
    ]
    assert len(shortcuts) >= SHORTCUT_COUNT_MIN
    for button in shortcuts:
        assert button["attrs"]["type"] == "button"
        group_tag, group_attrs = button["parent"]
        assert group_attrs.get("role") == "group"
        assert has_class(group_attrs, "c-button-group")


def assert_button_group_is_valid_and_labelled(html: str) -> None:
    """Check each group is outside any ``p``, labelled, and its shortcuts stay in the form."""
    groups = [
        element
        for element in parse_elements(html, "div")
        if element["attrs"].get("role") == "group"
    ]
    assert groups
    for group in groups:
        assert "p" not in [tag for tag, _ in group["ancestors"]]
        assert group["attrs"].get("aria-label") == ui_messages.DURATION_SHORTCUTS_LABEL
    shortcuts = [b for b in parse_elements(html, "button") if "data-value" in b["attrs"]]
    assert shortcuts
    for button in parse_elements(html, "button"):
        if "data-value" in button["attrs"]:
            assert "form" in [tag for tag, _ in button["ancestors"]]
            assert button["attrs"]["type"] == "button"
            assert button["attrs"]["class"] == "c-btn c-btn--secondary"
            assert "onclick" in button["attrs"]


def test_new_record_button_group_is_outside_paragraph_and_labelled(new_client):
    client = new_client()

    response = client.get("/records/new")

    assert_button_group_is_valid_and_labelled(response.text)


def test_edit_record_button_group_is_outside_paragraph_and_labelled(new_client, session):
    client = new_client()
    ana = catalog.create_person(session, "Ana Pérez")
    record = records.create_record(
        session,
        records.RecordInput(
            kind=records.RecordKind.MEETING,
            date=SEEDED_DATE,
            duration_min=45,
            person_ids=[ana.id],
            description="Edit me",
        ),
    )

    response = client.get(f"/records/{record.id}/edit")

    assert_button_group_is_valid_and_labelled(response.text)


def test_records_filter_form_groups_its_labels_in_a_row_and_keeps_htmx(new_client):
    client = new_client()

    response = client.get("/records")

    filter_forms = [
        form for form in parse_elements(response.text, "form") if "hx-get" in form["attrs"]
    ]
    assert len(filter_forms) == 1
    for attribute in FILTER_HX_ATTRIBUTES:
        assert filter_forms[0]["attrs"].get(attribute)
    labels = [
        label
        for label in parse_elements(response.text, "label")
        if any(tag == "form" and "hx-get" in attrs for tag, attrs in label["ancestors"])
    ]
    assert labels
    for label in labels:
        assert has_class(label["parent"][1], "c-row")


@pytest.mark.parametrize("path", PAGES)
def test_page_disables_htmx_history_restore_as_hx_request(new_client, path):
    client = new_client()

    response = client.get(path)

    assert HTMX_CONFIG_META in response.text


@pytest.mark.parametrize("path", PAGES)
def test_menu_strip_is_a_full_width_header_with_a_container_nav(new_client, path):
    client = new_client()

    response = client.get(path)

    headers = [h for h in parse_elements(response.text, "header") if h["parent"][0] == "body"]
    navs = [n for n in parse_elements(response.text, "nav") if n["parent"][0] == "header"]
    assert len(headers) == 1
    assert has_class(headers[0]["attrs"], "c-app-header")
    assert not has_class(headers[0]["attrs"], "container")
    assert len(navs) == 1
    assert has_class(navs[0]["attrs"], "container")


@pytest.mark.parametrize("path", PAGES)
def test_main_and_nav_carry_container_and_c_container(new_client, path):
    client = new_client()

    html = client.get(path).text

    mains = parse_elements(html, "main")
    navs = [n for n in parse_elements(html, "nav") if n["parent"][0] == "header"]
    assert len(mains) == 1
    assert len(navs) == 1
    for element in (mains[0], navs[0]):
        assert has_class(element["attrs"], "container")
        assert has_class(element["attrs"], "c-container")


def test_compiled_html_uses_a_percentage_font_size_and_no_rule_uses_px():
    css = compiled_css()

    assert "font-size:93.75%" in one_rule(css, "html")
    assert not FONT_SIZE_PX_PATTERN.search(css)


def test_compiled_header_uses_surface_and_border_tokens():
    body = one_rule(compiled_css(), ".c-app-header")

    assert "var(--c-surface-alt)" in body
    assert "var(--c-border)" in body


def test_compiled_nav_is_a_two_column_grid_on_mobile_and_three_columns_from_sm():
    css = compiled_css()

    mobile = one_rule(strip_at_rule(css, SM_MEDIA), ".c-app-header>nav")
    desktop = one_rule(at_rule_body(css, SM_MEDIA), ".c-app-header>nav")

    assert "display:grid" in mobile
    assert "grid-template-columns:1fr auto" in mobile
    assert "align-items:center" in mobile
    assert "grid-template-columns:auto 1fr auto" in desktop
    assert "1fr auto 1fr" not in css


def test_compiled_menu_row_spans_the_grid_wraps_and_is_split_by_a_border_token():
    body = one_rule(compiled_css(), MENU_ROW)

    assert grid_cell(body)[1:] == (1, -1)
    assert "display:flex" in body
    assert "flex-wrap:wrap" in body
    assert "border-top:1px solid var(--c-border)" in body


def test_compiled_menu_row_margin_and_gap_beat_the_list_rule():
    css = compiled_css()

    assert "margin-top:.75rem" in one_rule(css, MENU_ROW)
    assert rule_bodies(css, ".c-app-menu") == []


def test_menu_row_gap_is_the_same_in_pico_and_tailwind():
    pico = one_rule(COMMENT_PATTERN.sub("", COMPONENTS_CSS.read_text()), MENU_ROW)
    tailwind = one_rule(compiled_css(), MENU_ROW)

    pico_gap = ROW_GAP.search(pico)
    tailwind_gap = ROW_GAP.search(tailwind)

    assert pico_gap
    assert tailwind_gap
    assert float(pico_gap[1]) == float(tailwind_gap[1])


def test_compiled_tools_list_sits_at_the_end_of_the_first_row():
    assert "justify-self:end" in one_rule(compiled_css(), ".c-app-tools")


def test_compiled_menu_links_keep_icon_and_text_on_one_line():
    body = one_rule(compiled_css(), MENU_LINKS)

    assert "display:inline-flex" in body
    assert "align-items:center" in body
    assert "gap:" in body
    assert "white-space:nowrap" in body


def test_compiled_header_has_no_nth_of_type_selector_and_only_the_sm_media_rule():
    css = compiled_css()

    assert not re.search(r"\.c-app-header[^{}]*nth-of-type", css)
    assert ".c-app-header" in at_rule_body(css, SM_MEDIA)
    assert ".c-app-header" not in at_rule_body(css, "max-width")
    assert ".c-app-header" not in at_rule_body(css, "prefers-color-scheme")


def test_compiled_mobile_places_brand_and_tools_on_row_one_and_the_menu_on_row_two():
    mobile = strip_at_rule(compiled_css(), SM_MEDIA)

    brand = one_rule(mobile, BRAND_ROW)
    tools = one_rule(mobile, TOOLS_ROW)
    menu = one_rule(mobile, MENU_ROW)

    assert grid_cell(brand) == (1, 1, None)
    assert grid_cell(tools) == (1, 2, None)
    assert grid_cell(menu) == (2, 1, -1)
    assert "border-top:1px solid var(--c-border)" in menu
    assert "border-left" not in menu


def test_compiled_desktop_puts_the_menu_beside_the_brand_split_by_a_vertical_line():
    desktop = at_rule_body(compiled_css(), SM_MEDIA)

    menu = one_rule(desktop, MENU_ROW)
    tools = one_rule(desktop, TOOLS_ROW)

    assert grid_cell(menu) == (1, 2, None)
    assert "border-left:1px solid var(--c-border)" in menu
    assert "border-top:0" in menu
    assert "margin-top:0" in menu
    assert "padding-top:0" in menu
    assert re.search(r"padding-left:[\d.]+rem", menu)
    assert grid_cell(tools)[1] == 3


def test_compiled_current_menu_link_uses_primary_soft_tokens_and_no_bar():
    body = one_rule(compiled_css(), MENU_LINKS + "[aria-current=page]")

    assert "var(--c-primary-soft)" in body
    assert "var(--c-primary-soft-foreground)" in body
    assert "box-shadow" not in body


def test_pico_theme_toggle_keeps_the_secondary_outline_colours_and_focus_ring():
    css = COMPONENTS_CSS.read_text(encoding="utf-8")

    assert "border-color: var(--pico-secondary);" in one_rule(css, ".c-theme-toggle")
    assert "border-color: var(--pico-secondary-hover);" in one_rule(css, ".c-theme-toggle:hover")
    assert "var(--pico-secondary-focus)" in one_rule(css, ".c-theme-toggle:focus")


def test_compiled_headings_shrink_from_h1_to_h3():
    css = compiled_css()

    sizes = [
        float(FONT_SIZE_PATTERN.search(rule_bodies(css, tag)[-1]).group(1))
        for tag in ("h1", "h2", "h3")
    ]

    assert sizes[0] > sizes[1] > sizes[2]


def test_compiled_keyboard_focus_ring_uses_the_focus_token():
    body = one_rule(compiled_css(), ":focus-visible")

    assert "var(--c-focus)" in body
    assert "outline:2px solid" in body
