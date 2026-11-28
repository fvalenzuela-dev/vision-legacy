"""E-mail summary download (``/stats/summary.html``): file, standalone body and Jira summary."""

import datetime as dt
import html
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any, NamedTuple

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from email_styles import discover_styles
from jira_fakes import ANA_ACCOUNT, JIRA_URL, ZOE_ACCOUNT, FakeJira, issue_json
from person_sql import set_account
from radar_equipo.domain import catalog, records
from radar_equipo.web import email_style, email_view, ui_messages
from radar_equipo.web.stats_jira_view import CountRow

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
STORY_CARD_LABELS = ["Finalizados", "En QA", "En Desarrollo", "Pendientes", "Bloqueados"]
STORY_PENDING_NOTE = "Por hacer y sin persona asignada."
STORIES_SUMMARY_HEADING = "Resumen de Historias"
IN_PROGRESS_HEADING = "Historias en curso"
FINISHED_STORIES_HEADING = ui_messages.STORIES_FINISHED_CARD_TITLE
UNPLANNED_HEADING = "Incidencias no planeadas"
WARROOM_HEADING = "Warroom"
MEETING_HEADING = "Reunión"
UNOFFICIAL_HEADING = "Tarea no oficial"
EMPTY_CELL_TEXT = "—"
CARD_PATTERN = re.compile(
    r'<table[^>]*style="([^"]*)"[^>]*>\s*<tr>\s*<td[^>]*height="118"[^>]*style="([^"]*)"[^>]*>(.*?)</td>',
    re.DOTALL,
)
DIV_PATTERN = re.compile(r'<div style="([^"]*)">(.*?)</div>', re.DOTALL)
JIRA_SUMMARY_HEADING = "Resumen de Jira"
SUCCESS_TONE = "success"
JIRA_TONES = ["primary", "success", "neutral", "warning"]
STORY_TONES = ["success", "qa", "development", "warning", "blocked"]
CARD_ROWS = 2
WEEK_COUNTS = [
    ("lun 09/11", 2),
    ("mar 10/11", 1),
    ("mié 11/11", 0),
    ("jue 12/11", 0),
    ("vie 13/11", 1),
]
BAR_HALF_WIDTH = 150
BAR_THIRD_WIDTH = 100
WORKING_DAYS = 5
WIDTH_ATTRIBUTE_PATTERN = re.compile(r"\d+%?")
CARD_HEIGHT_ATTRIBUTE = 'height="118"'
CARD_FIGURE_FRAGMENT = "font-size: 30px"
STATS_CARDS_MACRO = "macro stat_cards"
END_MACRO = "endmacro"
PROGRESS_NOTE = "1 En desarrollo · 2 En QA · 3 Bloqueadas"
PROGRESS_HEADERS = [
    "Asignado",
    "En desarrollo",
    "En QA",
    "Bloqueadas",
    "Total",
    "Finalizadas (período)",
]
KIND_HEADERS = ["Nombre", "Fecha", "Duración", "Descripción"]
SCRIPT_NAME = "<script>alert(1)</script>"
ESCAPED_SCRIPT = "&lt;script&gt;alert(1)&lt;/script&gt;"
PAGE_LIMIT = 50
EXTRA_MEETINGS = 2
EXPECTED_SECTION_HEADINGS = 10
NOTICES = 3
EXPECTED_BLOCK_ROWS = 9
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
    "opacity",
    "hx-",
    "var(--",
    "<nav",
    "<form",
    "/theme",
)
SCREEN_HEADINGS = [
    "Resumen de Jira",
    DAY_HEADING,
    PERSON_HEADING,
    STORIES_SUMMARY_HEADING,
    IN_PROGRESS_HEADING,
    FINISHED_STORIES_HEADING,
    UNPLANNED_HEADING,
    WARROOM_HEADING,
    MEETING_HEADING,
    UNOFFICIAL_HEADING,
]
ESCAPED_NAME = "&lt;b&gt;Ana &amp; Co&lt;/b&gt;"
TEMPLATE_PATH = (
    Path(__file__).resolve().parents[2] / "src/radar_equipo/web/email_templates/stats_summary.html"
)
TAILWIND_SCANNED_DIR = Path(__file__).resolve().parents[2] / "src/radar_equipo/web/templates"
STYLE_ATTRIBUTE_PATTERN = re.compile(r'style="([^"]*)"')
STYLE_SOURCE_PATTERN = re.compile(r'style="\{\{ email_style\.[A-Z][A-Z_]*(\[[a-z_.]+\])? \}\}"')
TABLE_TAG_PATTERN = re.compile(r"<table([^>]*)>")
BRAND_TEXT = "LEGACY LEGEND TEAM · LLT"
TITLE_TEXT = "Resumen del equipo"
WEEK_SUBTITLE = "Semana actual · Lun 9 al dom 15 de noviembre de 2026"
MONTH_SUBTITLE = "Mes actual · Dom 1 al lun 30 de noviembre de 2026"
YEAR_SUBTITLE = "Año actual · Jue 1 de enero al jue 31 de diciembre de 2026"
DANGER_BORDER = "border-left: 4px solid #cc0000"
HEX_PATTERN = re.compile(r"#[0-9a-fA-F]{3,8}\b")
CELL_STYLE_PATTERN = re.compile(r'<t[hd][^>]*style="([^"]*)"[^>]*>(.*?)</t[hd]>', re.DOTALL)
ROW_PATTERN = re.compile(r"<tr[^>]*>(.*?)</tr>", re.DOTALL)
CELL_PATTERN = re.compile(r"<t[hd][^>]*>(.*?)</t[hd]>", re.DOTALL)
TAG_PATTERN = re.compile(r"<[^>]+>")
H1_STYLE_PATTERN = re.compile(r'<h1 style="([^"]*)"')
H2_STYLE_PATTERN = re.compile(r'<h2 style="([^"]*)"')
WEEK_FILENAME = 'attachment; filename="resumen_2026-11-09_2026-11-15.html"'
CURRENT_WEEK_FILENAME = 'attachment; filename="resumen_2026-11-16_2026-11-22.html"'
CURRENT_WEEK_SUBTITLE = "Semana actual · Lun 16 al dom 22 de noviembre de 2026"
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
    """Return every style text that ``email_style`` offers, discovered from its constants."""
    return {style for _, style in discover_styles()}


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


def test_blank_period_is_the_current_week(new_jira_client: JiraClientFactory):
    response = get_email(new_jira_client(now=NOV_20), period="")

    assert response.status_code == OK_STATUS
    assert response.headers.get("content-disposition") == CURRENT_WEEK_FILENAME
    assert CURRENT_WEEK_SUBTITLE in response.text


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


def test_document_title_names_the_summary(week_client: TestClient):
    text = get_email(week_client, period="current_week").text

    assert f"<title>{TITLE_TEXT}" in text


def test_cards_show_the_figures_and_notes_of_the_screen(week_client: TestClient):
    text = get_email(week_client, period="current_week").text

    lines = text_lines(text)
    assert CARD_LABELS[0] in lines
    start = lines.index(CARD_LABELS[0])
    assert lines[start - 1 : start + 9] == [
        "3",
        "Tickets resueltos",
        "1",
        "Historias finalizadas",
        "1",
        "Tickets desestimados",
        "6",
        "Tickets pendientes",
        PENDING_NOTE,
        SNAPSHOT_NOTE,
    ]


def test_title_uses_the_title_style_and_every_section_the_smaller_section_style(
    week_client: TestClient,
):
    text = get_email(week_client, period="current_week").text

    assert H1_STYLE_PATTERN.findall(text) == [email_style.TITLE]
    assert text.count(f">{TITLE_TEXT}</h1>") == 1
    section_styles = H2_STYLE_PATTERN.findall(text)
    assert len(section_styles) == EXPECTED_SECTION_HEADINGS
    assert section_styles.count(email_style.SECTION_HEADING) == EXPECTED_SECTION_HEADINGS - NOTICES
    assert set(section_styles) - {email_style.SECTION_HEADING} == set(
        email_style.NOTICE_HEADING_STYLES.values()
    )


def bar_rows_of(markup: str) -> list[tuple[str, int | None, str]]:
    """Return ``(label, bar width or None, amount)`` of every bar row of a fragment."""
    return [
        (html.unescape(label.strip()), int(width) if width else None, amount.strip())
        for label, width, amount in re.findall(
            rf'<td style="{re.escape(email_style.BAR_ROW_LABEL)}">(.*?)</td>\s*'
            rf'<td style="{re.escape(email_style.BAR_CELL)}">\s*'
            rf'<table[^>]*>\s*<tr>\s*(?:<td width="(\d+)"[^>]*style='
            rf'"{re.escape(email_style.BAR)}"[^>]*></td>\s*)?'
            rf'<td style="{re.escape(email_style.BAR_VALUE)}">(.*?)</td>',
            markup,
            re.DOTALL,
        )
    ]


def resolved_with_two_on_monday() -> dict[str, Any]:
    """Return the summary replies with a second ticket resolved on Monday the 9th."""
    done = {"status": "Done", "status_category": "done"}
    return summary_replies(
        **{
            TICKETS_RESOLVED: body(
                issue_json("OPS-10", resolved=resolved_on(9), **done),
                issue_json("OPS-14", resolved=resolved_on(9), **done),
                issue_json("OPS-11", resolved=resolved_on(10), **done),
                issue_json("OPS-12", ZOE_ACCOUNT, "Zoe", resolved=resolved_on(13), **done),
            )
        }
    )


def test_resolved_by_day_draws_a_bar_per_working_day_scaled_to_the_largest(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = resolved_with_two_on_monday()

    text = get_email(
        new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL), period="current_week"
    ).text

    expected = email_view.bar_rows([CountRow(label, amount) for label, amount in WEEK_COUNTS])
    assert [(row.label, row.width) for row in expected] == [
        ("lun 09/11", email_view.BAR_MAX_WIDTH),
        ("mar 10/11", BAR_HALF_WIDTH),
        ("mié 11/11", 0),
        ("jue 12/11", 0),
        ("vie 13/11", BAR_HALF_WIDTH),
    ]
    assert bar_rows_of(section_after(text, DAY_HEADING)) == [
        (row.label, row.width or None, str(row.amount)) for row in expected
    ]


def test_a_day_without_resolved_tickets_has_label_and_zero_but_no_bar(week_client: TestClient):
    text = get_email(week_client, period="current_week").text

    rows = bar_rows_of(section_after(text, DAY_HEADING))
    assert ("mié 11/11", None, "0") in rows
    assert ("lun 09/11", email_view.BAR_MAX_WIDTH, "1") in rows


def test_a_week_without_resolved_tickets_has_only_zero_figures_and_no_bar(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = summary_replies(**{TICKETS_RESOLVED: body()})

    text = get_email(
        new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL), period="current_week"
    ).text

    block = section_after(text, DAY_HEADING)
    assert [amount for _, _, amount in bar_rows_of(block)] == ["0"] * WORKING_DAYS
    assert email_style.BAR not in block


def test_resolved_by_day_of_a_year_is_a_bar_per_iso_week(week_client: TestClient):
    text = get_email(week_client, period="current_year").text

    rows = bar_rows_of(section_after(text, DAY_HEADING))
    assert rows
    assert all(label.startswith("Semana del ") for label, _, _ in rows)
    assert rows[-1] == ("Semana del 09/11", email_view.BAR_MAX_WIDTH, "3")


def test_resolved_by_person_draws_bars_most_first_scaled_to_the_largest(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    ana = catalog.create_person(session, "Ana Pérez")
    set_account(session, ana.id, ANA_ACCOUNT)
    fake_jira.search_by_jql = resolved_with_two_on_monday()

    text = get_email(
        new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL), period="current_week"
    ).text

    expected = email_view.bar_rows([CountRow("Ana Pérez", 3), CountRow("Zoe", 1)])
    assert bar_rows_of(section_after(text, PERSON_HEADING)) == [
        (row.label, row.width, str(row.amount)) for row in expected
    ]
    assert [row.width for row in expected] == [email_view.BAR_MAX_WIDTH, BAR_THIRD_WIDTH]


def test_resolved_blocks_have_no_table_header_row(week_client: TestClient):
    text = get_email(week_client, period="current_week").text

    for heading in (DAY_HEADING, PERSON_HEADING):
        block = section_after(text, heading)
        assert "<th" not in block
        assert ">Día<" not in block
        assert ">Tickets resueltos<" not in block


def test_resolved_bar_labels_are_escaped(new_jira_client: JiraClientFactory, fake_jira: FakeJira):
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

    block = section_after(text, PERSON_HEADING)
    assert f'<td style="{email_style.BAR_ROW_LABEL}">{ESCAPED_NAME}</td>' in block
    assert "<b>" not in block


def test_every_width_attribute_is_an_integer_or_a_percentage_and_bars_stay_in_range(
    week_client: TestClient,
):
    text = get_email(week_client, period="current_week").text

    widths = re.findall(r'\swidth="([^"]*)"', text)
    assert widths
    assert all(WIDTH_ATTRIBUTE_PATTERN.fullmatch(width) for width in widths)
    bars = [
        width
        for heading in (DAY_HEADING, PERSON_HEADING)
        for _, width, _ in bar_rows_of(section_after(text, heading))
        if width is not None
    ]
    assert bars
    assert all(email_view.BAR_MIN_WIDTH <= width <= email_view.BAR_MAX_WIDTH for width in bars)


def test_a_failing_resolved_search_leaves_no_resolved_titles_and_no_bars(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = summary_replies(
        **{TICKETS_RESOLVED: httpx.Response(SERVICE_UNAVAILABLE, json={})}
    )

    text = get_email(
        new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL), period="current_week"
    ).text

    assert f">{DAY_HEADING}</h2>" not in text
    assert f">{PERSON_HEADING}</h2>" not in text
    assert email_style.BAR not in text


def test_resolved_by_person_without_rows_says_there_is_no_data(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = summary_replies(**{TICKETS_RESOLVED: body()})

    text = get_email(
        new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL), period="current_week"
    ).text

    block = section_after(text, PERSON_HEADING)
    assert f'<p style="{email_style.NOTE}">{NO_DATA_TEXT}</p>' in block
    assert email_style.BAR not in block


def test_without_jira_only_the_not_configured_text_shows(new_jira_client: JiraClientFactory):
    response = get_email(new_jira_client(configured=False, now=FRIDAY), period="current_week")

    lines = text_lines(response.text)
    assert response.status_code == OK_STATUS
    assert NOT_CONFIGURED_TEXT in lines
    assert not set(CARD_LABELS) & set(lines)
    assert DAY_HEADING not in response.text
    assert PERSON_HEADING not in response.text
    assert email_style.BAR not in response.text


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
    assert lines[start - 1 : start + 7] == [
        "—",
        "Tickets resueltos",
        "—",
        "Historias finalizadas",
        "—",
        "Tickets desestimados",
        "—",
        "Tickets pendientes",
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
    assert lines[start : start + 4] == [
        "Historias finalizadas",
        STORIES_NOT_CONFIGURED_TEXT,
        "1",
        "Tickets desestimados",
    ]


@pytest.mark.parametrize(
    ("period", "subtitle"),
    [
        ("current_week", WEEK_SUBTITLE),
        ("current_month", MONTH_SUBTITLE),
        ("current_year", YEAR_SUBTITLE),
    ],
)
def test_subtitle_shows_the_period_and_its_date_range(
    week_client: TestClient, period: str, subtitle: str
):
    text = get_email(week_client, period=period).text

    assert f'<div style="{email_style.SUBTITLE}">{subtitle}</div>' in text
    assert text_lines(text).count(subtitle) == 1


def test_header_has_the_brand_before_the_title_inside_the_header_cell(week_client: TestClient):
    text = get_email(week_client, period="current_week").text

    opening = f'<td style="{email_style.HEADER_CELL}">'
    assert text.count(opening) == 1
    header = text.split(opening, 1)[1].split("</td>", 1)[0]
    assert header.count(BRAND_TEXT) == 1
    assert text.count(BRAND_TEXT) == 1
    assert header.index(BRAND_TEXT) < header.index("<h1")
    assert f'<div style="{email_style.BRAND}">{BRAND_TEXT}</div>' in header


def test_everything_lives_inside_the_640_px_container(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    client = story_client(new_jira_client, fake_jira)

    text = get_email(client, period="current_week").text

    first_table = TABLE_TAG_PATTERN.search(text)
    assert first_table
    attributes = first_table.group(1)
    assert 'width="640"' in attributes
    assert 'align="center"' in attributes
    assert 'role="presentation"' in attributes
    assert f'style="{email_style.CONTAINER}"' in attributes
    assert text.index("<body") < first_table.start()
    container_end = text.rindex("</table>")
    assert text.count("</h2>") == EXPECTED_SECTION_HEADINGS
    assert text.rindex("</h2>") < container_end
    assert text.rindex("<p") < container_end
    assert "</table>" not in text[container_end + len("</table>") :]


def test_every_block_sits_in_its_own_row_of_the_container(week_client: TestClient):
    text = get_email(week_client, period="current_week").text

    block_cell = f'<td style="{email_style.BLOCK_CELL}">'
    assert text.count(block_cell) == EXPECTED_BLOCK_ROWS


def test_sections_use_the_section_heading_style_in_the_screen_order(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    client = story_client(new_jira_client, fake_jira)

    text = get_email(client, period="current_week").text

    headings = re.findall(r'<h2 style="([^"]*)">([^<]*)</h2>', text)
    assert [name for _, name in headings] == SCREEN_HEADINGS
    notice_headings = {WARROOM_HEADING, MEETING_HEADING, UNOFFICIAL_HEADING}
    assert {style for style, name in headings if name not in notice_headings} == {
        email_style.SECTION_HEADING
    }
    assert [style for style, name in headings if name in notice_headings] == [
        email_style.NOTICE_HEADING_STYLES[tone] for tone in ("danger", "accent", "warning")
    ]


def test_without_jira_the_notice_uses_the_note_style_and_the_rest_stays(
    new_jira_client: JiraClientFactory,
):
    text = get_email(new_jira_client(configured=False, now=FRIDAY), period="current_week").text

    assert f'<p style="{email_style.NOTE}">{NOT_CONFIGURED_TEXT}</p>' in text
    assert BRAND_TEXT in text
    for heading in (UNPLANNED_HEADING, WARROOM_HEADING, MEETING_HEADING, UNOFFICIAL_HEADING):
        assert f">{heading}</h2>" in text
    assert not set(CARD_LABELS) & set(text_lines(text))


def test_a_failing_search_uses_the_danger_alert_with_its_red_border(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_status = SERVICE_UNAVAILABLE
    fake_jira.search_body = {}

    text = get_email(
        new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL), period="current_week"
    ).text

    assert f'<p style="{email_style.ALERT_STYLES["danger"]}">{UNAVAILABLE_TEXT}' in text
    assert DANGER_BORDER in email_style.ALERT_STYLES["danger"]


def test_without_history_jql_the_progress_notice_uses_the_note_style(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = summary_replies()

    text = get_email(new_jira_client(now=FRIDAY), period="current_week").text

    notice = f'<p style="{email_style.NOTE}">{STORIES_NOT_CONFIGURED_TEXT}</p>'
    assert notice in text
    assert text.index(f">{IN_PROGRESS_HEADING}</h2>") < text.index(notice)


def test_a_failing_open_stories_search_alerts_in_progress_with_the_danger_style(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    client = story_client(
        new_jira_client,
        fake_jira,
        **{STORIES_OPEN: httpx.Response(SERVICE_UNAVAILABLE, json={})},
    )

    text = get_email(client, period="current_week").text

    progress = section_after(text, IN_PROGRESS_HEADING).split(UNPLANNED_HEADING)[0]
    assert f'<p style="{email_style.ALERT_STYLES["danger"]}">{UNAVAILABLE_TEXT}</p>' in progress


def test_empty_blocks_use_the_note_style(new_jira_client: JiraClientFactory, fake_jira: FakeJira):
    fake_jira.search_by_jql = summary_replies(**{TICKETS_RESOLVED: body()})

    text = get_email(
        new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL), period="current_week"
    ).text

    note = f'<p style="{email_style.NOTE}">{NO_DATA_TEXT}</p>'
    assert text.count(note) >= 1
    assert note in text.split(f">{PERSON_HEADING}</h2>", 1)[1].split("</h2>", 1)[0]
    assert note in text.split(f">{WARROOM_HEADING}</h2>", 1)[1].split("</h2>", 1)[0]


def story_replies(**overrides: dict[str, Any]) -> dict[str, Any]:
    """Return the summary replies with finished and in-progress stories."""
    return summary_replies(
        **{
            STORIES_RESOLVED: body(
                issue_json(
                    "HIST-1", status="Done", status_category="done", resolved=resolved_on(12)
                ),
                issue_json(
                    "HIST-2",
                    ZOE_ACCOUNT,
                    "Zoe",
                    status="Done",
                    status_category="done",
                    resolved=resolved_on(10),
                ),
            ),
            STORIES_OPEN: body(
                issue_json("HIST-10", status="En Desarrollo", status_category="indeterminate"),
                issue_json("HIST-11", status=" en qa ", status_category="indeterminate"),
                issue_json("HIST-13", ZOE_ACCOUNT, "Zoe", status="To do", status_category="new"),
                issue_json("HIST-14", status="En QA", status_category="indeterminate"),
                issue_json(
                    "HIST-40", ZOE_ACCOUNT, "Zoe", status="Bloqueado", status_category="new"
                ),
                issue_json(
                    "HIST-41",
                    ZOE_ACCOUNT,
                    "Zoe",
                    status="Bloqueada",
                    status_category="indeterminate",
                ),
                issue_json("HIST-42", status="Bloqueado", status_category="indeterminate"),
            ),
            **overrides,
        }
    )


def add_record(session: Session, **overrides: object) -> None:
    """Create a record of the week of the 9th of November, by a new person, with overrides."""
    person = catalog.create_person(session, f"Person {len(catalog.list_people(session))}")
    values: dict[str, object] = {
        "kind": "meeting",
        "date": dt.date(2026, 11, 10),
        "duration_min": 60,
        "person_ids": [person.id],
        "description": "Weekly sync",
    }
    values.update(overrides)
    records.create_record(session, records.RecordInput.model_validate(values), lambda: FRIDAY)


def section_after(markup: str, heading: str) -> str:
    """Return the markup between the ``h2`` of ``heading`` and the next ``h2`` (or the end)."""
    marker = f">{heading}</h2>"
    assert marker in markup, heading
    return markup.split(marker, 1)[1].split("<h2", 1)[0]


def story_client(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, **overrides: Any
) -> TestClient:
    """Return a client of the week with finished and in-progress stories answered."""
    fake_jira.search_by_jql = story_replies(**overrides)
    return new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL)


def test_story_cards_show_the_five_cards_of_the_screen_in_order(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    client = story_client(new_jira_client, fake_jira)

    text = get_email(client, period="current_week").text

    assert text_lines(section_after(text, STORIES_SUMMARY_HEADING)) == [
        "2",
        "Finalizados",
        "2",
        "En QA",
        "1",
        "En Desarrollo",
        "0",
        "Pendientes",
        STORY_PENDING_NOTE,
        "3",
        "Bloqueados",
    ]


def test_without_history_jql_the_five_cards_and_the_progress_say_so(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = story_replies()

    text = get_email(new_jira_client(now=FRIDAY), period="current_week").text

    cards = text_lines(section_after(text, STORIES_SUMMARY_HEADING))
    expected_cards = [
        line for label in STORY_CARD_LABELS for line in (label, STORIES_NOT_CONFIGURED_TEXT)
    ]
    assert [line for line in cards if line != STORY_PENDING_NOTE] == expected_cards
    assert text_lines(section_after(text, IN_PROGRESS_HEADING))[0] == STORIES_NOT_CONFIGURED_TEXT
    assert "<table" not in progress_block(text)


def test_a_failing_open_stories_section_blanks_only_its_cards_and_alerts_in_progress(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    client = story_client(
        new_jira_client,
        fake_jira,
        **{STORIES_OPEN: httpx.Response(SERVICE_UNAVAILABLE, json={})},
    )

    text = get_email(client, period="current_week").text

    cards = text_lines(section_after(text, STORIES_SUMMARY_HEADING))
    assert cards[:2] == ["2", "Finalizados"]
    assert cards[2:] == [
        EMPTY_CELL_TEXT,
        "En QA",
        EMPTY_CELL_TEXT,
        "En Desarrollo",
        EMPTY_CELL_TEXT,
        "Pendientes",
        STORY_PENDING_NOTE,
        EMPTY_CELL_TEXT,
        "Bloqueados",
    ]
    progress = section_after(text, IN_PROGRESS_HEADING).split(UNPLANNED_HEADING)[0]
    assert UNAVAILABLE_TEXT in progress
    assert f'style="{email_style.ALERT_STYLES["danger"]}"' in progress
    assert "<table" not in progress
    assert not CARD_PATTERN.findall(progress)


def progress_block(text: str) -> str:
    """Return the markup of the in-progress block, up to the next section."""
    return section_after(text, IN_PROGRESS_HEADING).split(FINISHED_STORIES_HEADING)[0]


def finished_block(text: str) -> str:
    """Return the markup of the finished-stories block, up to the next section."""
    return section_after(text, FINISHED_STORIES_HEADING).split(UNPLANNED_HEADING)[0]


def row_cells(markup: str) -> list[list[tuple[str, str]]]:
    """Return ``(style, text)`` of every cell of every row of a fragment."""
    return [
        [
            (html.unescape(style), html.unescape(TAG_PATTERN.sub("", content).strip()))
            for style, content in CELL_STYLE_PATTERN.findall(row)
        ]
        for row in ROW_PATTERN.findall(markup)
    ]


def test_in_progress_draws_no_state_cards_only_the_breakdown(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    client = story_client(new_jira_client, fake_jira)

    text = get_email(client, period="current_week").text

    block = progress_block(text)
    assert not CARD_PATTERN.findall(block)
    assert "<table" in block
    assert PROGRESS_NOTE not in text_lines(text)
    assert "En desarrollo ·" not in text


def test_in_progress_breakdown_uses_the_uppercase_header_and_the_row_header_total(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    ana = catalog.create_person(session, "Ana Pérez")
    set_account(session, ana.id, ANA_ACCOUNT)
    client = story_client(new_jira_client, fake_jira)

    text = get_email(client, period="current_week").text

    block = progress_block(text)
    rows = row_cells(block.rsplit("<table", 1)[1])
    header, *body_rows, total = rows
    assert [(style, cell) for style, cell in header] == [
        (email_style.TH, label) for label in PROGRESS_HEADERS
    ]
    assert "text-transform: uppercase" in email_style.TH
    assert [[cell for _, cell in row] for row in body_rows] == [
        ["Ana Pérez", "1", "2", "1", "4", "1"],
        ["Zoe", "0", "0", "2", "2", "1"],
    ]
    for row in body_rows:
        assert row[-2][0] == email_style.TD_TOTAL
        assert row[-1][0] == email_style.TD_FINISHED
    assert [cell for _, cell in total] == ["Total", "1", "2", "3", "6", "2"]
    assert total[0][0] == email_style.TH_ROW
    assert block.count('<th scope="row"') == 1
    assert "Otros" not in block


def test_the_total_row_puts_every_figure_in_bold(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    client = story_client(new_jira_client, fake_jira)

    text = get_email(client, period="current_week").text

    total = row_cells(progress_block(text).rsplit("<table", 1)[1])[-1]
    assert [style for style, _ in total] == [
        email_style.TH_ROW,
        email_style.TD_TOTAL_ROW,
        email_style.TD_TOTAL_ROW,
        email_style.TD_TOTAL_ROW,
        email_style.TD_TOTAL,
        email_style.TD_FINISHED,
    ]


def test_in_progress_shows_zero_as_a_digit_and_missing_finished_as_the_empty_cell(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    client = story_client(
        new_jira_client,
        fake_jira,
        **{STORIES_RESOLVED: httpx.Response(SERVICE_UNAVAILABLE, json={})},
    )

    text = get_email(client, period="current_week").text

    rows = row_cells(progress_block(text).rsplit("<table", 1)[1])
    zoe = next(row for row in rows if row[0][1] == "Zoe")
    assert [cell for _, cell in zoe][1:3] == ["0", "0"]
    assert zoe[-1] == (email_style.TD_FINISHED, EMPTY_CELL_TEXT)


def test_in_progress_assignee_names_are_escaped(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    client = story_client(
        new_jira_client,
        fake_jira,
        **{
            STORIES_OPEN: body(
                issue_json(
                    "HIST-50",
                    "evil-account",
                    "<b>Ana</b>",
                    status="En Desarrollo",
                    status_category="indeterminate",
                )
            )
        },
    )

    text = get_email(client, period="current_week").text

    block = progress_block(text)
    assert "&lt;b&gt;Ana&lt;/b&gt;" in block
    assert "<b>" not in block


def test_in_progress_without_rows_says_there_is_no_data(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    client = story_client(
        new_jira_client, fake_jira, **{STORIES_RESOLVED: body(), STORIES_OPEN: body()}
    )

    text = get_email(client, period="current_week").text

    progress = section_after(text, IN_PROGRESS_HEADING).split(UNPLANNED_HEADING)[0]
    assert f'<p style="{email_style.NOTE}">{NO_DATA_TEXT}</p>' in progress
    assert "<table" not in progress
    assert not CARD_PATTERN.findall(progress)


def test_without_jira_the_story_blocks_are_missing_and_the_record_blocks_stay(
    new_jira_client: JiraClientFactory,
):
    text = get_email(new_jira_client(configured=False, now=FRIDAY), period="current_week").text

    assert STORIES_SUMMARY_HEADING not in text
    assert IN_PROGRESS_HEADING not in text
    for heading in (UNPLANNED_HEADING, WARROOM_HEADING, MEETING_HEADING, UNOFFICIAL_HEADING):
        assert f">{heading}</h2>" in text, heading


def test_warroom_shows_the_count_and_the_emergencies_with_people_date_duration_and_text(
    new_jira_client: JiraClientFactory, session: Session
):
    add_record(session, kind="meeting")
    add_record(session, kind="emergency", duration_min=30, description="Caída del servicio")
    add_record(
        session,
        kind="emergency",
        date=dt.date(2026, 11, 12),
        duration_min=45,
        description="Falla de pago",
    )

    text = get_email(new_jira_client(configured=False, now=FRIDAY), period="current_week").text

    section = section_after(text, WARROOM_HEADING).split("<h2")[0]
    assert text_lines(section)[0] == "2"
    assert table_after(text, f">{WARROOM_HEADING}</h2>") == [
        KIND_HEADERS,
        ["Person 2", "12/11/2026", "45 min", "Falla de pago"],
        ["Person 1", "10/11/2026", "30 min", "Caída del servicio"],
    ]


def test_a_failing_resolved_stories_section_blanks_only_finished_and_keeps_in_progress(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    client = story_client(
        new_jira_client,
        fake_jira,
        **{STORIES_RESOLVED: httpx.Response(SERVICE_UNAVAILABLE, json={})},
    )

    text = get_email(client, period="current_week").text

    cards = text_lines(section_after(text, STORIES_SUMMARY_HEADING))
    assert cards[:2] == [EMPTY_CELL_TEXT, "Finalizados"]
    assert cards[2:4] == ["2", "En QA"]
    progress = section_after(text, IN_PROGRESS_HEADING).split(UNPLANNED_HEADING)[0]
    assert "<table" in progress
    assert UNAVAILABLE_TEXT not in progress


def test_a_record_with_two_people_shows_both_names_in_the_name_column(
    new_jira_client: JiraClientFactory, session: Session
):
    first = catalog.create_person(session, "Ana Uno")
    second = catalog.create_person(session, "Beto Dos")
    add_record(session, kind="emergency", person_ids=[first.id, second.id])

    text = get_email(new_jira_client(configured=False, now=FRIDAY), period="current_week").text

    name_cell = table_after(text, f">{WARROOM_HEADING}</h2>")[1][0]
    assert "Ana Uno" in name_cell
    assert "Beto Dos" in name_cell


def test_warroom_without_emergencies_shows_zero_and_no_data(
    new_jira_client: JiraClientFactory, session: Session
):
    add_record(session, kind="meeting")

    text = get_email(new_jira_client(configured=False, now=FRIDAY), period="current_week").text

    notice = notice_of(text, WARROOM_HEADING)
    assert notice.figure == "0"
    assert text_lines(notice.rest) == [NO_DATA_TEXT]
    assert "<table" not in notice.rest


def test_more_than_a_page_of_meetings_lists_a_page_and_counts_the_rest(
    new_jira_client: JiraClientFactory, session: Session
):
    person = catalog.create_person(session, "Eva")
    for _ in range(PAGE_LIMIT + EXTRA_MEETINGS):
        add_record(session, person_ids=[person.id])

    text = get_email(new_jira_client(configured=False, now=FRIDAY), period="current_week").text

    section = section_after(text, MEETING_HEADING).split(f">{UNOFFICIAL_HEADING}</h2>")[0]
    assert text_lines(section)[0] == str(PAGE_LIMIT + EXTRA_MEETINGS)
    assert len(table_after(text, f">{MEETING_HEADING}</h2>")) == PAGE_LIMIT + 1
    assert f"y {EXTRA_MEETINGS} más" in text_lines(section)


def test_unofficial_task_card_closes_the_page(new_jira_client: JiraClientFactory, session: Session):
    add_record(session, kind="unofficial", description="Soporte interno")

    text = get_email(new_jira_client(configured=False, now=FRIDAY), period="current_week").text

    rows = table_after(text, f">{UNOFFICIAL_HEADING}</h2>")
    assert rows[1][3] == "Soporte interno"
    assert text.rindex(f">{UNOFFICIAL_HEADING}</h2>") > text.rindex(f">{MEETING_HEADING}</h2>")


def test_headings_follow_the_order_of_the_screen(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    client = story_client(new_jira_client, fake_jira)

    text = get_email(client, period="current_week").text

    positions = [text.find(f">{heading}</h2>") for heading in SCREEN_HEADINGS]
    assert min(positions) >= 0
    assert positions == sorted(positions)


def test_record_descriptions_are_escaped(new_jira_client: JiraClientFactory, session: Session):
    add_record(session, kind="emergency", description=SCRIPT_NAME)

    text = get_email(new_jira_client(configured=False, now=FRIDAY), period="current_week").text

    assert SCRIPT_NAME not in text
    assert "<script" not in text
    assert ESCAPED_SCRIPT in text


def test_every_block_drawn_keeps_the_standalone_and_style_rules(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    add_record(session, kind="emergency")
    add_record(session, kind="unofficial")
    client = story_client(new_jira_client, fake_jira)

    text = get_email(client, period="current_week").text

    for fragment in FORBIDDEN_FRAGMENTS:
        assert fragment not in text, fragment
    values = [html.unescape(value) for value in STYLE_ATTRIBUTE_PATTERN.findall(text)]
    assert set(values) <= known_styles()
    assert not HEX_PATTERN.findall(TEMPLATE_PATH.read_text(encoding="utf-8"))


class Card(NamedTuple):
    """One card of the e-mail: its box style and, in order, figure, label and notes."""

    box: str
    inner: str
    value_style: str | None
    value: str | None
    label_style: str
    label: str
    notes: list[tuple[str, str]]


def parse_cards(markup: str) -> list[Card]:
    """Return the cards drawn in a fragment, in order."""
    cards = []
    for box, inner, content in CARD_PATTERN.findall(markup):
        divs = [
            (html.unescape(style), html.unescape(text))
            for style, text in DIV_PATTERN.findall(content)
        ]
        value_style, value = (None, None)
        if divs and CARD_FIGURE_FRAGMENT in divs[0][0]:
            value_style, value = divs.pop(0)
        label_style, label = divs.pop(0)
        cards.append(
            Card(
                html.unescape(box),
                html.unescape(inner),
                value_style,
                value,
                label_style,
                label,
                divs,
            )
        )
    return cards


def assert_tones(cards: list[Card], tones: list[str]) -> None:
    """Check that every card draws its box, figure, label and notes with its own tone."""
    assert len(cards) == len(tones)
    for card, tone in zip(cards, tones, strict=True):
        assert card.box == email_style.CARD_BOX_STYLES[tone]
        assert card.label_style == email_style.CARD_LABEL_STYLES[tone]
        assert card.value_style in (None, email_style.CARD_VALUE_STYLES[tone])
        assert all(style == email_style.CARD_NOTE_STYLES[tone] for style, _ in card.notes)
        assert card.inner == email_style.CARD_INNER


def test_jira_summary_cards_use_the_style_of_their_tone(week_client: TestClient):
    text = get_email(week_client, period="current_week").text

    cards = parse_cards(section_after(text, JIRA_SUMMARY_HEADING).split("<h2")[0])

    assert_tones(cards, JIRA_TONES)
    assert [card.label for card in cards] == CARD_LABELS
    assert [card.value for card in cards] == ["3", "1", "1", "6"]
    assert all(card.value_style for card in cards)
    assert [text for _, text in cards[3].notes] == [PENDING_NOTE, SNAPSHOT_NOTE]
    assert all(not card.notes for card in cards[:3])


def test_card_cells_have_a_common_height_and_a_fixed_row(week_client: TestClient):
    text = get_email(week_client, period="current_week").text

    assert text.count(CARD_HEIGHT_ATTRIBUTE) == len(JIRA_TONES) + len(STORY_TONES)
    assert text.count(f'style="{email_style.CARD_ROW}"') == CARD_ROWS
    assert text.count(f'style="{email_style.CARD_CELL}"') == len(JIRA_TONES) + len(STORY_TONES)


def test_the_card_macro_does_not_compute_widths():
    source = TEMPLATE_PATH.read_text(encoding="utf-8")
    macro = source.split(STATS_CARDS_MACRO, 1)[1].split(END_MACRO, 1)[0]

    assert "width" not in macro.replace('width="100%"', "")
    assert "CARD_ROW" in macro


def test_jira_down_keeps_the_tones_of_the_ticket_cards(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_status = SERVICE_UNAVAILABLE
    fake_jira.search_body = {}

    text = get_email(
        new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL), period="current_week"
    ).text

    cards = parse_cards(section_after(text, JIRA_SUMMARY_HEADING).split("<h2")[0])
    assert_tones(cards, JIRA_TONES)
    assert [card.value for card in cards] == [EMPTY_CELL_TEXT] * len(JIRA_TONES)


def test_without_history_jql_the_stories_card_keeps_its_tone_and_has_no_figure(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = summary_replies()

    text = get_email(new_jira_client(now=FRIDAY), period="current_week").text

    cards = parse_cards(section_after(text, JIRA_SUMMARY_HEADING).split("<h2")[0])
    assert_tones(cards, JIRA_TONES)
    assert cards[1].value is None
    assert [text for _, text in cards[1].notes] == [STORIES_NOT_CONFIGURED_TEXT]
    assert cards[1].notes[0][0] == email_style.CARD_NOTE_STYLES[SUCCESS_TONE]


def test_without_jira_no_card_is_drawn(new_jira_client: JiraClientFactory):
    text = get_email(new_jira_client(configured=False, now=FRIDAY), period="current_week").text

    assert not parse_cards(text)
    for style in set(email_style.CARD_BOX_STYLES.values()):
        assert f'style="{style}"' not in text


def test_story_cards_use_the_style_of_their_tone_in_order(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    client = story_client(new_jira_client, fake_jira)

    text = get_email(client, period="current_week").text

    cards = parse_cards(section_after(text, STORIES_SUMMARY_HEADING).split("<h2")[0])
    assert_tones(cards, STORY_TONES)
    assert [card.label for card in cards] == STORY_CARD_LABELS
    assert [card.value for card in cards] == ["2", "2", "1", "0", "3"]
    assert [text for _, text in cards[3].notes] == [STORY_PENDING_NOTE]
    assert all(not card.notes for card in cards if card is not cards[3])


def test_without_history_jql_the_five_story_cards_keep_their_tones_and_say_so(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = story_replies()

    text = get_email(new_jira_client(now=FRIDAY), period="current_week").text

    cards = parse_cards(section_after(text, STORIES_SUMMARY_HEADING).split("<h2")[0])
    assert_tones(cards, STORY_TONES)
    assert all(card.value is None for card in cards)
    assert all([text for _, text in card.notes] == [STORIES_NOT_CONFIGURED_TEXT] for card in cards)


def test_a_failing_open_stories_section_blanks_four_cards_and_keeps_the_tones(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    client = story_client(
        new_jira_client,
        fake_jira,
        **{STORIES_OPEN: httpx.Response(SERVICE_UNAVAILABLE, json={})},
    )

    text = get_email(client, period="current_week").text

    cards = parse_cards(section_after(text, STORIES_SUMMARY_HEADING).split("<h2")[0])
    assert_tones(cards, STORY_TONES)
    assert [card.value for card in cards] == ["2", *[EMPTY_CELL_TEXT] * 4]


def test_a_failing_resolved_stories_section_blanks_only_the_finished_card_and_keeps_the_tones(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    client = story_client(
        new_jira_client,
        fake_jira,
        **{STORIES_RESOLVED: httpx.Response(SERVICE_UNAVAILABLE, json={})},
    )

    text = get_email(client, period="current_week").text

    cards = parse_cards(section_after(text, STORIES_SUMMARY_HEADING).split("<h2")[0])
    assert_tones(cards, STORY_TONES)
    assert [card.value for card in cards] == [EMPTY_CELL_TEXT, "2", "1", "0", "3"]


class Notice(NamedTuple):
    """One record notice of the e-mail: its three styles, figure and the rest of its markup."""

    box: str
    heading_style: str
    figure_style: str
    figure: str
    rest: str


NOTICE_PATTERN = re.compile(
    r'<table width="100%" cellpadding="0" cellspacing="0" role="presentation">\s*<tr>\s*'
    r'<td style="([^"]*)">\s*<h2 style="([^"]*)">{heading}</h2>\s*'
    r'<div style="([^"]*)">([^<]*)</div>(.*?)</td>\s*</tr>\s*</table>',
    re.DOTALL,
)


def notice_of(markup: str, heading: str) -> Notice:
    """Return the notice that is headed by ``heading``."""
    pattern = re.compile(NOTICE_PATTERN.pattern.replace("{heading}", re.escape(heading)), re.DOTALL)
    match = pattern.search(markup)
    assert match, heading
    box, heading_style, figure_style, figure, rest = match.groups()
    return Notice(box, heading_style, figure_style, figure, rest)


def test_warroom_is_a_danger_notice_with_its_figure_and_two_rows(
    new_jira_client: JiraClientFactory, session: Session
):
    add_record(session, kind="emergency", description="Caída del servicio")
    add_record(session, kind="emergency", description="Falla de pago")

    text = get_email(new_jira_client(configured=False, now=FRIDAY), period="current_week").text

    notice = notice_of(text, WARROOM_HEADING)
    assert notice.box == email_style.NOTICE_STYLES["danger"]
    assert notice.heading_style == email_style.NOTICE_HEADING_STYLES["danger"]
    assert notice.figure_style == email_style.NOTICE_TOTAL_STYLES["danger"]
    assert notice.figure == "2"
    assert f'<table style="{email_style.NOTICE_TABLE}">' in notice.rest
    assert len(table_after(text, f">{WARROOM_HEADING}</h2>")) == 1 + 2


def test_the_notice_headings_do_not_use_the_section_heading_style(
    new_jira_client: JiraClientFactory,
):
    text = get_email(new_jira_client(configured=False, now=FRIDAY), period="current_week").text

    for heading in (WARROOM_HEADING, MEETING_HEADING, UNOFFICIAL_HEADING):
        assert notice_of(text, heading).heading_style != email_style.SECTION_HEADING


def test_a_notice_without_records_shows_zero_and_the_no_data_note_without_a_table(
    new_jira_client: JiraClientFactory,
):
    text = get_email(new_jira_client(configured=False, now=FRIDAY), period="current_week").text

    notice = notice_of(text, WARROOM_HEADING)
    assert notice.figure == "0"
    assert f'<p style="{email_style.NOTE}">{NO_DATA_TEXT}</p>' in notice.rest
    assert "<table" not in notice.rest


def test_more_than_a_page_of_meetings_keeps_the_rest_note_inside_the_accent_notice(
    new_jira_client: JiraClientFactory, session: Session
):
    person = catalog.create_person(session, "Eva")
    for _ in range(PAGE_LIMIT + EXTRA_MEETINGS):
        add_record(session, person_ids=[person.id])

    text = get_email(new_jira_client(configured=False, now=FRIDAY), period="current_week").text

    notice = notice_of(text, MEETING_HEADING)
    assert notice.box == email_style.NOTICE_STYLES["accent"]
    assert notice.figure_style == email_style.NOTICE_TOTAL_STYLES["accent"]
    assert "Eva" in notice.rest
    assert f'<p style="{email_style.NOTE}">y {EXTRA_MEETINGS} más</p>' in notice.rest
    assert notice.rest.count("<tr>") == PAGE_LIMIT + 1


def test_a_record_of_two_people_lists_both_names_inside_the_notice(
    new_jira_client: JiraClientFactory, session: Session
):
    first = catalog.create_person(session, "Ana Uno")
    second = catalog.create_person(session, "Beto Dos")
    add_record(session, kind="unofficial", person_ids=[first.id, second.id])

    text = get_email(new_jira_client(configured=False, now=FRIDAY), period="current_week").text

    notice = notice_of(text, UNOFFICIAL_HEADING)
    assert "Ana Uno, Beto Dos" in notice.rest or "Beto Dos, Ana Uno" in notice.rest


def test_the_unofficial_task_notice_is_a_warning_notice_and_closes_the_body(
    new_jira_client: JiraClientFactory, session: Session
):
    add_record(session, kind="unofficial")

    text = get_email(new_jira_client(configured=False, now=FRIDAY), period="current_week").text

    notice = notice_of(text, UNOFFICIAL_HEADING)
    assert notice.box == email_style.NOTICE_STYLES["warning"]
    assert notice.heading_style == email_style.NOTICE_HEADING_STYLES["warning"]
    assert text.rindex(email_style.NOTICE_STYLES["warning"]) > text.rindex(
        email_style.NOTICE_STYLES["accent"]
    )


def test_without_jira_the_three_notices_keep_their_tones(new_jira_client: JiraClientFactory):
    text = get_email(new_jira_client(configured=False, now=FRIDAY), period="current_week").text

    tones = [
        (WARROOM_HEADING, "danger"),
        (MEETING_HEADING, "accent"),
        (UNOFFICIAL_HEADING, "warning"),
    ]
    for heading, tone in tones:
        assert notice_of(text, heading).box == email_style.NOTICE_STYLES[tone], heading


def test_the_unplanned_heading_comes_before_the_warroom_notice(
    new_jira_client: JiraClientFactory,
):
    text = get_email(new_jira_client(configured=False, now=FRIDAY), period="current_week").text

    unplanned = text.index(f">{UNPLANNED_HEADING}</h2>")
    assert unplanned < text.index(email_style.NOTICE_STYLES["danger"])


def test_a_description_is_escaped_inside_its_notice(
    new_jira_client: JiraClientFactory, session: Session
):
    add_record(session, kind="unofficial", description=SCRIPT_NAME)

    text = get_email(new_jira_client(configured=False, now=FRIDAY), period="current_week").text

    assert ESCAPED_SCRIPT in notice_of(text, UNOFFICIAL_HEADING).rest
    assert "<script" not in text


PRIORITY_LABEL = "LLT_Priorizado"
PRIORITIZED_TITLE = "Tickets priorizados"
ACCENT_TONE = "accent"
PRIORITIZED_POSITION = 4
JIRA_CARDS_WITH_LABEL = 5
SERVER_ERROR = 500


def labeled_replies(**overrides: Any) -> dict[str, Any]:
    """Return replies with 1 pending and 1 resolved ticket labeled, 1 dismissed labeled."""
    replies = summary_replies(
        **{
            TICKETS_OPEN: body(
                issue_json("OPS-20", labels=[PRIORITY_LABEL]),
                issue_json("OPS-21", labels=["other"]),
            ),
            TICKETS_RESOLVED: body(
                issue_json(
                    "OPS-10",
                    status="Done",
                    status_category="done",
                    resolved=resolved_on(9),
                    labels=[PRIORITY_LABEL],
                ),
                issue_json(
                    "OPS-11",
                    status="Desestimado",
                    status_category="done",
                    resolved=resolved_on(11),
                    labels=[PRIORITY_LABEL],
                ),
            ),
        }
    )
    replies.update(overrides)
    return replies


def labeled_jira_block(
    new_jira_client: JiraClientFactory,
    fake_jira: FakeJira,
    replies: dict[str, Any],
    **client_options: Any,
) -> str:
    """Return the markup of the Jira summary block of the e-mail of the week."""
    fake_jira.search_by_jql = replies
    client = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL, **client_options)
    return section_after(get_email(client, period="current_week").text, JIRA_SUMMARY_HEADING)


def prioritized_card(block: str) -> Card:
    """Return the fifth card of the block, after checking that there are five cells and cards."""
    assert block.count(f'style="{email_style.CARD_CELL}"') == JIRA_CARDS_WITH_LABEL
    cards = parse_cards(block)
    assert len(cards) == JIRA_CARDS_WITH_LABEL
    return cards[PRIORITIZED_POSITION]


def test_with_the_variable_the_first_card_row_has_five_cells(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    block = labeled_jira_block(
        new_jira_client, fake_jira, labeled_replies(), priority_label=PRIORITY_LABEL
    )

    assert block.count(f'style="{email_style.CARD_CELL}"') == JIRA_CARDS_WITH_LABEL


def test_the_fifth_card_has_the_accent_tone_figure_label_and_no_note(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    block = labeled_jira_block(
        new_jira_client, fake_jira, labeled_replies(), priority_label=PRIORITY_LABEL
    )

    card = prioritized_card(block)
    assert card.box == email_style.CARD_BOX_STYLES[ACCENT_TONE]
    assert card.value == "2"
    assert card.value_style == email_style.CARD_VALUE_STYLES[ACCENT_TONE]
    assert card.label == PRIORITIZED_TITLE
    assert card.label_style == email_style.CARD_LABEL_STYLES[ACCENT_TONE]
    assert card.notes == []


def test_the_first_four_cards_keep_their_tones_with_the_variable(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    block = labeled_jira_block(
        new_jira_client, fake_jira, labeled_replies(), priority_label=PRIORITY_LABEL
    )

    assert len(parse_cards(block)) == JIRA_CARDS_WITH_LABEL
    assert_tones(parse_cards(block), [*JIRA_TONES, ACCENT_TONE])


def test_without_the_variable_the_first_row_has_four_cells_and_no_prioritized_text(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = labeled_replies()
    client = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL)

    text = get_email(client, period="current_week").text

    block = section_after(text, JIRA_SUMMARY_HEADING)
    assert block.count(f'style="{email_style.CARD_CELL}"') == len(JIRA_TONES)
    assert PRIORITIZED_TITLE not in text


def test_with_the_open_search_failing_the_fifth_cell_shows_a_dash(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    replies = labeled_replies(**{TICKETS_OPEN: httpx.Response(SERVER_ERROR, json={})})

    block = labeled_jira_block(new_jira_client, fake_jira, replies, priority_label=PRIORITY_LABEL)

    card = prioritized_card(block)
    assert card.value == EMPTY_CELL_TEXT
    assert card.label == PRIORITIZED_TITLE


def test_with_the_resolved_search_failing_the_fifth_cell_shows_a_dash(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    replies = labeled_replies(**{TICKETS_RESOLVED: httpx.Response(SERVER_ERROR, json={})})

    block = labeled_jira_block(new_jira_client, fake_jira, replies, priority_label=PRIORITY_LABEL)

    card = prioritized_card(block)
    assert card.value == EMPTY_CELL_TEXT
    assert card.label == PRIORITIZED_TITLE


def test_without_jira_the_e_mail_has_no_prioritized_card(new_jira_client: JiraClientFactory):
    client = new_jira_client(configured=False, now=FRIDAY, priority_label=PRIORITY_LABEL)

    text = get_email(client, period="current_week").text

    assert PRIORITIZED_TITLE not in text
    assert NOT_CONFIGURED_TEXT in text


AGENT_LABEL = "LLT_Agent_Resolved"
AGENT_TITLE = "Tickets resueltos por agentes"
PRIMARY_TONE = "primary"
JIRA_CARDS_WITH_BOTH_LABELS = 6


def agent_replies(**overrides: Any) -> dict[str, Any]:
    """Return replies with 2 resolved agent tickets, 1 unlabeled and 1 dismissed labeled."""
    done = {"status": "Done", "status_category": "done"}
    replies = summary_replies(
        **{
            TICKETS_RESOLVED: body(
                issue_json("OPS-10", resolved=resolved_on(9), labels=[AGENT_LABEL], **done),
                issue_json("OPS-12", resolved=resolved_on(10), labels=[AGENT_LABEL], **done),
                issue_json("OPS-13", resolved=resolved_on(11), labels=["other"], **done),
                issue_json(
                    "OPS-11",
                    status="Desestimado",
                    status_category="done",
                    resolved=resolved_on(12),
                    labels=[AGENT_LABEL],
                ),
            ),
        }
    )
    replies.update(overrides)
    return replies


def agent_block(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, replies: dict[str, Any], **options: Any
) -> str:
    """Return the Jira summary block of the e-mail with the agent variable defined."""
    return labeled_jira_block(
        new_jira_client, fake_jira, replies, agent_label=AGENT_LABEL, **options
    )


def test_with_both_labels_the_first_row_has_six_cells_and_the_last_is_the_agent_card(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    block = agent_block(new_jira_client, fake_jira, agent_replies(), priority_label=PRIORITY_LABEL)

    assert block.count(f'style="{email_style.CARD_CELL}"') == JIRA_CARDS_WITH_BOTH_LABELS
    cards = parse_cards(block)
    assert len(cards) == JIRA_CARDS_WITH_BOTH_LABELS
    card = cards[-1]
    assert card.box == email_style.CARD_BOX_STYLES[PRIMARY_TONE]
    assert card.value == "2"
    assert card.value_style == email_style.CARD_VALUE_STYLES[PRIMARY_TONE]
    assert card.label == AGENT_TITLE
    assert card.label_style == email_style.CARD_LABEL_STYLES[PRIMARY_TONE]
    assert card.notes == []
    assert cards[PRIORITIZED_POSITION].label == PRIORITIZED_TITLE


def test_the_card_row_keeps_its_fixed_layout_with_six_cells():
    assert "table-layout: fixed" in email_style.CARD_ROW


def test_without_the_agent_variable_the_row_keeps_its_cells_and_has_no_agent_title(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = agent_replies()
    client = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL, priority_label=PRIORITY_LABEL)

    text = get_email(client, period="current_week").text

    block = section_after(text, JIRA_SUMMARY_HEADING)
    assert block.count(f'style="{email_style.CARD_CELL}"') == JIRA_CARDS_WITH_LABEL
    assert AGENT_TITLE not in text


def test_with_the_resolved_search_failing_the_agent_cell_shows_a_dash(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    replies = agent_replies(**{TICKETS_RESOLVED: httpx.Response(SERVER_ERROR, json={})})

    block = agent_block(new_jira_client, fake_jira, replies)

    card = parse_cards(block)[-1]
    assert card.label == AGENT_TITLE
    assert card.value == EMPTY_CELL_TEXT


AI_LABEL = "llt_agente"
ANA_TICKETS = 8
ANA_AI_TICKETS = 3
ZOE_TICKETS = 4
ANA_WIDTH = "300"
AGENT_WIDTH = "180"
ZOE_WIDTH = "240"
AI_ROW_PATTERN = re.compile(
    rf'<td style="{re.escape(email_style.BAR_ROW_LABEL)}">(.*?)</td>\s*'
    rf'<td style="{re.escape(email_style.BAR_CELL)}">\s*<table[^>]*>\s*<tr>\s*'
    r"(.*?)</tr>\s*</table>",
    re.DOTALL,
)
BAR_CELLS_PATTERN = re.compile(
    r'<td width="(\d+)" height="16" style="([^"]*)"></td>|'
    rf'<td style="({re.escape(email_style.BAR_VALUE)}|{re.escape(email_style.BAR_AI_VALUE)})">'
    r"(.*?)</td>",
    re.DOTALL,
)


class BarCells(NamedTuple):
    """The cells of one bar row: ``(width, style)`` per bar part and the figure markup."""

    label: str
    parts: list[tuple[str, str]]
    figure: str
    figure_style: str = ""


def bar_cells(markup: str) -> list[BarCells]:
    """Return the label, bar parts and figure cell of every bar row of a fragment."""
    rows = []
    for label, inner in AI_ROW_PATTERN.findall(markup):
        parts = []
        figure = ""
        figure_style = ""
        for width, style, value_style, value in BAR_CELLS_PATTERN.findall(inner):
            if width:
                parts.append((width, style))
            else:
                figure = value.strip()
                figure_style = value_style
        rows.append(BarCells(html.unescape(label.strip()), parts, figure, figure_style))
    return rows


def ai_issues(ana_total: int, ana_ai: int, zoe_total: int) -> list[dict[str, Any]]:
    """Return resolved issues of Ana (``ana_ai`` of them with the AI label) and Zoe."""
    done = {"status": "Done", "status_category": "done"}
    ana = [
        issue_json(
            f"OPS-{index}",
            resolved=resolved_on(9),
            labels=[AI_LABEL] if index <= ana_ai else None,
            **done,
        )
        for index in range(1, ana_total + 1)
    ]
    zoe = [
        issue_json(f"OPS-{100 + index}", ZOE_ACCOUNT, "Zoe", resolved=resolved_on(10), **done)
        for index in range(zoe_total)
    ]
    return ana + zoe


def ai_person_rows(
    new_jira_client: JiraClientFactory,
    fake_jira: FakeJira,
    session: Session,
    *,
    agent_label: str | None = AI_LABEL,
    ana_total: int = ANA_TICKETS,
    ana_ai: int = ANA_AI_TICKETS,
) -> tuple[str, list[BarCells]]:
    """Return the e-mail text and the bar rows of the person section."""
    ana = catalog.create_person(session, "Ana Pérez")
    set_account(session, ana.id, ANA_ACCOUNT)
    fake_jira.search_by_jql = summary_replies(
        **{TICKETS_RESOLVED: body(*ai_issues(ana_total, ana_ai, ZOE_TICKETS))}
    )
    client = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL, agent_label=agent_label)
    text = get_email(client, period="current_week").text
    return text, bar_cells(section_after(text, PERSON_HEADING))


def test_the_agent_row_has_only_the_green_cell_and_the_agent_figure(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    text, rows = ai_person_rows(new_jira_client, fake_jira, session)

    agent = next(row for row in rows if row.label == ui_messages.AGENT_ROW_LABEL)
    assert agent.parts == [(AGENT_WIDTH, email_style.BAR_AI)]
    assert agent.figure == str(ANA_AI_TICKETS)
    assert agent.figure_style == email_style.BAR_AI_VALUE
    assert "<span" not in agent.figure
    assert "con IA" not in text


def test_a_person_with_agent_tickets_has_only_the_blue_cell_and_her_net_figure(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    _, rows = ai_person_rows(new_jira_client, fake_jira, session)

    ana = next(row for row in rows if row.label == "Ana Pérez")
    assert ana.parts == [(ANA_WIDTH, email_style.BAR)]
    assert ana.figure == str(ANA_TICKETS - ANA_AI_TICKETS)
    assert ana.figure_style == email_style.BAR_VALUE


def test_the_people_are_ordered_by_the_net_amount_and_the_agent_row_is_last(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    _, rows = ai_person_rows(new_jira_client, fake_jira, session)

    assert [row.label for row in rows] == ["Ana Pérez", "Zoe", ui_messages.AGENT_ROW_LABEL]


def test_a_person_without_agent_tickets_keeps_the_single_blue_cell(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    _, rows = ai_person_rows(new_jira_client, fake_jira, session)

    zoe = next(row for row in rows if row.label == "Zoe")
    assert zoe.parts == [(ZOE_WIDTH, email_style.BAR)]
    assert zoe.figure == str(ZOE_TICKETS)
    assert zoe.figure_style == email_style.BAR_VALUE


def test_a_person_with_all_tickets_resolved_by_the_agent_leaves_the_rows(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    _, rows = ai_person_rows(
        new_jira_client, fake_jira, session, ana_total=ANA_AI_TICKETS, ana_ai=ANA_AI_TICKETS
    )

    assert [row.label for row in rows] == ["Zoe", ui_messages.AGENT_ROW_LABEL]


def test_without_the_agent_label_the_person_rows_have_no_agent_row_or_green_part(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    text, rows = ai_person_rows(new_jira_client, fake_jira, session, agent_label=None)

    assert [style for row in rows for _, style in row.parts] == [email_style.BAR] * len(rows)
    assert [row.figure for row in rows] == [str(ANA_TICKETS), str(ZOE_TICKETS)]
    assert email_style.BAR_AI not in text
    assert ui_messages.AGENT_ROW_LABEL not in text


def test_resolved_by_day_never_has_the_green_part_even_with_the_label(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira, session: Session
):
    text, _ = ai_person_rows(new_jira_client, fake_jira, session)

    day_block = section_after(text, DAY_HEADING)
    assert bar_cells(day_block)
    assert {row.figure_style for row in bar_cells(day_block)} == {email_style.BAR_VALUE}
    assert email_style.BAR_AI not in day_block
    assert email_style.BAR_AI_VALUE not in day_block
    assert "con IA" not in day_block


AGENT_KEYS_HEADING = "Tickets resueltos por agente"
AGENT_KEYS_PER_ROW = 5
AGENT_KEYS_H2 = f">{AGENT_KEYS_HEADING}</h2>"
AGENT_KEY_ORDER = ["OPS-3", "OPS-5", "OPS-11", "OPS-2", "OPS-4", "OPS-7", "OPS-8"]
AGENT_KEY_DAYS = dict(
    zip(AGENT_KEY_ORDER, [9, 9, 9, 10, 10, 11, 12], strict=True),
)
KEY_LINK_PATTERN = re.compile(r'<a href="([^"]*)" style="([^"]*)">(.*?)</a>', re.DOTALL)
BLANK_CELL_PATTERN = re.compile(r'<td style="([^"]*)"></td>')
NO_DATA_NOTE = f'<p style="{email_style.NOTE}">{NO_DATA_TEXT}</p>'


def agent_keys_replies(keys: dict[str, int]) -> dict[str, Any]:
    """Return replies resolving each key on its day with the agent label, plus an unlabeled one."""
    done = {"status": "Done", "status_category": "done"}
    issues = [
        issue_json(key, resolved=resolved_on(day), labels=[AGENT_LABEL], **done)
        for key, day in keys.items()
    ]
    issues.append(issue_json("OPS-99", resolved=resolved_on(9), **done))
    return summary_replies(**{TICKETS_RESOLVED: body(*issues)})


def agent_keys_block(
    new_jira_client: JiraClientFactory,
    fake_jira: FakeJira,
    replies: dict[str, Any],
    **options: Any,
) -> str:
    """Return the markup of the agent keys block of the e-mail of the week."""
    fake_jira.search_by_jql = replies
    client = new_jira_client(
        now=FRIDAY, history_jql=HISTORY_JQL, agent_label=AGENT_LABEL, **options
    )
    return section_after(get_email(client, period="current_week").text, AGENT_KEYS_HEADING)


def test_agent_keys_heading_follows_the_person_heading_with_the_section_style(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = agent_keys_replies(AGENT_KEY_DAYS)
    client = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL, agent_label=AGENT_LABEL)

    text = get_email(client, period="current_week").text

    headings = re.findall(r"<h2 style=\"([^\"]*)\">([^<]*)</h2>", text)
    names = [name for _, name in headings]
    assert names[names.index(PERSON_HEADING) + 1] == AGENT_KEYS_HEADING
    styles = dict((name, html.unescape(style)) for style, name in headings)
    assert styles[AGENT_KEYS_HEADING] == email_style.SECTION_HEADING


def test_agent_keys_fill_two_rows_of_five_cells_in_order(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    block = agent_keys_block(new_jira_client, fake_jira, agent_keys_replies(AGENT_KEY_DAYS))

    rows = ROW_PATTERN.findall(block.split("</table>", 1)[0])
    assert len(rows) == len(AGENT_KEY_ORDER) // AGENT_KEYS_PER_ROW + 1
    for row in rows:
        assert row.count("<td") == AGENT_KEYS_PER_ROW
        assert row.count(f'<td style="{email_style.TD}">') == AGENT_KEYS_PER_ROW
    assert [text for _, _, text in KEY_LINK_PATTERN.findall(block)] == AGENT_KEY_ORDER


def test_agent_keys_link_to_jira_with_the_key_link_style(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    block = agent_keys_block(new_jira_client, fake_jira, agent_keys_replies(AGENT_KEY_DAYS))

    links = KEY_LINK_PATTERN.findall(block)
    assert len(links) == len(AGENT_KEY_ORDER)
    for href, style, text in links:
        assert href == f"{JIRA_URL}/browse/{text}"
        assert html.unescape(style) == email_style.KEY_LINK
    assert "target=" not in block


def test_agent_keys_leave_the_unused_cells_empty_but_styled(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    block = agent_keys_block(new_jira_client, fake_jira, agent_keys_replies(AGENT_KEY_DAYS))

    blanks = BLANK_CELL_PATTERN.findall(block)
    assert len(blanks) == AGENT_KEYS_PER_ROW * 2 - len(AGENT_KEY_ORDER)
    assert {html.unescape(style) for style in blanks} == {email_style.TD}


def test_agent_keys_without_labeled_tickets_say_there_is_no_data(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    block = agent_keys_block(new_jira_client, fake_jira, agent_keys_replies({}))

    assert NO_DATA_NOTE in block.split("</td>", 1)[0]
    assert "<table" not in block.split("</td>", 1)[0]


def test_agent_keys_are_absent_without_the_agent_label(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = agent_keys_replies(AGENT_KEY_DAYS)
    client = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL)

    text = get_email(client, period="current_week").text

    assert AGENT_KEYS_H2 not in text


def test_agent_keys_are_absent_without_jira(new_jira_client: JiraClientFactory):
    client = new_jira_client(configured=False, now=FRIDAY, agent_label=AGENT_LABEL)

    text = get_email(client, period="current_week").text

    assert AGENT_KEYS_H2 not in text


def test_agent_keys_are_absent_when_the_resolved_search_fails(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    replies = summary_replies(**{TICKETS_RESOLVED: httpx.Response(SERVER_ERROR, json={})})
    fake_jira.search_by_jql = replies
    client = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL, agent_label=AGENT_LABEL)

    text = get_email(client, period="current_week").text

    assert AGENT_KEYS_H2 not in text


def test_the_block_with_keys_keeps_the_standalone_and_style_rules(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = agent_keys_replies(AGENT_KEY_DAYS)
    client = new_jira_client(now=FRIDAY, history_jql=HISTORY_JQL, agent_label=AGENT_LABEL)

    text = get_email(client, period="current_week").text

    assert AGENT_KEYS_H2 in text
    for fragment in FORBIDDEN_FRAGMENTS:
        assert fragment not in text, fragment
    values = [html.unescape(value) for value in STYLE_ATTRIBUTE_PATTERN.findall(text)]
    assert set(values) <= known_styles()


def test_finished_stories_follow_in_progress_as_key_title_assignee_table(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    client = story_client(new_jira_client, fake_jira)

    text = get_email(client, period="current_week").text

    assert text.index(f">{IN_PROGRESS_HEADING}</h2>") < text.index(
        f">{FINISHED_STORIES_HEADING}</h2>"
    )
    assert text.index(f">{FINISHED_STORIES_HEADING}</h2>") < text.index(
        f">{UNPLANNED_HEADING}</h2>"
    )
    block = finished_block(text)
    headers = [TAG_PATTERN.sub("", cell) for cell in re.findall(r"<th[^>]*>.*?</th>", block)]
    assert headers == [
        ui_messages.KEY_HEADING,
        ui_messages.SUMMARY_HEADING,
        ui_messages.ASSIGNEE_HEADING,
    ]
    assert [row[:3] for row in table_after(text, f">{FINISHED_STORIES_HEADING}</h2>")[1:]] == [
        ["HIST-1", "Summary of HIST-1", "Ana"],
        ["HIST-2", "Summary of HIST-2", "Zoe"],
    ]


def test_finished_story_key_links_to_jira_with_the_key_link_style(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    client = story_client(new_jira_client, fake_jira)

    block = finished_block(get_email(client, period="current_week").text)

    expected = f'<a href="{JIRA_URL}/browse/HIST-1" style="{email_style.KEY_LINK}">HIST-1</a>'
    assert expected in block
    assert "target=" not in block
    assert f'style="{email_style.TH}"' in block
    assert f'style="{email_style.TD}"' in block


def test_without_history_jql_the_finished_block_says_so(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    fake_jira.search_by_jql = story_replies()

    text = get_email(new_jira_client(now=FRIDAY), period="current_week").text

    block = finished_block(text)
    assert text_lines(block)[0] == STORIES_NOT_CONFIGURED_TEXT
    assert f'style="{email_style.NOTE}"' in block
    assert "<table" not in block


def test_a_failing_finished_stories_search_uses_the_danger_alert(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    client = story_client(
        new_jira_client,
        fake_jira,
        **{STORIES_RESOLVED: httpx.Response(SERVICE_UNAVAILABLE, json={})},
    )

    block = finished_block(get_email(client, period="current_week").text)

    assert UNAVAILABLE_TEXT in block
    assert f'style="{email_style.DANGER_ALERT}"' in block
    assert "<table" not in block


def test_finished_stories_without_rows_say_there_is_no_data(
    new_jira_client: JiraClientFactory, fake_jira: FakeJira
):
    client = story_client(new_jira_client, fake_jira, **{STORIES_RESOLVED: body()})

    block = finished_block(get_email(client, period="current_week").text)

    assert text_lines(block)[0] == ui_messages.NO_DATA_TEXT
    assert f'style="{email_style.NOTE}"' in block
    assert "<table" not in block


def test_without_jira_there_is_no_finished_block(new_jira_client: JiraClientFactory):
    text = get_email(new_jira_client(configured=False, now=FRIDAY), period="current_week").text

    assert f">{FINISHED_STORIES_HEADING}</h2>" not in text
