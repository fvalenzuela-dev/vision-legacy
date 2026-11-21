import csv
import datetime as dt
import io
from collections.abc import Callable

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from area_sql import insert_area, set_record_area
from radar_equipo.domain import catalog, records
from radar_equipo.web import deps, routes_stats, ui_messages

type ClientFactory = Callable[[], TestClient]

OK_STATUS = 200
BAD_REQUEST_STATUS = 400
STATS_PATH = "/stats"
EXPORT_PATH = "/stats/export.csv"
HTMX_HEADERS = {"HX-Request": "true"}
NOW = dt.datetime(2026, 11, 20, 15, 0)
PERIOD = {"from": "2026-11-01", "to": "2026-11-30"}
DEFAULT_FROM = "2026-10-22"
DEFAULT_TO = "2026-11-20"
BOM_BYTES = b"\xef\xbb\xbf"
ORDER_ERROR_TEXT = "La fecha «Desde» no puede ser posterior a «Hasta»."
INVALID_DATE_TEXT = "Las fechas no son válidas. Use el formato AAAA-MM-DD."
TOO_LONG_TEXT = "El período no puede superar 731 días."
INVALID_PERSON_TEXT = "La persona elegida no es válida."
INVALID_SECTION_TEXT = "La sección elegida no existe."
MISSING_PERSON_ID = "999"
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


def test_stats_without_parameters_shows_the_last_thirty_days_up_to_today(
    new_client: ClientFactory,
):
    response = client_at_now(new_client).get(STATS_PATH)

    assert response.status_code == OK_STATUS
    assert f'name="from" value="{DEFAULT_FROM}"' in response.text
    assert f'name="to" value="{DEFAULT_TO}"' in response.text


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
    assert 'id="member-detail"' in response.text
    assert (
        "/stats/export.csv?section=by_kind&amp;from=2026-11-01&amp;to=2026-11-30" in response.text
    )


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


@pytest.mark.parametrize(
    ("params", "message"),
    [
        ({"from": "2026-11-10", "to": "2026-11-01"}, ORDER_ERROR_TEXT),
        ({"from": "hola"}, INVALID_DATE_TEXT),
        ({"to": "2026-13-45"}, INVALID_DATE_TEXT),
        ({"from": "2020-01-01", "to": "2026-11-01"}, TOO_LONG_TEXT),
    ],
)
def test_stats_rejects_invalid_periods_with_a_spanish_message(
    new_client: ClientFactory, params: dict[str, str], message: str
):
    response = client_at_now(new_client).get(STATS_PATH, params=params)

    assert response.status_code == BAD_REQUEST_STATUS
    assert message in response.text
    assert "<html" in response.text


def test_stats_rejects_person_filters_that_are_not_valid(
    new_client: ClientFactory, people: dict[str, int]
):
    client = client_at_now(new_client)

    not_a_number = client.get(STATS_PATH, params={**PERIOD, "person_id": "abc"})
    missing = client.get(STATS_PATH, params={**PERIOD, "person_id": MISSING_PERSON_ID})

    assert not_a_number.status_code == BAD_REQUEST_STATUS
    assert missing.status_code == BAD_REQUEST_STATUS
    assert INVALID_PERSON_TEXT in not_a_number.text
    assert INVALID_PERSON_TEXT in missing.text


def test_htmx_request_with_person_returns_only_that_members_partial(
    new_client: ClientFactory, people: dict[str, int]
):
    params = {**PERIOD, "person_id": str(people["Eva"])}

    response = client_at_now(new_client).get(STATS_PATH, params=params, headers=HTMX_HEADERS)

    assert response.status_code == OK_STATUS
    assert "<html" not in response.text
    assert "Eva" in response.text
    assert "Ana" not in response.text
    assert "Luis" not in response.text
    assert "30 min (33,3 %)" in response.text


def test_htmx_request_with_blank_person_returns_every_member(
    new_client: ClientFactory, people: dict[str, int]
):
    params = {**PERIOD, "person_id": ""}

    response = client_at_now(new_client).get(STATS_PATH, params=params, headers=HTMX_HEADERS)

    assert "<html" not in response.text
    assert all(name in response.text for name in people)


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
    detail = response.text.split('id="member-detail"')[1].split("</section>")[0]
    assert "Luis" in detail
    assert "Ana" not in detail
    assert f'<option value="{people["Ana"]}"' in response.text
    assert f'<option value="{people["Luis"]}" selected' in response.text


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


def test_export_uses_the_default_period_when_none_is_given(
    new_client: ClientFactory,
):
    response = client_at_now(new_client).get(EXPORT_PATH, params={"section": "weekly"})

    assert response.status_code == OK_STATUS
    assert f"{DEFAULT_FROM}_{DEFAULT_TO}" in response.headers["content-disposition"]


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


@pytest.mark.parametrize(
    ("params", "message"),
    [
        ({"from": "2026-11-10", "to": "2026-11-01"}, ORDER_ERROR_TEXT),
        ({"from": "hola"}, INVALID_DATE_TEXT),
    ],
)
def test_export_rejects_invalid_periods(
    new_client: ClientFactory, params: dict[str, str], message: str
):
    response = client_at_now(new_client).get(EXPORT_PATH, params={**params, "section": "by_kind"})

    assert response.status_code == BAD_REQUEST_STATUS
    assert message in response.text


def test_stats_without_people_says_there_is_no_data(new_client: ClientFactory):
    response = client_at_now(new_client).get(STATS_PATH, params=PERIOD)

    detail = response.text.split('id="member-detail"')[1].split("</section>")[0]
    assert "Sin datos en el período." in detail


def get_without_server_error(
    client: TestClient, path: str, params: dict[str, str]
) -> httpx.Response:
    """GET a path, failing the test if the app raises instead of answering."""
    try:
        return client.get(path, params=params)
    except Exception as error:
        pytest.fail(f"{path} raised {type(error).__name__}: {error}")


@pytest.mark.parametrize("path", [STATS_PATH, EXPORT_PATH])
def test_period_that_would_start_before_the_first_calendar_day_is_a_400(
    new_client: ClientFactory, path: str
):
    params = {"to": "0001-01-10", "section": "weekly"}

    response = get_without_server_error(client_at_now(new_client), path, params)

    assert response.status_code == BAD_REQUEST_STATUS
    assert INVALID_DATE_TEXT in response.text


@pytest.mark.parametrize("path", [STATS_PATH, EXPORT_PATH])
def test_period_at_the_end_of_the_calendar_is_answered_normally(
    new_client: ClientFactory, path: str
):
    params = {"from": "9999-12-28", "to": "9999-12-31", "section": "weekly"}

    response = get_without_server_error(client_at_now(new_client), path, params)

    assert response.status_code == OK_STATUS
