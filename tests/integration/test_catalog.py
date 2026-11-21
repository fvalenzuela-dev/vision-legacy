import pytest
from sqlalchemy.orm import Session

from radar_equipo.domain import catalog

PERSON_NAME = "Ana Pérez"
PERSON_NAME_UPPER = "ANA PÉREZ"
PERSON_NAME_PADDED = "  Ana Pérez "
PERSON_NAME_LOWER = "ana pérez"
OTHER_PERSON_NAME = "Luis Soto"
THIRD_PERSON_NAME = "Beto Vega"
AREA_NAME = "Soporte"
OTHER_AREA_NAME = "Ventas"
THIRD_AREA_NAME = "Finanzas"
ACCOUNT_ID = "5b10a2844c20165700ede21g"
EMAIL = "ana@example.com"
MAX_NAME_LENGTH = 100
TOO_LONG_NAME = "a" * (MAX_NAME_LENGTH + 1)
MAX_LENGTH_NAME = "a" * MAX_NAME_LENGTH
MISSING_ID = 999


@pytest.mark.parametrize("raw_name", ["", "   ", TOO_LONG_NAME])
def test_normalize_name_rejects_empty_and_too_long_names(raw_name: str):
    with pytest.raises(catalog.ValidationError):
        catalog.normalize_name(raw_name)


def test_normalize_name_accepts_the_maximum_length():
    assert catalog.normalize_name(MAX_LENGTH_NAME) == MAX_LENGTH_NAME


def test_normalize_name_strips_surrounding_spaces():
    assert catalog.normalize_name(PERSON_NAME_PADDED) == PERSON_NAME


def test_create_person_strips_name_and_activates(session: Session):
    person = catalog.create_person(session, PERSON_NAME_PADDED)

    assert person.name == PERSON_NAME
    assert person.active is True
    assert person.id is not None


def test_create_person_rejects_duplicate_ignoring_case(session: Session):
    catalog.create_person(session, PERSON_NAME)

    with pytest.raises(catalog.DuplicateNameError):
        catalog.create_person(session, PERSON_NAME_LOWER)


def test_create_person_rejects_duplicate_ignoring_case_for_non_ascii_letters(session: Session):
    catalog.create_person(session, PERSON_NAME)

    with pytest.raises(catalog.DuplicateNameError):
        catalog.create_person(session, PERSON_NAME_UPPER)


@pytest.mark.parametrize("raw_name", ["", TOO_LONG_NAME])
def test_create_person_rejects_invalid_name(session: Session, raw_name: str):
    with pytest.raises(catalog.ValidationError):
        catalog.create_person(session, raw_name)


def test_create_person_accepts_the_maximum_length_name(session: Session):
    person = catalog.create_person(session, MAX_LENGTH_NAME)

    assert person.name == MAX_LENGTH_NAME


def test_create_person_stores_email_and_turns_blank_email_into_none(session: Session):
    with_email = catalog.create_person(session, PERSON_NAME, email=f" {EMAIL} ")
    blank_email = catalog.create_person(session, OTHER_PERSON_NAME, email="   ")

    assert with_email.email == EMAIL
    assert blank_email.email is None


def test_update_person_changes_name_and_email(session: Session):
    person = catalog.create_person(session, PERSON_NAME)

    updated = catalog.update_person(session, person.id, OTHER_PERSON_NAME, email=EMAIL)

    assert updated.name == OTHER_PERSON_NAME
    assert updated.email == EMAIL


def test_update_person_allows_changing_only_the_case_of_its_own_name(session: Session):
    person = catalog.create_person(session, PERSON_NAME)

    updated = catalog.update_person(session, person.id, PERSON_NAME_UPPER)

    assert updated.name == PERSON_NAME_UPPER


def test_update_person_rejects_name_of_another_person(session: Session):
    catalog.create_person(session, PERSON_NAME)
    other = catalog.create_person(session, OTHER_PERSON_NAME)

    with pytest.raises(catalog.DuplicateNameError):
        catalog.update_person(session, other.id, PERSON_NAME_LOWER)


def test_update_person_raises_not_found_for_missing_person(session: Session):
    with pytest.raises(catalog.NotFoundError):
        catalog.update_person(session, MISSING_ID, PERSON_NAME)


def test_set_jira_account_id_saves_it(session: Session):
    person = catalog.create_person(session, PERSON_NAME)

    updated = catalog.set_jira_account_id(session, person.id, ACCOUNT_ID)

    assert updated.jira_account_id == ACCOUNT_ID


def test_set_jira_account_id_rejects_id_used_by_another_person(session: Session):
    first = catalog.create_person(session, PERSON_NAME)
    second = catalog.create_person(session, OTHER_PERSON_NAME)
    catalog.set_jira_account_id(session, first.id, ACCOUNT_ID)

    with pytest.raises(catalog.DuplicateJiraAccountError) as error:
        catalog.set_jira_account_id(session, second.id, ACCOUNT_ID)

    assert ACCOUNT_ID not in str(error.value)


def test_set_jira_account_id_accepts_the_same_id_on_the_same_person(session: Session):
    person = catalog.create_person(session, PERSON_NAME)
    catalog.set_jira_account_id(session, person.id, ACCOUNT_ID)

    updated = catalog.set_jira_account_id(session, person.id, ACCOUNT_ID)

    assert updated.jira_account_id == ACCOUNT_ID


def test_set_jira_account_id_none_removes_it(session: Session):
    person = catalog.create_person(session, PERSON_NAME)
    catalog.set_jira_account_id(session, person.id, ACCOUNT_ID)

    updated = catalog.set_jira_account_id(session, person.id, None)

    assert updated.jira_account_id is None


def test_set_jira_account_id_rejects_blank_id(session: Session):
    person = catalog.create_person(session, PERSON_NAME)

    with pytest.raises(catalog.ValidationError):
        catalog.set_jira_account_id(session, person.id, "   ")


def test_set_jira_account_id_raises_not_found_for_missing_person(session: Session):
    with pytest.raises(catalog.NotFoundError):
        catalog.set_jira_account_id(session, MISSING_ID, ACCOUNT_ID)


def test_deactivate_person_keeps_data_and_hides_it_from_active_list(session: Session):
    person = catalog.create_person(session, PERSON_NAME, email=EMAIL)
    catalog.set_jira_account_id(session, person.id, ACCOUNT_ID)

    deactivated = catalog.deactivate_person(session, person.id)

    assert deactivated.active is False
    assert deactivated.email == EMAIL
    assert deactivated.jira_account_id == ACCOUNT_ID
    assert catalog.list_people(session, active_only=True) == []
    assert [item.id for item in catalog.list_people(session)] == [person.id]


def test_activate_person_restores_it(session: Session):
    person = catalog.create_person(session, PERSON_NAME)
    catalog.deactivate_person(session, person.id)

    activated = catalog.activate_person(session, person.id)

    assert activated.active is True
    assert [item.id for item in catalog.list_people(session, active_only=True)] == [person.id]


def test_deactivate_person_raises_not_found_for_missing_person(session: Session):
    with pytest.raises(catalog.NotFoundError):
        catalog.deactivate_person(session, MISSING_ID)


def test_list_people_is_ordered_by_name(session: Session):
    catalog.create_person(session, OTHER_PERSON_NAME)
    catalog.create_person(session, PERSON_NAME)
    catalog.create_person(session, THIRD_PERSON_NAME)

    names = [person.name for person in catalog.list_people(session)]

    assert names == [PERSON_NAME, THIRD_PERSON_NAME, OTHER_PERSON_NAME]


def test_create_area_strips_name_and_activates(session: Session):
    area = catalog.create_area(session, f"  {AREA_NAME} ")

    assert area.name == AREA_NAME
    assert area.active is True


def test_create_area_rejects_duplicate_ignoring_case(session: Session):
    catalog.create_area(session, AREA_NAME)

    with pytest.raises(catalog.DuplicateNameError):
        catalog.create_area(session, AREA_NAME.upper())


@pytest.mark.parametrize("raw_name", ["", TOO_LONG_NAME])
def test_create_area_rejects_invalid_name(session: Session, raw_name: str):
    with pytest.raises(catalog.ValidationError):
        catalog.create_area(session, raw_name)


def test_update_area_renames_it(session: Session):
    area = catalog.create_area(session, AREA_NAME)

    updated = catalog.update_area(session, area.id, OTHER_AREA_NAME)

    assert updated.name == OTHER_AREA_NAME


def test_update_area_rejects_name_of_another_area(session: Session):
    catalog.create_area(session, AREA_NAME)
    other = catalog.create_area(session, OTHER_AREA_NAME)

    with pytest.raises(catalog.DuplicateNameError):
        catalog.update_area(session, other.id, AREA_NAME.upper())


def test_update_area_raises_not_found_for_missing_area(session: Session):
    with pytest.raises(catalog.NotFoundError):
        catalog.update_area(session, MISSING_ID, AREA_NAME)


def test_deactivate_and_activate_area(session: Session):
    area = catalog.create_area(session, AREA_NAME)

    catalog.deactivate_area(session, area.id)
    active_after_deactivation = area.active
    hidden = catalog.list_areas(session, active_only=True)
    all_areas = catalog.list_areas(session)
    catalog.activate_area(session, area.id)

    assert active_after_deactivation is False
    assert hidden == []
    assert [item.id for item in all_areas] == [area.id]
    assert area.active is True


def test_deactivate_area_raises_not_found_for_missing_area(session: Session):
    with pytest.raises(catalog.NotFoundError):
        catalog.deactivate_area(session, MISSING_ID)


def test_list_areas_is_ordered_by_name(session: Session):
    catalog.create_area(session, OTHER_AREA_NAME)
    catalog.create_area(session, AREA_NAME)
    catalog.create_area(session, THIRD_AREA_NAME)

    names = [area.name for area in catalog.list_areas(session)]

    assert names == [THIRD_AREA_NAME, AREA_NAME, OTHER_AREA_NAME]
