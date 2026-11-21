import datetime as dt
from collections.abc import Callable

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from area_sql import insert_area, read_record_area, set_record_area
from issue_sql import insert_record_issue
from radar_equipo.domain import catalog, records
from radar_equipo.models import Record, RecordPerson
from radar_equipo.web import deps, ui_messages

type ClientFactory = Callable[[], TestClient]

OK_STATUS = 200
SEE_OTHER_STATUS = 303
FORBIDDEN_STATUS = 403
UNPROCESSABLE_STATUS = 422
FORM_PATH = "/records/new"
RECORDS_PATH = "/records"
SAVED_NOTICE = "El registro se guardó correctamente."
NOT_FOUND_TEXT = "No se encontró el registro."
NO_PERSON_TEXT = "Seleccione al menos una persona."
DURATION_TEXT = "La duración debe estar entre 1 y 1440 minutos."
AREA_FIELD = 'name="area"'
AREA_DATALIST = '<datalist id="areas-list"'
AREA_LABEL_MARKUP = "<label>Área"
INACTIVE_PERSON_TEXT = "Seleccione solo personas activas."
DESCRIPTION_TEXT = "La descripción es obligatoria y puede tener hasta 2000 caracteres."
INVALID_ISSUE_NOTICE = "no es válido y se ignoró"
ISSUE_FORM_MARKERS = ('name="issue_key"', 'name="issue_relation"', "Issues de Jira")
FORM_FIELDS = (
    'name="kind"',
    'name="date"',
    'name="duration_min"',
    'name="person_ids"',
    'name="requester"',
    'name="impact"',
    'name="description"',
)
LEGACY_ISSUE_KEY = "PROJ-9"
REMOVED_ISSUE_TEXTS = (
    "ISSUES_LEGEND",
    "ISSUE_KEY_LABEL",
    "ISSUE_RELATION_LABEL",
    "RELATION_LABELS",
    "INVALID_ISSUE_KEY_NOTICE",
    "INVALID_ISSUES_ERROR",
)
SCRIPT_KEY = "<script>"
SANTIAGO_LATE_NIGHT_UTC = dt.datetime(2026, 1, 1, 2, 0)
SANTIAGO_DATE_VALUE = 'value="2025-12-31"'
UTC_DATE_VALUE = 'value="2026-01-01"'
DURATION_SHORTCUTS = ("15", "30", "60", "120")
LONG_TEXT = "x" * 2001


def post_form(
    client: TestClient, app_url: str, path: str, data: dict[str, str | list[str]]
) -> httpx.Response:
    """POST a form with the app ``Origin`` without following redirects."""
    return client.post(path, data=data, headers={"Origin": app_url}, follow_redirects=False)


def valid_form(person_id: int, **overrides: str | list[str]) -> dict[str, str | list[str]]:
    """Build the data of a valid form for one person."""
    data: dict[str, str | list[str]] = {
        "kind": "emergency",
        "date": "2026-03-10",
        "duration_min": "30",
        "person_ids": [str(person_id)],
        "requester": "",
        "impact": "",
        "description": "Production incident",
    }
    data.update(overrides)
    return data


def fixed_clock(moment: dt.datetime) -> Callable[[], Callable[[], dt.datetime]]:
    """Build a dependency override that makes the app clock return ``moment``."""
    return lambda: lambda: moment


def stored_records(session: Session) -> list[Record]:
    """Read every record straight from the database."""
    session.expire_all()
    return list(session.scalars(select(Record)))


def test_form_defaults_to_today_in_santiago_and_offers_duration_shortcuts(
    new_client: ClientFactory,
):
    client = new_client()
    client.app.dependency_overrides[deps.get_clock] = fixed_clock(SANTIAGO_LATE_NIGHT_UTC)

    response = client.get(FORM_PATH)

    assert response.status_code == OK_STATUS
    assert SANTIAGO_DATE_VALUE in response.text
    assert UTC_DATE_VALUE not in response.text
    for minutes in DURATION_SHORTCUTS:
        assert f'data-minutes="{minutes}"' in response.text


def test_form_lists_only_active_people(new_client: ClientFactory, session: Session):
    client = new_client()
    catalog.create_person(session, "Ana Activa")
    inactive = catalog.create_person(session, "Iván Inactivo")
    catalog.deactivate_person(session, inactive.id)

    response = client.get(FORM_PATH)

    assert "Ana Activa" in response.text
    assert "Iván Inactivo" not in response.text


def test_new_form_has_no_area_field_nor_datalist(new_client: ClientFactory, session: Session):
    client = new_client()
    insert_area(session, "Soporte")

    response = client.get(FORM_PATH)

    assert response.status_code == OK_STATUS
    assert AREA_FIELD not in response.text
    assert AREA_DATALIST not in response.text
    assert AREA_LABEL_MARKUP not in response.text
    assert 'value="Soporte"' not in response.text


def test_layout_menu_links_to_the_record_form(new_client: ClientFactory):
    client = new_client()

    response = client.get(FORM_PATH)

    assert f'href="{FORM_PATH}"' in response.text
    assert "Registrar" in response.text


def test_new_form_has_no_issue_fields_and_keeps_the_others(
    new_client: ClientFactory, session: Session
):
    client = new_client()
    catalog.create_person(session, "Ana Pérez")

    response = client.get(FORM_PATH)

    assert response.status_code == OK_STATUS
    for marker in ISSUE_FORM_MARKERS:
        assert marker not in response.text
    for field in FORM_FIELDS:
        assert field in response.text


@pytest.mark.parametrize("raw_key", ["proj-7", SCRIPT_KEY])
def test_issue_key_parameter_is_ignored_without_notice(new_client: ClientFactory, raw_key: str):
    client = new_client()

    response = client.get(FORM_PATH, params={"issue_key": raw_key})

    assert response.status_code == OK_STATUS
    assert "PROJ-7" not in response.text
    assert SCRIPT_KEY not in response.text
    assert INVALID_ISSUE_NOTICE not in response.text


def test_from_record_copies_the_record_with_todays_date(
    new_client: ClientFactory, session: Session
):
    client = new_client()
    client.app.dependency_overrides[deps.get_clock] = fixed_clock(SANTIAGO_LATE_NIGHT_UTC)
    ana = catalog.create_person(session, "Ana Pérez")
    bea = catalog.create_person(session, "Bea Soto")
    original = records.create_record(
        session,
        records.RecordInput(
            kind=records.RecordKind.EMERGENCY,
            date=dt.date(2026, 1, 5),
            duration_min=45,
            person_ids=[ana.id, bea.id],
            description="Copy me please",
        ),
    )
    insert_record_issue(session, original.id, LEGACY_ISSUE_KEY, "blocked")
    set_record_area(session, original.id, insert_area(session, "Soporte"))

    response = client.get(FORM_PATH, params={"from_record": original.id})

    text = response.text
    assert response.status_code == OK_STATUS
    assert SANTIAGO_DATE_VALUE in text
    assert 'value="2026-01-05"' not in text
    assert 'value="emergency" checked' in text
    assert f'value="{ana.id}" checked' in text
    assert f'value="{bea.id}" checked' in text
    assert AREA_FIELD not in text
    assert AREA_DATALIST not in text
    assert 'value="Soporte"' not in text
    assert LEGACY_ISSUE_KEY not in text
    for marker in ISSUE_FORM_MARKERS:
        assert marker not in text
    assert "Copy me please" in text
    assert 'value="45"' in text


def test_from_record_with_a_deleted_or_missing_id_shows_a_notice(
    new_client: ClientFactory, session: Session
):
    client = new_client()
    person = catalog.create_person(session, "Ana Pérez")
    deleted = records.create_record(
        session,
        records.RecordInput(
            kind=records.RecordKind.MEETING,
            duration_min=15,
            person_ids=[person.id],
            description="Gone",
        ),
    )
    records.soft_delete_record(session, deleted.id)

    for record_id in (str(deleted.id), "9999", "abc"):
        response = client.get(FORM_PATH, params={"from_record": record_id})

        assert response.status_code == OK_STATUS
        assert NOT_FOUND_TEXT in response.text


def test_edit_form_of_a_record_with_legacy_links_does_not_show_them(
    new_client: ClientFactory, session: Session
):
    client = new_client()
    person = catalog.create_person(session, "Ana Pérez")
    record = records.create_record(
        session,
        records.RecordInput(
            kind=records.RecordKind.MEETING,
            duration_min=15,
            person_ids=[person.id],
            description="Base text",
        ),
    )
    insert_record_issue(session, record.id, LEGACY_ISSUE_KEY, "blocked")

    response = client.get(f"{RECORDS_PATH}/{record.id}/edit")

    assert response.status_code == OK_STATUS
    assert "Base text" in response.text
    assert LEGACY_ISSUE_KEY not in response.text
    for marker in ISSUE_FORM_MARKERS:
        assert marker not in response.text


def test_post_valid_form_saves_the_record_and_redirects(
    new_client: ClientFactory, session: Session, app_url: str
):
    client = new_client()
    ana = catalog.create_person(session, "Ana Pérez")
    bea = catalog.create_person(session, "Bea Soto")
    data = valid_form(
        ana.id,
        person_ids=[str(ana.id), str(bea.id)],
        requester="Carla",
        impact="Orders stopped",
    )

    response = post_form(client, app_url, RECORDS_PATH, data)

    assert response.status_code == SEE_OTHER_STATUS
    assert response.headers["location"] == f"{FORM_PATH}?saved=1"
    [saved] = stored_records(session)
    assert saved.kind == "emergency"
    assert saved.date == dt.date(2026, 3, 10)
    assert saved.duration_min == 30
    assert read_record_area(session, saved.id) is None
    assert saved.requester == "Carla"
    assert saved.impact == "Orders stopped"
    people = set(session.scalars(select(RecordPerson.person_id)))
    assert people == {ana.id, bea.id}


def test_post_without_date_uses_today_in_santiago(
    new_client: ClientFactory, session: Session, app_url: str
):
    client = new_client()
    client.app.dependency_overrides[deps.get_clock] = fixed_clock(SANTIAGO_LATE_NIGHT_UTC)
    person = catalog.create_person(session, "Ana Pérez")

    response = post_form(client, app_url, RECORDS_PATH, valid_form(person.id, date=""))

    assert response.status_code == SEE_OTHER_STATUS
    [saved] = stored_records(session)
    assert saved.date == dt.date(2025, 12, 31)


def test_saved_notice_is_shown_on_the_empty_form(new_client: ClientFactory):
    client = new_client()

    response = client.get(FORM_PATH, params={"saved": "1"})

    assert SAVED_NOTICE in response.text


def test_form_without_saved_flag_shows_no_notice(new_client: ClientFactory):
    client = new_client()

    response = client.get(FORM_PATH)

    assert response.status_code == OK_STATUS
    assert SAVED_NOTICE not in response.text


@pytest.mark.parametrize(
    ("overrides", "expected_text"),
    [
        ({"person_ids": []}, NO_PERSON_TEXT),
        ({"duration_min": "0"}, DURATION_TEXT),
        ({"duration_min": "abc"}, DURATION_TEXT),
        ({"description": "   "}, DESCRIPTION_TEXT),
        ({"description": LONG_TEXT}, DESCRIPTION_TEXT),
    ],
)
def test_post_invalid_form_shows_the_error_keeping_the_values(
    new_client: ClientFactory,
    session: Session,
    app_url: str,
    overrides: dict[str, str | list[str]],
    expected_text: str,
):
    client = new_client()
    person = catalog.create_person(session, "Ana Pérez")
    data = valid_form(person.id, requester="Carla", impact="Kept impact", **overrides)

    response = post_form(client, app_url, RECORDS_PATH, data)

    assert response.status_code == UNPROCESSABLE_STATUS
    assert expected_text in response.text
    assert 'value="Carla"' in response.text
    assert "Kept impact" in response.text
    assert 'value="2026-03-10"' in response.text
    assert stored_records(session) == []


@pytest.mark.parametrize("name", REMOVED_ISSUE_TEXTS)
def test_ui_messages_no_longer_defines_issue_texts(name: str):
    assert not hasattr(ui_messages, name)


def test_post_with_leftover_issue_fields_saves_without_links(
    new_client: ClientFactory, session: Session, app_url: str
):
    client = new_client()
    person = catalog.create_person(session, "Ana Pérez")
    data = valid_form(person.id, issue_key="PROJ-1", issue_relation="related")

    response = post_form(client, app_url, RECORDS_PATH, data)

    assert response.status_code == SEE_OTHER_STATUS
    assert len(stored_records(session)) == 1
    count = session.execute(text("SELECT count(*) FROM record_issue")).scalar_one()
    assert count == 0


def test_post_with_a_leftover_area_field_saves_without_area(
    new_client: ClientFactory, session: Session, app_url: str
):
    client = new_client()
    person = catalog.create_person(session, "Ana Pérez")
    insert_area(session, "Soporte")

    response = post_form(client, app_url, RECORDS_PATH, valid_form(person.id, area="Soporte"))

    assert response.status_code == SEE_OTHER_STATUS
    [saved] = stored_records(session)
    assert read_record_area(session, saved.id) is None


def test_post_with_an_inactive_person_is_rejected(
    new_client: ClientFactory, session: Session, app_url: str
):
    client = new_client()
    person = catalog.create_person(session, "Iván Inactivo")
    catalog.deactivate_person(session, person.id)

    response = post_form(client, app_url, RECORDS_PATH, valid_form(person.id))

    assert response.status_code == UNPROCESSABLE_STATUS
    assert INACTIVE_PERSON_TEXT in response.text
    assert stored_records(session) == []


def test_error_page_keeps_the_selected_people_and_kind(
    new_client: ClientFactory, session: Session, app_url: str
):
    client = new_client()
    person = catalog.create_person(session, "Ana Pérez")

    response = post_form(client, app_url, RECORDS_PATH, valid_form(person.id, duration_min="0"))

    assert f'value="{person.id}" checked' in response.text
    assert 'value="emergency" checked' in response.text


def test_post_without_origin_is_forbidden(new_client: ClientFactory, session: Session):
    client = new_client()
    person = catalog.create_person(session, "Ana Pérez")

    response = client.post(RECORDS_PATH, data=valid_form(person.id), follow_redirects=False)

    assert response.status_code == FORBIDDEN_STATUS
    assert stored_records(session) == []
