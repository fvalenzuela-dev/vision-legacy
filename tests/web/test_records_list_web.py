import csv
import datetime as dt
import io
import re
from collections.abc import Callable

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from area_sql import insert_area, read_record_area, set_record_area
from html_tree import has_class, parse_elements, without_theme_form
from issue_sql import insert_record_issue, read_record_issues
from radar_equipo.domain import catalog, records
from radar_equipo.models import Record
from radar_equipo.web import deps

type ClientFactory = Callable[[], TestClient]

OK_STATUS = 200
SEE_OTHER_STATUS = 303
BAD_REQUEST_STATUS = 400
FORBIDDEN_STATUS = 403
NOT_FOUND_STATUS = 404
UNPROCESSABLE_STATUS = 422
LIST_PATH = "/records"
EXPORT_PATH = "/records/export.csv"
NOW = dt.datetime(2026, 3, 1, 12, 0)
LATER = dt.datetime(2026, 3, 5, 9, 30)
MISSING_ID = 999
PAGE_SIZE = 50
BOM_BYTES = b"\xef\xbb\xbf"
CSV_HEADERS = [
    "Fecha",
    "Tipo",
    "Duración (min)",
    "Personas",
    "Solicitante",
    "Impacto",
    "Descripción",
]
LEGACY_ISSUE_KEY = "PROJ-9"
LEGACY_RELATION = "blocked"
ISSUE_HEADER = "Issues de Jira"
FILTER_TRIGGER = 'hx-trigger="change"'
ISSUE_FILTER_MARKERS = ('name="issue_key"', 'id="issue_key"', "from:#issue_key")
UPDATED_REDIRECT = "/records?done=updated"
DELETED_REDIRECT = "/records?done=deleted"
UPDATED_NOTICE = "El registro se actualizó correctamente."
DELETED_NOTICE = "El registro se eliminó correctamente."
CONFIRM_TEXT = "¿Eliminar este registro?"
INVALID_DURATION_TEXT = "La duración debe estar entre 1 y 1440 minutos."
AREA_FIELD = 'name="area"'
AREA_DATALIST = '<datalist id="areas-list"'
INACTIVE_PERSON_TEXT = "Seleccione solo personas activas."
EMPTY_TEXT = "No hay registros para los filtros elegidos."
NEXT_PAGE_LINK = "page=2"
PREVIOUS_PAGE_LINK = "page=1"
FILTER_FORM_ATTRIBUTES = {
    "method": "get",
    "action": "/records",
    "hx-get": "/records",
    "hx-target": "#records-table",
    "hx-trigger": "change",
    "hx-push-url": "true",
}
FILTER_CONTROL_NAMES = ["period", "kind", "person_id"]
PERIOD_OPTIONS = [
    ("current_week", "Semana actual"),
    ("current_month", "Mes actual"),
    ("current_year", "Año actual"),
    ("all", "Todos"),
]
LEGACY_DATE_PARAMS = {"date_from": "2026-03-01", "date_to": "2026-03-31"}
INVALID_PERIODS = ["week", "CURRENT_WEEK", "last_year"]
SANTIAGO_NEW_YEAR_EVE_UTC = dt.datetime(2026, 1, 1, 2, 0)
OPEN_ENDED_FILENAME = 'attachment; filename="registros_inicio_fin.csv"'
SCRIPT = "<script>alert(1)</script>"
ESCAPED_SCRIPT = "&lt;script&gt;alert(1)&lt;/script&gt;"


def fixed_clock(moment: dt.datetime) -> Callable[[], Callable[[], dt.datetime]]:
    """Build a dependency override that makes the app clock return ``moment``."""
    return lambda: lambda: moment


def add_record(session: Session, person_ids: list[int], **overrides: object) -> Record:
    """Create a record for the given people with optional field overrides."""
    values: dict[str, object] = {
        "kind": "meeting",
        "date": dt.date(2026, 3, 10),
        "duration_min": 30,
        "person_ids": person_ids,
        "description": "Weekly sync",
    }
    values.update(overrides)
    data = records.RecordInput.model_validate(values)
    return records.create_record(session, data, clock=lambda: NOW)


def post_form(
    client: TestClient, app_url: str, path: str, data: dict[str, str | list[str]] | None = None
) -> httpx.Response:
    """POST a form with the app ``Origin`` without following redirects."""
    return client.post(path, data=data or {}, headers={"Origin": app_url}, follow_redirects=False)


def edit_form(person_id: int, **overrides: str | list[str]) -> dict[str, str | list[str]]:
    """Build the data of a valid edit form for one person."""
    data: dict[str, str | list[str]] = {
        "kind": "emergency",
        "date": "2026-03-12",
        "duration_min": "45",
        "person_ids": [str(person_id)],
        "requester": "",
        "impact": "",
        "description": "Edited description",
    }
    data.update(overrides)
    return data


def read_csv(response: httpx.Response) -> list[list[str]]:
    """Parse the CSV body of a response (BOM and semicolon separator)."""
    return list(csv.reader(io.StringIO(response.text.removeprefix("﻿")), delimiter=";"))


def stored(session: Session, record_id: int) -> Record:
    """Read a record straight from the database."""
    session.expire_all()
    record = session.scalars(select(Record).where(Record.id == record_id)).one()
    return record


def test_list_shows_every_active_record_in_a_full_page(new_client: ClientFactory, session: Session):
    ana = catalog.create_person(session, "Ana Activa")
    add_record(session, [ana.id], description="Visible record")

    response = new_client().get(LIST_PATH)

    assert response.status_code == OK_STATUS
    assert "<html" in response.text
    assert "Visible record" in response.text
    assert "Ana Activa" in response.text
    assert 'id="records-table"' in response.text


def test_list_filters_by_kind_and_person(new_client: ClientFactory, session: Session):
    ana = catalog.create_person(session, "Ana Activa")
    luis = catalog.create_person(session, "Luis Lopez")
    add_record(session, [ana.id], kind="emergency", description="Match record")
    add_record(session, [luis.id], kind="emergency", description="Other person")
    add_record(session, [ana.id], kind="meeting", description="Other kind")

    response = new_client().get(LIST_PATH, params={"kind": "emergency", "person_id": ana.id})

    assert "Match record" in response.text
    assert "Other person" not in response.text
    assert "Other kind" not in response.text


def client_at(new_client: ClientFactory, moment: dt.datetime = NOW) -> TestClient:
    """Build a client whose app clock is fixed at ``moment`` (UTC)."""
    client = new_client()
    client.app.dependency_overrides[deps.get_clock] = fixed_clock(moment)
    return client


def add_dated(session: Session, person_id: int, day: dt.date, **overrides: object) -> Record:
    """Create a record on ``day`` described by its ISO date."""
    return add_record(
        session, [person_id], date=day, description=f"On {day.isoformat()}", **overrides
    )


def listed_days(html: str) -> set[str]:
    """Return the ISO dates named in the descriptions shown in ``html``."""
    return set(re.findall(r"On (\d{4}-\d{2}-\d{2})", html))


PERIOD_CASES = [
    pytest.param(
        "current_week",
        [(2026, 2, 23), (2026, 3, 1), (2026, 2, 22), (2026, 3, 2)],
        {"2026-02-23", "2026-03-01"},
        id="week",
    ),
    pytest.param(
        "current_month",
        [(2026, 3, 1), (2026, 3, 31), (2026, 2, 28), (2026, 4, 1)],
        {"2026-03-01", "2026-03-31"},
        id="month",
    ),
    pytest.param(
        "current_year",
        [(2026, 1, 1), (2026, 12, 31), (2025, 12, 31), (2027, 1, 1)],
        {"2026-01-01", "2026-12-31"},
        id="year",
    ),
]


@pytest.mark.parametrize(("period", "days", "expected"), PERIOD_CASES)
def test_list_filters_by_the_period_of_the_clock_day(
    new_client: ClientFactory, session: Session, period: str, days: list, expected: set[str]
):
    ana = catalog.create_person(session, "Ana Activa")
    for year, month, day in days:
        add_dated(session, ana.id, dt.date(year, month, day))

    response = client_at(new_client).get(LIST_PATH, params={"period": period})

    assert listed_days(response.text) == expected


def test_list_period_uses_the_santiago_day_not_the_utc_day(
    new_client: ClientFactory, session: Session
):
    ana = catalog.create_person(session, "Ana Activa")
    add_dated(session, ana.id, dt.date(2025, 12, 31))
    add_dated(session, ana.id, dt.date(2026, 1, 1))

    response = client_at(new_client, SANTIAGO_NEW_YEAR_EVE_UTC).get(
        LIST_PATH, params={"period": "current_year"}
    )

    assert listed_days(response.text) == {"2025-12-31"}


def test_list_without_period_shows_every_year(new_client: ClientFactory, session: Session):
    ana = catalog.create_person(session, "Ana Activa")
    add_dated(session, ana.id, dt.date(2025, 6, 1))
    add_dated(session, ana.id, dt.date(2026, 6, 1))

    response = client_at(new_client).get(LIST_PATH)

    assert listed_days(response.text) == {"2025-06-01", "2026-06-01"}


def test_list_combines_the_period_with_the_kind(new_client: ClientFactory, session: Session):
    ana = catalog.create_person(session, "Ana Activa")
    add_dated(session, ana.id, dt.date(2026, 3, 10), kind="emergency")
    add_dated(session, ana.id, dt.date(2026, 3, 11), kind="meeting")
    add_dated(session, ana.id, dt.date(2026, 2, 10), kind="emergency")

    response = client_at(new_client).get(
        LIST_PATH, params={"period": "current_month", "kind": "emergency"}
    )

    assert listed_days(response.text) == {"2026-03-10"}


@pytest.mark.parametrize("period", ["all", ""])
def test_list_period_all_or_blank_matches_no_filter(
    new_client: ClientFactory, session: Session, period: str
):
    ana = catalog.create_person(session, "Ana Activa")
    add_dated(session, ana.id, dt.date(2025, 6, 1))
    add_dated(session, ana.id, dt.date(2026, 6, 1))

    response = client_at(new_client).get(LIST_PATH, params={"period": period})

    assert response.status_code == OK_STATUS
    assert listed_days(response.text) == {"2025-06-01", "2026-06-01"}


def test_list_ignores_the_legacy_date_parameters(new_client: ClientFactory, session: Session):
    ana = catalog.create_person(session, "Ana Activa")
    add_dated(session, ana.id, dt.date(2025, 6, 1))
    add_dated(session, ana.id, dt.date(2026, 3, 10))

    response = client_at(new_client).get(LIST_PATH, params=LEGACY_DATE_PARAMS)

    assert response.status_code == OK_STATUS
    assert listed_days(response.text) == {"2025-06-01", "2026-03-10"}


def test_list_pagination_links_carry_the_period_only_when_chosen(
    new_client: ClientFactory, session: Session
):
    ana = catalog.create_person(session, "Ana Activa")
    for index in range(PAGE_SIZE + 1):
        add_record(session, [ana.id], date=dt.date(2026, 3, 10), description=f"Item {index:03d}")
    client = client_at(new_client)

    first = client.get(LIST_PATH, params={"period": "current_month"})
    second = client.get(LIST_PATH, params={"period": "current_month", "page": "2"})
    plain = client.get(LIST_PATH)

    first_text = without_theme_form(first.text)
    assert "period=current_month" in first_text
    assert "period=current_month&amp;page=2" in first_text
    assert "period=current_month&amp;page=1" in without_theme_form(second.text)
    assert NEXT_PAGE_LINK in without_theme_form(plain.text)
    assert "period=" not in without_theme_form(plain.text)


def test_htmx_request_filters_by_period_and_keeps_it_in_the_export_link(
    new_client: ClientFactory, session: Session
):
    ana = catalog.create_person(session, "Ana Activa")
    add_dated(session, ana.id, dt.date(2026, 2, 24))
    add_dated(session, ana.id, dt.date(2026, 3, 2))

    response = client_at(new_client).get(
        LIST_PATH, params={"period": "current_week"}, headers={"HX-Request": "true"}
    )

    assert "<html" not in response.text
    assert listed_days(response.text) == {"2026-02-24"}
    assert f'href="{EXPORT_PATH}?period=current_week"' in response.text


def test_export_link_has_no_query_without_filters(new_client: ClientFactory):
    response = client_at(new_client).get(LIST_PATH)

    assert f'href="{EXPORT_PATH}"' in response.text


def test_list_has_no_issue_filter_nor_column(new_client: ClientFactory, session: Session):
    ana = catalog.create_person(session, "Ana Activa")
    add_record(session, [ana.id], description="Visible record")
    client = new_client()

    full = client.get(LIST_PATH)
    partial = client.get(LIST_PATH, headers={"HX-Request": "true"})

    for text in (full.text, partial.text):
        assert ISSUE_HEADER not in text
    for marker in ISSUE_FILTER_MARKERS:
        assert marker not in full.text
    assert FILTER_TRIGGER in full.text


def test_list_ignores_legacy_issue_links_and_the_issue_key_parameter(
    new_client: ClientFactory, session: Session
):
    ana = catalog.create_person(session, "Ana Activa")
    linked = add_record(session, [ana.id], description="Linked record")
    add_record(session, [ana.id], description="Plain record")
    insert_record_issue(session, linked.id, LEGACY_ISSUE_KEY, "related")
    client = new_client()

    plain = client.get(LIST_PATH)
    filtered = client.get(LIST_PATH, params={"issue_key": LEGACY_ISSUE_KEY})

    for response in (plain, filtered):
        assert response.status_code == OK_STATUS
        assert "Linked record" in response.text
        assert "Plain record" in response.text
        assert LEGACY_ISSUE_KEY not in without_theme_form(response.text)


def test_list_pagination_links_do_not_carry_the_issue_key(
    new_client: ClientFactory, session: Session
):
    ana = catalog.create_person(session, "Ana Activa")
    for index in range(PAGE_SIZE + 1):
        add_record(session, [ana.id], description=f"Item {index:03d}")

    response = new_client().get(LIST_PATH, params={"issue_key": "X", "kind": "meeting"})

    assert NEXT_PAGE_LINK in response.text
    assert "issue_key=" not in without_theme_form(response.text)


def test_list_has_no_area_filter_nor_column(new_client: ClientFactory, session: Session):
    ana = catalog.create_person(session, "Ana Activa")
    add_record(session, [ana.id], description="Visible record")

    response = new_client().get(LIST_PATH)

    assert 'name="area_id"' not in response.text
    assert "Área" not in response.text


def test_area_id_query_parameter_is_ignored(new_client: ClientFactory, session: Session):
    ana = catalog.create_person(session, "Ana Activa")
    add_record(session, [ana.id], description="First record")
    add_record(session, [ana.id], description="Second record")

    response = new_client().get(LIST_PATH, params={"area_id": "3"})

    assert response.status_code == OK_STATUS
    assert "First record" in response.text
    assert "Second record" in response.text


def test_blank_filters_from_the_form_are_ignored(new_client: ClientFactory, session: Session):
    ana = catalog.create_person(session, "Ana Activa")
    add_record(session, [ana.id], description="Visible record")

    response = new_client().get(
        LIST_PATH,
        params={
            "period": "",
            "kind": "",
            "person_id": "",
            "issue_key": "",
        },
    )

    assert response.status_code == OK_STATUS
    assert "Visible record" in response.text


def test_htmx_request_returns_only_the_table_fragment(new_client: ClientFactory, session: Session):
    ana = catalog.create_person(session, "Ana Activa")
    add_record(session, [ana.id], description="Visible record")

    response = new_client().get(LIST_PATH, headers={"HX-Request": "true"})

    assert response.status_code == OK_STATUS
    assert "Visible record" in response.text
    assert "<html" not in response.text
    assert "<nav" not in response.text
    assert "Área" not in response.text


def test_list_shows_an_empty_message_without_records(new_client: ClientFactory):
    response = new_client().get(LIST_PATH)

    assert EMPTY_TEXT in response.text


def test_invalid_filters_return_bad_request(new_client: ClientFactory):
    client = new_client()
    invalid_queries = [
        {"kind": "party"},
        *[{"period": period} for period in INVALID_PERIODS],
        {"person_id": "abc"},
        {"page": "0"},
        {"page": "abc"},
    ]

    codes = [client.get(LIST_PATH, params=query).status_code for query in invalid_queries]

    assert codes == [BAD_REQUEST_STATUS] * len(invalid_queries)


def test_list_paginates_by_fifty_keeping_the_filters(new_client: ClientFactory, session: Session):
    ana = catalog.create_person(session, "Ana Activa")
    for index in range(PAGE_SIZE + 1):
        add_record(session, [ana.id], description=f"Item {index:03d}")
    client = new_client()

    first = client.get(LIST_PATH, params={"kind": "meeting"})
    second = client.get(LIST_PATH, params={"kind": "meeting", "page": "2"})

    assert f"{NEXT_PAGE_LINK}" in first.text
    assert "kind=meeting" in without_theme_form(first.text)
    assert "Item 000" not in first.text
    assert "Item 000" in second.text
    assert NEXT_PAGE_LINK not in without_theme_form(second.text)
    assert PREVIOUS_PAGE_LINK in second.text


def test_list_escapes_user_text(new_client: ClientFactory, session: Session):
    ana = catalog.create_person(session, "Ana Activa")
    add_record(session, [ana.id], description=SCRIPT)

    response = new_client().get(LIST_PATH)

    assert SCRIPT not in response.text
    assert ESCAPED_SCRIPT in response.text


def test_list_links_to_edit_delete_with_confirmation_and_export(
    new_client: ClientFactory, session: Session
):
    ana = catalog.create_person(session, "Ana Activa")
    record = add_record(session, [ana.id])

    response = new_client().get(LIST_PATH, params={"kind": "meeting"})

    assert f'href="/records/{record.id}/edit"' in response.text
    assert f'action="/records/{record.id}/delete"' in response.text
    assert CONFIRM_TEXT in response.text
    assert f'href="{EXPORT_PATH}?kind=meeting"' in response.text


def test_layout_menu_links_to_the_records_screen(new_client: ClientFactory):
    response = new_client().get(LIST_PATH)

    assert f'href="{LIST_PATH}"' in response.text
    assert "Registros" in response.text


def test_list_shows_the_done_notices_and_ignores_unknown_ones(new_client: ClientFactory):
    client = new_client()

    updated = client.get(LIST_PATH, params={"done": "updated"})
    deleted = client.get(LIST_PATH, params={"done": "deleted"})
    unknown = client.get(LIST_PATH, params={"done": "other"})

    assert UPDATED_NOTICE in updated.text
    assert DELETED_NOTICE in deleted.text
    assert UPDATED_NOTICE not in unknown.text
    assert DELETED_NOTICE not in unknown.text


def test_edit_form_is_preloaded_with_the_record_and_posts_to_its_id(
    new_client: ClientFactory, session: Session
):
    ana = catalog.create_person(session, "Ana Activa")
    record = add_record(
        session,
        [ana.id],
        requester="Marta",
        description="Original text",
        date=dt.date(2026, 3, 10),
    )

    set_record_area(session, record.id, insert_area(session, "Soporte"))

    response = new_client().get(f"/records/{record.id}/edit")

    assert response.status_code == OK_STATUS
    assert f'action="/records/{record.id}"' in response.text
    assert 'value="2026-03-10"' in response.text
    assert "Original text" in response.text
    assert AREA_FIELD not in response.text
    assert AREA_DATALIST not in response.text
    assert 'value="Soporte"' not in response.text
    assert 'value="Marta"' in response.text


def test_edit_form_keeps_people_that_were_deactivated_since(
    new_client: ClientFactory, session: Session
):
    ana = catalog.create_person(session, "Ana Activa")
    old = catalog.create_person(session, "Iván Inactivo")
    record = add_record(session, [ana.id, old.id])
    catalog.deactivate_person(session, old.id)

    response = new_client().get(f"/records/{record.id}/edit")

    assert "Iván Inactivo" in response.text
    assert f'value="{old.id}" checked' in response.text


def test_edit_form_of_a_missing_or_deleted_record_is_not_found(
    new_client: ClientFactory, session: Session
):
    ana = catalog.create_person(session, "Ana Activa")
    record = add_record(session, [ana.id])
    alive = add_record(session, [ana.id])
    records.soft_delete_record(session, record.id, clock=lambda: LATER)
    client = new_client()

    found = client.get(f"/records/{alive.id}/edit")
    missing = client.get(f"/records/{MISSING_ID}/edit")
    deleted = client.get(f"/records/{record.id}/edit")

    assert found.status_code == OK_STATUS
    assert (missing.status_code, deleted.status_code) == (NOT_FOUND_STATUS, NOT_FOUND_STATUS)


def test_update_saves_the_changes_and_touches_updated_at(
    new_client: ClientFactory, session: Session, app_url: str
):
    ana = catalog.create_person(session, "Ana Activa")
    record = add_record(session, [ana.id])
    client = new_client()
    client.app.dependency_overrides[deps.get_clock] = fixed_clock(LATER)

    response = post_form(client, app_url, f"/records/{record.id}", edit_form(ana.id))

    assert response.status_code == SEE_OTHER_STATUS
    assert response.headers["location"] == UPDATED_REDIRECT
    saved = stored(session, record.id)
    assert saved.kind == "emergency"
    assert saved.date == dt.date(2026, 3, 12)
    assert saved.duration_min == 45
    assert saved.description == "Edited description"
    assert saved.updated_at == LATER


def test_update_keeps_a_deactivated_person_when_unchanged(
    new_client: ClientFactory, session: Session, app_url: str
):
    old = catalog.create_person(session, "Iván Inactivo")
    record = add_record(session, [old.id])
    catalog.deactivate_person(session, old.id)

    response = post_form(new_client(), app_url, f"/records/{record.id}", edit_form(old.id))

    assert response.status_code == SEE_OTHER_STATUS
    assert stored(session, record.id).description == "Edited description"


def test_update_keeps_the_area_the_record_already_had(
    new_client: ClientFactory, session: Session, app_url: str
):
    ana = catalog.create_person(session, "Ana Activa")
    record = add_record(session, [ana.id])
    area_id = insert_area(session, "Antigua")
    set_record_area(session, record.id, area_id)

    response = post_form(
        new_client(), app_url, f"/records/{record.id}", edit_form(ana.id, area="Otra")
    )

    assert response.status_code == SEE_OTHER_STATUS
    assert stored(session, record.id).description == "Edited description"
    assert read_record_area(session, record.id) == area_id


def test_update_with_invalid_data_shows_errors_keeping_the_values(
    new_client: ClientFactory, session: Session, app_url: str
):
    ana = catalog.create_person(session, "Ana Activa")
    record = add_record(session, [ana.id])

    response = post_form(
        new_client(),
        app_url,
        f"/records/{record.id}",
        edit_form(ana.id, duration_min="0", description="Typed text"),
    )

    assert response.status_code == UNPROCESSABLE_STATUS
    assert INVALID_DURATION_TEXT in response.text
    assert "Typed text" in response.text
    assert f'action="/records/{record.id}"' in response.text
    assert stored(session, record.id).description == "Weekly sync"


def test_update_with_an_inactive_new_person_shows_an_error(
    new_client: ClientFactory, session: Session, app_url: str
):
    ana = catalog.create_person(session, "Ana Activa")
    inactive = catalog.create_person(session, "Iván Inactivo")
    catalog.deactivate_person(session, inactive.id)
    record = add_record(session, [ana.id])
    client = new_client()
    path = f"/records/{record.id}"

    person_error = post_form(client, app_url, path, edit_form(inactive.id))

    assert person_error.status_code == UNPROCESSABLE_STATUS
    assert INACTIVE_PERSON_TEXT in person_error.text


def test_update_of_a_deleted_or_missing_record_is_not_found(
    new_client: ClientFactory, session: Session, app_url: str
):
    ana = catalog.create_person(session, "Ana Activa")
    record = add_record(session, [ana.id])
    alive = add_record(session, [ana.id])
    records.soft_delete_record(session, record.id, clock=lambda: LATER)
    client = new_client()

    updated = post_form(client, app_url, f"/records/{alive.id}", edit_form(ana.id))
    deleted = post_form(client, app_url, f"/records/{record.id}", edit_form(ana.id))
    missing = post_form(client, app_url, f"/records/{MISSING_ID}", edit_form(ana.id))

    assert updated.status_code == SEE_OTHER_STATUS
    assert (deleted.status_code, missing.status_code) == (NOT_FOUND_STATUS, NOT_FOUND_STATUS)


def test_delete_hides_the_record_from_list_and_csv_but_keeps_it_stored(
    new_client: ClientFactory, session: Session, app_url: str
):
    ana = catalog.create_person(session, "Ana Activa")
    record = add_record(session, [ana.id], description="Doomed record")
    client = new_client()
    client.app.dependency_overrides[deps.get_clock] = fixed_clock(LATER)

    response = post_form(client, app_url, f"/records/{record.id}/delete")

    assert response.status_code == SEE_OTHER_STATUS
    assert response.headers["location"] == DELETED_REDIRECT
    assert "Doomed record" not in client.get(LIST_PATH).text
    assert "Doomed record" not in client.get(EXPORT_PATH).text
    assert stored(session, record.id).deleted_at == LATER


def test_edit_keeps_the_legacy_issue_links_of_the_record(
    new_client: ClientFactory, session: Session, app_url: str
):
    ana = catalog.create_person(session, "Ana Activa")
    record = add_record(session, [ana.id], description="Linked record")
    insert_record_issue(session, record.id, LEGACY_ISSUE_KEY, LEGACY_RELATION)

    response = post_form(new_client(), app_url, f"/records/{record.id}", edit_form(ana.id))

    assert response.status_code == SEE_OTHER_STATUS
    assert stored(session, record.id).description == "Edited description"
    assert read_record_issues(session, record.id) == [(LEGACY_ISSUE_KEY, LEGACY_RELATION)]


def test_delete_keeps_the_legacy_issue_links_of_the_record(
    new_client: ClientFactory, session: Session, app_url: str
):
    ana = catalog.create_person(session, "Ana Activa")
    record = add_record(session, [ana.id], description="Linked record")
    insert_record_issue(session, record.id, LEGACY_ISSUE_KEY, LEGACY_RELATION)
    client = new_client()

    response = post_form(client, app_url, f"/records/{record.id}/delete")

    assert response.status_code == SEE_OTHER_STATUS
    assert "Linked record" not in client.get(LIST_PATH).text
    assert read_record_issues(session, record.id) == [(LEGACY_ISSUE_KEY, LEGACY_RELATION)]


def test_delete_of_a_missing_or_already_deleted_record_is_not_found(
    new_client: ClientFactory, session: Session, app_url: str
):
    ana = catalog.create_person(session, "Ana Activa")
    record = add_record(session, [ana.id])
    alive = add_record(session, [ana.id])
    records.soft_delete_record(session, record.id, clock=lambda: LATER)
    client = new_client()

    removed = post_form(client, app_url, f"/records/{alive.id}/delete")
    again = post_form(client, app_url, f"/records/{record.id}/delete")
    missing = post_form(client, app_url, f"/records/{MISSING_ID}/delete")

    assert removed.status_code == SEE_OTHER_STATUS
    assert (again.status_code, missing.status_code) == (NOT_FOUND_STATUS, NOT_FOUND_STATUS)


def test_delete_without_the_app_origin_is_rejected(new_client: ClientFactory, session: Session):
    ana = catalog.create_person(session, "Ana Activa")
    record = add_record(session, [ana.id])

    response = new_client().post(
        f"/records/{record.id}/delete",
        headers={"Origin": "http://evil.example"},
        follow_redirects=False,
    )

    assert response.status_code == FORBIDDEN_STATUS
    assert stored(session, record.id).deleted_at is None


def test_export_returns_the_filtered_rows_as_csv_with_a_dated_filename(
    new_client: ClientFactory, session: Session
):
    ana = catalog.create_person(session, "Ana Activa")
    luis = catalog.create_person(session, "Luis Lopez")
    add_record(
        session,
        [ana.id, luis.id],
        kind="emergency",
        requester="Marta",
        impact="High",
        description="Filtered record",
    )
    add_record(session, [ana.id], kind="meeting", description="Excluded record")

    response = client_at(new_client).get(
        EXPORT_PATH, params={"kind": "emergency", "period": "current_month"}
    )

    assert response.status_code == OK_STATUS
    assert response.headers["content-type"].startswith("text/csv")
    assert response.headers["content-disposition"] == (
        'attachment; filename="registros_2026-03-01_2026-03-31.csv"'
    )
    assert response.content.startswith(BOM_BYTES)
    assert read_csv(response) == [
        CSV_HEADERS,
        [
            "2026-03-10",
            "Emergencia",
            "30",
            "Ana Activa, Luis Lopez",
            "Marta",
            "High",
            "Filtered record",
        ],
    ]


def test_export_has_no_issues_column_even_with_legacy_links(
    new_client: ClientFactory, session: Session
):
    ana = catalog.create_person(session, "Ana Activa")
    record = add_record(session, [ana.id])
    insert_record_issue(session, record.id, LEGACY_ISSUE_KEY, "related")

    response = new_client().get(EXPORT_PATH)

    rows = read_csv(response)
    assert rows[0] == CSV_HEADERS
    assert len(rows) == 2
    assert {len(row) for row in rows} == {len(CSV_HEADERS)}
    assert LEGACY_ISSUE_KEY not in response.text


@pytest.mark.parametrize(
    ("params", "filename"),
    [
        ({}, "registros_inicio_fin.csv"),
        ({"period": "all"}, "registros_inicio_fin.csv"),
        ({"period": "current_week"}, "registros_2026-02-23_2026-03-01.csv"),
        ({"period": "current_year"}, "registros_2026-01-01_2026-12-31.csv"),
    ],
)
def test_export_filename_names_the_dates_of_the_period(
    new_client: ClientFactory, params: dict[str, str], filename: str
):
    response = client_at(new_client).get(EXPORT_PATH, params=params)

    assert response.headers["content-disposition"] == f'attachment; filename="{filename}"'
    assert read_csv(response) == [CSV_HEADERS]


def test_export_by_week_has_only_the_rows_of_that_week(new_client: ClientFactory, session: Session):
    ana = catalog.create_person(session, "Ana Activa")
    for day in (dt.date(2026, 2, 23), dt.date(2026, 3, 1), dt.date(2026, 2, 22)):
        add_dated(session, ana.id, day)

    response = client_at(new_client).get(EXPORT_PATH, params={"period": "current_week"})

    assert {row[0] for row in read_csv(response)[1:]} == {"2026-02-23", "2026-03-01"}


def test_export_ignores_the_legacy_date_parameters(new_client: ClientFactory, session: Session):
    ana = catalog.create_person(session, "Ana Activa")
    add_dated(session, ana.id, dt.date(2025, 6, 1))
    add_dated(session, ana.id, dt.date(2026, 3, 10))

    response = client_at(new_client).get(EXPORT_PATH, params={"date_from": "2026-03-01"})

    assert response.headers["content-disposition"] == OPEN_ENDED_FILENAME
    assert len(read_csv(response)) == 3


def test_export_includes_every_page_of_the_filtered_records(
    new_client: ClientFactory, session: Session
):
    ana = catalog.create_person(session, "Ana Activa")
    for index in range(PAGE_SIZE + 1):
        add_record(session, [ana.id], description=f"Item {index:03d}")

    response = new_client().get(EXPORT_PATH)

    assert len(read_csv(response)) == PAGE_SIZE + 2


def test_export_neutralizes_cells_that_could_run_as_formulas(
    new_client: ClientFactory, session: Session
):
    ana = catalog.create_person(session, "Ana Activa")
    add_record(session, [ana.id], description="=HYPERLINK(1)", requester="@cmd")

    rows = read_csv(new_client().get(EXPORT_PATH))

    assert rows[1][4] == "'@cmd"
    assert rows[1][6] == "'=HYPERLINK(1)"


@pytest.mark.parametrize("params", [{"kind": "party"}, {"period": "week"}])
def test_export_with_invalid_filters_is_a_bad_request(
    new_client: ClientFactory, params: dict[str, str]
):
    response = new_client().get(EXPORT_PATH, params=params)

    assert response.status_code == BAD_REQUEST_STATUS


def test_export_matches_the_rows_of_the_list(new_client: ClientFactory, session: Session):
    ana = catalog.create_person(session, "Ana Activa")
    add_record(session, [ana.id], description="First", date=dt.date(2026, 3, 9))
    add_record(session, [ana.id], description="Second", date=dt.date(2026, 3, 11))
    client = new_client()

    listing = client.get(LIST_PATH).text
    exported = [row[6] for row in read_csv(client.get(EXPORT_PATH))[1:]]

    assert exported == ["Second", "First"]
    assert listing.index("Second") < listing.index("First")


def filter_form(html: str) -> dict:
    """Return the single form of the page that carries the HTMX filter attributes."""
    forms = [form for form in parse_elements(html, "form") if "hx-get" in form["attrs"]]
    assert len(forms) == 1
    return forms[0]


def inside_filter(element: dict) -> bool:
    """Whether ``element`` is a descendant of the HTMX filter form."""
    return any(tag == "form" and "hx-get" in attrs for tag, attrs in element["ancestors"])


def selected_options(html: str) -> dict[str, str]:
    """Map each filter ``select`` name to the value of its ``selected`` option."""
    return {
        option["parent"][1]["name"]: option["attrs"]["value"]
        for option in parse_elements(html, "option")
        if "selected" in option["attrs"] and inside_filter(option)
    }


def test_filter_form_keeps_its_htmx_attributes_and_uses_the_compact_form_class(
    new_client: ClientFactory,
):
    response = new_client().get(LIST_PATH)

    attributes = filter_form(response.text)["attrs"]
    for name, value in FILTER_FORM_ATTRIBUTES.items():
        assert attributes.get(name) == value
    assert has_class(attributes, "c-form")
    assert has_class(attributes, "c-form--toolbar")


def test_filter_labels_are_fields_inside_a_row_and_hold_the_four_controls(
    new_client: ClientFactory,
):
    response = new_client().get(LIST_PATH)

    labels = [label for label in parse_elements(response.text, "label") if inside_filter(label)]
    assert len(labels) == len(FILTER_CONTROL_NAMES)
    for label in labels:
        assert has_class(label["attrs"], "c-field")
        assert label["parent"][0] == "div"
        assert has_class(label["parent"][1], "c-row")
    controls = [
        control["attrs"]["name"]
        for tag in ("input", "select")
        for control in parse_elements(response.text, tag)
        if inside_filter(control) and control["attrs"].get("type") != "hidden"
    ]
    assert sorted(controls) == sorted(FILTER_CONTROL_NAMES)


def test_filter_keeps_the_selection_from_the_url(new_client: ClientFactory, session: Session):
    ana = catalog.create_person(session, "Ana Activa")

    response = new_client().get(
        LIST_PATH, params={"period": "current_month", "kind": "meeting", "person_id": str(ana.id)}
    )

    assert selected_options(response.text) == {
        "period": "current_month",
        "kind": "meeting",
        "person_id": str(ana.id),
    }


def test_filter_selects_the_all_option_without_filters(new_client: ClientFactory, session: Session):
    catalog.create_person(session, "Ana Activa")

    response = new_client().get(LIST_PATH)

    assert selected_options(response.text) == {"period": "all", "kind": "", "person_id": ""}


def test_filter_offers_the_four_periods_in_order_and_no_date_inputs(new_client: ClientFactory):
    response = new_client().get(LIST_PATH)

    select = re.search(r'<select[^>]*name="period".*?</select>', response.text, re.DOTALL)
    assert select is not None
    period_options = re.findall(r'<option value="([^"]*)"[^>]*>\s*([^<]*?)\s*</option>', select[0])
    date_inputs = [
        control
        for control in parse_elements(response.text, "input")
        if inside_filter(control) and control["attrs"].get("type") == "date"
    ]
    assert period_options == PERIOD_OPTIONS
    assert date_inputs == []


def test_filter_button_sits_inside_the_actions_container(new_client: ClientFactory):
    response = new_client().get(LIST_PATH)

    buttons = [
        button
        for button in parse_elements(response.text, "button")
        if inside_filter(button) and button["attrs"].get("type") == "submit"
    ]
    assert len(buttons) == 1
    assert button_parent_is_actions(buttons[0])
    assert inside_noscript(buttons[0])


def inside_noscript(element: dict) -> bool:
    """Whether ``element`` has a ``noscript`` ancestor."""
    return any(tag == "noscript" for tag, _ in element["ancestors"])


def test_filter_form_has_no_submit_button_outside_noscript(new_client: ClientFactory):
    response = new_client().get(LIST_PATH)

    visible = [
        button
        for button in parse_elements(response.text, "button")
        if inside_filter(button)
        and button["attrs"].get("type") == "submit"
        and not inside_noscript(button)
    ]
    assert visible == []
    empty_actions = [
        div
        for div in parse_elements(response.text, "div")
        if inside_filter(div) and has_class(div["attrs"], "c-actions") and not inside_noscript(div)
    ]
    assert empty_actions == []


def button_parent_is_actions(button: dict) -> bool:
    """Whether the direct parent of ``button`` is a ``div.c-actions``."""
    tag, attributes = button["parent"]
    return tag == "div" and has_class(attributes, "c-actions")


def test_filter_escapes_person_names(new_client: ClientFactory, session: Session):
    catalog.create_person(session, SCRIPT)

    response = new_client().get(LIST_PATH)

    assert SCRIPT not in response.text
    assert ESCAPED_SCRIPT in response.text


def test_delete_form_uses_a_class_instead_of_inline_style(
    new_client: ClientFactory, session: Session
):
    ana = catalog.create_person(session, "Ana Activa")
    add_record(session, [ana.id])

    response = new_client().get(LIST_PATH)

    delete_forms = [
        form
        for form in parse_elements(response.text, "form")
        if form["attrs"].get("action", "").endswith("/delete")
    ]
    assert len(delete_forms) == 1
    attributes = delete_forms[0]["attrs"]
    assert has_class(attributes, "c-inline-form")
    assert "style" not in attributes
    assert CONFIRM_TEXT in attributes["onsubmit"]
    assert 'style="' not in response.text


def test_htmx_partial_has_no_page_chrome_nor_filter_form(new_client: ClientFactory):
    response = new_client().get(LIST_PATH, headers={"HX-Request": "true"})

    assert "<html" not in response.text
    assert "<nav" not in response.text


NOWRAP_COLUMNS = 3


def test_date_kind_and_minutes_cells_do_not_wrap(new_client: ClientFactory, session: Session):
    ana = catalog.create_person(session, "Ana Activa")
    add_record(session, [ana.id])

    response = new_client().get(LIST_PATH)

    cells = parse_elements(response.text, "td")
    assert len(cells) == 7
    for cell in cells[:NOWRAP_COLUMNS]:
        assert has_class(cell["attrs"], "c-nowrap")
    for cell in cells[NOWRAP_COLUMNS:]:
        assert not has_class(cell["attrs"], "c-nowrap")


def test_edit_link_and_delete_form_share_one_row_actions_container(
    new_client: ClientFactory, session: Session
):
    ana = catalog.create_person(session, "Ana Activa")
    add_record(session, [ana.id])

    response = new_client().get(LIST_PATH)

    containers = [
        div
        for div in parse_elements(response.text, "div")
        if has_class(div["attrs"], "c-row-actions")
    ]
    assert len(containers) == 1
    link = next(
        a for a in parse_elements(response.text, "a") if a["attrs"]["href"].endswith("/edit")
    )
    delete = next(
        f
        for f in parse_elements(response.text, "form")
        if f["attrs"].get("action", "").endswith("/delete")
    )
    assert has_class(link["parent"][1], "c-row-actions")
    assert has_class(delete["parent"][1], "c-row-actions")
    assert delete["attrs"]["method"] == "post"
    assert CONFIRM_TEXT in delete["attrs"]["onsubmit"]


def test_filter_button_shares_the_row_of_the_filter_fields(new_client: ClientFactory):
    response = new_client().get(LIST_PATH)

    button = next(
        b
        for b in parse_elements(response.text, "button")
        if inside_filter(b) and b["attrs"].get("type") == "submit"
    )
    label = next(label for label in parse_elements(response.text, "label") if inside_filter(label))
    assert inside_noscript(button)
    actions_parent_attrs = button["ancestors"][-3][1]
    assert has_class(actions_parent_attrs, "c-row")
    assert has_class(actions_parent_attrs, "c-row--toolbar")
    assert label["parent"][1] == actions_parent_attrs


def test_list_links_only_the_compiled_bundle(new_client: ClientFactory):
    page = new_client().get(LIST_PATH).text

    assert re.findall(r'<link rel="stylesheet" href="([^"]+)"', page) == ["/static/app.css"]


def test_done_notice_is_a_success_alert_with_status_role(new_client: ClientFactory):
    page = new_client().get(LIST_PATH, params={"done": "updated"}).text

    alerts = [p for p in parse_elements(page, "p") if has_class(p["attrs"], "c-alert")]
    assert len(alerts) == 1
    assert has_class(alerts[0]["attrs"], "c-alert--success")
    assert alerts[0]["attrs"]["role"] == "status"
    assert f">{UPDATED_NOTICE}<" in page


def test_filter_button_is_a_primary_button(new_client: ClientFactory):
    page = new_client().get(LIST_PATH).text

    buttons = [
        b
        for b in parse_elements(page, "button")
        if b["attrs"].get("type") == "submit"
        and has_class(b["attrs"], "c-btn")
        and not has_class(b["attrs"], "c-btn--danger-soft")
    ]
    assert any(has_class(b["attrs"], "c-btn--primary") and inside_noscript(b) for b in buttons)


def test_delete_button_is_a_small_danger_soft_button_and_keeps_its_confirmation(
    new_client: ClientFactory, session: Session
):
    person = catalog.create_person(session, "Ana")
    add_record(session, [person.id])

    page = new_client().get(LIST_PATH).text

    delete = next(
        f for f in parse_elements(page, "form") if f["attrs"].get("action", "").endswith("/delete")
    )
    button = next(
        b
        for b in parse_elements(page, "button")
        if b["parent"][1].get("action", "").endswith("/delete")
    )
    assert CONFIRM_TEXT in delete["attrs"]["onsubmit"]
    assert button["attrs"]["class"] == "c-btn c-btn--danger-soft c-btn--sm"


@pytest.mark.parametrize("headers", [{}, {"HX-Request": "true"}], ids=["full-page", "htmx-partial"])
def test_table_is_a_direct_child_of_the_table_wrap_and_uses_c_table(
    new_client: ClientFactory, session: Session, headers: dict[str, str]
):
    person = catalog.create_person(session, "Ana")
    add_record(session, [person.id])

    page = new_client().get(LIST_PATH, headers=headers).text

    tables = parse_elements(page, "table")
    assert len(tables) == 1
    assert has_class(tables[0]["attrs"], "c-table")
    parent_tag, parent_attrs = tables[0]["parent"]
    assert parent_tag == "div"
    assert has_class(parent_attrs, "c-table-wrap")
    assert "overflow-auto" not in page


def test_table_headers_are_plain_column_headings(new_client: ClientFactory, session: Session):
    person = catalog.create_person(session, "Ana")
    add_record(session, [person.id])

    page = new_client().get(LIST_PATH).text

    headings = re.findall(r'<th scope="col"[^>]*>([^<]*)</th>', page)
    assert headings == [
        "Fecha",
        "Tipo",
        "Minutos",
        "Personas",
        "Solicitante",
        "Descripción",
        "Acciones",
    ]
