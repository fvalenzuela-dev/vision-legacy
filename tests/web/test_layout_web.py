from html.parser import HTMLParser

import pytest

from radar_equipo.web import ui_messages as ui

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
