"""Structure of the stats page on the Tailwind layout: cards, tables, alerts and buttons."""

import datetime as dt
from collections.abc import Callable
from html.parser import HTMLParser

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from html_tree import has_class
from jira_fakes import NOW, FakeJira, issue_json
from radar_equipo.domain import catalog, records

type JiraClientFactory = Callable[..., TestClient]
type Attributes = dict[str, str | None]

OK_STATUS = 200
BAD_REQUEST_STATUS = 400
SERVICE_UNAVAILABLE = 503
STATS_PATH = "/stats"
PERIOD = {"period": "current_month"}
LATER = NOW + dt.timedelta(minutes=10)
SCRIPT_NAME = "<script>alert(1)</script>"
ESCAPED_SCRIPT = "&lt;script&gt;alert(1)&lt;/script&gt;"
STATS_CARD_COUNT = 4
SECTION_COUNT = 5
SECTION_HEADINGS = {
    "stats-team-heading": "by_kind",
    "stats-members-heading": "by_member",
    "stats-requesters-heading": "requesters",
    "stats-weekly-heading": "weekly",
    "stats-jira-heading": None,
}
JIRA_NOT_CONFIGURED_TEXT = "Jira no está configurado."
EXPORT_PATH = "/stats/export.csv"
SUMMARY_PATH = "/stats/summary.json"
NO_DATA_TEXT = "Sin datos en el período."
WEEKLY_HEADERS = ["Semana (lunes)", "Reunión", "Emergencia", "Tarea no oficial", "Total"]


class Node:
    """An element of the parsed page with its children and the text it contains."""

    def __init__(self, tag: str, attrs: Attributes, parent: Node | None) -> None:
        self.tag = tag
        self.attrs = attrs
        self.parent = parent
        self.children: list[Node] = []
        self.text = ""

    def classes(self) -> list[str]:
        return (self.attrs.get("class") or "").split()

    def find_all(self, tag: str, css_class: str | None = None) -> list[Node]:
        found = [
            node
            for node in self.walk()
            if node.tag == tag and (css_class is None or css_class in node.classes())
        ]
        return found

    def find(self, tag: str, css_class: str | None = None) -> Node:
        found = self.find_all(tag, css_class)
        assert len(found) == 1, f"{tag}.{css_class}: {len(found)} found"
        return found[0]

    def walk(self) -> list[Node]:
        nodes: list[Node] = []
        for child in self.children:
            nodes.append(child)
            nodes.extend(child.walk())
        return nodes

    def by_id(self, element_id: str) -> Node:
        found = [node for node in self.walk() if node.attrs.get("id") == element_id]
        assert len(found) == 1
        return found[0]

    def full_text(self) -> str:
        return (self.text + "".join(child.full_text() for child in self.children)).strip()


class TreeBuilder(HTMLParser):
    """Build a ``Node`` tree from the page, treating void tags as leaves."""

    VOID_TAGS = frozenset({"input", "meta", "link", "br", "img", "hr", "path", "circle", "line"})

    def __init__(self) -> None:
        super().__init__()
        self.root = Node("root", {}, None)
        self.current = self.root

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        node = Node(tag, dict(attrs), self.current)
        self.current.children.append(node)
        if tag not in self.VOID_TAGS:
            self.current = node

    def handle_endtag(self, tag: str) -> None:
        node = self.current
        while node.parent is not None and node.tag != tag:
            node = node.parent
        if node.parent is not None:
            self.current = node.parent

    def handle_data(self, data: str) -> None:
        self.current.text += data


def parse_page(html: str) -> Node:
    builder = TreeBuilder()
    builder.feed(html)
    return builder.root


def main_of(html: str) -> Node:
    return parse_page(html).find("main")


@pytest.fixture
def team(session: Session) -> dict[str, int]:
    """Create Ana, an inactive Beto and a person named with a script, all with records."""
    ids = {
        "Ana": catalog.create_person(session, "Ana").id,
        "Beto": catalog.create_person(session, "Beto").id,
        SCRIPT_NAME: catalog.create_person(session, SCRIPT_NAME).id,
    }
    data = records.RecordInput.model_validate(
        {
            "kind": "meeting",
            "date": dt.date(2026, 11, 10),
            "duration_min": 60,
            "person_ids": list(ids.values()),
            "description": "Sync",
            "requester": SCRIPT_NAME,
        }
    )
    records.create_record(session, data, lambda: NOW)
    catalog.deactivate_person(session, ids["Beto"])
    return ids


def results_of(html: str) -> Node:
    return main_of(html).by_id("stats-results")


def record_sections(results: Node) -> list[Node]:
    """Return the five cards of the records and Jira tickets tables, in page order."""
    return [
        section
        for section in results.find_all("section", "c-card")
        if section.attrs["aria-labelledby"] in SECTION_HEADINGS
    ]


def test_page_links_only_the_compiled_bundle_and_extends_the_layout(
    new_jira_client: JiraClientFactory, team: dict[str, int]
):
    response = new_jira_client(configured=False).get(STATS_PATH, params=PERIOD)

    links = [n.attrs["href"] for n in parse_page(response.text).find_all("link")]
    stylesheets = [href for href in links if href and href.endswith(".css")]
    assert response.status_code == OK_STATUS
    assert stylesheets == ["/static/app.css"]


def test_filters_card_and_results_are_the_two_children_of_the_card_stack(
    new_jira_client: JiraClientFactory, team: dict[str, int]
):
    response = new_jira_client(configured=False).get(STATS_PATH, params=PERIOD)

    main = main_of(response.text)
    stack = main.find("div", "c-card-stack")
    filters, results = stack.children
    assert [child.tag for child in main.children][0] == "h1"
    assert filters.tag == "section"
    assert has_class(filters.attrs, "c-card")
    assert filters.attrs["aria-labelledby"] == "stats-filters-heading"
    heading = filters.find("h2")
    assert heading.attrs["id"] == "stats-filters-heading"
    assert heading.full_text() == "Filtros"
    form = filters.find("form")
    assert form.attrs["method"] == "get"
    names = [select.attrs["name"] for select in form.find_all("select")]
    assert names == ["period", "person_id", "jira_filter"]
    assert results.tag == "div"
    assert results.attrs["id"] == "stats-results"
    assert has_class(results.attrs, "c-stats-results")
    assert len(main.find_all("div", "c-stats-results")) == 1


def test_results_hold_toolbar_cards_and_five_sections_in_order(
    new_jira_client: JiraClientFactory, team: dict[str, int]
):
    response = new_jira_client(configured=False).get(STATS_PATH, params=PERIOD)

    results = results_of(response.text)
    kinds = [(child.tag, (child.classes() or [None])[0]) for child in results.children]
    assert kinds == [
        ("div", "c-stats-toolbar"),
        ("div", "c-card-grid"),
        ("section", None),
        ("section", "c-card"),
        *[("section", "c-card")] * SECTION_COUNT,
    ]
    assert results.children[2].attrs["aria-labelledby"] == "stats-jira-summary-heading"
    assert results.children[3].attrs["aria-labelledby"] == "stats-warroom-heading"
    toolbar = results.children[0]
    link = toolbar.find("a")
    assert link.classes() == ["c-btn", "c-btn--secondary", "c-btn--sm"]
    assert link.attrs["href"] == f"{SUMMARY_PATH}?period=current_month&jira_filter=open"
    assert link.children[0].tag == "svg"
    assert link.children[0].attrs["data-icon"] == "download"
    grid = results.children[1]
    articles = grid.find_all("article")
    assert len(articles) == STATS_CARD_COUNT
    for article in articles:
        assert article.classes() == ["c-card", "c-stat"]
        assert article.find("p", "c-stat__label").full_text()


def test_every_section_points_to_its_heading_and_csv_buttons_have_the_download_icon(
    new_jira_client: JiraClientFactory, team: dict[str, int]
):
    response = new_jira_client(configured=False).get(STATS_PATH, params=PERIOD)

    sections = record_sections(results_of(response.text))
    assert [s.attrs["aria-labelledby"] for s in sections] == list(SECTION_HEADINGS)
    for section, (heading_id, export_section) in zip(
        sections, SECTION_HEADINGS.items(), strict=True
    ):
        assert section.find("h2").attrs["id"] == heading_id
        if export_section is None:
            assert section.find_all("a") == []
            assert section.find_all("div", "c-card-header") == []
            continue
        header = section.find("div", "c-card-header")
        assert header.children[0].tag == "h2"
        button = header.find("a")
        assert button.classes() == ["c-btn", "c-btn--success-soft", "c-btn--sm"]
        assert button.attrs["href"] == (
            f"{EXPORT_PATH}?section={export_section}&period=current_month"
        )
        assert button.children[0].attrs["data-icon"] == "download"
        assert button.full_text() == "Exportar CSV"


def test_tables_are_drawn_by_the_macro_without_overflow_auto(
    new_jira_client: JiraClientFactory, team: dict[str, int]
):
    response = new_jira_client().get(STATS_PATH, params=PERIOD)

    results = results_of(response.text)
    sections = record_sections(results)
    assert sum(len(section.find_all("table")) for section in sections) == SECTION_COUNT
    for section in sections:
        wrap = section.find("div", "c-table-wrap")
        assert [child.tag for child in wrap.children] == ["table"]
        assert wrap.children[0].classes() == ["c-table"]
    assert "overflow-auto" not in response.text
    weekly = sections[3].find("table")
    assert [th.full_text() for th in weekly.find_all("th")] == WEEKLY_HEADERS


def test_inactive_member_row_is_muted_and_active_rows_have_no_class(
    new_jira_client: JiraClientFactory, team: dict[str, int]
):
    response = new_jira_client(configured=False).get(STATS_PATH, params=PERIOD)

    sections = results_of(response.text).find_all("section", "c-card")
    members = next(
        section
        for section in sections
        if section.attrs["aria-labelledby"] == "stats-members-heading"
    )
    rows = {row.find_all("td")[0].full_text(): row for row in members.find_all("tr")[1:]}
    assert rows["Beto"].classes() == ["text-muted"]
    assert rows["Ana"].attrs == {}
    assert "inactive" not in response.text


def test_invalid_period_shows_the_danger_alert_inside_the_results_and_nothing_else(
    new_jira_client: JiraClientFactory,
):
    response = new_jira_client(configured=False).get(STATS_PATH, params={"period": "all"})

    results = results_of(response.text)
    alert = results.find("p", "c-alert")
    assert response.status_code == BAD_REQUEST_STATUS
    assert alert.classes() == ["c-alert", "c-alert--danger"]
    assert alert.attrs["role"] == "alert"
    assert results.find_all("article") == []
    assert results.find_all("table") == []
    assert 'class="error"' not in response.text


def test_stale_snapshot_warnings_are_warning_alerts(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, team: dict[str, int]
):
    fake_jira.search_body = {"issues": [issue_json("OPS-1")]}
    assert new_jira_client(now=NOW).get(STATS_PATH, params=PERIOD).status_code == OK_STATUS
    fake_jira.search_status = SERVICE_UNAVAILABLE
    fake_jira.search_body = {}

    response = new_jira_client(now=LATER).get(STATS_PATH, params=PERIOD)

    jira_section = results_of(response.text).by_id("stats-jira-heading").parent
    assert jira_section is not None
    warnings = jira_section.find_all("p", "c-alert--warning")
    assert warnings
    for warning in warnings:
        assert warning.classes() == ["c-alert", "c-alert--warning"]
        assert warning.attrs["role"] == "alert"
    assert 'class="error"' not in response.text


def test_without_jira_the_card_and_the_table_section_show_the_reason_in_plain_paragraphs(
    new_jira_client: JiraClientFactory, team: dict[str, int]
):
    response = new_jira_client(configured=False).get(STATS_PATH, params=PERIOD)

    results = results_of(response.text)
    card = results.find_all("article")[-1]
    assert card.find("p", "c-stat__note").full_text() == JIRA_NOT_CONFIGURED_TEXT
    assert card.find_all("strong") == []
    jira_section = results.by_id("stats-jira-heading").parent
    assert jira_section is not None
    paragraphs = jira_section.find_all("p")
    assert [p.full_text() for p in paragraphs] == [JIRA_NOT_CONFIGURED_TEXT]
    assert paragraphs[0].classes() == []
    assert jira_section.find_all("table") == []


def test_truncated_snapshot_puts_the_notice_in_the_card_note(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_pages = [
        {"issues": [issue_json("OPS-1")], "nextPageToken": "same"},
        {"issues": [issue_json("OPS-2")], "nextPageToken": "same"},
    ]

    response = new_jira_client().get(STATS_PATH, params=PERIOD)

    card = results_of(response.text).find_all("article")[STATS_CARD_COUNT - 1]
    assert card.find("strong", "c-stat__value").full_text() == "2"
    assert "Puede haber más tickets" in card.find("p", "c-stat__note").full_text()


def test_without_people_members_and_requesters_say_there_is_no_data_without_a_table(
    new_jira_client: JiraClientFactory,
):
    response = new_jira_client(configured=False).get(STATS_PATH, params=PERIOD)

    sections = record_sections(results_of(response.text))
    for section in (sections[1], sections[2]):
        assert section.find_all("div", "c-table-wrap") == []
        assert [p.full_text() for p in section.find_all("p")] == [NO_DATA_TEXT]


def test_person_and_requester_names_are_escaped(
    new_jira_client: JiraClientFactory, team: dict[str, int]
):
    response = new_jira_client(configured=False).get(STATS_PATH, params=PERIOD)

    assert SCRIPT_NAME not in response.text
    assert ESCAPED_SCRIPT in response.text
