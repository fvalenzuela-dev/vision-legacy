import datetime as dt
from collections.abc import Callable

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from radar_equipo.domain import catalog, records
from radar_equipo.models import Record, RecordIssue, RecordPerson
from radar_equipo.web import deps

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
UNKNOWN_AREA_TEXT = "El área no existe o está inactiva. Elija una de la lista."
INACTIVE_PERSON_TEXT = "Seleccione solo personas activas."
DESCRIPTION_TEXT = "La descripción es obligatoria y puede tener hasta 2000 caracteres."
DUPLICATE_ISSUES_TEXT = "Revise los issues: use el formato PROJ-123, sin repetir y hasta 10."
INVALID_ISSUE_NOTICE = "no es válido y se ignoró"
SCRIPT_KEY = "<script>"
ESCAPED_SCRIPT_KEY = "&lt;script&gt;"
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
        "area": "",
        "requester": "",
        "impact": "",
        "description": "Production incident",
        "issue_key": [""],
        "issue_relation": ["related"],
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


def test_form_offers_active_areas_in_a_datalist(new_client: ClientFactory, session: Session):
    client = new_client()
    catalog.create_area(session, "Soporte")
    old = catalog.create_area(session, "Antigua")
    catalog.deactivate_area(session, old.id)

    response = client.get(FORM_PATH)

    assert "<datalist" in response.text
    assert 'value="Soporte"' in response.text
    assert 'value="Antigua"' not in response.text


def test_layout_menu_links_to_the_record_form(new_client: ClientFactory):
    client = new_client()

    response = client.get(FORM_PATH)

    assert f'href="{FORM_PATH}"' in response.text
    assert "Registrar" in response.text


def test_issue_key_parameter_preloads_the_normalized_key(new_client: ClientFactory):
    client = new_client()

    response = client.get(FORM_PATH, params={"issue_key": "proj-7"})

    assert 'value="PROJ-7"' in response.text
    assert INVALID_ISSUE_NOTICE not in response.text


def test_invalid_issue_key_is_ignored_and_reported_escaped(new_client: ClientFactory):
    client = new_client()

    response = client.get(FORM_PATH, params={"issue_key": SCRIPT_KEY})

    assert response.status_code == OK_STATUS
    assert INVALID_ISSUE_NOTICE in response.text
    assert ESCAPED_SCRIPT_KEY in response.text
    assert SCRIPT_KEY not in response.text


def test_from_record_copies_the_record_with_todays_date(
    new_client: ClientFactory, session: Session
):
    client = new_client()
    client.app.dependency_overrides[deps.get_clock] = fixed_clock(SANTIAGO_LATE_NIGHT_UTC)
    ana = catalog.create_person(session, "Ana Pérez")
    bea = catalog.create_person(session, "Bea Soto")
    area = catalog.create_area(session, "Soporte")
    original = records.create_record(
        session,
        records.RecordInput(
            kind=records.RecordKind.EMERGENCY,
            date=dt.date(2026, 1, 5),
            duration_min=45,
            person_ids=[ana.id, bea.id],
            area_id=area.id,
            description="Copy me please",
            issues=[records.IssueLink(issue_key="PROJ-9", relation=records.IssueRelation.BLOCKED)],
        ),
    )

    response = client.get(FORM_PATH, params={"from_record": original.id})

    text = response.text
    assert response.status_code == OK_STATUS
    assert SANTIAGO_DATE_VALUE in text
    assert 'value="2026-01-05"' not in text
    assert 'value="emergency" checked' in text
    assert f'value="{ana.id}" checked' in text
    assert f'value="{bea.id}" checked' in text
    assert 'value="Soporte"' in text
    assert 'value="PROJ-9"' in text
    assert 'value="blocked" selected' in text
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


def test_issue_key_is_added_to_a_copied_record(new_client: ClientFactory, session: Session):
    client = new_client()
    person = catalog.create_person(session, "Ana Pérez")
    original = records.create_record(
        session,
        records.RecordInput(
            kind=records.RecordKind.MEETING,
            duration_min=15,
            person_ids=[person.id],
            description="Base",
            issues=[records.IssueLink(issue_key="PROJ-1", relation=records.IssueRelation.RELATED)],
        ),
    )

    response = client.get(FORM_PATH, params={"from_record": original.id, "issue_key": "PROJ-2"})

    assert 'value="PROJ-1"' in response.text
    assert 'value="PROJ-2"' in response.text


def test_issue_key_already_in_a_copied_record_is_not_duplicated(
    new_client: ClientFactory, session: Session
):
    client = new_client()
    person = catalog.create_person(session, "Ana Pérez")
    original = records.create_record(
        session,
        records.RecordInput(
            kind=records.RecordKind.MEETING,
            duration_min=15,
            person_ids=[person.id],
            description="Base",
            issues=[records.IssueLink(issue_key="PROJ-7", relation=records.IssueRelation.BLOCKED)],
        ),
    )

    response = client.get(FORM_PATH, params={"from_record": original.id, "issue_key": "proj-7"})

    assert response.text.count('value="PROJ-7"') == 1
    assert 'value="blocked" selected' in response.text


def test_issue_key_is_not_added_when_the_copied_record_has_the_maximum_issues(
    new_client: ClientFactory, session: Session
):
    client = new_client()
    person = catalog.create_person(session, "Ana Pérez")
    issue_keys = [f"PROJ-{number}" for number in range(1, records.MAX_ISSUES + 1)]
    original = records.create_record(
        session,
        records.RecordInput(
            kind=records.RecordKind.MEETING,
            duration_min=15,
            person_ids=[person.id],
            description="Full",
            issues=[
                records.IssueLink(issue_key=key, relation=records.IssueRelation.RELATED)
                for key in issue_keys
            ],
        ),
    )

    response = client.get(FORM_PATH, params={"from_record": original.id, "issue_key": "NEW-1"})

    assert 'value="NEW-1"' not in response.text
    assert response.text.count('name="issue_key"') == records.MAX_ISSUES


def test_post_valid_form_saves_the_record_and_redirects(
    new_client: ClientFactory, session: Session, app_url: str
):
    client = new_client()
    ana = catalog.create_person(session, "Ana Pérez")
    bea = catalog.create_person(session, "Bea Soto")
    area = catalog.create_area(session, "Soporte")
    data = valid_form(
        ana.id,
        person_ids=[str(ana.id), str(bea.id)],
        area=" soporte ",
        requester="Carla",
        impact="Orders stopped",
        issue_key=["proj-5", "", "PROJ-6"],
        issue_relation=["blocked", "related", "related"],
    )

    response = post_form(client, app_url, RECORDS_PATH, data)

    assert response.status_code == SEE_OTHER_STATUS
    assert response.headers["location"] == f"{FORM_PATH}?saved=1"
    [saved] = stored_records(session)
    assert saved.kind == "emergency"
    assert saved.date == dt.date(2026, 3, 10)
    assert saved.duration_min == 30
    assert saved.area_id == area.id
    assert saved.requester == "Carla"
    assert saved.impact == "Orders stopped"
    people = set(session.scalars(select(RecordPerson.person_id)))
    assert people == {ana.id, bea.id}
    links = {(i.issue_key, i.relation) for i in session.scalars(select(RecordIssue))}
    assert links == {("PROJ-5", "blocked"), ("PROJ-6", "related")}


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
        ({"area": "Nowhere"}, UNKNOWN_AREA_TEXT),
        ({"description": "   "}, DESCRIPTION_TEXT),
        ({"description": LONG_TEXT}, DESCRIPTION_TEXT),
        (
            {"issue_key": ["PROJ-1", "proj-1"], "issue_relation": ["related", "related"]},
            DUPLICATE_ISSUES_TEXT,
        ),
        ({"issue_key": ["bad key"]}, DUPLICATE_ISSUES_TEXT),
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
    catalog.create_area(session, "Soporte")
    data = valid_form(person.id, requester="Carla", impact="Kept impact", **overrides)

    response = post_form(client, app_url, RECORDS_PATH, data)

    assert response.status_code == UNPROCESSABLE_STATUS
    assert expected_text in response.text
    assert 'value="Carla"' in response.text
    assert "Kept impact" in response.text
    assert 'value="2026-03-10"' in response.text
    assert stored_records(session) == []


def test_post_with_an_inactive_area_name_is_rejected(
    new_client: ClientFactory, session: Session, app_url: str
):
    client = new_client()
    person = catalog.create_person(session, "Ana Pérez")
    area = catalog.create_area(session, "Antigua")
    catalog.deactivate_area(session, area.id)

    response = post_form(client, app_url, RECORDS_PATH, valid_form(person.id, area="Antigua"))

    assert response.status_code == UNPROCESSABLE_STATUS
    assert UNKNOWN_AREA_TEXT in response.text
    assert stored_records(session) == []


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
