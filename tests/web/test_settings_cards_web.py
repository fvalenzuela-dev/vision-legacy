"""The settings page groups People and Jira in two cards."""

from collections.abc import Callable

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from html_tree import has_class, parse_elements
from radar_equipo.domain import catalog

type JiraClientFactory = Callable[..., TestClient]

SETTINGS_PATH = "/settings"
SYNC_PATH = "/settings/jira/sync"
HTMX_HEADER = {"HX-Request": "true"}
CARD_CLASS = "c-card"
EXPECTED_CARDS = 2
PEOPLE_HEADING_TEXT = "Personas"
JIRA_HEADING_TEXT = "Jira"
SYNC_ACTION = "/settings/jira/sync"


def card_headings(html: str) -> list[tuple[dict, str]]:
    """Return each card's attributes with the id of the ``h2`` it references."""
    cards = [e for e in parse_elements(html, "section") if has_class(e["attrs"], CARD_CLASS)]
    return [(card["attrs"], card["attrs"].get("aria-labelledby")) for card in cards]


def two_cards(html: str) -> tuple[dict, dict]:
    """Return the attributes of the People and Jira cards, asserting both exist."""
    cards = [attrs for attrs, _ in card_headings(html)]
    assert len(cards) == EXPECTED_CARDS
    return cards[0], cards[1]


def inside_card(element: dict, card_attrs: dict) -> bool:
    return any(attrs == card_attrs for _, attrs in element["ancestors"])


def test_settings_has_one_card_for_people_and_one_for_jira(new_client: Callable[[], TestClient]):
    html = new_client().get(SETTINGS_PATH).text

    cards = card_headings(html)
    h2s = parse_elements(html, "h2")

    assert len(cards) == EXPECTED_CARDS
    assert [attrs.get("aria-labelledby") for attrs, _ in cards] == [
        h2["attrs"].get("id") for h2 in h2s
    ]
    assert all(label for _, label in cards)
    for h2, (attrs, _) in zip(h2s, cards, strict=True):
        assert inside_card(h2, attrs)


def test_card_headings_are_people_and_jira(new_client: Callable[[], TestClient]):
    html = new_client().get(SETTINGS_PATH).text

    texts = [text for text in (PEOPLE_HEADING_TEXT, JIRA_HEADING_TEXT) if f">{text}</h2>" in html]

    assert texts == [PEOPLE_HEADING_TEXT, JIRA_HEADING_TEXT]
    assert html.index(f">{PEOPLE_HEADING_TEXT}</h2>") < html.index(f">{JIRA_HEADING_TEXT}</h2>")


def test_people_grid_is_inside_the_people_card(
    new_client: Callable[[], TestClient], session: Session
):
    catalog.create_person(session, "Ana Pérez")
    html = new_client().get(SETTINGS_PATH).text

    people_card, jira_card = two_cards(html)
    (grid,) = [e for e in parse_elements(html, "div") if e["attrs"].get("id") == "people-grid"]

    assert inside_card(grid, people_card)
    assert not inside_card(grid, jira_card)


def test_table_scrolls_in_its_wrapper_inside_the_people_card(
    new_client: Callable[[], TestClient], session: Session
):
    catalog.create_person(session, "Ana Pérez")
    html = new_client().get(SETTINGS_PATH).text

    people_card, _ = two_cards(html)
    (table,) = parse_elements(html, "table")

    assert inside_card(table, people_card)
    assert any(has_class(attrs, "c-table-wrap") for _, attrs in table["ancestors"])


def test_sync_form_is_inside_the_jira_card(new_client: Callable[[], TestClient]):
    html = new_client().get(SETTINGS_PATH).text

    people_card, jira_card = two_cards(html)
    (sync,) = [e for e in parse_elements(html, "form") if e["attrs"].get("action") == SYNC_ACTION]

    assert inside_card(sync, jira_card)
    assert not inside_card(sync, people_card)


def test_alerts_stay_outside_the_cards(new_jira_client: JiraClientFactory, app_url: str):
    client = new_jira_client(configured=False)

    html = client.post(SYNC_PATH, data={}, headers={"Origin": app_url}, follow_redirects=False).text

    cards = [attrs for attrs, _ in card_headings(html)]
    (alert,) = [e for e in parse_elements(html, "p") if has_class(e["attrs"], "c-alert")]

    assert len(cards) == EXPECTED_CARDS
    assert not any(inside_card(alert, card) for card in cards)


def test_htmx_partial_is_only_the_grid_without_cards(
    new_client: Callable[[], TestClient], session: Session
):
    catalog.create_person(session, "Ana Pérez")

    html = new_client().get(SETTINGS_PATH, headers=HTMX_HEADER).text

    assert card_headings(html) == []
    assert 'id="people-grid"' in html


def test_active_rows_have_no_empty_class_attribute(
    new_client: Callable[[], TestClient], session: Session
):
    ana = catalog.create_person(session, "Ana Pérez")
    beto = catalog.create_person(session, "Beto Ruiz")
    catalog.deactivate_person(session, beto.id)
    html = new_client().get(SETTINGS_PATH).text

    rows = [e for e in parse_elements(html, "tr") if e["parent"][0] == "tbody"]

    assert ana.id
    assert 'class=""' not in html
    assert sorted(has_class(row["attrs"], "text-muted") for row in rows) == [False, True]
    assert sum("class" in row["attrs"] for row in rows) == 1
