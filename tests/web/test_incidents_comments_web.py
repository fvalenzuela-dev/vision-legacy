"""Incidents screen: the GET route that opens the comments dialog of a ticket."""

import datetime as dt
import html as html_lib
import re
from collections.abc import Callable

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from html_tree import has_class, parse_elements
from jira_fakes import JIRA_TOKEN, FakeJira, comment_json, issue_json
from person_sql import set_account
from radar_equipo.domain import catalog
from radar_equipo.jira.incidents import IncidentService
from radar_equipo.jira.jql import IssueFilters
from radar_equipo.jira.ticket_comments import CommentsErrorKind, TicketComments
from radar_equipo.web import routes_incidents, ui_messages

type JiraClientFactory = Callable[..., TestClient]

OK_STATUS = 200
BAD_REQUEST_STATUS = 400
NOT_FOUND_STATUS = 404
SERVICE_UNAVAILABLE = 503
HTMX = {"HX-Request": "true"}
OPEN_FILTER = {"date_from": "2026-11-16", "date_to": "2026-11-22"}
UNASSIGNED_TAB = "unassigned"
KEY_ANA = "OPS-1"
KEY_UNASSIGNED = "OPS-2"
ANA_ACCOUNT = "acc-ana"
DIALOG_ID = "incident-dialog"
CANCEL_FORM_ID = "incident-dialog-cancel"
TITLE_TEXT = "Comentarios del ticket"
NO_COMMENTS_TEXT = "Este ticket aún no tiene comentarios."
VIEW_ALL_TEXT = "Ver todos en Jira"
NOT_IN_VIEW_TEXT = "El ticket ya no está disponible en esta vista."
NOT_AVAILABLE_TEXT = "Los comentarios de tickets no están disponibles con esta configuración."
INVALID_KEY_TEXT = "La clave del ticket no es válida."
INVALID_FILTER_TEXT = ui_messages.INVALID_DATE_RANGE_ERROR
JIRA_UNAVAILABLE_TEXT = "Jira no respondió."
JIRA_AUTH_TEXT = "Revise `JIRA_EMAIL`/`JIRA_API_TOKEN`."
UNKNOWN_AUTHOR_TEXT = "Autor desconocido"
SCRIPT_PAYLOAD = "<script>alert(1)</script>"
MORE_TEXT = "Se muestran los últimos 10 de 25 comentarios."
TOTAL_WITH_MORE = 25
RECEIVED_COMMENTS = 10
THREE_COMMENTS = 3
BROWSE_URL = "https://acme.atlassian.net/browse/OPS-1"
SANTIAGO_TIME = "02-12-2026 07:15"
REPORTER_ACCOUNT = "acc-vicente"
REPORTER_MARKER = "reporter"
REPORTER_LABEL = "Vicente Rojas (creador)"
NO_MENTIONABLE_TEXT = "No hay personas activas con cuenta de Jira para mencionar."


@pytest.fixture
def ana(session: Session) -> None:
    person = catalog.create_person(session, "Ana Gómez")
    set_account(session, person.id, ANA_ACCOUNT)


def serve(fake_jira: FakeJira, comments: list[dict] | None = None, total: int | None = None):
    """Serve two tickets (Ana's and unassigned) and the given comments, newest first."""
    fake_jira.search_body = {
        "issues": [
            issue_json(KEY_ANA, status="En Deploy", status_category="indeterminate"),
            issue_json(KEY_UNASSIGNED, account_id=None),
        ]
    }
    items = comments or []
    fake_jira.comments_body = {"comments": items, "total": len(items) if total is None else total}


def get_comments(
    client: TestClient,
    issue_key: str = KEY_ANA,
    *,
    filters: dict[str, str] = OPEN_FILTER,
    tab: str | None = UNASSIGNED_TAB,
    htmx: bool = False,
) -> httpx.Response:
    params = dict(filters)
    if tab is not None:
        params["incidents-tab"] = tab
    response = client.get(
        f"/incidents/{issue_key}/comments", params=params, headers=HTMX if htmx else {}
    )
    assert JIRA_TOKEN not in response.text
    return response


def dialog_html(html: str) -> str:
    match = re.search(rf'<div id="{DIALOG_ID}">(.*?)</div>\s*<section', html, re.DOTALL)
    assert match is not None
    return match.group(1)


def alerts(html: str) -> dict[str, list[str]]:
    found: dict[str, list[str]] = {}
    for match in re.finditer(r'<p class="c-alert c-alert--(\w+)" role="(\w+)">(.*?)</p>', html):
        found.setdefault(match.group(1), []).append(html_lib.unescape(match.group(3)))
    return found


def comment_items(html: str) -> list[str]:
    """Inner HTML of every ``li`` of the comments list of the dialog."""
    return re.findall(r"<li[^>]*>(.*?)</li>", dialog_html(html), re.DOTALL)


# --- the open dialog -------------------------------------------------------------------------


def test_the_dialog_opens_non_modal_with_heading_ticket_and_close_form(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira, [comment_json("1", "hola")])

    response = get_comments(new_jira_client())
    html = dialog_html(response.text)
    dialog = parse_elements(html, "dialog")[0]
    heading = parse_elements(html, "h2")[0]

    assert response.status_code == OK_STATUS
    assert dialog["attrs"]["open"] is None
    assert dialog["attrs"]["class"] == "c-dialog"
    assert dialog["attrs"]["aria-labelledby"] == "incident-dialog-heading"
    assert "aria-modal" not in dialog["attrs"]
    assert heading["attrs"]["id"] == "incident-dialog-heading"
    assert TITLE_TEXT in html
    assert f"<strong>{KEY_ANA}</strong> · Summary of {KEY_ANA}" in html
    cancel_form = parse_elements(html, "form")[-1]
    assert cancel_form["attrs"] == {"id": CANCEL_FORM_ID, "method": "dialog"}
    close = parse_elements(html, "button")[-1]
    assert close["attrs"]["form"] == CANCEL_FORM_ID
    assert has_class(close["attrs"], "c-btn--secondary")
    assert "Cerrar" in html


def test_three_comments_are_listed_newest_first_with_author_date_and_line_breaks(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(
        fake_jira,
        [
            comment_json("3", "tercero\nconsalto", name="Zoe"),
            comment_json("2", "segundo", name="Luis", created="2026-12-01T10:15:00.000+0000"),
            comment_json("1", "primero", name="Ana"),
        ],
    )

    response = get_comments(new_jira_client())
    items = comment_items(response.text)
    ordered = parse_elements(dialog_html(response.text), "ol")

    assert len(ordered) == 1
    assert len(items) == THREE_COMMENTS
    assert [re.search(r"<strong>(.*?)</strong>", item).group(1) for item in items] == [
        "Zoe",
        "Luis",
        "Ana",
    ]
    assert SANTIAGO_TIME in items[0]
    assert "01-12-2026 07:15" in items[1]
    assert "tercero\nconsalto" in items[0]
    paragraph = parse_elements(items[0], "p")[0]
    assert has_class(paragraph["attrs"], "whitespace-pre-line")
    assert has_class(parse_elements(items[0], "span")[0]["attrs"], "text-muted")
    assert len(fake_jira.comment_list_requests) == 1


def test_a_comment_of_an_app_account_is_shown(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira, [comment_json("1", "automatic", name="Bot", account_type="app")])

    items = comment_items(get_comments(new_jira_client()).text)

    assert len(items) == 1
    assert "Bot" in items[0]
    assert "automatic" in items[0]


def test_an_author_without_a_name_shows_the_unknown_author_text(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira, [comment_json("1", "hola", account_id=None, name=None)])

    items = comment_items(get_comments(new_jira_client()).text)

    assert f"<strong>{UNKNOWN_AUTHOR_TEXT}</strong>" in items[0]


def test_the_text_of_a_comment_is_escaped(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira, [comment_json("1", SCRIPT_PAYLOAD)])

    response = get_comments(new_jira_client())
    html = dialog_html(response.text)

    assert html_lib.escape(SCRIPT_PAYLOAD) in html
    assert "<script" not in html


def test_without_comments_the_dialog_says_so_and_draws_no_list(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira, [])

    html = dialog_html(get_comments(new_jira_client()).text)

    assert NO_COMMENTS_TEXT in html
    assert parse_elements(html, "ol") == []


def test_more_comments_than_received_show_the_count_and_a_link_to_jira(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(
        fake_jira,
        [comment_json(str(n), f"c{n}") for n in range(RECEIVED_COMMENTS)],
        total=TOTAL_WITH_MORE,
    )

    html = dialog_html(get_comments(new_jira_client()).text)
    link = next(a for a in parse_elements(html, "a"))

    assert MORE_TEXT in html
    assert link["attrs"] == {
        "href": BROWSE_URL,
        "target": "_blank",
        "rel": "noopener noreferrer",
    }
    assert VIEW_ALL_TEXT in html


def test_all_comments_received_show_neither_the_count_nor_the_link(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira, [comment_json(str(n), f"c{n}") for n in range(RECEIVED_COMMENTS)])

    html = dialog_html(get_comments(new_jira_client()).text)

    assert VIEW_ALL_TEXT not in html
    assert "Se muestran" not in html
    assert parse_elements(html, "a") == []


def test_a_failed_comment_read_shows_a_danger_alert_and_no_list(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira, [comment_json("1", "hola")])
    fake_jira.comments_status = SERVICE_UNAVAILABLE
    fake_jira.comments_body = {}

    response = get_comments(new_jira_client())
    html = dialog_html(response.text)

    assert response.status_code == OK_STATUS
    assert alerts(html) == {"danger": [JIRA_UNAVAILABLE_TEXT]}
    assert parse_elements(html, "ol") == []
    assert NO_COMMENTS_TEXT not in html
    assert KEY_ANA in html


def test_a_forbidden_comment_read_uses_the_text_of_its_kind(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)
    fake_jira.comments_status = 401
    fake_jira.comments_body = {}

    html = dialog_html(get_comments(new_jira_client()).text)

    assert alerts(html) == {"danger": [JIRA_AUTH_TEXT]}


def test_the_dialog_is_outside_the_results_and_keeps_the_refresh_and_the_tab(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira, [comment_json("1", "hola")])

    html = get_comments(new_jira_client()).text
    dialog = parse_elements(html, "dialog")[0]
    refresh = next(
        d for d in parse_elements(html, "div") if d["attrs"].get("id") == "incidents-refresh"
    )
    checked = [
        radio["attrs"]["value"]
        for radio in parse_elements(html, "input")
        if has_class(radio["attrs"], "c-tabs__radio") and "checked" in radio["attrs"]
    ]

    assert dialog["parent"][1] == {"id": DIALOG_ID}
    assert not any(ancestor[1].get("id") == "incident-results" for ancestor in dialog["ancestors"])
    assert refresh["attrs"]["hx-sync"] == "closest .c-card-stack:drop"
    assert checked == [UNASSIGNED_TAB]


def test_the_comments_href_keeps_the_filters():
    open_filters = IssueFilters(False, dt.date(2026, 11, 16), dt.date(2026, 11, 22))
    closed_filters = IssueFilters(True, dt.date(2026, 11, 1), dt.date(2026, 11, 30))

    assert routes_incidents.comments_path("OPS-1") == "/incidents/OPS-1/comments"
    assert (
        routes_incidents.comments_href("OPS-1", open_filters)
        == "/incidents/OPS-1/comments?date_from=2026-11-16&date_to=2026-11-22"
    )
    assert (
        routes_incidents.comments_href("OPS-1", closed_filters)
        == "/incidents/OPS-1/comments?date_from=2026-11-01&date_to=2026-11-30&include_closed=on"
    )


def test_the_closed_dialog_is_empty_on_the_regular_page(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)

    html = new_jira_client().get("/incidents").text

    assert dialog_html(html).strip() == ""
    assert fake_jira.comment_list_requests == []


# --- the reporter checkbox ---------------------------------------------------------------------


def reporter_json(
    account_id: str = REPORTER_ACCOUNT,
    name: str = "Vicente Rojas",
    account_type: str = "atlassian",
) -> dict[str, str]:
    return {"accountId": account_id, "displayName": name, "accountType": account_type}


def serve_reporter(fake_jira: FakeJira, reporter: dict | None) -> None:
    fake_jira.search_body = {"issues": [issue_json(KEY_ANA, reporter=reporter)]}
    fake_jira.comments_body = {"comments": [], "total": 0}


def mention_boxes(html: str) -> list[str]:
    return [
        box["attrs"]["value"]
        for box in parse_elements(dialog_html(html), "input")
        if box["attrs"].get("name") == "mention"
    ]


def chip_labels(html: str) -> list[str]:
    return [
        html_lib.unescape(re.sub(r"<[^>]+>", "", label).strip())
        for label in re.findall(r'<label class="c-chip">.*?</label>', dialog_html(html), re.DOTALL)
    ]


def test_a_reporter_outside_the_catalog_gets_the_last_checkbox_without_its_account(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve_reporter(fake_jira, reporter_json())

    response = get_comments(new_jira_client())

    assert response.status_code == OK_STATUS
    assert mention_boxes(response.text)[-1] == REPORTER_MARKER
    assert len(mention_boxes(response.text)) == 2
    assert chip_labels(response.text) == ["Ana Gómez", REPORTER_LABEL]
    assert REPORTER_ACCOUNT not in response.text


def test_a_reporter_that_is_a_catalog_person_has_no_extra_checkbox(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve_reporter(fake_jira, reporter_json(ANA_ACCOUNT, "Ana Gómez"))

    response = get_comments(new_jira_client())

    assert REPORTER_MARKER not in mention_boxes(response.text)
    assert chip_labels(response.text) == ["Ana Gómez"]


@pytest.mark.parametrize(
    "reporter",
    [pytest.param(reporter_json(account_type="app"), id="app"), pytest.param(None, id="none")],
)
def test_an_app_or_missing_reporter_has_no_checkbox(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None, reporter: dict | None
):
    serve_reporter(fake_jira, reporter)

    response = get_comments(new_jira_client())

    assert REPORTER_MARKER not in mention_boxes(response.text)


def test_without_people_the_reporter_is_still_offered_and_the_empty_text_is_not_shown(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    serve_reporter(fake_jira, reporter_json())

    response = get_comments(new_jira_client())

    assert mention_boxes(response.text) == [REPORTER_MARKER]
    assert NO_MENTIONABLE_TEXT not in response.text


def test_the_name_of_the_reporter_is_escaped_in_its_label(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve_reporter(fake_jira, reporter_json(name=SCRIPT_PAYLOAD))

    response = get_comments(new_jira_client())

    assert chip_labels(response.text)[-1] == f"{SCRIPT_PAYLOAD} (creador)"
    assert html_lib.escape(SCRIPT_PAYLOAD) in response.text
    assert "<script>alert" not in response.text


def test_opening_the_dialog_with_a_reporter_makes_no_extra_request(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve_reporter(fake_jira, reporter_json())

    get_comments(new_jira_client())

    assert len(fake_jira.requests) == 1
    assert len(fake_jira.comment_list_requests) == 1


# --- validations -------------------------------------------------------------------------------


def test_without_jira_the_route_is_a_404_and_nothing_is_called(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    response = get_comments(new_jira_client(configured=False))

    assert response.status_code == NOT_FOUND_STATUS
    assert response.json() == {"detail": NOT_AVAILABLE_TEXT}
    assert fake_jira.requests == []
    assert fake_jira.comment_list_requests == []


def test_an_invalid_key_is_a_400_and_nothing_is_called(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    response = get_comments(new_jira_client(), "ops-1")

    assert response.status_code == BAD_REQUEST_STATUS
    assert response.json() == {"detail": INVALID_KEY_TEXT}
    assert fake_jira.requests == []
    assert fake_jira.comment_list_requests == []


def test_invalid_dates_are_a_400_and_nothing_is_called(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    response = get_comments(new_jira_client(), filters={"date_from": "2026-02-30"})

    assert response.status_code == BAD_REQUEST_STATUS
    assert response.json() == {"detail": INVALID_FILTER_TEXT}
    assert fake_jira.requests == []
    assert fake_jira.comment_list_requests == []


def test_a_ticket_outside_the_view_is_a_404_without_htmx_and_reads_no_comments(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira, [comment_json("1", "hola")])

    response = get_comments(new_jira_client(), "OPS-99")

    assert response.status_code == NOT_FOUND_STATUS
    assert response.json() == {"detail": NOT_IN_VIEW_TEXT}
    assert fake_jira.comment_list_requests == []


def test_a_ticket_outside_the_view_with_htmx_shows_only_the_alert_and_close(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira, [comment_json("1", "hola")])

    response = get_comments(new_jira_client(), "OPS-99", htmx=True)
    html = dialog_html(response.text)

    assert response.status_code == OK_STATUS
    assert alerts(html) == {"danger": [NOT_IN_VIEW_TEXT]}
    assert parse_elements(html, "ol") == []
    assert [f["attrs"].get("method") for f in parse_elements(html, "form")] == ["dialog"]
    assert "Cerrar" in html
    assert fake_jira.comment_list_requests == []


@pytest.mark.parametrize("htmx", [False, True])
def test_when_the_view_cannot_be_loaded_the_page_shows_the_error_without_a_dialog(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None, htmx: bool
):
    fake_jira.search_status = SERVICE_UNAVAILABLE
    fake_jira.search_body = {}

    response = get_comments(new_jira_client(), htmx=htmx)

    assert response.status_code == OK_STATUS
    assert alerts(response.text) == {"danger": [JIRA_UNAVAILABLE_TEXT]}
    assert dialog_html(response.text).strip() == ""
    assert fake_jira.comment_list_requests == []


def test_a_service_that_reports_no_configuration_is_a_404(
    new_jira_client: JiraClientFactory,
    fake_jira: FakeJira,
    ana: None,
    monkeypatch: pytest.MonkeyPatch,
):
    serve(fake_jira)
    monkeypatch.setattr(
        IncidentService,
        "get_ticket_comments",
        lambda *_args: TicketComments(error_kind=CommentsErrorKind.NOT_CONFIGURED),
    )

    response = get_comments(new_jira_client())

    assert response.status_code == NOT_FOUND_STATUS
    assert response.json() == {"detail": NOT_AVAILABLE_TEXT}


# --- the Comentarios button in the Acciones column --------------------------------------------

HX_INCLUDE = "#incident-results input[name='incidents-tab']:checked"
MONTH_FILTER = {"include_closed": "on", "date_from": "2026-11-01", "date_to": "2026-11-30"}
MONTH_QUERY = "date_from=2026-11-01&date_to=2026-11-30&include_closed=on"
COMMENTS_ICON = "message"
SLOT_CLASSES = ["c-action-slot-1", "c-action-slot-2", "c-action-slot-3"]
EMPTY_CELL = "—"


def actions_cell(html: str, issue_key: str) -> str:
    row = next(
        match
        for match in re.findall(r"<tr>(.*?)</tr>", html, re.DOTALL)
        if f'/{issue_key}"' in match
    )
    return re.findall(r"<td[^>]*>(.*?)</td>", row, re.DOTALL)[-1]


def test_a_ticket_in_deploy_lists_finish_dismiss_and_comments_in_their_fixed_slots(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)
    html = new_jira_client().get("/incidents").text

    links = parse_elements(actions_cell(html, KEY_ANA), "a")

    assert [link["attrs"]["class"].split()[-1] for link in links] == SLOT_CLASSES


def test_a_ticket_without_finish_or_dismiss_only_has_the_comments_slot(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)
    fake_jira.search_body = {
        "issues": [issue_json(KEY_ANA, status="Finalizado", status_category="done")]
    }
    html = new_jira_client().get("/incidents", params=MONTH_FILTER).text

    cell = actions_cell(html, KEY_ANA)

    assert [link["attrs"]["class"].split()[-1] for link in parse_elements(cell, "a")] == [
        SLOT_CLASSES[-1]
    ]
    assert EMPTY_CELL not in cell


def test_the_comments_link_opens_the_dialog_with_the_same_htmx_pattern_as_the_other_actions(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)
    html = new_jira_client().get("/incidents", params=MONTH_FILTER).text

    cell = actions_cell(html, KEY_ANA)
    link = parse_elements(cell, "a")[-1]
    href = f"/incidents/{KEY_ANA}/comments?{MONTH_QUERY}"
    anchor = re.findall(r"<a .*?</a>", cell, re.DOTALL)[-1]

    assert link["attrs"] == {
        "class": "c-btn c-btn--info-soft c-btn--icon c-action-slot-3",
        "href": href,
        "hx-get": href,
        "hx-target": "#incident-dialog",
        "hx-select": "#incident-dialog",
        "hx-swap": "outerHTML",
        "hx-push-url": "false",
        "hx-include": HX_INCLUDE,
        "aria-label": "Comentarios de OPS-1",
        "title": "Comentarios de OPS-1",
    }
    assert parse_elements(cell, "svg")[-1]["attrs"]["data-icon"] == COMMENTS_ICON
    assert re.sub(r"<svg.*?</svg>|<[^>]+>", "", anchor).strip() == ""


def test_without_jira_there_is_no_comments_link(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)

    assert "/comments" not in new_jira_client(configured=False).get("/incidents").text


def test_history_has_no_comments_link(new_jira_client: JiraClientFactory, fake_jira: FakeJira):
    serve(fake_jira)

    html = new_jira_client(history_jql="project = HIS").get("/history").text

    assert "/comments" not in html
