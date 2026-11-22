import datetime as dt
import re
from collections.abc import Callable

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from area_sql import insert_area, read_record_area, set_record_area
from html_tree import has_class, parse_elements, without_theme_form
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
OPTIONAL_TEXT = "Opcional"
MULTILINE_IMPACT = "línea 1\nlínea 2"
SCRIPT_IMPACT = "<script>alert(1)</script>"
ESCAPED_SCRIPT_IMPACT = "&lt;script&gt;alert(1)&lt;/script&gt;"
SHORTCUT_VALUES = ["15", "30", "60", "120"]
EXPECTED_ERROR_COUNT = 3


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
        assert f'data-value="{minutes}"' in response.text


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


def find_one(html: str, tag: str, **attrs: str) -> dict:
    """Return the only ``tag`` element whose attributes include ``attrs``."""
    found = [
        element
        for element in parse_elements(html, tag)
        if all(element["attrs"].get(key) == value for key, value in attrs.items())
    ]
    assert len(found) == 1
    return found[0]


def ancestor_with_class(element: dict, name: str) -> int | None:
    """Return the document index of the nearest ancestor of ``element`` with the class ``name``."""
    for (_, attributes), index in zip(
        reversed(element["ancestors"]), reversed(element["ancestor_indexes"]), strict=True
    ):
        if has_class(attributes, name):
            return index
    return None


def make_record(session: Session, person_ids: list[int], **overrides) -> Record:
    """Create a record of kind emergency for ``person_ids``."""
    data = {
        "kind": records.RecordKind.EMERGENCY,
        "duration_min": 20,
        "person_ids": person_ids,
        "description": "Edit me",
    }
    data.update(overrides)
    return records.create_record(session, records.RecordInput(**data))


def test_new_form_uses_the_component_structure(new_client: ClientFactory, session: Session):
    client = new_client()
    ana = catalog.create_person(session, "Ana Pérez")
    bea = catalog.create_person(session, "Bea Soto")

    html = without_theme_form(client.get(FORM_PATH).text)

    form = find_one(html, "form", method="post")
    assert has_class(form["attrs"], "c-form")
    segmented = [
        e for e in parse_elements(html, "fieldset") if has_class(e["attrs"], "c-segmented")
    ]
    assert len(segmented) == 1
    radios = [e for e in parse_elements(html, "input") if e["attrs"].get("name") == "kind"]
    assert [r["attrs"]["value"] for r in radios] == list(ui_messages.KIND_LABELS)
    assert all(r["attrs"]["type"] == "radio" and "required" in r["attrs"] for r in radios)
    chips = [e for e in parse_elements(html, "fieldset") if has_class(e["attrs"], "c-chips--auto")]
    assert len(chips) == 1
    assert has_class(chips[0]["attrs"], "c-chips")
    boxes = [e for e in parse_elements(html, "input") if e["attrs"].get("name") == "person_ids"]
    assert [b["attrs"]["value"] for b in boxes] == [str(ana.id), str(bea.id)]
    assert all(b["attrs"]["type"] == "checkbox" for b in boxes)


def test_date_duration_and_shortcuts_share_an_inline_row_next_to_the_kind(
    new_client: ClientFactory,
):
    client = new_client()

    html = client.get(FORM_PATH).text

    date = find_one(html, "input", name="date")
    duration = find_one(html, "input", name="duration_min")
    group = find_one(html, "div", role="group")
    assert duration["attrs"]["type"] == "number" and "required" in duration["attrs"]
    assert date["attrs"]["type"] == "date"
    inline_rows = []
    for element in (date, duration, group):
        inline_rows.append(ancestor_with_class(element, "c-row--inline"))
    assert all(row is not None for row in inline_rows)
    assert inline_rows[0] == inline_rows[1] == inline_rows[2]
    segmented = next(
        e for e in parse_elements(html, "fieldset") if has_class(e["attrs"], "c-segmented")
    )
    split_of_inline = ancestor_with_class(date, "c-row--split")
    assert split_of_inline is not None
    assert ancestor_with_class(segmented, "c-row--split") is split_of_inline
    assert ancestor_with_class(segmented, "c-row--inline") is None


def test_duration_shortcuts_are_generic_buttons_inside_the_form(new_client: ClientFactory):
    client = new_client()

    html = client.get(FORM_PATH).text

    buttons = [e for e in parse_elements(html, "button") if "data-target" in e["attrs"]]
    assert [b["attrs"]["data-value"] for b in buttons] == SHORTCUT_VALUES
    for button in buttons:
        assert button["attrs"]["data-target"] == "duration_min"
        assert button["attrs"]["type"] == "button"
        assert button["attrs"]["class"] == "c-btn c-btn--secondary"
        assert "onclick" in button["attrs"]
        assert "form" in [tag for tag, _ in button["ancestors"]]
        assert button["parent"][1].get("aria-label") == ui_messages.DURATION_SHORTCUTS_LABEL
    assert "data-minutes" not in html


def test_requester_and_impact_share_a_split_row_with_optional_placeholders(
    new_client: ClientFactory,
):
    client = new_client()

    html = client.get(FORM_PATH).text

    requester = find_one(html, "input", name="requester")
    impact = find_one(html, "input", name="impact")
    assert impact["attrs"]["type"] == "text"
    assert "maxlength" not in impact["attrs"]
    assert requester["attrs"]["placeholder"] == OPTIONAL_TEXT == ui_messages.OPTIONAL_PLACEHOLDER
    assert impact["attrs"]["placeholder"] == ui_messages.OPTIONAL_PLACEHOLDER
    row = ancestor_with_class(requester, "c-row--split")
    assert row is not None
    assert ancestor_with_class(impact, "c-row--split") is row
    assert '<textarea name="impact"' not in html


def test_description_is_a_required_textarea_of_three_rows(new_client: ClientFactory):
    client = new_client()

    html = client.get(FORM_PATH).text

    assert '<textarea name="description" rows="3" required>' in html


def test_submit_button_is_inside_the_actions_container(new_client: ClientFactory):
    client = new_client()

    html = without_theme_form(client.get(FORM_PATH).text)

    submit = find_one(html, "button", type="submit")
    assert ancestor_with_class(submit, "c-actions") is not None
    assert submit["attrs"].get("class") == "c-btn c-btn--primary"
    assert ui_messages.SAVE_RECORD_BUTTON in html


def test_form_without_active_people_shows_the_empty_text_and_no_checkbox(
    new_client: ClientFactory,
):
    client = new_client()

    html = client.get(FORM_PATH).text

    assert ui_messages.NO_ACTIVE_PEOPLE_TEXT in html
    assert not [e for e in parse_elements(html, "input") if e["attrs"].get("type") == "checkbox"]


def test_edit_form_preselects_kind_people_and_single_line_impact(
    new_client: ClientFactory, session: Session
):
    client = new_client()
    ana = catalog.create_person(session, "Ana Pérez")
    bea = catalog.create_person(session, "Bea Soto")
    record = make_record(session, [ana.id, bea.id], impact="Orders stopped")

    html = client.get(f"{RECORDS_PATH}/{record.id}/edit").text

    assert 'value="emergency" checked' in html
    assert f'value="{ana.id}" checked' in html
    assert f'value="{bea.id}" checked' in html
    assert find_one(html, "input", name="impact")["attrs"]["value"] == "Orders stopped"
    assert '<textarea name="impact"' not in html


def test_edit_form_shows_a_multiline_impact_in_a_textarea(
    new_client: ClientFactory, session: Session
):
    client = new_client()
    ana = catalog.create_person(session, "Ana Pérez")
    record = make_record(session, [ana.id], impact=MULTILINE_IMPACT)

    html = client.get(f"{RECORDS_PATH}/{record.id}/edit").text

    textarea = find_one(html, "textarea", name="impact")
    assert textarea["attrs"]["rows"] == "2"
    assert textarea["attrs"]["placeholder"] == ui_messages.OPTIONAL_PLACEHOLDER
    assert f">{MULTILINE_IMPACT}</textarea>" in html
    assert not [e for e in parse_elements(html, "input") if e["attrs"].get("name") == "impact"]
    requester = find_one(html, "input", name="requester")
    assert ancestor_with_class(textarea, "c-row--split") is ancestor_with_class(
        requester, "c-row--split"
    )


def test_multiline_impact_with_carriage_return_also_uses_a_textarea(
    new_client: ClientFactory, session: Session, app_url: str
):
    client = new_client()
    ana = catalog.create_person(session, "Ana Pérez")

    response = post_form(
        client, app_url, RECORDS_PATH, valid_form(ana.id, impact="a\rb", duration_min="0")
    )

    assert response.status_code == UNPROCESSABLE_STATUS
    assert find_one(response.text, "textarea", name="impact")


def test_new_form_impact_is_a_single_line_input(new_client: ClientFactory):
    client = new_client()

    html = client.get(FORM_PATH).text

    assert find_one(html, "input", name="impact")["attrs"]["type"] == "text"
    impact_textareas = [
        e for e in parse_elements(html, "textarea") if e["attrs"].get("name") == "impact"
    ]
    assert not impact_textareas


def test_impact_with_markup_is_escaped_in_the_value_attribute(
    new_client: ClientFactory, session: Session
):
    client = new_client()
    ana = catalog.create_person(session, "Ana Pérez")
    record = make_record(session, [ana.id], impact=SCRIPT_IMPACT)

    html = client.get(f"{RECORDS_PATH}/{record.id}/edit").text

    assert SCRIPT_IMPACT not in html
    assert f'value="{ESCAPED_SCRIPT_IMPACT}"' in html


def test_form_keeps_the_seven_field_names(new_client: ClientFactory, session: Session):
    client = new_client()
    catalog.create_person(session, "Ana Pérez")

    html = client.get(FORM_PATH).text

    for field in FORM_FIELDS:
        assert field in html


def delete_forms(html: str) -> list[dict]:
    """Return the forms that post to a record ``/delete`` route."""
    return [
        form
        for form in parse_elements(html, "form")
        if form["attrs"].get("action", "").endswith("/delete")
    ]


@pytest.mark.parametrize("edit", [False, True], ids=["new", "edit"])
def test_form_pages_link_only_the_compiled_bundle(
    new_client: ClientFactory, session: Session, edit: bool
):
    person = catalog.create_person(session, "Ana Pérez")
    path = f"/records/{make_record(session, [person.id]).id}/edit" if edit else FORM_PATH

    page = new_client().get(path).text

    assert re.findall(r'<link rel="stylesheet" href="([^"]+)"', page) == ["/static/app.css"]


def test_validation_errors_are_one_danger_alert_each_in_order(
    new_client: ClientFactory, session: Session, app_url: str
):
    person = catalog.create_person(session, "Ana Pérez")
    data = valid_form(person.id, duration_min="0", description="   ", person_ids=[])

    response = post_form(new_client(), app_url, RECORDS_PATH, data)

    alerts = [
        e for e in parse_elements(response.text, "p") if has_class(e["attrs"], "c-alert--danger")
    ]
    assert len(alerts) == EXPECTED_ERROR_COUNT
    assert all(a["attrs"]["role"] == "alert" for a in alerts)
    assert all(a["attrs"]["class"] == "c-alert c-alert--danger" for a in alerts)
    assert not [e for e in parse_elements(response.text, "p") if has_class(e["attrs"], "error")]


def test_saved_notice_is_a_success_alert(new_client: ClientFactory):
    page = new_client().get(FORM_PATH, params={"saved": "1"}).text

    notices = [e for e in parse_elements(page, "p") if has_class(e["attrs"], "c-alert--success")]
    assert len(notices) == 1
    assert notices[0]["attrs"]["role"] == "status"
    assert not [e for e in parse_elements(page, "p") if has_class(e["attrs"], "notice")]


@pytest.mark.parametrize("edit", [False, True], ids=["new", "edit"])
def test_form_is_inside_a_card_with_the_actions_in_the_actions_container(
    new_client: ClientFactory, session: Session, edit: bool
):
    person = catalog.create_person(session, "Ana Pérez")
    path = f"/records/{make_record(session, [person.id]).id}/edit" if edit else FORM_PATH

    html = without_theme_form(new_client().get(path).text)

    form = find_one(html, "form", method="post", **{"class": "c-form"})
    assert ancestor_with_class(form, "c-card") is not None
    submits = [e for e in parse_elements(html, "button") if e["attrs"].get("type") == "submit"]
    assert len(submits) == (2 if edit else 1)
    assert all(ancestor_with_class(submit, "c-actions") is not None for submit in submits)


def test_new_form_has_no_delete_button(new_client: ClientFactory):
    page = new_client().get(FORM_PATH).text

    assert delete_forms(page) == []
    assert ui_messages.DELETE_BUTTON not in without_theme_form(page)


def test_edit_form_has_a_separate_delete_form_with_confirmation(
    new_client: ClientFactory, session: Session
):
    person = catalog.create_person(session, "Ana Pérez")
    record = make_record(session, [person.id])

    html = without_theme_form(new_client().get(f"/records/{record.id}/edit").text)

    found = delete_forms(html)
    assert len(found) == 1
    delete = found[0]
    assert delete["attrs"]["method"] == "post"
    assert delete["attrs"]["action"] == f"/records/{record.id}/delete"
    assert ui_messages.DELETE_CONFIRMATION in delete["attrs"]["onsubmit"]
    assert delete["attrs"]["onsubmit"].startswith("return confirm(")
    assert all(tag != "form" for tag, _ in delete["ancestors"])
    button = next(
        b for b in parse_elements(html, "button") if b["parent"] == ("form", delete["attrs"])
    )
    assert button["attrs"]["class"] == "c-btn c-btn--danger"
    assert button["attrs"]["type"] == "submit"
    assert ancestor_with_class(delete, "c-actions") is not None
    assert ancestor_with_class(delete, "c-card") is not None
    save = find_one(html, "form", action=f"/records/{record.id}")
    assert ancestor_with_class(delete, "c-form") is None
    assert save["attrs"]["method"] == "post"


def test_posting_the_edit_delete_form_soft_deletes_and_redirects_like_the_list(
    new_client: ClientFactory, session: Session, app_url: str
):
    person = catalog.create_person(session, "Ana Pérez")
    record = make_record(session, [person.id])
    client = new_client()
    page = client.get(f"/records/{record.id}/edit").text
    found = delete_forms(page)
    assert len(found) == 1
    delete = found[0]

    response = client.post(
        delete["attrs"]["action"], headers={"Origin": app_url}, follow_redirects=False
    )

    assert response.status_code == SEE_OTHER_STATUS
    assert response.headers["location"] == f"{RECORDS_PATH}?done=deleted"
    assert stored_records(session)[0].deleted_at is not None


def chip_label(html: str, person_id: int) -> str:
    """Return the text of the chip whose checkbox value is ``person_id``."""
    match = re.search(rf'value="{person_id}"(?: checked)?> ([^<]*)</label>', html)
    assert match, f"no chip for person {person_id}"
    return match.group(1)


def test_new_form_chips_show_first_name_and_surname(new_client: ClientFactory, session: Session):
    client = new_client()
    person = catalog.create_person(session, "Fernando Andrés Valenzuela Soto")

    html = client.get(FORM_PATH).text

    assert chip_label(html, person.id) == "Fernando Valenzuela"
    assert "Fernando Andrés Valenzuela Soto" not in html


def test_edit_form_chips_show_first_name_and_surname_and_keep_the_id_value(
    new_client: ClientFactory, session: Session
):
    client = new_client()
    person = catalog.create_person(session, "Fernando Andrés Valenzuela Soto")
    record = make_record(session, [person.id])

    html = client.get(f"{RECORDS_PATH}/{record.id}/edit").text

    assert chip_label(html, person.id) == "Fernando Valenzuela"
    assert f'value="{person.id}" checked' in html
    assert "Fernando Andrés Valenzuela Soto" not in html


def test_form_chips_show_full_names_when_short_names_collide(
    new_client: ClientFactory, session: Session
):
    client = new_client()
    first = catalog.create_person(session, "Ana María Gómez Soto")
    second = catalog.create_person(session, "Ana Luisa Gómez Rojas")
    other = catalog.create_person(session, "Bea Andrea Soto Pérez")

    html = client.get(FORM_PATH).text

    assert chip_label(html, first.id) == "Ana María Gómez Soto"
    assert chip_label(html, second.id) == "Ana Luisa Gómez Rojas"
    assert chip_label(html, other.id) == "Bea Soto"
    assert f'value="{first.id}"' in html
