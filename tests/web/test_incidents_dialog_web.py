"""Incidents grid: the Acciones column, and the GET routes that open the confirmation dialog."""

import html as html_lib
import re
from collections.abc import Callable

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from html_tree import has_class, parse_elements
from jira_fakes import JIRA_TOKEN, FakeJira, issue_json
from person_sql import set_account
from radar_equipo.domain import catalog
from radar_equipo.jira.comment_text import MAX_COMMENT_LENGTH
from radar_equipo.web import ui_messages

type JiraClientFactory = Callable[..., TestClient]

OK_STATUS = 200
BAD_REQUEST_STATUS = 400
NOT_FOUND_STATUS = 404
CONFLICT_STATUS = 409
SERVICE_UNAVAILABLE = 503
INCIDENTS_PATH = "/incidents"
HTMX = {"HX-Request": "true"}
ANA_ACCOUNT = "acc-ana"
KEY_ANA = "OPS-1"
KEY_UNASSIGNED = "OPS-2"
KEY_BUSY = "OPS-3"
KEY_DONE = "OPS-4"
EN_DEPLOY = "En Deploy"
OPEN_FILTER = {"date_from": "2026-11-16", "date_to": "2026-11-22"}
MONTH_FILTER = {"include_closed": "on", "date_from": "2026-11-01", "date_to": "2026-11-30"}
OPEN_QUERY = "date_from=2026-11-16&date_to=2026-11-22"
MONTH_QUERY = "date_from=2026-11-01&date_to=2026-11-30&include_closed=on"
UNASSIGNED_TAB = "unassigned"
PRIORITY_LABEL = "LLT_Priorizado"
FINISH = "finish"
DISMISS = "dismiss"
DIALOG_ID = "incident-dialog"
RESULTS_ID = "incident-results"
HX_INCLUDE = "#incident-results input[name='incidents-tab']:checked"
HX_SYNC = "closest .c-card-stack:replace"
EMPTY_CELL = "—"
ACTIONS_HEADING = "Acciones"
FINISH_ICON = "check-circle"
DISMISS_ICON = "x-circle"
CANCEL_TEXT = "Cancelar"
NOT_IN_VIEW_TEXT = "El ticket ya no está disponible en esta vista."
FINISH_NOT_ALLOWED_TEXT = "El ticket ya no está en «En Deploy»; no se puede finalizar."
DISMISS_NOT_ALLOWED_TEXT = "El ticket ya está cerrado; no se puede desestimar."
INVALID_KEY_TEXT = "La clave del ticket no es válida."
INVALID_FILTER_TEXT = ui_messages.INVALID_DATE_RANGE_ERROR
JIRA_UNAVAILABLE_TEXT = "Jira no respondió."
NOT_AVAILABLE_TEXT = "Finalizar y desestimar tickets no está disponible con esta configuración."
CANCEL_FORM_ID = "incident-dialog-cancel"
EXPECTED_LINKS = 2
EXPECTED_CELL_LINKS = 3
COMMENTS_SEGMENT = "/comments"
COMMENTS_ICON = "message"
BASE_COLUMNS = 9
PRIORITY_COLUMNS = 10


@pytest.fixture
def ana(session: Session) -> None:
    person = catalog.create_person(session, "Ana Gómez")
    set_account(session, person.id, ANA_ACCOUNT)


def serve(fake_jira: FakeJira) -> None:
    """Serve two tickets En Deploy (Ana's and unassigned), one En curso and one Finalizado."""
    fake_jira.search_body = {
        "issues": [
            issue_json(KEY_ANA, status=EN_DEPLOY, status_category="indeterminate"),
            issue_json(
                KEY_UNASSIGNED, account_id=None, status=EN_DEPLOY, status_category="indeterminate"
            ),
            issue_json(
                KEY_BUSY, "acc-out", "Out", status="En curso", status_category="indeterminate"
            ),
            issue_json(KEY_DONE, "acc-out", "Out", status="Finalizado", status_category="done"),
        ]
    }


def action_url(issue_key: str, action: str, query: str = OPEN_QUERY) -> str:
    return f"/incidents/{issue_key}/{action}?{query}"


def row_cells(html: str, issue_key: str) -> list[str]:
    """Return the inner HTML of the cells of the row of ``issue_key``."""
    row = next(
        match
        for match in re.findall(r"<tr>(.*?)</tr>", html, re.DOTALL)
        if f'/{issue_key}"' in match
    )
    return re.findall(r"<td[^>]*>(.*?)</td>", row, re.DOTALL)


def actions_cell(html: str, issue_key: str) -> str:
    return row_cells(html, issue_key)[-1]


def action_links(html: str, issue_key: str) -> list[dict]:
    return [
        link
        for link in parse_elements(actions_cell(html, issue_key), "a")
        if link["attrs"].get("hx-get") and COMMENTS_SEGMENT not in link["attrs"]["hx-get"]
    ]


def get_dialog(
    client: TestClient,
    issue_key: str = KEY_UNASSIGNED,
    action: str = FINISH,
    *,
    filters: dict[str, str] = OPEN_FILTER,
    tab: str | None = UNASSIGNED_TAB,
    htmx: bool = False,
) -> httpx.Response:
    params = dict(filters)
    if tab is not None:
        params["incidents-tab"] = tab
    response = client.get(
        f"/incidents/{issue_key}/{action}", params=params, headers=HTMX if htmx else {}
    )
    assert JIRA_TOKEN not in response.text
    return response


def dialog_div(html: str) -> dict:
    found = [d for d in parse_elements(html, "div") if d["attrs"].get("id") == DIALOG_ID]
    assert len(found) == 1
    return found[0]


def dialog_html(html: str) -> str:
    match = re.search(rf'<div id="{DIALOG_ID}">(.*?)</div>\s*<section', html, re.DOTALL)
    assert match is not None
    return match.group(1)


def alerts(html: str) -> dict[str, list[str]]:
    found: dict[str, list[str]] = {}
    for match in re.finditer(r'<p class="c-alert c-alert--(\w+)" role="(\w+)">(.*?)</p>', html):
        found.setdefault(match.group(1), []).append(html_lib.unescape(match.group(3)))
    return found


def writes(fake_jira: FakeJira) -> int:
    return len(fake_jira.transition_requests)


def element_with(html: str, tag: str, **attrs: str) -> dict:
    found = [
        item
        for item in parse_elements(html, tag)
        if all(item["attrs"].get(name) == value for name, value in attrs.items())
    ]
    assert len(found) == 1, (tag, attrs)
    return found[0]


# --- the Acciones column --------------------------------------------------------------------


def test_a_ticket_in_deploy_has_a_finish_and_a_dismiss_link_with_the_htmx_attributes(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)
    html = new_jira_client().get(INCIDENTS_PATH).text

    links = action_links(html, KEY_ANA)
    assert len(links) == EXPECTED_LINKS
    finish, dismiss = links

    assert finish["attrs"] == {
        "class": "c-btn c-btn--success-soft c-btn--icon c-action-slot-1",
        "href": f"/incidents/OPS-1/finish?{OPEN_QUERY}",
        "hx-get": f"/incidents/OPS-1/finish?{OPEN_QUERY}",
        "hx-target": "#incident-dialog",
        "hx-select": "#incident-dialog",
        "hx-swap": "outerHTML",
        "hx-push-url": "false",
        "hx-include": HX_INCLUDE,
        "aria-label": "Finalizar OPS-1",
        "title": "Finalizar OPS-1",
    }
    assert dismiss["attrs"] == {
        "class": "c-btn c-btn--danger-soft c-btn--icon c-action-slot-2",
        "href": f"/incidents/OPS-1/dismiss?{OPEN_QUERY}",
        "hx-get": f"/incidents/OPS-1/dismiss?{OPEN_QUERY}",
        "hx-target": "#incident-dialog",
        "hx-select": "#incident-dialog",
        "hx-swap": "outerHTML",
        "hx-push-url": "false",
        "hx-include": HX_INCLUDE,
        "aria-label": "Desestimar OPS-1",
        "title": "Desestimar OPS-1",
    }


def test_the_links_are_icon_only_and_follow_the_selected_filter(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)
    html = new_jira_client().get(INCIDENTS_PATH, params=MONTH_FILTER).text

    cell = actions_cell(html, KEY_ANA)

    assert [
        re.sub(r"<[^>]+>", "", re.sub(r"<svg.*?</svg>", "", item, flags=re.DOTALL)).strip()
        for item in re.findall(r"<a .*?</a>", cell, re.DOTALL)
    ] == ["", "", ""]
    assert [svg["attrs"]["data-icon"] for svg in parse_elements(cell, "svg")] == [
        FINISH_ICON,
        DISMISS_ICON,
        COMMENTS_ICON,
    ]
    assert [link["attrs"]["href"] for link in action_links(html, KEY_ANA)] == [
        action_url(KEY_ANA, FINISH, MONTH_QUERY),
        action_url(KEY_ANA, DISMISS, MONTH_QUERY),
    ]


def test_a_ticket_in_progress_only_offers_dismiss(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)
    html = new_jira_client().get(INCIDENTS_PATH).text

    links = action_links(html, KEY_BUSY)

    assert [link["attrs"]["href"] for link in links] == [action_url(KEY_BUSY, DISMISS)]
    assert links[0]["attrs"]["class"].split()[-1] == "c-action-slot-2"


def test_a_finished_ticket_only_has_the_comments_link_and_no_empty_text(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)
    html = new_jira_client().get(INCIDENTS_PATH, params=MONTH_FILTER).text

    assert action_links(html, KEY_DONE) == []
    links = parse_elements(actions_cell(html, KEY_DONE), "a")
    assert [link["attrs"]["class"].split()[-1] for link in links] == ["c-action-slot-3"]
    assert EMPTY_CELL not in actions_cell(html, KEY_DONE)


def test_the_actions_cell_is_centered_and_does_not_wrap(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)
    html = new_jira_client().get(INCIDENTS_PATH).text

    row = next(r for r in re.findall(r"<tr>.*?</tr>", html, re.DOTALL) if '/OPS-1"' in r)
    cell = parse_elements(row, "td")[-1]

    assert cell["attrs"] == {"class": "c-nowrap c-cell-center"}


def test_the_last_heading_is_acciones_and_centered_and_the_table_has_nine_columns(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)
    html = new_jira_client().get(INCIDENTS_PATH).text

    first_table = html[html.index("<table") : html.index("</table>")]
    headings = parse_elements(first_table, "th")
    texts = re.findall(r"<th[^>]*>(.*?)</th>", first_table, re.DOTALL)

    assert len(headings) == BASE_COLUMNS
    assert texts[-1] == ACTIONS_HEADING
    assert has_class(headings[-1]["attrs"], "c-cell-center")
    assert headings[-1]["attrs"]["scope"] == "col"


def test_with_the_priority_column_the_table_has_ten_columns_and_acciones_stays_last(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)
    html = new_jira_client(priority_label=PRIORITY_LABEL).get(INCIDENTS_PATH).text

    first_table = html[html.index("<table") : html.index("</table>")]
    texts = re.findall(r"<th[^>]*>(.*?)</th>", first_table, re.DOTALL)

    assert len(texts) == PRIORITY_COLUMNS
    assert texts[-1] == ACTIONS_HEADING


def test_without_jira_there_is_no_table_and_no_action_link(new_jira_client: JiraClientFactory):
    html = new_jira_client(configured=False).get(INCIDENTS_PATH).text

    assert "/finish" not in html
    assert "/dismiss" not in html
    assert ACTIONS_HEADING not in html


def test_the_stories_screen_has_no_actions_column(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)

    html = new_jira_client(history_jql="project = HIS").get("/history").text

    assert ACTIONS_HEADING not in html
    assert "/finish" not in html
    assert "/dismiss" not in html


# --- the dialog -----------------------------------------------------------------------------


def test_the_dialog_container_is_empty_on_the_incidents_page_and_outside_the_results(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)
    html = new_jira_client().get(INCIDENTS_PATH).text

    div = dialog_div(html)

    assert div["parent"][1] == {"class": "c-card-stack"}
    assert f'<div id="{DIALOG_ID}"></div>' in html
    assert html.index(f'id="{DIALOG_ID}"') < html.index(f'id="{RESULTS_ID}"')


def test_finish_opens_a_non_modal_dialog_labelled_by_its_heading(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)

    response = get_dialog(new_jira_client())
    dialog = element_with(dialog_html(response.text), "dialog")
    heading = element_with(response.text, "h2", id=dialog["attrs"]["aria-labelledby"])

    assert response.status_code == OK_STATUS
    assert dialog["attrs"]["open"] is None
    assert dialog["attrs"]["class"] == "c-dialog"
    assert "aria-modal" not in dialog["attrs"]
    assert element_with(response.text, "dialog")["parent"][1] == {"id": DIALOG_ID}
    assert heading["attrs"]["id"] == "incident-dialog-heading"
    assert KEY_UNASSIGNED in dialog_html(response.text)
    assert "Summary of OPS-2" in dialog_html(response.text)


def test_the_finish_form_posts_with_the_htmx_attributes_and_the_hidden_filter(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)

    html = dialog_html(get_dialog(new_jira_client()).text)
    form = element_with(html, "form", method="post")
    hidden = [
        (item["attrs"]["name"], item["attrs"]["value"])
        for item in parse_elements(html, "input")
        if item["attrs"].get("type") == "hidden"
    ]

    assert form["attrs"] == {
        "method": "post",
        "action": "/incidents/OPS-2/finish",
        "hx-post": "/incidents/OPS-2/finish",
        "hx-target": "#incident-results",
        "hx-select": "#incident-results",
        "hx-select-oob": "#incident-dialog",
        "hx-swap": "outerHTML",
        "hx-push-url": "false",
        "hx-include": HX_INCLUDE,
        "hx-sync": HX_SYNC,
    }
    assert hidden == list(OPEN_FILTER.items())


def test_the_finish_observation_is_optional_limited_and_focused(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)

    html = dialog_html(get_dialog(new_jira_client()).text)
    textarea = element_with(html, "textarea", name="observation")

    assert textarea["attrs"]["maxlength"] == str(MAX_COMMENT_LENGTH)
    assert "autofocus" in textarea["attrs"]
    assert "required" not in textarea["attrs"]


def test_the_confirm_button_is_a_submit_of_the_form_with_the_primary_variant(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)

    html = dialog_html(get_dialog(new_jira_client()).text)
    buttons = parse_elements(html, "button")
    confirm = next(b for b in buttons if has_class(b["attrs"], "c-btn--primary"))

    assert confirm["attrs"] == {"type": "submit", "class": "c-btn c-btn--primary"}
    assert confirm["parent"][0] == "div"


def test_cancel_submits_an_empty_dialog_form_without_htmx_attributes(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)

    html = dialog_html(get_dialog(new_jira_client()).text)
    cancel_form = element_with(html, "form", id=CANCEL_FORM_ID)
    cancel_button = element_with(html, "button", form=CANCEL_FORM_ID)

    assert cancel_form["attrs"] == {"id": CANCEL_FORM_ID, "method": "dialog"}
    assert cancel_button["attrs"]["type"] == "submit"
    assert has_class(cancel_button["attrs"], "c-btn--secondary")
    assert re.search(rf"<form[^>]*{CANCEL_FORM_ID}[^>]*></form>", html)
    assert CANCEL_TEXT in html


def test_dismiss_requires_the_observation_and_confirms_with_the_danger_variant(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)

    html = dialog_html(get_dialog(new_jira_client(), KEY_BUSY, DISMISS).text)
    textarea = element_with(html, "textarea", name="observation")
    form = element_with(html, "form", method="post")
    buttons = parse_elements(html, "button")

    assert "required" in textarea["attrs"]
    assert form["attrs"]["action"] == "/incidents/OPS-3/dismiss"
    assert any(has_class(b["attrs"], "c-btn--danger") for b in buttons)


def test_the_dialog_keeps_the_marked_tab_of_the_page(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)

    html = get_dialog(new_jira_client()).text
    checked = [
        radio["attrs"]["value"]
        for radio in parse_elements(html, "input")
        if has_class(radio["attrs"], "c-tabs__radio") and "checked" in radio["attrs"]
    ]

    assert checked == [UNASSIGNED_TAB]


def test_the_refresh_element_keeps_its_attributes_with_the_dialog_open(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)

    html = get_dialog(new_jira_client()).text
    refresh = element_with(html, "div", id="incidents-refresh")

    assert refresh["attrs"]["hx-target"] == "#incident-results"
    assert refresh["attrs"]["hx-swap"] == "outerHTML"
    assert refresh["attrs"]["hx-sync"] == "closest .c-card-stack:drop"


@pytest.mark.parametrize("action", [FINISH, DISMISS])
def test_a_get_of_the_dialog_never_writes_to_jira(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None, action: str
):
    serve(fake_jira)

    response = get_dialog(new_jira_client(), KEY_ANA, action)

    assert response.status_code == OK_STATUS
    assert writes(fake_jira) == 0
    assert fake_jira.transition_list_requests == []
    assert fake_jira.label_requests == []


def test_the_dialog_page_also_opens_with_htmx(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)

    response = get_dialog(new_jira_client(), htmx=True)

    assert response.status_code == OK_STATUS
    assert "<dialog" in dialog_html(response.text)


# --- degraded GETs --------------------------------------------------------------------------


@pytest.mark.parametrize("action", [FINISH, DISMISS])
def test_without_jira_the_get_is_a_404_and_nothing_is_called(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, action: str
):
    response = get_dialog(new_jira_client(configured=False), KEY_ANA, action)

    assert response.status_code == NOT_FOUND_STATUS
    assert response.json() == {"detail": NOT_AVAILABLE_TEXT}
    assert fake_jira.requests == []


@pytest.mark.parametrize("action", [FINISH, DISMISS])
def test_an_invalid_key_is_a_400_and_nothing_is_called(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None, action: str
):
    response = get_dialog(new_jira_client(), "ops-1", action)

    assert response.status_code == BAD_REQUEST_STATUS
    assert response.json() == {"detail": INVALID_KEY_TEXT}
    assert fake_jira.requests == []


def test_invalid_dates_are_a_400_and_nothing_is_called(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    response = get_dialog(new_jira_client(), filters={"date_from": "2026-02-30"})

    assert response.status_code == BAD_REQUEST_STATUS
    assert response.json() == {"detail": INVALID_FILTER_TEXT}
    assert fake_jira.requests == []


def test_a_ticket_that_is_not_in_the_view_is_a_404_without_htmx(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)

    response = get_dialog(new_jira_client(), "OPS-99")

    assert response.status_code == NOT_FOUND_STATUS
    assert response.json() == {"detail": NOT_IN_VIEW_TEXT}
    assert writes(fake_jira) == 0


def test_a_ticket_that_is_not_in_the_view_with_htmx_shows_a_danger_alert_in_the_dialog(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)

    response = get_dialog(new_jira_client(), "OPS-99", htmx=True)
    html = dialog_html(response.text)

    assert response.status_code == OK_STATUS
    assert alerts(html) == {"danger": [NOT_IN_VIEW_TEXT]}
    assert parse_elements(html, "textarea") == []
    assert [f["attrs"].get("method") for f in parse_elements(html, "form")] == ["dialog"]
    assert writes(fake_jira) == 0


def test_finishing_a_ticket_not_in_deploy_is_a_409_without_htmx(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)

    response = get_dialog(new_jira_client(), KEY_BUSY, FINISH)

    assert response.status_code == CONFLICT_STATUS
    assert response.json() == {"detail": FINISH_NOT_ALLOWED_TEXT}
    assert writes(fake_jira) == 0


def test_finishing_a_ticket_not_in_deploy_with_htmx_shows_a_danger_alert_in_the_dialog(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)

    response = get_dialog(new_jira_client(), KEY_BUSY, FINISH, htmx=True)
    html = dialog_html(response.text)

    assert response.status_code == OK_STATUS
    assert alerts(html) == {"danger": [FINISH_NOT_ALLOWED_TEXT]}
    assert parse_elements(html, "textarea") == []


def test_dismissing_a_closed_ticket_is_a_409_without_htmx_and_an_alert_with_htmx(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)
    client = new_jira_client()

    plain = get_dialog(client, KEY_DONE, DISMISS, filters=MONTH_FILTER)
    htmx = get_dialog(client, KEY_DONE, DISMISS, filters=MONTH_FILTER, htmx=True)

    assert plain.status_code == CONFLICT_STATUS
    assert plain.json() == {"detail": DISMISS_NOT_ALLOWED_TEXT}
    assert htmx.status_code == OK_STATUS
    assert alerts(dialog_html(htmx.text)) == {"danger": [DISMISS_NOT_ALLOWED_TEXT]}


@pytest.mark.parametrize("htmx", [False, True])
def test_when_the_view_cannot_be_loaded_the_page_shows_the_error_without_a_dialog(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None, htmx: bool
):
    fake_jira.search_status = SERVICE_UNAVAILABLE
    fake_jira.search_body = {}

    response = get_dialog(new_jira_client(), htmx=htmx)

    assert response.status_code == OK_STATUS
    assert alerts(response.text) == {"danger": [JIRA_UNAVAILABLE_TEXT]}
    assert dialog_html(response.text).strip() == ""
    assert writes(fake_jira) == 0


def test_the_links_share_one_row_actions_container_inside_the_centered_cell(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, ana: None
):
    serve(fake_jira)
    html = new_jira_client().get(INCIDENTS_PATH).text

    cell = actions_cell(html, KEY_ANA)
    containers = parse_elements(cell, "div")
    links = parse_elements(cell, "a")

    assert [c["attrs"] for c in containers] == [{"class": "c-icon-actions"}]
    assert len(links) == EXPECTED_CELL_LINKS
    assert all(link["parent"][1] == {"class": "c-icon-actions"} for link in links)
