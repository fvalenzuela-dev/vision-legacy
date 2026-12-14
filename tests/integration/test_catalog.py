import pytest
from sqlalchemy.orm import Session

from person_sql import set_account
from radar_equipo.domain import catalog

PERSON_NAME = "Ana Pérez"
PERSON_NAME_UPPER = "ANA PÉREZ"
PERSON_NAME_PADDED = "  Ana Pérez "
PERSON_NAME_LOWER = "ana pérez"
OTHER_PERSON_NAME = "Luis Soto"
THIRD_PERSON_NAME = "Beto Vega"
REMOVED_AREA_FUNCTIONS = [
    "create_area",
    "update_area",
    "activate_area",
    "deactivate_area",
    "list_areas",
]
REMOVED_MANUAL_EDIT_NAMES = ["update_person", "set_jira_account_id", "DuplicateJiraAccountError"]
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


def test_deactivate_person_keeps_data_and_hides_it_from_active_list(session: Session):
    person = catalog.create_person(session, PERSON_NAME, email=EMAIL)
    set_account(session, person.id, ACCOUNT_ID)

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


@pytest.mark.parametrize("name", REMOVED_AREA_FUNCTIONS)
def test_catalog_no_longer_exposes_area_functions(name: str):
    assert not hasattr(catalog, name)


@pytest.mark.parametrize("name", REMOVED_MANUAL_EDIT_NAMES)
def test_catalog_no_longer_exposes_the_manual_edit_api(name: str):
    assert not hasattr(catalog, name)


def make_grid_people(session: Session) -> None:
    """Ana (active, email), beto (inactive, account id only) and Ca (active, no account)."""
    catalog.create_person(session, "Ana", email="ana@x.cl")
    beto = catalog.create_person(session, "beto")
    set_account(session, beto.id, "zeta-beto")
    catalog.deactivate_person(session, beto.id)
    catalog.create_person(session, "Ca")


def grid_names(
    session: Session, status: str = "all", sort: str = "name", order: str = "asc"
) -> list[str]:
    """Names of the grid for the given enum values, resolved at call time."""
    people = catalog.people_grid(
        session, catalog.PeopleStatus(status), catalog.PeopleSort(sort), catalog.SortOrder(order)
    )
    return [person.name for person in people]


def test_people_grid_defaults_sort_by_name_ignoring_case(session: Session):
    make_grid_people(session)

    assert grid_names(session) == ["Ana", "beto", "Ca"]


def test_people_grid_sorts_by_name_descending(session: Session):
    make_grid_people(session)

    assert grid_names(session, order="desc") == ["Ca", "beto", "Ana"]


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        ("all", ["Ana", "beto", "Ca"]),
        ("active", ["Ana", "Ca"]),
        ("inactive", ["beto"]),
    ],
)
def test_people_grid_filters_by_status(session: Session, status: str, expected: list[str]):
    make_grid_people(session)

    assert grid_names(session, status=status) == expected


def test_people_grid_sorts_by_account_with_people_without_account_last(session: Session):
    make_grid_people(session)

    names = grid_names(session, sort="account")

    assert names == ["Ana", "beto", "Ca"]


def test_people_grid_account_descending_still_puts_people_without_account_last(session: Session):
    make_grid_people(session)

    names = grid_names(session, sort="account", order="desc")

    assert names == ["beto", "Ana", "Ca"]


def test_people_grid_account_prefers_email_over_account_id(session: Session):
    zed = catalog.create_person(session, "Zed", email="a@x.cl")
    set_account(session, zed.id, "acc-zzz")
    ben = catalog.create_person(session, "Ben")
    set_account(session, ben.id, "acc-bbb")

    names = grid_names(session, sort="account")

    assert names == ["Zed", "Ben"]


def test_people_grid_status_ascending_puts_active_people_first(session: Session):
    make_grid_people(session)

    names = grid_names(session, sort="status")

    assert names == ["Ana", "Ca", "beto"]


def test_people_grid_status_descending_puts_inactive_people_first(session: Session):
    make_grid_people(session)

    names = grid_names(session, sort="status", order="desc")

    assert names == ["beto", "Ana", "Ca"]


def test_people_grid_is_empty_without_people(session: Session):
    assert grid_names(session) == []


@pytest.mark.parametrize("order", ["asc", "desc"])
def test_people_grid_breaks_account_ties_by_name(session: Session, order: str):
    for name in ("Carla", "Berta"):
        person = catalog.create_person(session, name, email="shared@x.cl")
        set_account(session, person.id, f"acc-{name}")

    names = grid_names(session, sort="account", order=order)

    assert names == ["Berta", "Carla"]


def test_people_grid_enum_values_are_closed():
    assert [member.value for member in catalog.PeopleStatus] == ["all", "active", "inactive"]
    assert [member.value for member in catalog.PeopleSort] == ["name", "account", "status"]
    assert [member.value for member in catalog.SortOrder] == ["asc", "desc"]


def test_people_grid_compares_accounts_ignoring_case(session: Session):
    catalog.create_person(session, "Zed", email="B@x.cl")
    catalog.create_person(session, "Amy", email="a@x.cl")

    names = grid_names(session, sort="account")

    assert names == ["Amy", "Zed"]


@pytest.mark.parametrize("order", ["asc", "desc"])
def test_people_grid_breaks_account_ties_by_name_ignoring_case(session: Session, order: str):
    for name in ("Ca", "beto"):
        person = catalog.create_person(session, name, email="shared@x.cl")
        set_account(session, person.id, f"acc-{name}")

    names = grid_names(session, sort="account", order=order)

    assert names == ["beto", "Ca"]


def test_catalog_account_names_can_leave_out_inactive_people(session: Session):
    from radar_equipo.web import routes_stats

    active = catalog.create_person(session, PERSON_NAME)
    inactive = catalog.create_person(session, OTHER_PERSON_NAME)
    set_account(session, active.id, ACCOUNT_ID)
    set_account(session, inactive.id, "acc-inactive")
    catalog.deactivate_person(session, inactive.id)

    only_active = routes_stats.catalog_account_names(session, active_only=True)
    everyone = routes_stats.catalog_account_names(session)

    assert only_active == {ACCOUNT_ID: PERSON_NAME}
    assert everyone == {ACCOUNT_ID: PERSON_NAME, "acc-inactive": OTHER_PERSON_NAME}
