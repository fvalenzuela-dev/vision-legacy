import datetime as dt
from html.parser import HTMLParser

import pytest

from radar_equipo.domain import catalog, records
from radar_equipo.web import ui_messages

PAGES = ["/records", "/records/new", "/incidents", "/stats", "/settings"]
STYLESHEET_LINK = '<link rel="stylesheet" href="/static/pico.min.css">'
COMPONENTS_LINK = '<link rel="stylesheet" href="/static/components.css">'
MAIN_CONTAINER = '<main class="container">'
HTMX_CONFIG_META = '<meta name="htmx-config" content=\'{"historyRestoreAsHxRequest":false}\'>'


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
def test_page_links_pico_and_wraps_content_in_container(new_client, path):
    client = new_client()

    response = client.get(path)

    assert response.status_code == 200
    assert STYLESHEET_LINK in response.text
    assert MAIN_CONTAINER in response.text


@pytest.mark.parametrize("path", PAGES)
def test_page_links_components_after_pico_and_has_no_style_block(new_client, path):
    client = new_client()

    html = client.get(path).text

    assert COMPONENTS_LINK in html
    assert html.index(COMPONENTS_LINK) > html.index(STYLESHEET_LINK)
    assert "<style" not in html


@pytest.mark.parametrize("path", PAGES)
def test_page_head_loads_nothing_from_the_internet(new_client, path):
    client = new_client()
    parser = HeadUrls()

    parser.feed(client.get(path).text)

    assert parser.urls
    assert not [url for url in parser.urls if url.startswith("http")]


def test_error_page_keeps_alert_message_with_pico_loaded(new_client):
    client = new_client()

    response = client.get("/stats?from=no-es-fecha")

    assert response.status_code == 400
    assert STYLESHEET_LINK in response.text
    assert 'class="error"' in response.text
    assert 'role="alert"' in response.text


class NavParser(HTMLParser):
    """Collect the ``<ul>`` blocks of ``<nav>`` with their links and plain text."""

    def __init__(self):
        super().__init__()
        self.in_nav = False
        self.lists: list[dict] = []
        self.links: list[dict] = []
        self._link: dict | None = None

    def handle_starttag(self, tag, attrs):
        if tag == "nav":
            self.in_nav = True
        elif self.in_nav and tag == "ul":
            self.lists.append({"text": "", "links": []})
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

    assert len(parser.lists) == 2
    title_list, links_list = parser.lists
    assert "Radar Equipo" in title_list["text"]
    assert not title_list["links"]
    assert [link["text"].strip() for link in links_list["links"]] == [
        "Registros",
        "Registrar",
        "Incidencias Jira",
        "Estadísticas",
        "Configuración",
    ]
    assert [link["href"] for link in links_list["links"]] == [
        "/records",
        "/records/new",
        "/incidents",
        "/stats",
        "/settings",
    ]


TABLE_WRAPPER_CLASS = "overflow-auto"
HTMX_HEADERS = {"HX-Request": "true"}
SEEDED_DATE = dt.date(2026, 11, 10)
STATS_PERIOD = {"from": "2026-11-01", "to": "2026-11-30"}
FILTER_HX_ATTRIBUTES = ("hx-get", "hx-target", "hx-trigger")
SHORTCUT_COUNT_MIN = 1


class ElementTree(HTMLParser):
    """Record, for every start tag, its attributes and the tag and attributes of its parent."""

    VOID_TAGS = frozenset({"input", "meta", "link", "br", "img", "hr"})

    def __init__(self):
        super().__init__()
        self.stack: list[tuple[str, dict]] = []
        self.elements: list[dict] = []

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        parent = self.stack[-1] if self.stack else (None, {})
        self.elements.append(
            {
                "tag": tag,
                "attrs": attributes,
                "parent": parent,
                "ancestors": [item for item in self.stack],
            }
        )
        if tag not in self.VOID_TAGS:
            self.stack.append((tag, attributes))

    def handle_endtag(self, tag):
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index][0] == tag:
                del self.stack[index:]
                return


def parse_elements(html: str, tag: str) -> list[dict]:
    """Return every element named ``tag`` with its parent and ancestors."""
    parser = ElementTree()
    parser.feed(html)
    return [element for element in parser.elements if element["tag"] == tag]


def has_class(attributes: dict, name: str) -> bool:
    """Whether the ``class`` attribute of an element contains ``name``."""
    return name in (attributes.get("class") or "").split()


def assert_tables_are_wrapped(html: str) -> None:
    """Check that the page has tables and every one is a direct child of ``overflow-auto``."""
    tables = parse_elements(html, "table")
    assert tables
    for table in tables:
        parent_tag, parent_attrs = table["parent"]
        assert parent_tag == "div"
        assert has_class(parent_attrs, TABLE_WRAPPER_CLASS)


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
        if "data-minutes" in button["attrs"]
    ]
    assert len(shortcuts) >= SHORTCUT_COUNT_MIN
    for button in shortcuts:
        assert button["attrs"]["type"] == "button"
        group_tag, group_attrs = button["parent"]
        assert group_attrs.get("role") == "group"
        assert has_class(group_attrs, "secondary")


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
    for button in parse_elements(html, "button"):
        if "data-minutes" in button["attrs"]:
            assert "form" in [tag for tag, _ in button["ancestors"]]
            assert button["attrs"]["type"] == "button"
            assert has_class(button["attrs"], "secondary")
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


def test_records_filter_form_groups_its_labels_in_a_grid_and_keeps_htmx(new_client):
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
        assert has_class(label["parent"][1], "grid")


@pytest.mark.parametrize("path", PAGES)
def test_page_disables_htmx_history_restore_as_hx_request(new_client, path):
    client = new_client()

    response = client.get(path)

    assert HTMX_CONFIG_META in response.text
