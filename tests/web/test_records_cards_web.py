"""The records page groups filters and the listing in two cards with button-styled actions."""

import datetime as dt
import re
from collections.abc import Callable

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from html_tree import has_class, parse_elements
from radar_equipo.domain import catalog, records

type ClientFactory = Callable[[], TestClient]

LIST_PATH = "/records"
HTMX_HEADER = {"HX-Request": "true"}
CARD_CLASS = "c-card"
EXPECTED_CARDS = 2
FILTERS_HEADING_TEXT = "Filtros"
LISTING_HEADING_TEXT = "Registros"
CENTER_CLASS = "c-cell-center"
MAIN_BLOCK = re.compile(r"<main\b.*?</main>", re.DOTALL)
EDIT_WITH_PENCIL = re.compile(
    r'<a class="c-btn c-btn--info-soft[^"]*"[^>]*>\s*'
    r'<svg [^>]*data-icon="pencil"[^>]*aria-hidden="true"'
    r".*?</svg>\s*Editar\s*</a>",
    re.DOTALL,
)
DELETE_WITH_TRASH = re.compile(
    r'<button [^>]*class="c-btn c-btn--danger-soft[^"]*"[^>]*>\s*'
    r'<svg [^>]*data-icon="trash"[^>]*aria-hidden="true"'
    r".*?</svg>\s*Eliminar\s*</button>",
    re.DOTALL,
)
EXPORT_WITH_DOWNLOAD = re.compile(
    r'<a class="c-btn c-btn--success-soft c-btn--sm"[^>]*>\s*'
    r'<svg [^>]*data-icon="download"[^>]*aria-hidden="true"'
    r".*?</svg>\s*Exportar CSV\s*</a>",
    re.DOTALL,
)
NOW = dt.datetime(2026, 3, 1, 12, 0)


def add_record(session: Session) -> None:
    person = catalog.create_person(session, "Ana")
    data = records.RecordInput.model_validate(
        {
            "kind": "meeting",
            "date": dt.date(2026, 3, 10),
            "duration_min": 30,
            "person_ids": [person.id],
            "description": "Weekly sync",
        }
    )
    records.create_record(session, data, clock=lambda: NOW)


def cards(html: str) -> list[dict]:
    return [e for e in parse_elements(html, "section") if has_class(e["attrs"], CARD_CLASS)]


def inside(element: dict, container: dict) -> bool:
    return any(attrs == container["attrs"] for _, attrs in element["ancestors"])


def test_records_page_has_a_filters_card_and_a_listing_card(new_client: ClientFactory):
    html = new_client().get(LIST_PATH).text

    found = cards(html)
    h2s = parse_elements(html, "h2")

    assert len(found) == EXPECTED_CARDS
    assert [c["attrs"].get("aria-labelledby") for c in found] == [h["attrs"].get("id") for h in h2s]
    assert all(c["attrs"].get("aria-labelledby") for c in found)
    for h2, card in zip(h2s, found, strict=True):
        assert inside(h2, card)
    assert f">{FILTERS_HEADING_TEXT}</h2>" in html
    assert f">{LISTING_HEADING_TEXT}</h2>" in html


def test_title_and_cards_sit_in_a_card_stack_with_the_title_outside(new_client: ClientFactory):
    html = new_client().get(LIST_PATH).text

    stack = next(d for d in parse_elements(html, "div") if has_class(d["attrs"], "c-card-stack"))
    h1 = parse_elements(html, "h1")[0]

    assert all(inside(card, stack) for card in cards(html))
    assert not any(a == stack["attrs"] for _, a in h1["ancestors"])


def test_filters_form_is_in_the_first_card_and_results_in_the_second(new_client: ClientFactory):
    html = new_client().get(LIST_PATH).text

    first, second = cards(html)
    form = next(f for f in parse_elements(html, "form") if f["attrs"].get("hx-get"))
    target = next(d for d in parse_elements(html, "div") if d["attrs"].get("id") == "records-table")

    assert inside(form, first)
    assert inside(target, second)


def test_htmx_partial_has_no_card(new_client: ClientFactory, session: Session):
    add_record(session)

    html = new_client().get(LIST_PATH, headers=HTMX_HEADER).text

    assert cards(html) == []
    assert 'class="c-card"' not in html
    assert parse_elements(html, "table")


def test_edit_link_is_a_small_info_soft_button(new_client: ClientFactory, session: Session):
    add_record(session)

    html = new_client().get(LIST_PATH).text

    link = next(a for a in parse_elements(html, "a") if a["attrs"]["href"].endswith("/edit"))
    assert link["attrs"]["class"] == "c-btn c-btn--info-soft c-btn--sm"


def test_export_link_is_a_small_success_soft_button(new_client: ClientFactory):
    html = new_client().get(LIST_PATH).text

    link = next(a for a in parse_elements(html, "a") if "export.csv" in a["attrs"]["href"])
    assert link["attrs"]["class"] == "c-btn c-btn--success-soft c-btn--sm"


def test_actions_column_is_centered(new_client: ClientFactory, session: Session):
    add_record(session)

    html = new_client().get(LIST_PATH).text

    headers = [h for h in parse_elements(html, "th") if has_class(h["attrs"], CENTER_CLASS)]
    cells = [c for c in parse_elements(html, "td") if has_class(c["attrs"], CENTER_CLASS)]
    assert len(headers) == 1
    assert len(cells) == 1


def test_edit_link_shows_a_pencil_before_its_text(new_client: ClientFactory, session: Session):
    add_record(session)

    html = new_client().get(LIST_PATH).text

    assert EDIT_WITH_PENCIL.search(html)


def test_delete_button_shows_a_trash_before_its_text_and_keeps_confirm(
    new_client: ClientFactory, session: Session
):
    add_record(session)

    html = new_client().get(LIST_PATH).text

    form = next(f for f in parse_elements(html, "form") if f["attrs"]["action"].endswith("/delete"))
    assert DELETE_WITH_TRASH.search(html)
    assert "confirm(" in form["attrs"]["onsubmit"]


def test_htmx_partial_shows_both_icons(new_client: ClientFactory, session: Session):
    add_record(session)

    html = new_client().get(LIST_PATH, headers=HTMX_HEADER).text

    assert EDIT_WITH_PENCIL.search(html)
    assert DELETE_WITH_TRASH.search(html)


def test_export_link_shows_a_download_icon_before_its_text(
    new_client: ClientFactory, session: Session
):
    add_record(session)

    html = new_client().get(LIST_PATH).text

    assert EXPORT_WITH_DOWNLOAD.search(html)


def test_htmx_partial_shows_the_export_download_icon(new_client: ClientFactory, session: Session):
    add_record(session)

    html = new_client().get(LIST_PATH, headers=HTMX_HEADER).text

    assert EXPORT_WITH_DOWNLOAD.search(html)


def test_listing_without_records_has_no_action_icons(new_client: ClientFactory):
    html = new_client().get(LIST_PATH).text

    main = MAIN_BLOCK.search(html)
    assert main is not None
    icons = {s["attrs"].get("data-icon") for s in parse_elements(main.group(0), "svg")}
    assert not icons & {"pencil", "trash"}


HEADER_CLASS = "c-card-header"
HEADING_ID = "records-list-heading"
FILTERED_PATH = "/records?kind=meeting"
FILTER_QUERY = "kind=meeting"


def header_of(html: str) -> dict:
    return next(d for d in parse_elements(html, "div") if has_class(d["attrs"], HEADER_CLASS))


def first_child_tag_of_header(html: str) -> str:
    start = html.index(HEADER_CLASS)
    return re.search(r"<(\w+)", html[html.index(">", start) + 1 :]).group(1)


def test_export_link_shares_the_card_header_with_the_title(new_client: ClientFactory):
    page = new_client().get(LIST_PATH).text

    for html in (page, new_client().get(LIST_PATH, headers=HTMX_HEADER).text):
        header = header_of(html)
        h2 = next(h for h in parse_elements(html, "h2") if h["attrs"].get("id") == HEADING_ID)
        link = next(a for a in parse_elements(html, "a") if "export.csv" in a["attrs"]["href"])
        assert inside(h2, header)
        assert inside(link, header)
        assert first_child_tag_of_header(html) == "h2"
        assert link["attrs"]["class"] == "c-btn c-btn--success-soft c-btn--sm"
        assert EXPORT_WITH_DOWNLOAD.search(html)


def test_header_is_inside_the_records_table_target(new_client: ClientFactory):
    html = new_client().get(LIST_PATH).text

    target = next(d for d in parse_elements(html, "div") if d["attrs"].get("id") == "records-table")
    assert inside(header_of(html), target)


def test_partial_export_link_keeps_the_applied_filter(new_client: ClientFactory):
    html = new_client().get(FILTERED_PATH, headers=HTMX_HEADER).text

    link = next(a for a in parse_elements(html, "a") if "export.csv" in a["attrs"]["href"])
    assert FILTER_QUERY in link["attrs"]["href"]
    assert inside(link, header_of(html))


def test_listing_card_is_labelled_by_the_single_heading(new_client: ClientFactory):
    html = new_client().get(LIST_PATH).text

    listing = cards(html)[1]
    ids = [h["attrs"].get("id") for h in parse_elements(html, "h2")]
    assert listing["attrs"]["aria-labelledby"] == HEADING_ID
    assert ids.count(HEADING_ID) == 1
    assert "<p><a" not in html
