import csv
import datetime as dt
import io
import re
from collections.abc import Callable

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from area_sql import insert_area, set_record_area
from html_tree import has_class, parse_elements
from radar_equipo.domain import catalog, records
from radar_equipo.web import deps, routes_stats, ui_messages

type ClientFactory = Callable[[], TestClient]

OK_STATUS = 200
BAD_REQUEST_STATUS = 400
STATS_PATH = "/stats"
EXPORT_PATH = "/stats/export.csv"
HTMX_HEADERS = {"HX-Request": "true"}
NOW = dt.datetime(2026, 11, 20, 15, 0)
PERIOD = {"period": "current_month"}
END_OF_CALENDAR = dt.datetime(9999, 12, 30, 12, 0)
BOM_BYTES = b"\xef\xbb\xbf"
INVALID_PERIOD_TEXT = "El período elegido no es válido."
PERIOD_OPTIONS = [
    ("current_week", "Semana actual"),
    ("current_month", "Mes actual"),
    ("current_year", "Año actual"),
]
WEEKS_IN_2026_RANGE = 53
PERIOD_SELECT_PATTERN = re.compile(r'<select[^>]*name="period"[^>]*>(.*?)</select>', re.DOTALL)
OPTION_PATTERN = re.compile(r'<option value="([^"]*)"[^>]*>(.*?)</option>', re.DOTALL)
INVALID_PERSON_TEXT = "La persona elegida no es válida."
INVALID_SECTION_TEXT = "La sección elegida no existe."
MISSING_PERSON_ID = "999"
SCRIPT = '"><script>x</script>'
AREAS_HEADING_TEXT = "Áreas con más horas-persona"
NO_AREA_TEXT = "Sin área"
ISSUES_HEADING_TEXT = "Issues más frecuentes"
BLOCKED_HEADING_TEXT = "Bloqueados"
SECTION_HEADERS = {
    "by_kind": ["Tipo", "Registros", "Minutos-persona", "Porcentaje (%)"],
    "by_member": [
        "Persona",
        "Estado",
        "Registros",
        "Minutos",
        "Reunión (min)",
        "Emergencia (min)",
        "Tarea no oficial (min)",
    ],
    "requesters": ["Solicitante", "Registros", "Minutos-persona"],
    "weekly": ["Semana (lunes)", "Reunión", "Emergencia", "Tarea no oficial", "Total"],
}
SECTION_FIRST_ROW = {
    "by_kind": ["Reunión", "1", "180", "85,7"],
    "by_member": ["Ana", "Activa", "1", "60", "60", "0", "0"],
    "requesters": ["gerencia", "1", "180"],
    "weekly": ["2026-10-26", "0", "0", "0", "0"],
}


def fixed_clock(moment: dt.datetime) -> Callable[[], Callable[[], dt.datetime]]:
    """Build a dependency override that makes the app clock return ``moment``."""
    return lambda: lambda: moment


def client_at_now(new_client: ClientFactory) -> TestClient:
    """Build a client whose app clock is fixed at ``NOW``."""
    client = new_client()
    client.app.dependency_overrides[deps.get_clock] = fixed_clock(NOW)  # type: ignore[attr-defined]
    return client


def read_csv(response: httpx.Response) -> list[list[str]]:
    """Parse the CSV body of a response (BOM and semicolon separator)."""
    return list(csv.reader(io.StringIO(response.text.removeprefix("﻿")), delimiter=";"))


def members_section(html: str) -> str:
    """Return the HTML of the members card of the stats page."""
    marker = 'aria-labelledby="stats-members-heading"'
    assert marker in html, "the response is not the full stats page"
    return html.split(marker)[1].split("</section>")[0]


def add_record(session: Session, person_ids: list[int], **overrides: object) -> records.Record:
    """Create a record for the given people with optional field overrides."""
    values: dict[str, object] = {
        "kind": "meeting",
        "date": dt.date(2026, 11, 10),
        "duration_min": 60,
        "person_ids": person_ids,
        "description": "Weekly sync",
    }
    values.update(overrides)
    return records.create_record(session, records.RecordInput.model_validate(values), lambda: NOW)


@pytest.fixture
def people(session: Session) -> dict[str, int]:
    """Create Ana, Luis and Eva, a meeting of the three and an emergency of Eva."""
    ids = {name: catalog.create_person(session, name).id for name in ("Ana", "Eva", "Luis")}
    with_area = add_record(
        session,
        list(ids.values()),
        requester="Gerencia ",
    )
    set_record_area(session, with_area.id, insert_area(session, "Support"))
    add_record(session, [ids["Eva"]], kind="emergency", duration_min=30, date=dt.date(2026, 11, 12))
    return ids


def test_stats_without_parameters_shows_the_current_month(
    new_client: ClientFactory, people: dict[str, int], session: Session
):
    add_record(session, [people["Ana"]], date=dt.date(2026, 10, 31))

    client = client_at_now(new_client)
    response = client.get(STATS_PATH)
    export = client.get(EXPORT_PATH, params={"section": "by_member"})

    assert response.status_code == OK_STATUS
    assert selected_period(response.text) == "current_month"
    assert "section=by_kind&amp;period=current_month" in response.text
    assert read_csv(export)[1] == ["Ana", "Activa", "1", "60", "60", "0", "0"]
    assert read_csv(export)[2] == ["Eva", "Activa", "2", "90", "60", "30", "0"]


def selected_period(html: str) -> str | None:
    """Return the value of the selected option of the period select, if any."""
    selected = [
        option["attrs"]["value"]
        for option in parse_elements(html, "option")
        if "selected" in option["attrs"]
        and option["parent"][0] == "select"
        and option["parent"][1].get("name") == "period"
    ]
    assert len(selected) <= 1
    return selected[0] if selected else None


def test_current_week_period_runs_from_monday_to_sunday(
    new_client: ClientFactory, session: Session
):
    ana = catalog.create_person(session, "Ana").id
    add_record(session, [ana], date=dt.date(2026, 11, 15))
    add_record(session, [ana], date=dt.date(2026, 11, 16), duration_min=30)
    client = client_at_now(new_client)
    params = {"period": "current_week", "section": "by_member"}

    page = client.get(STATS_PATH, params={"period": "current_week"})
    export = client.get(EXPORT_PATH, params=params)

    assert selected_period(page.text) == "current_week"
    assert "section=by_kind&amp;period=current_week" in page.text
    assert export.headers["content-disposition"] == (
        'attachment; filename="estadisticas_by_member_2026-11-16_2026-11-22.csv"'
    )
    assert read_csv(export)[1] == ["Ana", "Activa", "1", "30", "30", "0", "0"]


def test_current_year_period_covers_the_whole_year_and_every_iso_week(new_client: ClientFactory):
    client = client_at_now(new_client)

    export = client.get(EXPORT_PATH, params={"period": "current_year", "section": "weekly"})

    table = read_csv(export)
    assert export.headers["content-disposition"] == (
        'attachment; filename="estadisticas_weekly_2026-01-01_2026-12-31.csv"'
    )
    assert len(table) - 1 == WEEKS_IN_2026_RANGE
    assert table[1][0] == "2025-12-29"
    assert table[-1][0] == "2026-12-28"


def test_period_select_offers_the_three_calendar_periods_without_all(
    new_client: ClientFactory,
):
    response = client_at_now(new_client).get(STATS_PATH, params=PERIOD)

    select = PERIOD_SELECT_PATTERN.search(response.text)
    assert select is not None
    options = [(value, label.strip()) for value, label in OPTION_PATTERN.findall(select.group(1))]
    assert options == PERIOD_OPTIONS


def test_stats_page_shows_every_table_with_decimal_comma_percentages(
    new_client: ClientFactory, people: dict[str, int]
):
    response = client_at_now(new_client).get(STATS_PATH, params=PERIOD)

    assert response.status_code == OK_STATUS
    for text in (
        "85,7 %",
        "14,3 %",
        "Estadísticas",
        "Reunión",
        "gerencia",
        "2026-11-09",
        "Ana",
        "Luis",
        "Eva",
    ):
        assert text in response.text
    assert "85.7" not in response.text
    assert 'id="member-detail"' not in response.text
    assert "/stats/export.csv?section=by_kind&amp;period=current_month" in response.text


def test_stats_page_does_not_show_areas(new_client: ClientFactory, people: dict[str, int]):
    response = client_at_now(new_client).get(STATS_PATH, params=PERIOD)

    assert response.status_code == OK_STATUS
    assert AREAS_HEADING_TEXT not in response.text
    assert NO_AREA_TEXT not in response.text
    assert "Support" not in response.text


def test_stats_page_links_every_section_except_areas(
    new_client: ClientFactory, people: dict[str, int]
):
    response = client_at_now(new_client).get(STATS_PATH, params=PERIOD)

    assert "section=areas" not in response.text
    for section in SECTION_HEADERS:
        assert f"section={section}&amp;" in response.text


def test_export_rejects_the_removed_areas_section(
    new_client: ClientFactory, people: dict[str, int]
):
    response = client_at_now(new_client).get(EXPORT_PATH, params={**PERIOD, "section": "areas"})

    assert response.status_code == BAD_REQUEST_STATUS
    assert INVALID_SECTION_TEXT in response.text


def test_stats_page_does_not_show_the_issues_table(
    new_client: ClientFactory, people: dict[str, int]
):
    response = client_at_now(new_client).get(STATS_PATH, params=PERIOD)

    assert response.status_code == OK_STATUS
    assert ISSUES_HEADING_TEXT not in response.text
    assert BLOCKED_HEADING_TEXT not in response.text
    assert "section=issues" not in response.text


def test_export_rejects_the_removed_issues_section(
    new_client: ClientFactory, people: dict[str, int]
):
    response = client_at_now(new_client).get(EXPORT_PATH, params={**PERIOD, "section": "issues"})

    assert response.status_code == BAD_REQUEST_STATUS
    assert ui_messages.INVALID_SECTION_ERROR in response.text


def test_stats_sections_do_not_include_issues():
    assert "issues" not in {section.value for section in routes_stats.StatsSection}


@pytest.mark.parametrize("name", ["ISSUES_HEADING", "ISSUE_HEADING", "BLOCKED_HEADING"])
def test_issue_texts_were_removed(name: str):
    assert not hasattr(ui_messages, name)


def test_stats_page_for_an_empty_period_shows_zeros_without_errors(
    new_client: ClientFactory,
):
    response = client_at_now(new_client).get(STATS_PATH, params=PERIOD)

    assert response.status_code == OK_STATUS
    assert "0,0 %" in response.text


@pytest.mark.parametrize("period", ["all", "last_week", "<script>"])
def test_stats_rejects_periods_that_are_not_offered(new_client: ClientFactory, period: str):
    response = client_at_now(new_client).get(STATS_PATH, params={"period": period})

    assert response.status_code == BAD_REQUEST_STATUS
    assert INVALID_PERIOD_TEXT in response.text
    assert "<script>" not in response.text
    assert "<article" not in response.text
    assert "<html" in response.text


def test_stats_blank_period_is_the_current_month(new_client: ClientFactory):
    response = client_at_now(new_client).get(STATS_PATH, params={"period": ""})

    assert response.status_code == OK_STATUS
    assert selected_period(response.text) == "current_month"


def test_stats_ignores_the_removed_from_and_to_parameters(new_client: ClientFactory):
    client = client_at_now(new_client)

    garbage = client.get(STATS_PATH, params={"from": "hola", "to": "2020-01-01"})
    with_period = client.get(STATS_PATH, params={"from": "2026-01-01", "period": "current_week"})

    assert garbage.status_code == OK_STATUS
    assert selected_period(garbage.text) == "current_month"
    assert with_period.status_code == OK_STATUS
    assert selected_period(with_period.text) == "current_week"
    assert 'name="from"' not in with_period.text
    assert 'name="to"' not in with_period.text


@pytest.mark.parametrize("person_id", ["abc", "1.5"])
@pytest.mark.parametrize("headers", [{}, HTMX_HEADERS], ids=["page", "htmx"])
def test_stats_rejects_person_ids_that_are_not_integers(
    new_client: ClientFactory, people: dict[str, int], person_id: str, headers: dict[str, str]
):
    response = client_at_now(new_client).get(
        STATS_PATH, params={**PERIOD, "person_id": person_id}, headers=headers
    )

    assert response.status_code == BAD_REQUEST_STATUS
    assert INVALID_PERSON_TEXT in response.text


def test_stats_person_that_does_not_exist_falls_back_to_everyone(
    new_client: ClientFactory, people: dict[str, int]
):
    response = client_at_now(new_client).get(
        STATS_PATH, params={**PERIOD, "person_id": MISSING_PERSON_ID}
    )

    assert response.status_code == OK_STATUS
    assert INVALID_PERSON_TEXT not in response.text
    assert all(name in members_section(response.text) for name in people)


def test_htmx_request_with_person_returns_the_full_page_with_only_that_member(
    new_client: ClientFactory, people: dict[str, int]
):
    params = {**PERIOD, "person_id": str(people["Eva"])}

    response = client_at_now(new_client).get(STATS_PATH, params=params, headers=HTMX_HEADERS)

    members = members_section(response.text)
    assert response.status_code == OK_STATUS
    assert "<html" in response.text
    assert "<h1>Estadísticas</h1>" in response.text
    assert response.text.count('id="stats-results"') == 1
    assert "Eva" in members
    assert "Ana" not in members
    assert "Luis" not in members
    assert "30 min (33,3 %)" in members


def test_htmx_request_with_blank_person_returns_every_member(
    new_client: ClientFactory, people: dict[str, int]
):
    params = {**PERIOD, "person_id": ""}

    response = client_at_now(new_client).get(STATS_PATH, params=params, headers=HTMX_HEADERS)

    assert "<html" in response.text
    assert all(name in members_section(response.text) for name in people)


def test_htmx_request_without_person_returns_the_full_page(
    new_client: ClientFactory, people: dict[str, int]
):
    response = client_at_now(new_client).get(STATS_PATH, params=PERIOD, headers=HTMX_HEADERS)

    assert "<html" in response.text


def test_page_with_person_shows_only_that_member_but_lists_everyone_in_the_selector(
    new_client: ClientFactory, people: dict[str, int]
):
    params = {**PERIOD, "person_id": str(people["Luis"])}

    response = client_at_now(new_client).get(STATS_PATH, params=params)

    assert response.status_code == OK_STATUS
    detail = members_section(response.text)
    assert "Luis" in detail
    assert "Ana" not in detail
    assert f'<option value="{people["Ana"]}"' in response.text
    assert f'<option value="{people["Luis"]}" selected' in response.text


@pytest.fixture
def october_inactive(session: Session, people: dict[str, int]) -> int:
    """Create an inactive person whose only record is in October 2026."""
    person_id = catalog.create_person(session, "Zoe").id
    add_record(session, [person_id], date=dt.date(2026, 10, 5))
    catalog.deactivate_person(session, person_id)
    return person_id


def person_select_options(html: str) -> list[tuple[str, bool]]:
    """Return the (value, selected) pairs of the person select of the filter."""
    return [
        (option["attrs"]["value"], "selected" in option["attrs"])
        for option in parse_elements(html, "option")
        if option["parent"][1].get("name") == "person_id"
    ]


@pytest.mark.parametrize("headers", [{}, HTMX_HEADERS], ids=["page", "htmx"])
def test_person_outside_the_period_falls_back_to_everyone(
    new_client: ClientFactory, people: dict[str, int], october_inactive: int, headers: dict
):
    params = {**PERIOD, "person_id": str(october_inactive)}

    response = client_at_now(new_client).get(STATS_PATH, params=params, headers=headers)

    options = person_select_options(response.text)
    assert response.status_code == OK_STATUS
    assert all(name in members_section(response.text) for name in people)
    assert "c-alert--danger" not in response.text
    assert ("", True) in options
    assert str(october_inactive) not in [value for value, _ in options]
    assert [value for value, selected in options if selected] == [""]


@pytest.mark.parametrize(("period", "listed"), [("current_year", True), ("current_week", False)])
def test_period_change_updates_the_people_of_the_person_select(
    new_client: ClientFactory,
    people: dict[str, int],
    october_inactive: int,
    period: str,
    listed: bool,
):
    response = client_at_now(new_client).get(
        STATS_PATH, params={"period": period}, headers=HTMX_HEADERS
    )

    values = [value for value, _ in person_select_options(response.text)]
    assert (str(october_inactive) in values) is listed


def test_htmx_person_inside_the_period_is_selected_and_alone_in_the_table(
    new_client: ClientFactory, people: dict[str, int]
):
    params = {**PERIOD, "person_id": str(people["Eva"])}

    response = client_at_now(new_client).get(STATS_PATH, params=params, headers=HTMX_HEADERS)

    selected = [value for value, chosen in person_select_options(response.text) if chosen]
    members = members_section(response.text)
    assert selected == [str(people["Eva"])]
    assert "Eva" in members
    assert "Ana" not in members


def test_stats_page_has_a_single_results_container_and_no_member_detail(
    new_client: ClientFactory, people: dict[str, int]
):
    response = client_at_now(new_client).get(STATS_PATH, params=PERIOD)

    assert response.text.count('id="stats-results"') == 1
    assert "member-detail" not in response.text


def test_routes_stats_has_no_member_partial_template():
    assert not hasattr(routes_stats, "MEMBER_TEMPLATE")


def test_menu_links_to_the_stats_screen(new_client: ClientFactory):
    response = new_client().get("/records")

    assert 'href="/stats"' in response.text


@pytest.mark.parametrize("section", list(SECTION_HEADERS))
def test_export_writes_each_section_with_spanish_headers(
    new_client: ClientFactory, people: dict[str, int], section: str
):
    response = client_at_now(new_client).get(EXPORT_PATH, params={**PERIOD, "section": section})

    table = read_csv(response)
    assert response.status_code == OK_STATUS
    assert response.content.startswith(BOM_BYTES)
    assert response.headers["content-type"].startswith("text/csv")
    assert table[0] == SECTION_HEADERS[section]
    assert table[1] == SECTION_FIRST_ROW[section]


def test_export_by_member_has_one_row_per_person(new_client: ClientFactory, people: dict[str, int]):
    response = client_at_now(new_client).get(EXPORT_PATH, params={**PERIOD, "section": "by_member"})

    assert read_csv(response)[1:] == [
        ["Ana", "Activa", "1", "60", "60", "0", "0"],
        ["Eva", "Activa", "2", "90", "60", "30", "0"],
        ["Luis", "Activa", "1", "60", "60", "0", "0"],
    ]


def test_export_names_the_file_after_section_and_period(
    new_client: ClientFactory, people: dict[str, int]
):
    response = client_at_now(new_client).get(EXPORT_PATH, params={**PERIOD, "section": "by_kind"})

    assert response.status_code == OK_STATUS
    assert response.headers["content-disposition"] == (
        'attachment; filename="estadisticas_by_kind_2026-11-01_2026-11-30.csv"'
    )


def test_export_uses_the_current_month_when_no_period_is_given(new_client: ClientFactory):
    response = client_at_now(new_client).get(EXPORT_PATH, params={"section": "weekly"})

    assert response.status_code == OK_STATUS
    assert response.headers["content-disposition"] == (
        'attachment; filename="estadisticas_weekly_2026-11-01_2026-11-30.csv"'
    )


def test_export_ignores_the_removed_from_and_to_parameters(new_client: ClientFactory):
    params = {"section": "weekly", "from": "hola", "to": "2020-01-01"}

    response = client_at_now(new_client).get(EXPORT_PATH, params=params)

    assert response.status_code == OK_STATUS
    assert "2026-11-01_2026-11-30" in response.headers["content-disposition"]


def test_export_neutralizes_formulas_in_text_cells(new_client: ClientFactory, session: Session):
    ana = catalog.create_person(session, "Ana")
    add_record(session, [ana.id], requester="=cmd")

    response = client_at_now(new_client).get(
        EXPORT_PATH, params={**PERIOD, "section": "requesters"}
    )

    assert response.status_code == OK_STATUS
    assert read_csv(response)[1][0] == "'=cmd"


@pytest.mark.parametrize("section", ["foo", ""])
def test_export_rejects_unknown_sections(new_client: ClientFactory, section: str):
    response = client_at_now(new_client).get(EXPORT_PATH, params={**PERIOD, "section": section})

    assert response.status_code == BAD_REQUEST_STATUS
    assert INVALID_SECTION_TEXT in response.text


@pytest.mark.parametrize("period", ["all", "last_week"])
def test_export_rejects_periods_that_are_not_offered(new_client: ClientFactory, period: str):
    params = {"period": period, "section": "by_kind"}

    response = client_at_now(new_client).get(EXPORT_PATH, params=params)

    assert response.status_code == BAD_REQUEST_STATUS
    assert INVALID_PERIOD_TEXT in response.text


def test_stats_without_people_says_there_is_no_data(new_client: ClientFactory):
    response = client_at_now(new_client).get(STATS_PATH, params=PERIOD)

    assert "Sin datos en el período." in members_section(response.text)


def get_without_server_error(
    client: TestClient, path: str, params: dict[str, str]
) -> httpx.Response:
    """GET a path, failing the test if the app raises instead of answering."""
    try:
        return client.get(path, params=params)
    except Exception as error:
        pytest.fail(f"{path} raised {type(error).__name__}: {error}")


@pytest.mark.parametrize("path", [STATS_PATH, EXPORT_PATH])
def test_period_that_overflows_the_calendar_is_a_400(new_client: ClientFactory, path: str):
    client = new_client()
    client.app.dependency_overrides[deps.get_clock] = fixed_clock(END_OF_CALENDAR)  # type: ignore[attr-defined]
    params = {"period": "current_week", "section": "weekly"}

    response = get_without_server_error(client, path, params)

    assert response.status_code == BAD_REQUEST_STATUS
    assert INVALID_PERIOD_TEXT in response.text


def test_ui_messages_dropped_the_date_texts_and_routes_the_default_range():
    for name in (
        "DATE_FROM_LABEL",
        "DATE_TO_LABEL",
        "PERIOD_ORDER_ERROR",
        "PERIOD_TOO_LONG_ERROR",
        "INVALID_STATS_DATE_ERROR",
    ):
        assert not hasattr(ui_messages, name)
    assert not hasattr(routes_stats, "DEFAULT_RANGE_DAYS")


def test_stats_has_no_jira_filter_constants_left():
    for name in ("STATS_FILTERS", "FILTER_OPTION_LABELS", "JiraFilterQuery", "_jira_filter"):
        assert not hasattr(routes_stats, name)
    for name in ("FILTER_OPTION_RANGE", "JIRA_FILTER_LABEL"):
        assert not hasattr(ui_messages, name)
    assert routes_stats.STATS_JIRA_FILTER.value == "range"


FILTER_NAMES = ["period", "person_id"]
FORM_HTMX_ATTRIBUTES = {
    "hx-get": "/stats",
    "hx-trigger": "change",
    "hx-target": "#stats-results",
    "hx-select": "#stats-results",
    "hx-swap": "outerHTML",
    "hx-push-url": "true",
    "hx-select-oob": "#stats-person-filter",
}
PERSON_SELECT_ID = "stats-person-filter"
FILTER_NAMES_SORTED = sorted(FILTER_NAMES)


def stats_filter_form(html: str) -> dict:
    """Return the single GET form that posts to the stats path."""
    forms = [
        form
        for form in parse_elements(html, "form")
        if form["attrs"].get("action") == STATS_PATH and form["attrs"].get("method") == "get"
    ]
    assert len(forms) == 1
    return forms[0]


def inside_stats_filter(element: dict) -> bool:
    """Whether ``element`` is a descendant of the stats filter form."""
    return any(
        tag == "form" and attrs.get("action") == STATS_PATH and attrs.get("method") == "get"
        for tag, attrs in element["ancestors"]
    )


def filter_controls(html: str) -> list[dict]:
    """Return the inputs and selects of the stats filter."""
    return [
        control
        for tag in ("input", "select")
        for control in parse_elements(html, tag)
        if inside_stats_filter(control)
    ]


def test_stats_filter_uses_the_compact_form_class_keeping_method_and_action(
    new_client: ClientFactory, people: dict[str, int]
):
    response = client_at_now(new_client).get(STATS_PATH, params=PERIOD)

    attributes = stats_filter_form(response.text)["attrs"]
    assert has_class(attributes, "c-form")
    assert has_class(attributes, "c-form--toolbar")
    assert attributes["method"] == "get"
    assert attributes["action"] == STATS_PATH


def test_stats_filter_labels_are_fields_inside_one_toolbar_row(
    new_client: ClientFactory, people: dict[str, int]
):
    response = client_at_now(new_client).get(STATS_PATH, params=PERIOD)

    labels = [
        label for label in parse_elements(response.text, "label") if inside_stats_filter(label)
    ]
    assert len(labels) == len(FILTER_NAMES)
    for label in labels:
        assert has_class(label["attrs"], "c-field")
        assert label["parent"][0] == "div"
        assert has_class(label["parent"][1], "c-row")
        assert has_class(label["parent"][1], "c-row--toolbar")
    names = [control["attrs"]["name"] for control in filter_controls(response.text)]
    assert sorted(names) == sorted(FILTER_NAMES)


def test_stats_form_filters_with_htmx_outside_the_results(
    new_client: ClientFactory, people: dict[str, int]
):
    response = client_at_now(new_client).get(STATS_PATH, params=PERIOD)

    form = stats_filter_form(response.text)
    results = parse_elements(response.text, "div")
    assert form["attrs"]["method"] == "get"
    assert form["attrs"]["action"] == STATS_PATH
    for name, value in FORM_HTMX_ATTRIBUTES.items():
        assert form["attrs"].get(name) == value
    assert not any(attrs.get("id") == "stats-results" for _, attrs in form["ancestors"]), (
        "the form must not be inside the results"
    )
    assert any(div["attrs"].get("id") == "stats-results" for div in results)


def test_stats_person_select_has_an_id_and_no_htmx_attributes(
    new_client: ClientFactory, people: dict[str, int]
):
    response = client_at_now(new_client).get(STATS_PATH, params=PERIOD)

    select = next(c for c in filter_controls(response.text) if c["attrs"]["name"] == "person_id")
    assert select["attrs"]["id"] == PERSON_SELECT_ID
    assert [name for name in select["attrs"] if name.startswith("hx-")] == []
    assert not any(attrs.get("id") == "stats-results" for _, attrs in select["ancestors"]), (
        "the select must not be inside the results"
    )
    assert select["parent"][0] == "label"
    assert has_class(select["parent"][1], "c-field")


def test_stats_filter_button_sits_inside_noscript_in_the_actions_of_the_same_row(
    new_client: ClientFactory, people: dict[str, int]
):
    response = client_at_now(new_client).get(STATS_PATH, params=PERIOD)

    buttons = [b for b in parse_elements(response.text, "button") if inside_stats_filter(b)]
    assert len(buttons) == 1
    assert buttons[0]["attrs"].get("type") == "submit"
    assert has_class(buttons[0]["attrs"], "c-btn")
    assert has_class(buttons[0]["attrs"], "c-btn--primary")
    assert buttons[0]["parent"][0] == "div"
    assert has_class(buttons[0]["parent"][1], "c-actions")
    assert buttons[0]["ancestors"][-2][0] == "noscript"
    assert has_class(buttons[0]["ancestors"][-3][1], "c-row--toolbar")


def test_stats_filter_marks_the_selected_period_and_person(
    new_client: ClientFactory, people: dict[str, int]
):
    params = {**PERIOD, "person_id": str(people["Eva"]), "jira_filter": "week"}

    response = client_at_now(new_client).get(STATS_PATH, params=params)

    selected = {
        option["parent"][1]["name"]: option["attrs"]["value"]
        for option in parse_elements(response.text, "option")
        if "selected" in option["attrs"] and inside_stats_filter(option)
    }
    assert selected == {
        "period": "current_month",
        "person_id": str(people["Eva"]),
    }
    assert f'<option value="{people["Eva"]}" selected>' in response.text
    assert has_class(stats_filter_form(response.text)["attrs"], "c-form")


def test_stats_filter_without_a_report_has_the_person_select_with_only_everyone(
    new_client: ClientFactory,
):
    response = client_at_now(new_client).get(STATS_PATH, params={"period": "all"})

    assert response.status_code == BAD_REQUEST_STATUS
    names = [control["attrs"]["name"] for control in filter_controls(response.text)]
    assert sorted(names) == FILTER_NAMES_SORTED
    assert has_class(stats_filter_form(response.text)["attrs"], "c-form")
    assert person_select_options(response.text) == [("", True)]


def test_stats_filter_without_a_report_keeps_the_htmx_attributes_with_htmx(
    new_client: ClientFactory,
):
    response = client_at_now(new_client).get(
        STATS_PATH, params={"period": "all"}, headers=HTMX_HEADERS
    )

    form = stats_filter_form(response.text)
    assert response.status_code == BAD_REQUEST_STATUS
    for name, value in FORM_HTMX_ATTRIBUTES.items():
        assert form["attrs"].get(name) == value
    assert person_select_options(response.text) == [("", True)]


def test_stats_filter_escapes_the_invalid_period_value(new_client: ClientFactory):
    response = client_at_now(new_client).get(STATS_PATH, params={"period": SCRIPT})

    assert response.status_code == BAD_REQUEST_STATUS
    assert SCRIPT not in response.text
    assert has_class(stats_filter_form(response.text)["attrs"], "c-form")


def test_stats_short_columns_do_not_wrap(new_client: ClientFactory, people: dict[str, int]):
    response = client_at_now(new_client).get(STATS_PATH, params=PERIOD)

    for cell in ("Reunión", "180", "85,7 %", "2026-11-09", "Activa", "60", "30"):
        assert f'<td class="c-nowrap">{cell}</td>' in response.text
    assert '<td class="c-nowrap">gerencia</td>' not in response.text


def test_stats_member_names_do_not_wrap(new_client: ClientFactory, people: dict[str, int]):
    response = client_at_now(new_client).get(STATS_PATH, params=PERIOD)

    for name in people:
        assert f'<td class="c-nowrap">{name}</td>' in response.text
