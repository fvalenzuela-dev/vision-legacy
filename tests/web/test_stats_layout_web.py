"""Structure of the stats page on the Tailwind layout: cards, tables, alerts and buttons."""

import datetime as dt
from collections.abc import Callable
from html.parser import HTMLParser
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from html_tree import has_class
from jira_fakes import NOW
from radar_equipo.domain import catalog, records

type JiraClientFactory = Callable[..., TestClient]
type Attributes = dict[str, str | None]

OK_STATUS = 200
BAD_REQUEST_STATUS = 400
SERVICE_UNAVAILABLE = 503
STATS_PATH = "/stats"
PERIOD = {"date_from": "2026-11-01", "date_to": "2026-11-30"}
LATER = NOW + dt.timedelta(minutes=10)
SCRIPT_NAME = "<script>alert(1)</script>"
ESCAPED_SCRIPT = "&lt;script&gt;alert(1)&lt;/script&gt;"
MEMBERS_HEADING_ID = "stats-members-heading"
MEMBERS_HEADING_TEXT = "Por persona"
MEMBER_TEMPLATE = (
    Path(__file__).resolve().parents[2]
    / "src"
    / "radar_equipo"
    / "web"
    / "templates"
    / "stats_member.html"
)
KIND_CARD_HEADINGS = ("stats-meeting-heading", "stats-unofficial-heading")
REMOVED_HEADING_IDS = ("stats-team-heading", "stats-requesters-heading", "stats-weekly-heading")
REMOVED_JIRA_HEADING_ID = "stats-jira-heading"
REMOVED_JIRA_HEADING_TEXT = "Tickets de Jira por persona"
EXPORT_PATH = "/stats/export.csv"
ZERO_TOTAL = "0"
SUMMARY_PATH = "/stats/summary.html"
NO_DATA_TEXT = "Sin datos en el período."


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
    assert form.find_all("select") == []
    names = [item.attrs["name"] for item in form.find_all("input")]
    assert names == ["date_from", "date_to"]
    assert results.tag == "div"
    assert results.attrs["id"] == "stats-results"
    assert has_class(results.attrs, "c-stats-results")
    assert len(main.find_all("div", "c-stats-results")) == 1


def test_results_hold_toolbar_and_cards_in_order_ending_with_the_unofficial_card(
    new_jira_client: JiraClientFactory, team: dict[str, int]
):
    response = new_jira_client(configured=False).get(STATS_PATH, params=PERIOD)

    results = results_of(response.text)
    kinds = [(child.tag, (child.classes() or [None])[0]) for child in results.children]
    assert kinds == [
        ("div", "c-stats-toolbar"),
        ("section", None),
        ("section", None),
        ("section", "c-card"),
        ("section", "c-card"),
    ]
    assert results.children[1].attrs["aria-labelledby"] == "stats-jira-summary-heading"
    unplanned = results.children[2]
    assert unplanned.attrs["aria-labelledby"] == "stats-unplanned-heading"
    assert [child.tag for child in unplanned.children] == ["h2", "section"]
    assert unplanned.children[0].attrs["id"] == "stats-unplanned-heading"
    assert unplanned.children[1].attrs["aria-labelledby"] == "stats-warroom-heading"
    assert results.children[3].attrs["aria-labelledby"] == "stats-meeting-heading"
    assert results.children[4].attrs["aria-labelledby"] == "stats-unofficial-heading"
    assert results.children[-1].attrs["aria-labelledby"] == "stats-unofficial-heading"
    toolbar = results.children[0]
    link = toolbar.find("a")
    assert link.classes() == ["c-btn", "c-btn--secondary", "c-btn--sm"]
    assert link.attrs["href"] == f"{SUMMARY_PATH}?date_from=2026-11-01&date_to=2026-11-30"
    assert link.children[0].tag == "svg"
    assert link.children[0].attrs["data-icon"] == "download"
    assert results.find_all("article") == []


def test_page_has_no_members_card_csv_link_or_members_template(
    new_jira_client: JiraClientFactory, team: dict[str, int]
):
    response = new_jira_client(configured=False).get(STATS_PATH, params=PERIOD)

    assert response.status_code == OK_STATUS
    assert EXPORT_PATH not in response.text
    assert MEMBERS_HEADING_ID not in response.text
    assert MEMBERS_HEADING_TEXT not in response.text
    assert not MEMBER_TEMPLATE.exists()


def test_tables_are_drawn_by_the_macro_without_overflow_auto(
    new_jira_client: JiraClientFactory, team: dict[str, int]
):
    response = new_jira_client().get(STATS_PATH, params=PERIOD)

    results = results_of(response.text)
    wraps = results.find_all("div", "c-table-wrap")
    assert wraps
    for wrap in wraps:
        assert [child.tag for child in wrap.children] == ["table"]
        assert wrap.children[0].classes() == ["c-table"]
    assert "overflow-auto" not in response.text


def test_inactive_person_with_records_leaves_no_muted_rows(
    new_jira_client: JiraClientFactory, team: dict[str, int]
):
    response = new_jira_client(configured=False).get(STATS_PATH, params=PERIOD)

    assert response.status_code == OK_STATUS
    assert "text-muted" not in response.text.split('id="stats-results"')[1]


def test_invalid_range_shows_the_danger_alert_inside_the_results_and_nothing_else(
    new_jira_client: JiraClientFactory,
):
    response = new_jira_client(configured=False).get(STATS_PATH, params={"date_from": "x"})

    results = results_of(response.text)
    alert = results.find("p", "c-alert")
    assert response.status_code == BAD_REQUEST_STATUS
    assert alert.classes() == ["c-alert", "c-alert--danger"]
    assert alert.attrs["role"] == "alert"
    assert results.find_all("article") == []
    assert results.find_all("table") == []
    assert 'class="error"' not in response.text


@pytest.mark.parametrize("configured", [True, False])
def test_page_has_no_jira_tickets_per_person_card(
    new_jira_client: JiraClientFactory, team: dict[str, int], configured: bool
):
    response = new_jira_client(configured=configured).get(STATS_PATH, params=PERIOD)

    assert response.status_code == OK_STATUS
    assert REMOVED_JIRA_HEADING_ID not in response.text
    assert REMOVED_JIRA_HEADING_TEXT not in response.text


def test_without_people_the_kind_cards_show_zero_and_no_data(
    new_jira_client: JiraClientFactory,
):
    response = new_jira_client(configured=False).get(STATS_PATH, params=PERIOD)

    results = results_of(response.text)
    assert response.status_code == OK_STATUS
    for heading in KIND_CARD_HEADINGS:
        card = next(
            section
            for section in results.find_all("section", "c-card")
            if section.attrs["aria-labelledby"] == heading
        )
        assert card.find("strong").full_text() == ZERO_TOTAL
        assert [p.full_text() for p in card.find_all("p")] == [NO_DATA_TEXT]
    for heading in REMOVED_HEADING_IDS:
        assert heading not in response.text


def test_person_names_are_escaped(new_jira_client: JiraClientFactory, team: dict[str, int]):
    response = new_jira_client(configured=False).get(STATS_PATH, params=PERIOD)

    meeting = next(
        section
        for section in results_of(response.text).find_all("section", "c-card")
        if section.attrs["aria-labelledby"] == "stats-meeting-heading"
    )
    assert SCRIPT_NAME not in response.text
    assert ESCAPED_SCRIPT in response.text
    assert SCRIPT_NAME in "".join(td.text for td in meeting.find_all("td"))
