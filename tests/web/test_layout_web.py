import datetime as dt
from html.parser import HTMLParser

import pytest

from radar_equipo.domain import catalog, records

PAGES = ["/records", "/records/new", "/incidents", "/stats", "/settings"]
STYLESHEET_LINK = '<link rel="stylesheet" href="/static/pico.min.css">'
MAIN_CONTAINER = '<main class="container">'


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
