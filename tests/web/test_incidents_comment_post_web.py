"""Incidents screen: the POST route that adds a comment, with mentions, from the dialog."""

import html as html_lib
import json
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
from radar_equipo.jira.comment_text import MAX_COMMENT_LENGTH
from radar_equipo.jira.incidents import IncidentService
from radar_equipo.jira.ticket_comments import CommentErrorKind, CommentOutcome
from radar_equipo.web import ui_messages

type JiraClientFactory = Callable[..., TestClient]

OK_STATUS = 200
SEE_OTHER_STATUS = 303
BAD_REQUEST_STATUS = 400
FORBIDDEN_STATUS = 403
NOT_FOUND_STATUS = 404
SERVICE_UNAVAILABLE = 503
APP_URL = "http://127.0.0.1:8000"
FOREIGN_ORIGIN = "http://evil.example"
HTMX = {"HX-Request": "true"}
OPEN_FILTER = {"date_from": "2026-11-16", "date_to": "2026-11-22"}
OPEN_QUERY = "date_from=2026-11-16&date_to=2026-11-22"
UNASSIGNED_TAB = "unassigned"
KEY_ANA = "OPS-1"
KEY_UNASSIGNED = "OPS-2"
ANA_ACCOUNT = "acc-ana"
LUIS_ACCOUNT = "acc-luis"
NEW_AUTHOR = "Cuenta Token"
DIALOG_ID = "incident-dialog"
COMMENT_TEXT = "Hola *equipo*\nsegunda línea"
ADDED_TEXT = "Se agregó el comentario a OPS-1."
NOT_AVAILABLE_TEXT = "Los comentarios de tickets no están disponibles con esta configuración."
NOT_IN_VIEW_TEXT = "El ticket ya no está disponible en esta vista."
INVALID_KEY_TEXT = "La clave del ticket no es válida."
INVALID_FILTER_TEXT = ui_messages.INVALID_DATE_RANGE_ERROR
EMPTY_TEXT = "El comentario no puede estar vacío."
TOO_LONG_TEXT = "El comentario puede tener hasta 2000 caracteres."
CONTROL_TEXT = "El comentario contiene caracteres no permitidos."
INVALID_MENTION_TEXT = "La persona elegida para mencionar no es válida."
NO_MENTIONABLE_TEXT = "No hay personas activas con cuenta de Jira para mencionar."
CACHE_STALE_TEXT = "Jira guardó el cambio, pero esta tabla lo mostrará cuando venza la caché."
FORBIDDEN_TEXT = (
    "El usuario de Jira no tiene permiso para comentar este ticket. No se guardó el comentario."
)
UNKNOWN_TEXT = (
    "Jira no respondió al guardar el comentario; puede haberse guardado. "
    "Revise el ticket antes de reintentar."
)
REJECTED_TEXT = "Jira rechazó el cambio: Body is too long No se guardó el comentario."
REJECTED_UNKNOWN_TEXT = "Jira rechazó el cambio sin dar detalles. No se guardó el comentario."
JIRA_UNAVAILABLE_TEXT = "Jira no respondió."
SCRIPT_PAYLOAD = "<script>alert(1)</script>"
TWO_MENTIONS = 2
REPORTER_ACCOUNT = "acc-vicente"
REPORTER_MARKER = "reporter"
REPORTER = {
    "accountId": REPORTER_ACCOUNT,
    "displayName": "Vicente Rojas",
    "accountType": "atlassian",
}


@pytest.fixture
def people(session: Session) -> dict[str, int]:
    """Ana and Luis, active with a Jira account, and Zoe, inactive with one."""
    ids = {}
    for name, account in (
        ("Ana Gómez", ANA_ACCOUNT),
        ("Luis Pérez", LUIS_ACCOUNT),
        ("Zoe Rojas", "acc-zoe"),
    ):
        person = catalog.create_person(session, name)
        set_account(session, person.id, account)
        ids[name] = person.id
    catalog.deactivate_person(session, ids["Zoe Rojas"])
    return ids


def serve(fake_jira: FakeJira, comments: list[dict] | None = None) -> None:
    """Serve two tickets (Ana's and unassigned); a POST answers with a comment of the token."""
    fake_jira.search_body = {
        "issues": [
            issue_json(KEY_ANA, status="En Deploy", status_category="indeterminate"),
            issue_json(KEY_UNASSIGNED, account_id=None),
        ]
    }
    items = comments or []
    fake_jira.comments_body = {"comments": items, "total": len(items)}
    fake_jira.comment_post_body = comment_json(
        "9", COMMENT_TEXT, account_id="acc-me", name=NEW_AUTHOR
    )


def post_comment(
    client: TestClient,
    issue_key: str = KEY_ANA,
    *,
    comment: str | None = COMMENT_TEXT,
    mentions: list[str] | None = None,
    filters: dict[str, str] = OPEN_FILTER,
    tab: str | None = UNASSIGNED_TAB,
    htmx: bool = True,
    origin: str | None = APP_URL,
) -> httpx.Response:
    data: dict[str, str | list[str]] = dict(filters)
    if comment is not None:
        data["comment"] = comment
    if mentions is not None:
        data["mention"] = mentions
    if tab is not None:
        data["incidents-tab"] = tab
    headers = {**(HTMX if htmx else {}), **({} if origin is None else {"Origin": origin})}
    response = client.post(
        f"/incidents/{issue_key}/comments", data=data, headers=headers, follow_redirects=False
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


def textarea_value(html: str) -> str:
    match = re.search(r"<textarea[^>]*>(.*?)</textarea>", dialog_html(html), re.DOTALL)
    assert match is not None
    return html_lib.unescape(match.group(1))


def mention_boxes(html: str) -> list[dict]:
    return [
        box
        for box in parse_elements(dialog_html(html), "input")
        if box["attrs"].get("name") == "mention"
    ]


def comment_items(html: str) -> list[str]:
    return re.findall(r"<li[^>]*>(.*?)</li>", dialog_html(html), re.DOTALL)


def posted_body(fake_jira: FakeJira) -> dict:
    assert len(fake_jira.comment_requests) == 1
    return json.loads(fake_jira.comment_requests[0].content)


def nothing_sent(fake_jira: FakeJira) -> bool:
    return not (fake_jira.requests or fake_jira.myself_requests or fake_jira.comment_requests)


# --- validations -----------------------------------------------------------------------------


def test_without_jira_the_route_is_a_404_and_nothing_is_called(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    response = post_comment(new_jira_client(configured=False))

    assert response.status_code == NOT_FOUND_STATUS
    assert response.json() == {"detail": NOT_AVAILABLE_TEXT}
    assert nothing_sent(fake_jira)


@pytest.mark.parametrize("origin", [FOREIGN_ORIGIN, None])
def test_a_foreign_or_missing_origin_is_a_403_and_nothing_is_written(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, people: dict, origin: str | None
):
    serve(fake_jira)

    response = post_comment(new_jira_client(), origin=origin)

    assert response.status_code == FORBIDDEN_STATUS
    assert nothing_sent(fake_jira)


def test_the_get_of_the_same_route_still_opens_the_dialog_without_writing(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, people: dict
):
    serve(fake_jira)

    response = new_jira_client().get(f"/incidents/{KEY_ANA}/comments", params=OPEN_FILTER)

    assert response.status_code == OK_STATUS
    assert "<dialog" in response.text
    assert fake_jira.comment_requests == []


def test_an_invalid_key_is_a_400_and_nothing_is_called(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, people: dict
):
    response = post_comment(new_jira_client(), "ops-1")

    assert response.status_code == BAD_REQUEST_STATUS
    assert response.json() == {"detail": INVALID_KEY_TEXT}
    assert nothing_sent(fake_jira)


def test_invalid_dates_are_a_400_and_nothing_is_called(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, people: dict
):
    response = post_comment(new_jira_client(), filters={"date_from": "2026-02-30"})

    assert response.status_code == BAD_REQUEST_STATUS
    assert response.json() == {"detail": INVALID_FILTER_TEXT}
    assert nothing_sent(fake_jira)


@pytest.mark.parametrize(
    ("comment", "expected"),
    [
        (None, EMPTY_TEXT),
        ("", EMPTY_TEXT),
        ("  \n\t ", EMPTY_TEXT),
        ("x" * (MAX_COMMENT_LENGTH + 1), TOO_LONG_TEXT),
        ("hola\x00chao", CONTROL_TEXT),
    ],
)
def test_an_invalid_comment_is_a_400_and_nothing_is_called(
    new_jira_client: JiraClientFactory,
    fake_jira: FakeJira,
    people: dict,
    comment: str | None,
    expected: str,
):
    serve(fake_jira)

    response = post_comment(new_jira_client(), comment=comment)

    assert response.status_code == BAD_REQUEST_STATUS
    assert response.json() == {"detail": expected}
    assert nothing_sent(fake_jira)


def test_a_comment_of_the_maximum_length_is_accepted(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, people: dict
):
    serve(fake_jira)

    response = post_comment(new_jira_client(), comment="x" * MAX_COMMENT_LENGTH)

    assert response.status_code == OK_STATUS
    assert len(fake_jira.comment_requests) == 1


@pytest.mark.parametrize("raw", ["99", "abc", "-1", ""])
def test_an_unknown_mention_is_a_400_and_nothing_is_called(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, people: dict, raw: str
):
    serve(fake_jira)

    response = post_comment(new_jira_client(), mentions=[raw])

    assert response.status_code == BAD_REQUEST_STATUS
    assert response.json() == {"detail": INVALID_MENTION_TEXT}
    assert nothing_sent(fake_jira)


def test_the_mention_of_an_inactive_person_is_a_400_and_nothing_is_called(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, people: dict
):
    serve(fake_jira)

    response = post_comment(new_jira_client(), mentions=[str(people["Zoe Rojas"])])

    assert response.status_code == BAD_REQUEST_STATUS
    assert nothing_sent(fake_jira)


def test_a_ticket_outside_the_view_is_a_404_without_htmx_and_is_never_written(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, people: dict
):
    serve(fake_jira)

    response = post_comment(new_jira_client(), "OPS-99", htmx=False)

    assert response.status_code == NOT_FOUND_STATUS
    assert response.json() == {"detail": NOT_IN_VIEW_TEXT}
    assert fake_jira.comment_requests == []


def test_a_ticket_outside_the_view_with_htmx_shows_the_alert_and_no_form(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, people: dict
):
    serve(fake_jira)

    response = post_comment(new_jira_client(), "OPS-99")
    assert response.status_code == OK_STATUS
    html = dialog_html(response.text)

    assert response.status_code == OK_STATUS
    assert alerts(html) == {"danger": [NOT_IN_VIEW_TEXT]}
    assert [f["attrs"].get("method") for f in parse_elements(html, "form")] == ["dialog"]
    assert "Cerrar" in html
    assert fake_jira.comment_requests == []


# --- the reporter -----------------------------------------------------------------------------


def serve_reporter(fake_jira: FakeJira, reporter: dict | None) -> None:
    serve(fake_jira)
    fake_jira.search_body = {
        "issues": [issue_json(KEY_ANA, reporter=reporter), issue_json(KEY_UNASSIGNED)]
    }


def test_the_reporter_marker_mentions_the_reporter_read_by_the_server(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, people: dict
):
    serve_reporter(fake_jira, REPORTER)

    response = post_comment(new_jira_client(), mentions=[REPORTER_MARKER])
    nodes = posted_body(fake_jira)["body"]["content"][0]["content"]

    assert response.status_code == OK_STATUS
    assert alerts(dialog_html(response.text)) == {"success": [ADDED_TEXT]}
    assert [n["attrs"] for n in nodes if n["type"] == "mention"] == [
        {"id": REPORTER_ACCOUNT, "text": "@Vicente Rojas"}
    ]
    assert REPORTER_ACCOUNT not in response.text


@pytest.mark.parametrize(
    "reporter",
    [pytest.param(None, id="none"), pytest.param({**REPORTER, "accountType": "app"}, id="app")],
)
def test_the_marker_for_a_ticket_without_a_mentionable_reporter_is_a_400_and_writes_nothing(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, people: dict, reporter: dict | None
):
    serve_reporter(fake_jira, reporter)

    response = post_comment(new_jira_client(), mentions=[REPORTER_MARKER])

    assert response.status_code == BAD_REQUEST_STATUS
    assert response.json() == {"detail": INVALID_MENTION_TEXT}
    assert fake_jira.comment_requests == []


def test_a_marker_that_is_not_exact_is_a_400_and_nothing_is_called(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, people: dict
):
    serve_reporter(fake_jira, REPORTER)

    response = post_comment(new_jira_client(), mentions=["REPORTER"])

    assert response.status_code == BAD_REQUEST_STATUS
    assert nothing_sent(fake_jira)


def test_a_failed_write_keeps_the_text_and_the_reporter_checked(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, people: dict
):
    serve_reporter(fake_jira, REPORTER)
    fake_jira.comment_post_status = FORBIDDEN_STATUS
    fake_jira.comment_post_body = {}

    response = post_comment(new_jira_client(), mentions=[REPORTER_MARKER])

    assert response.status_code == OK_STATUS
    assert alerts(dialog_html(response.text)) == {"danger": [FORBIDDEN_TEXT]}
    assert textarea_value(response.text) == COMMENT_TEXT
    assert [
        b["attrs"]["value"] for b in mention_boxes(response.text) if "checked" in b["attrs"]
    ] == [REPORTER_MARKER]
    assert REPORTER_ACCOUNT not in response.text


def test_a_failed_view_keeps_the_text_and_the_people_but_offers_no_reporter(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, people: dict
):
    fake_jira.search_status = SERVICE_UNAVAILABLE
    fake_jira.search_body = {}
    chosen = str(people["Luis Pérez"])

    response = post_comment(new_jira_client(), mentions=[chosen])

    assert alerts(dialog_html(response.text)) == {"danger": [JIRA_UNAVAILABLE_TEXT]}
    assert textarea_value(response.text) == COMMENT_TEXT
    values = [b["attrs"]["value"] for b in mention_boxes(response.text)]
    assert REPORTER_MARKER not in values
    assert [
        b["attrs"]["value"] for b in mention_boxes(response.text) if "checked" in b["attrs"]
    ] == [chosen]


def test_the_marker_without_origin_is_a_403_and_nothing_is_written(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, people: dict
):
    serve_reporter(fake_jira, REPORTER)

    response = post_comment(new_jira_client(), mentions=[REPORTER_MARKER], origin=None)

    assert response.status_code == FORBIDDEN_STATUS
    assert nothing_sent(fake_jira)


# --- success ----------------------------------------------------------------------------------


def test_a_success_with_htmx_posts_the_mentions_and_keeps_the_dialog_open_with_the_new_list(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, people: dict
):
    serve(fake_jira, [comment_json("9", COMMENT_TEXT, name=NEW_AUTHOR)])

    response = post_comment(
        new_jira_client(), mentions=[str(people["Luis Pérez"]), str(people["Ana Gómez"])]
    )
    assert response.status_code == OK_STATUS
    html = dialog_html(response.text)
    nodes = posted_body(fake_jira)["body"]["content"][0]["content"]
    mentions = [node["attrs"] for node in nodes if node["type"] == "mention"]

    assert response.status_code == OK_STATUS
    assert mentions == [
        {"id": LUIS_ACCOUNT, "text": "@Luis Pérez"},
        {"id": ANA_ACCOUNT, "text": "@Ana Gómez"},
    ]
    assert "<dialog open" in html
    assert alerts(html) == {"success": [ADDED_TEXT]}
    assert len(comment_items(response.text)) == 1
    assert NEW_AUTHOR in comment_items(response.text)[0]
    assert len(fake_jira.comment_list_requests) == 1
    assert textarea_value(response.text) == ""
    assert [box for box in mention_boxes(response.text) if "checked" in box["attrs"]] == []


def test_a_success_refreshes_the_results_with_the_new_author_in_the_comment_column(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, people: dict
):
    serve(fake_jira)

    response = post_comment(new_jira_client())
    html = response.text
    results = html[html.find('id="incident-results"') :]

    assert response.status_code == OK_STATUS
    assert html.index(f'id="{DIALOG_ID}"') < html.index('id="incident-results"')
    assert NEW_AUTHOR in results
    assert NEW_AUTHOR not in dialog_html(html)


def test_the_form_without_mentions_posts_only_the_text(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, people: dict
):
    serve(fake_jira)

    response = post_comment(new_jira_client())
    nodes = posted_body(fake_jira)["body"]["content"]

    assert response.status_code == OK_STATUS
    assert [node["content"][0]["text"] for node in nodes] == ["Hola *equipo*", "segunda línea"]


@pytest.mark.parametrize(
    ("tab", "expected_query"),
    [
        (UNASSIGNED_TAB, f"{OPEN_QUERY}&incidents-tab=unassigned"),
        ("person-999", OPEN_QUERY),
        (None, OPEN_QUERY),
    ],
)
def test_without_htmx_a_success_redirects_to_the_comments_dialog_of_the_ticket(
    new_jira_client: JiraClientFactory,
    fake_jira: FakeJira,
    people: dict,
    tab: str | None,
    expected_query: str,
):
    serve(fake_jira)

    response = post_comment(new_jira_client(), htmx=False, tab=tab)

    assert response.status_code == SEE_OTHER_STATUS
    assert response.headers["location"] == f"/incidents/{KEY_ANA}/comments?{expected_query}"
    assert len(fake_jira.comment_requests) == 1


@pytest.mark.parametrize("htmx", [True, False])
def test_a_success_whose_cache_was_not_patched_draws_the_page_with_a_warning(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, people: dict, htmx: bool
):
    serve(fake_jira, [comment_json("9", COMMENT_TEXT)])
    fake_jira.comment_post_body = None

    response = post_comment(new_jira_client(), htmx=htmx)

    assert response.status_code == OK_STATUS
    assert alerts(dialog_html(response.text)) == {
        "success": [ADDED_TEXT],
        "warning": [CACHE_STALE_TEXT],
    }
    assert "<dialog open" in dialog_html(response.text)


# --- failures ---------------------------------------------------------------------------------


def test_a_forbidden_write_keeps_the_text_and_the_mentions_and_draws_no_list(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, people: dict
):
    serve(fake_jira, [comment_json("1", "viejo")])
    fake_jira.comment_post_status = FORBIDDEN_STATUS
    fake_jira.comment_post_body = {}
    chosen = str(people["Luis Pérez"])

    response = post_comment(new_jira_client(), mentions=[chosen])
    assert response.status_code == OK_STATUS
    html = dialog_html(response.text)

    assert response.status_code == OK_STATUS
    assert alerts(html) == {"danger": [FORBIDDEN_TEXT]}
    assert textarea_value(response.text) == COMMENT_TEXT
    assert [
        b["attrs"]["value"] for b in mention_boxes(response.text) if "checked" in b["attrs"]
    ] == [chosen]
    assert parse_elements(html, "ol") == []
    assert fake_jira.comment_list_requests == []
    assert len(fake_jira.comment_requests) == 1


def test_an_unknown_result_says_the_comment_may_have_been_saved_and_posts_once(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, people: dict
):
    serve(fake_jira)
    fake_jira.comment_post_status = SERVICE_UNAVAILABLE
    fake_jira.comment_post_body = {}

    response = post_comment(new_jira_client())

    assert response.status_code == OK_STATUS
    assert alerts(dialog_html(response.text)) == {"danger": [UNKNOWN_TEXT]}
    assert "No se guardó" not in response.text
    assert len(fake_jira.comment_requests) == 1
    assert textarea_value(response.text) == COMMENT_TEXT


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ({"errorMessages": ["Body is too long"]}, REJECTED_TEXT),
        ({}, REJECTED_UNKNOWN_TEXT),
    ],
)
def test_a_rejection_shows_the_details_of_jira_or_a_generic_text(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, people: dict, body: dict, expected: str
):
    serve(fake_jira)
    fake_jira.comment_post_status = BAD_REQUEST_STATUS
    fake_jira.comment_post_body = body

    response = post_comment(new_jira_client())

    assert response.status_code == OK_STATUS
    assert alerts(dialog_html(response.text)) == {"danger": [expected]}


def test_the_kept_text_is_escaped(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, people: dict
):
    serve(fake_jira)
    fake_jira.comment_post_status = FORBIDDEN_STATUS
    fake_jira.comment_post_body = {}

    response = post_comment(new_jira_client(), comment=SCRIPT_PAYLOAD)
    assert response.status_code == OK_STATUS
    html = dialog_html(response.text)

    assert response.status_code == OK_STATUS
    assert html_lib.escape(SCRIPT_PAYLOAD) in html
    assert "<script" not in html


def test_a_failed_view_shows_its_error_in_the_dialog_and_keeps_the_text(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, people: dict
):
    fake_jira.search_status = SERVICE_UNAVAILABLE
    fake_jira.search_body = {}

    response = post_comment(new_jira_client())

    assert response.status_code == OK_STATUS
    assert alerts(dialog_html(response.text)) == {"danger": [JIRA_UNAVAILABLE_TEXT]}
    assert textarea_value(response.text) == COMMENT_TEXT
    assert fake_jira.comment_requests == []


# --- the form ---------------------------------------------------------------------------------


def get_dialog(client: TestClient) -> str:
    response = client.get(f"/incidents/{KEY_ANA}/comments", params=OPEN_FILTER)
    assert response.status_code == OK_STATUS
    return response.text


def test_the_form_offers_one_checkbox_per_mentionable_person_with_the_id_as_value(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, people: dict
):
    serve(fake_jira)

    html = get_dialog(new_jira_client())
    labels = [
        re.sub(r"<[^>]+>", "", label).strip()
        for label in re.findall(r'<label class="c-chip">.*?</label>', dialog_html(html), re.DOTALL)
    ]

    assert [box["attrs"]["value"] for box in mention_boxes(html)] == [
        str(people["Ana Gómez"]),
        str(people["Luis Pérez"]),
    ]
    assert labels == ["Ana Gómez", "Luis Pérez"]
    assert NO_MENTIONABLE_TEXT not in html
    assert ANA_ACCOUNT not in html
    assert LUIS_ACCOUNT not in html


def test_without_mentionable_people_the_fieldset_says_so(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    serve(fake_jira)

    html = get_dialog(new_jira_client())

    assert NO_MENTIONABLE_TEXT in dialog_html(html)
    assert mention_boxes(html) == []


def test_the_form_posts_to_the_comments_route_with_the_htmx_wiring(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, people: dict
):
    serve(fake_jira)

    html = dialog_html(get_dialog(new_jira_client()))
    forms = [f for f in parse_elements(html, "form") if f["attrs"].get("method") == "post"]
    assert len(forms) == 1
    form = forms[0]
    textarea = parse_elements(html, "textarea")[0]
    hidden = [
        i["attrs"] for i in parse_elements(html, "input") if i["attrs"].get("type") == "hidden"
    ]

    assert form["attrs"]["action"] == f"/incidents/{KEY_ANA}/comments"
    assert form["attrs"]["hx-post"] == f"/incidents/{KEY_ANA}/comments"
    assert form["attrs"]["hx-target"] == "#incident-dialog"
    assert form["attrs"]["hx-select"] == "#incident-dialog"
    assert form["attrs"]["hx-select-oob"] == "#incident-results"
    assert form["attrs"]["hx-swap"] == "outerHTML"
    assert form["attrs"]["hx-push-url"] == "false"
    assert form["attrs"]["hx-include"] == "#incident-results input[name='incidents-tab']:checked"
    assert form["attrs"]["hx-sync"] == "closest .c-card-stack:replace"
    for name, value in OPEN_FILTER.items():
        assert {"name": name, "type": "hidden", "value": value} in hidden
    assert "filter" not in [item["name"] for item in hidden]
    assert textarea["attrs"]["name"] == "comment"
    assert "required" in textarea["attrs"]
    assert textarea["attrs"]["maxlength"] == str(MAX_COMMENT_LENGTH)
    assert "autofocus" in textarea["attrs"]
    assert has_class(parse_elements(html, "button")[0]["attrs"], "c-btn--primary")
    assert "Comentar" in html


def test_a_ticket_outside_the_view_on_get_still_shows_no_form(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, people: dict
):
    serve(fake_jira)

    response = new_jira_client().get("/incidents/OPS-99/comments", params=OPEN_FILTER, headers=HTMX)

    assert parse_elements(dialog_html(response.text), "textarea") == []


def test_a_service_that_reports_no_configuration_is_a_404(
    new_jira_client: JiraClientFactory,
    fake_jira: FakeJira,
    people: dict,
    monkeypatch: pytest.MonkeyPatch,
):
    serve(fake_jira)
    monkeypatch.setattr(
        IncidentService,
        "add_ticket_comment",
        lambda *_args: CommentOutcome(error_kind=CommentErrorKind.NOT_CONFIGURED),
    )

    response = post_comment(new_jira_client())

    assert response.status_code == NOT_FOUND_STATUS
    assert response.json() == {"detail": NOT_AVAILABLE_TEXT}
