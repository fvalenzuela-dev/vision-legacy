"""E-mail summary download (``/stats/summary.html``): file, standalone body and Jira summary."""

import datetime as dt
import html
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from jira_fakes import ANA_ACCOUNT, ZOE_ACCOUNT, FakeJira, issue_json
from person_sql import set_account
from radar_equipo.domain import catalog
from radar_equipo.web import email_style

type JiraClientFactory = Callable[..., TestClient]

OK_STATUS = 200
BAD_REQUEST_STATUS = 400
METHOD_NOT_ALLOWED_STATUS = 405
SERVICE_UNAVAILABLE = 503
EMAIL_PATH = "/stats/summary.html"
FRIDAY = dt.datetime(2026, 11, 13, 15, 0)
LATER = FRIDAY + dt.timedelta(minutes=10)
NOV_20 = dt.datetime(2026, 11, 20, 15, 0)
HISTORY_JQL = "project = HIST"
TICKETS_RESOLVED = "(project = OPS) AND resolutiondate"
TICKETS_OPEN = "(project = OPS) AND statusCategory"
STORIES_RESOLVED = "(project = HIST) AND resolutiondate"
STORIES_OPEN = "(project = HIST) AND statusCategory"
RANGE_CLAUSE = "created >= "
INVALID_PERIOD_TEXT = "El período elegido no es válido."
NOT_CONFIGURED_TEXT = "Jira no está configurado."
UNAVAILABLE_TEXT = "Jira no respondió."
NO_DATA_TEXT = "Sin datos en el período."
STORIES_NOT_CONFIGURED_TEXT = "Defina JIRA_JQL_HISTORY para ver las historias."
TRUNCATED_TEXT = "Se alcanzó el tope de"
WEEK_PERIOD_TEXT = "Período: Semana actual (09/11/2026 al 15/11/2026)"
PENDING_NOTE = "2 en deploy · 1 en curso · 1 por hacer · 1 bloqueados · 1 otros"
SNAPSHOT_NOTE = "Pendientes: foto del momento de la consulta."
CARD_LABELS = [
    "Tickets resueltos",
    "Historias finalizadas",
    "Tickets desestimados",
    "Tickets pendientes",
]
DAY_HEADING = "Tickets resueltos por día"
PERSON_HEADING = "Tickets resueltos por persona"
FORBIDDEN_FRAGMENTS = (
    "<link",
    "<script",
    "<style",
    "class=",
    "hx-",
    "var(--",
    "<nav",
    "<form",
    "/theme",
)
ESCAPED_NAME = "&lt;b&gt;Ana &amp; Co&lt;/b&gt;"
TEMPLATE_PATH = (
    Path(__file__).resolve().parents[2] / "src/radar_equipo/web/email_templates/stats_summary.html"
)
TAILWIND_SCANNED_DIR = Path(__file__).resolve().parents[2] / "src/radar_equipo/web/templates"
STYLE_ATTRIBUTE_PATTERN = re.compile(r'style="([^"]*)"')
STYLE_SOURCE_PATTERN = re.compile(r'style="\{\{ email_style\.[A-Za-z_\[\]]+ \}\}"')
HEX_PATTERN = re.compile(r"#[0-9a-fA-F]{3,8}\b")
ROW_PATTERN = re.compile(r"<tr[^>]*>(.*?)</tr>", re.DOTALL)
CELL_PATTERN = re.compile(r"<t[hd][^>]*>(.*?)</t[hd]>", re.DOTALL)
TAG_PATTERN = re.compile(r"<[^>]+>")
H1_STYLE_PATTERN = re.compile(r'<h1 style="([^"]*)"')
H2_STYLE_PATTERN = re.compile(r'<h2 style="([^"]*)"')
WEEK_FILENAME = 'attachment; filename="resumen_2026-11-09_2026-11-15.html"'
MONTH_FILENAME = 'attachment; filename="resumen_2026-11-01_2026-11-30.html"'
SEARCHES_WITH_HISTORY = 4
SEARCHES_WITHOUT_HISTORY = 2


def resolved_on(day: int) -> str:
    """Return a Jira ``resolutiondate`` of a day of November 2026 in the Santiago offset."""
    return f"2026-11-{day:02d}T12:00:00.000-0300"


def body(*issues: dict[str, Any]) -> dict[str, Any]:
    """Return the body of a search reply with the given issues."""
    return {"issues": list(issues)}


def summary_replies(**overrides: dict[str, Any]) -> dict[str, Any]:
    """Return the replies of the four summary searches of the week of the 9th of November."""
    replies = {
        TICKETS_RESOLVED: body(
            issue_json("OPS-10", status="Done", status_category="done", resolved=resolved_on(9)),
            issue_json("OPS-11", status="Done", status_category="done", resolved=resolved_on(10)),
            issue_json(
                "OPS-12",
                ZOE_ACCOUNT,
                "Zoe",
                status="Done",
                status_category="done",
                resolved=resolved_on(13),
            ),
            issue_json(
                "OPS-13", status=" Desestimado ", status_category="done", resolved=resolved_on(11)
            ),
        ),
        TICKETS_OPEN: body(
            issue_json("OPS-20", status="En Deploy", status_category="new"),
            issue_json("OPS-21", status="Deploy", status_category="indeterminate"),
            issue_json("OPS-22", status="Bloqueado", status_category="indeterminate"),
            issue_json("OPS-23", status="Working", status_category="indeterminate"),
            issue_json("OPS-24", status="To do", status_category="new"),
            issue_json("OPS-25", status="Weird", status_category=""),
        ),
        STORIES_RESOLVED: body(
            issue_json("HIST-1", status="Done", status_category="done", resolved=resolved_on(12))
        ),
        STORIES_OPEN: body(),
    }
    replies.update(overrides)
    return replies


def get_email(client: TestClient, **params: str) -> httpx.Response:
    """Download the e-mail summary with the given query parameters."""
    return client.get(EMAIL_PATH, params=params)


def text_lines(markup: str) -> list[str]:
    """Return the visible text of a fragment, one entry per element, unescaped."""
    return [
        html.unescape(part.strip())
        for part in TAG_PATTERN.sub("\n", markup).split("\n")
        if part.strip()
    ]


def table_after(markup: str, heading: str) -> list[list[str]]:
    """Return the cells of the rows of the first table that follows ``heading``."""
    assert heading in markup, heading
    fragment = markup.split(heading, 1)[1].split("</table>", 1)[0]
    return [
        [TAG_PATTERN.sub("", cell).strip() for cell in CELL_PATTERN.findall(row)]
        for row in ROW_PATTERN.findall(fragment)
    ]


def known_styles() -> set[str]:
    """Return every style text that ``email_style`` offers."""
    names = (
        "BODY",
        "HEADING",
        "SECTION_HEADING",
        "TABLE",
        "TH",
        "TD",
        "CARD_LABEL",
        "CARD_VALUE",
        "NOTE",
    )
    return {getattr(email_style, name) for name in names} | set(email_style.ALERT_STYLES.values())


@pytest.fixture
def week_client(new_jira_client: JiraClientFactory, fake_jira: FakeJira) -> TestClient:
    """Client of the week of the 9th of November with all four Jira searches answered."""
    fake_jira.search_by_jql = summary_replies()
    return new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL)


def test_month_download_has_type_attachment_and_dates_in_the_name(
    new_jira_client: JiraClientFactory,
):
    response = get_email(new_jira_client(now=NOV_20), period="current_month")

    assert response.status_code == OK_STATUS
    assert response.headers.get("content-type") == "text/html; charset=utf-8"
    assert response.headers.get("content-disposition") == MONTH_FILENAME


def test_week_download_is_named_after_monday_and_sunday(week_client: TestClient):
    response = get_email(week_client, period="current_week")

    assert response.headers.get("content-disposition") == WEEK_FILENAME


def test_blank_period_is_the_current_month(new_jira_client: JiraClientFactory):
    response = get_email(new_jira_client(now=NOV_20), period="")

    assert response.status_code == OK_STATUS
    assert response.headers.get("content-disposition") == MONTH_FILENAME


@pytest.mark.parametrize("period", ["all", "otro"])
def test_a_period_that_is_not_offered_is_a_bad_request(
    new_jira_client: JiraClientFactory, period: str
):
    response = get_email(new_jira_client(now=NOV_20), period=period)

    assert response.status_code == BAD_REQUEST_STATUS
    assert INVALID_PERIOD_TEXT in response.text


def test_other_parameters_are_ignored(week_client: TestClient):
    plain = get_email(week_client, period="current_week")

    response = get_email(
        week_client,
        period="current_week",
        person_id="1",
        jira_filter="week",
        **{"from": "2020-01-01", "to": "2020-01-31"},
    )

    assert response.status_code == OK_STATUS
    assert response.headers.get("content-disposition") == WEEK_FILENAME
    assert plain.headers.get("content-disposition") == WEEK_FILENAME
    assert response.text == plain.text


def test_cold_load_makes_the_four_searches_of_the_page_and_no_range_search(
    week_client: TestClient, fake_jira: FakeJira
):
    get_email(week_client, period="current_week")

    assert len(fake_jira.jqls()) == SEARCHES_WITH_HISTORY
    assert not any(RANGE_CLAUSE in jql for jql in fake_jira.jqls())


def test_cold_load_without_history_makes_two_searches(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = summary_replies()

    get_email(new_jira_client(now=FRIDAY), period="current_week")

    assert len(fake_jira.jqls()) == SEARCHES_WITHOUT_HISTORY


def test_post_is_not_allowed(week_client: TestClient, app_url: str):
    response = week_client.post(EMAIL_PATH, headers={"Origin": app_url})

    assert response.status_code == METHOD_NOT_ALLOWED_STATUS


def test_a_foreign_host_is_rejected(week_client: TestClient):
    response = week_client.get(EMAIL_PATH, headers={"Host": "evil.example"})

    assert response.status_code == BAD_REQUEST_STATUS


def test_body_is_a_standalone_document(week_client: TestClient):
    text = get_email(week_client, period="current_week").text

    assert text.startswith("<!DOCTYPE html>")
    assert '<html lang="es">' in text
    assert '<meta charset="utf-8">' in text
    for fragment in FORBIDDEN_FRAGMENTS:
        assert fragment not in text, fragment


def test_every_style_attribute_is_a_constant_of_email_style(week_client: TestClient):
    text = get_email(week_client, period="current_week").text

    values = [html.unescape(value) for value in STYLE_ATTRIBUTE_PATTERN.findall(text)]

    assert values
    assert set(values) <= known_styles()


def test_template_source_has_no_hex_no_safe_and_only_email_style_in_style_attributes():
    assert TEMPLATE_PATH.is_file()
    source = TEMPLATE_PATH.read_text(encoding="utf-8")

    assert not HEX_PATTERN.findall(source)
    assert "|safe" not in source.replace(" ", "")
    assert source.count("style=") > 0
    assert len(STYLE_SOURCE_PATTERN.findall(source)) == source.count("style=")


def test_template_lives_outside_the_directory_tailwind_scans():
    assert TEMPLATE_PATH.is_file()

    assert TAILWIND_SCANNED_DIR not in TEMPLATE_PATH.parents


def test_title_and_period_line_name_the_dates(week_client: TestClient):
    text = get_email(week_client, period="current_week").text

    assert "<title>Resumen del equipo" in text
    assert "09/11/2026" in text
    assert "15/11/2026" in text


def test_cards_show_the_figures_and_notes_of_the_screen(week_client: TestClient):
    text = get_email(week_client, period="current_week").text

    lines = text_lines(text)
    assert CARD_LABELS[0] in lines
    start = lines.index(CARD_LABELS[0])
    assert lines[start : start + 10] == [
        "Tickets resueltos",
        "3",
        "Historias finalizadas",
        "1",
        "Tickets desestimados",
        "1",
        "Tickets pendientes",
        "6",
        PENDING_NOTE,
        SNAPSHOT_NOTE,
    ]


def test_title_uses_the_heading_style_and_every_section_the_smaller_section_style(
    week_client: TestClient,
):
    text = get_email(week_client, period="current_week").text

    assert H1_STYLE_PATTERN.findall(text) == [email_style.HEADING]
    section_styles = H2_STYLE_PATTERN.findall(text)
    assert len(section_styles) >= 3
    assert set(section_styles) == {email_style.SECTION_HEADING}


def test_resolved_by_day_lists_the_working_days(week_client: TestClient):
    text = get_email(week_client, period="current_week").text

    assert table_after(text, DAY_HEADING) == [
        ["Día", "Tickets resueltos"],
        ["lun 09/11", "1"],
        ["mar 10/11", "1"],
        ["mié 11/11", "0"],
        ["jue 12/11", "0"],
        ["vie 13/11", "1"],
    ]


def test_resolved_by_day_of_a_year_is_a_row_per_week(week_client: TestClient):
    text = get_email(week_client, period="current_year").text

    rows = table_after(text, DAY_HEADING)
    assert rows
    assert rows[0] == ["Semana", "Tickets resueltos"]
    assert rows[-1] == ["Semana del 09/11", "3"]


def test_resolved_by_person_uses_catalog_names_most_first(
    week_client: TestClient, session: Session
):
    ana = catalog.create_person(session, "Ana Pérez")
    set_account(session, ana.id, ANA_ACCOUNT)

    text = get_email(week_client, period="current_week").text

    assert table_after(text, PERSON_HEADING) == [
        ["Persona", "Tickets resueltos"],
        ["Ana Pérez", "2"],
        ["Zoe", "1"],
    ]


def test_resolved_by_person_without_rows_says_there_is_no_data(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = summary_replies(**{TICKETS_RESOLVED: body()})

    text = get_email(
        new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL), period="current_week"
    ).text

    assert PERSON_HEADING in text
    assert NO_DATA_TEXT in text.split(PERSON_HEADING, 1)[1]


def test_without_jira_only_the_not_configured_text_shows(new_jira_client: JiraClientFactory):
    response = get_email(new_jira_client(configured=False, now=FRIDAY), period="current_week")

    lines = text_lines(response.text)
    assert response.status_code == OK_STATUS
    assert NOT_CONFIGURED_TEXT in lines
    assert not set(CARD_LABELS) & set(lines)
    assert DAY_HEADING not in response.text
    assert PERSON_HEADING not in response.text


def test_jira_down_shows_the_danger_alert_and_empty_ticket_cards(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_status = SERVICE_UNAVAILABLE
    fake_jira.search_body = {}

    text = get_email(
        new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL), period="current_week"
    ).text

    assert UNAVAILABLE_TEXT in text
    assert f'style="{email_style.ALERT_STYLES["danger"]}"' in text
    lines = text_lines(text)
    assert CARD_LABELS[0] in lines
    start = lines.index(CARD_LABELS[0])
    assert lines[start : start + 8] == [
        "Tickets resueltos",
        "—",
        "Historias finalizadas",
        "—",
        "Tickets desestimados",
        "—",
        "Tickets pendientes",
        "—",
    ]


def test_stale_snapshot_shows_one_warning_alert(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = summary_replies()
    get_email(new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL), period="current_week")
    fake_jira.search_status = SERVICE_UNAVAILABLE
    fake_jira.search_by_jql = {}
    fake_jira.search_body = {}

    text = get_email(
        new_jira_client(now=LATER, history_jql=HISTORY_JQL), period="current_week"
    ).text

    warning = f'style="{email_style.ALERT_STYLES["warning"]}"'
    assert text.count(warning) == 1
    assert "Datos del" in text
    assert f'style="{email_style.ALERT_STYLES["danger"]}"' not in text


def test_person_names_from_jira_are_escaped(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = summary_replies(
        **{
            TICKETS_RESOLVED: body(
                issue_json(
                    "OPS-10",
                    "acc-evil",
                    "<b>Ana & Co</b>",
                    status="Done",
                    status_category="done",
                    resolved=resolved_on(9),
                )
            )
        }
    )

    text = get_email(
        new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL), period="current_week"
    ).text

    assert ESCAPED_NAME in text
    assert "<b>Ana" not in text


def test_truncated_snapshot_shows_a_warning_alert(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = summary_replies(
        **{TICKETS_OPEN: {**body(issue_json("OPS-20")), "nextPageToken": "same"}}
    )

    text = get_email(
        new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL), period="current_week"
    ).text

    warning = f'style="{email_style.ALERT_STYLES["warning"]}"'
    assert text.count(warning) == 1
    assert TRUNCATED_TEXT in text


def test_without_history_jql_the_stories_card_has_the_notice_and_no_figure(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = summary_replies()

    text = get_email(new_jira_client(now=FRIDAY), period="current_week").text

    lines = text_lines(text)
    start = lines.index(CARD_LABELS[1])
    assert lines[start : start + 3] == [
        "Historias finalizadas",
        STORIES_NOT_CONFIGURED_TEXT,
        "Tickets desestimados",
    ]


def test_period_line_shows_the_label_of_the_period_and_the_dates(week_client: TestClient):
    text = get_email(week_client, period="current_week").text

    assert WEEK_PERIOD_TEXT in text_lines(text)
