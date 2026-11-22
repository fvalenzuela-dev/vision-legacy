import html
import re
from collections.abc import Callable

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from html_tree import has_class, parse_elements
from person_sql import set_account
from radar_equipo.domain import catalog
from radar_equipo.web.routes_settings import ACTIVATE_ACTION, DEACTIVATE_ACTION

type ClientFactory = Callable[[], TestClient]

OK_STATUS = 200
SEE_OTHER_STATUS = 303
FORBIDDEN_STATUS = 403
BAD_REQUEST_STATUS = 400
SETTINGS_PATH = "/settings"
PERSON_PATH = "/settings/people/{person_id}"
HTMX_HEADER = {"HX-Request": "true"}
GRID_ID = 'id="people-grid"'
NO_MATCH_TEXT = "No hay personas con el estado elegido."
NO_PEOPLE_TEXT = "Aún no hay personas registradas."
NO_ACCOUNT_TEXT = "Sin cuenta de Jira"
ASCENDING_LABEL = "Ordenar por {column} de menor a mayor"
DESCENDING_LABEL = "Ordenar por {column} de mayor a menor"
HIDDEN_INPUT = '<input type="hidden" name="{name}" value="{value}">'
ALL_SELECTED = '<option value="all" selected>Todas</option>'
INACTIVE_SELECTED = '<option value="inactive" selected>Solo inactivas</option>'
SCRIPT_NAME = "<script>alert(1)</script>"
ESCAPED_SCRIPT_NAME = "&lt;script&gt;alert(1)&lt;/script&gt;"
PERSON_FORM = re.compile(r'<form[^>]*action="/settings/people/\d+"[^>]*>.*?</form>', re.DOTALL)
TH_ELEMENT = re.compile(r"<th.*?</th>", re.DOTALL)


def make_people(session: Session) -> None:
    """Ana (active, email), beto (inactive, account id only) and Ca (active, no account)."""
    catalog.create_person(session, "Ana", email="ana@x.cl")
    beto = catalog.create_person(session, "beto")
    set_account(session, beto.id, "zeta-beto")
    catalog.deactivate_person(session, beto.id)
    catalog.create_person(session, "Ca")


def row_order(page: str, names: tuple[str, ...] = ("Ana", "beto", "Ca")) -> list[str]:
    """Names present in the page, in the order they appear."""
    return sorted(
        (name for name in names if f">{name}<" in page), key=lambda n: page.index(f">{n}<")
    )


def header(page: str, label: str) -> str:
    """The unescaped ``<th>`` element whose link text is ``label``."""
    matches = [item for item in TH_ELEMENT.findall(page) if f">{label}</a>" in item]
    assert len(matches) == 1
    return html.unescape(matches[0])


def post_person(
    client: TestClient, app_url: str, person_id: int, data: dict[str, str], htmx: bool = False
) -> httpx.Response:
    """POST a person action with the app ``Origin``, optionally as an HTMX request."""
    headers = {"Origin": app_url, **(HTMX_HEADER if htmx else {})}
    return client.post(
        PERSON_PATH.format(person_id=person_id),
        data=data,
        headers=headers,
        follow_redirects=False,
    )


def test_default_grid_is_sorted_by_name_ascending_with_all_people(
    new_client: ClientFactory, session: Session
):
    make_people(session)

    response = new_client().get(SETTINGS_PATH)

    assert response.status_code == OK_STATUS
    assert row_order(response.text) == ["Ana", "beto", "Ca"]
    assert 'aria-sort="ascending"' in header(response.text, "Nombre")
    assert ALL_SELECTED in response.text


def test_name_descending_reverses_the_rows_and_links_back_to_ascending(
    new_client: ClientFactory, session: Session
):
    make_people(session)

    page = new_client().get(SETTINGS_PATH, params={"sort": "name", "order": "desc"}).text

    name_header = header(page, "Nombre")
    assert row_order(page) == ["Ca", "beto", "Ana"]
    assert 'aria-sort="descending"' in name_header
    assert "order=asc" in name_header
    assert "sort=name" in name_header


def test_headers_of_other_columns_have_no_aria_sort_and_link_to_ascending(
    new_client: ClientFactory, session: Session
):
    make_people(session)

    page = new_client().get(SETTINGS_PATH, params={"status": "active"}).text

    for label in ("Cuenta Jira", "Estado"):
        other = header(page, label)
        assert "aria-sort" not in other
        assert "order=asc" in other
        assert "status=active" in other
        assert 'hx-target="#people-grid"' in other


def test_status_column_sorts_and_reports_its_direction(new_client: ClientFactory, session: Session):
    make_people(session)

    page = new_client().get(SETTINGS_PATH, params={"sort": "status", "order": "desc"}).text

    assert row_order(page) == ["beto", "Ana", "Ca"]
    assert 'aria-sort="descending"' in header(page, "Estado")
    assert "aria-sort" not in header(page, "Nombre")


def test_header_aria_label_announces_the_order_its_link_applies(
    new_client: ClientFactory, session: Session
):
    make_people(session)

    page = new_client().get(SETTINGS_PATH, params={"sort": "name", "order": "asc"}).text

    assert f'aria-label="{DESCENDING_LABEL.format(column="Nombre")}"' in header(page, "Nombre")
    assert f'aria-label="{ASCENDING_LABEL.format(column="Estado")}"' in header(page, "Estado")
    descending = new_client().get(SETTINGS_PATH, params={"sort": "name", "order": "desc"}).text
    assert f'aria-label="{ASCENDING_LABEL.format(column="Nombre")}"' in header(descending, "Nombre")


def test_inactive_filter_lists_only_inactive_people(new_client: ClientFactory, session: Session):
    make_people(session)

    page = new_client().get(SETTINGS_PATH, params={"status": "inactive"}).text

    assert row_order(page) == ["beto"]
    assert INACTIVE_SELECTED in page


def test_filter_without_matches_shows_the_no_match_text(
    new_client: ClientFactory, session: Session
):
    catalog.create_person(session, "Ana")

    page = new_client().get(SETTINGS_PATH, params={"status": "inactive"}).text

    assert NO_MATCH_TEXT in page
    assert row_order(page) == []


def test_empty_catalog_shows_the_no_people_text_and_not_the_no_match_text(
    new_client: ClientFactory,
):
    page = new_client().get(SETTINGS_PATH, params={"status": "all"}).text

    assert NO_PEOPLE_TEXT in page
    assert NO_MATCH_TEXT not in page


def test_account_column_shows_email_account_id_or_the_no_account_text(
    new_client: ClientFactory, session: Session
):
    make_people(session)

    page = new_client().get(SETTINGS_PATH, params={"sort": "account", "order": "desc"}).text

    assert row_order(page) == ["beto", "Ana", "Ca"]
    assert "ana@x.cl" in page
    assert "zeta-beto" in page
    assert page.count(NO_ACCOUNT_TEXT) == 1


@pytest.mark.parametrize(
    "params",
    [
        {"status": "x"},
        {"sort": "email"},
        {"order": "up"},
        {"sort": "name;drop"},
        {"status": ""},
    ],
)
def test_invalid_grid_parameters_are_rejected(
    new_client: ClientFactory, session: Session, params: dict[str, str]
):
    make_people(session)

    response = new_client().get(SETTINGS_PATH, params=params)

    assert response.status_code == BAD_REQUEST_STATUS


def test_htmx_request_returns_only_the_grid(new_client: ClientFactory, session: Session):
    make_people(session)

    response = new_client().get(SETTINGS_PATH, params={"status": "active"}, headers=HTMX_HEADER)

    assert response.status_code == OK_STATUS
    assert GRID_ID in response.text
    assert "<html" not in response.text
    assert "<nav" not in response.text
    assert row_order(response.text) == ["Ana", "Ca"]


def test_full_page_wraps_the_grid_and_the_filter_uses_htmx(
    new_client: ClientFactory, session: Session
):
    make_people(session)

    page = new_client().get(SETTINGS_PATH).text

    assert GRID_ID in page
    assert 'hx-get="/settings"' in page
    assert 'hx-trigger="change"' in page
    assert '<select name="status"' in page


def test_filter_form_carries_the_current_sort_and_order(
    new_client: ClientFactory, session: Session
):
    make_people(session)
    params = {"status": "active", "sort": "account", "order": "desc"}

    page = new_client().get(SETTINGS_PATH, params=params).text

    assert HIDDEN_INPUT.format(name="sort", value="account") in page.split("<table")[0]
    assert HIDDEN_INPUT.format(name="order", value="desc") in page.split("<table")[0]


def test_htmx_activate_returns_the_grid_with_the_same_filter(
    new_client: ClientFactory, app_url: str, session: Session
):
    ana = catalog.create_person(session, "Ana")
    catalog.deactivate_person(session, ana.id)
    beto = catalog.create_person(session, "Beto")
    catalog.deactivate_person(session, beto.id)
    data = {"action": "activate", "status": "inactive", "sort": "name", "order": "asc"}

    response = post_person(new_client(), app_url, ana.id, data, htmx=True)

    session.expire_all()
    assert response.status_code == OK_STATUS
    assert GRID_ID in response.text
    assert "<html" not in response.text
    assert row_order(response.text, ("Ana", "Beto")) == ["Beto"]
    assert INACTIVE_SELECTED in response.text
    assert [person.name for person in catalog.list_people(session, active_only=True)] == ["Ana"]


@pytest.mark.parametrize(
    ("sort", "order", "expected_rows"),
    [("status", "desc", ["beto", "Ca", "Ana"]), ("account", "desc", ["beto", "Ana", "Ca"])],
)
def test_htmx_post_returns_the_grid_keeping_a_non_default_sort_and_order(
    new_client: ClientFactory,
    app_url: str,
    session: Session,
    sort: str,
    order: str,
    expected_rows: list[str],
):
    make_people(session)
    ca = next(person for person in catalog.list_people(session) if person.name == "Ca")
    data = {"action": "deactivate", "status": "all", "sort": sort, "order": order}

    response = post_person(new_client(), app_url, ca.id, data, htmx=True)

    assert response.status_code == OK_STATUS
    assert row_order(response.text) == expected_rows
    assert 'aria-sort="descending"' in header(
        response.text, "Estado" if sort == "status" else "Cuenta Jira"
    )
    assert HIDDEN_INPUT.format(name="sort", value=sort) in response.text
    assert HIDDEN_INPUT.format(name="order", value=order) in response.text


@pytest.mark.parametrize(
    ("sort", "order"), [("account", "desc"), ("status", "desc"), ("status", "asc")]
)
def test_post_without_htmx_redirect_keeps_a_non_default_sort_and_order(
    new_client: ClientFactory, app_url: str, session: Session, sort: str, order: str
):
    ana = catalog.create_person(session, "Ana")
    data = {"action": "deactivate", "status": "inactive", "sort": sort, "order": order}

    response = post_person(new_client(), app_url, ana.id, data)

    assert response.status_code == SEE_OTHER_STATUS
    assert response.headers["location"] == f"/settings?status=inactive&sort={sort}&order={order}"


def test_post_without_htmx_redirects_keeping_filter_and_order(
    new_client: ClientFactory, app_url: str, session: Session
):
    ana = catalog.create_person(session, "Ana")
    catalog.deactivate_person(session, ana.id)
    data = {"action": "activate", "status": "inactive", "sort": "name", "order": "asc"}

    response = post_person(new_client(), app_url, ana.id, data)

    assert response.status_code == SEE_OTHER_STATUS
    assert response.headers["location"] == "/settings?status=inactive&sort=name&order=asc"


def test_post_without_grid_fields_redirects_with_the_defaults(
    new_client: ClientFactory, app_url: str, session: Session
):
    ana = catalog.create_person(session, "Ana")

    response = post_person(new_client(), app_url, ana.id, {"action": "deactivate"})

    assert response.status_code == SEE_OTHER_STATUS
    assert response.headers["location"] == "/settings?status=all&sort=name&order=asc"


@pytest.mark.parametrize("field", ["status", "sort", "order"])
def test_post_with_an_invalid_hidden_field_is_rejected_and_changes_nothing(
    new_client: ClientFactory, app_url: str, session: Session, field: str
):
    ana = catalog.create_person(session, "Ana")
    data = {"action": "deactivate", "status": "all", "sort": "name", "order": "asc", field: "x"}

    response = post_person(new_client(), app_url, ana.id, data)

    session.expire_all()
    assert response.status_code == BAD_REQUEST_STATUS
    assert catalog.list_people(session, active_only=True)[0].name == "Ana"


@pytest.mark.parametrize("headers", [{}, HTMX_HEADER])
def test_post_without_origin_is_forbidden(
    new_client: ClientFactory, session: Session, headers: dict[str, str]
):
    ana = catalog.create_person(session, "Ana")

    response = new_client().post(
        PERSON_PATH.format(person_id=ana.id), data={"action": "deactivate"}, headers=headers
    )

    session.expire_all()
    assert response.status_code == FORBIDDEN_STATUS
    assert catalog.list_people(session, active_only=True)[0].name == "Ana"


@pytest.mark.parametrize(("status", "count"), [("all", 3), ("active", 2), ("inactive", 1)])
def test_every_button_posts_with_htmx_and_carries_the_current_state(
    new_client: ClientFactory, session: Session, status: str, count: int
):
    make_people(session)
    params = {"status": status, "sort": "account", "order": "desc"}

    page = new_client().get(SETTINGS_PATH, params=params).text

    forms = PERSON_FORM.findall(page)
    assert len(forms) == count
    for form in forms:
        assert 'method="post"' in form
        assert re.search(r'hx-post="/settings/people/\d+"', form)
        assert 'hx-target="#people-grid"' in form
        assert 'method="get"' not in form
        assert "hx-get" not in form
        assert HIDDEN_INPUT.format(name="status", value=status) in form
        assert HIDDEN_INPUT.format(name="sort", value="account") in form
        assert HIDDEN_INPUT.format(name="order", value="desc") in form


def test_person_name_with_script_is_escaped_in_the_partial(
    new_client: ClientFactory, session: Session
):
    catalog.create_person(session, SCRIPT_NAME)

    page = new_client().get(SETTINGS_PATH, headers=HTMX_HEADER).text

    assert ESCAPED_SCRIPT_NAME in page
    assert SCRIPT_NAME not in page


FILTER_HX = {
    "hx-get": "/settings",
    "hx-trigger": "change",
    "hx-target": "#people-grid",
    "hx-swap": "outerHTML",
    "hx-push-url": "true",
}
VIEW_PARAMS = {"status": "all", "sort": "account", "order": "desc"}


def person_forms(page: str) -> list[dict]:
    """Return the per-row ``POST`` forms of the grid."""
    return [
        form
        for form in parse_elements(page, "form")
        if form["attrs"].get("action", "").startswith("/settings/people/")
    ]


def filter_form(page: str) -> dict:
    """Return the filter ``GET`` form of the grid."""
    forms = [f for f in parse_elements(page, "form") if f["attrs"].get("method") == "get"]
    assert len(forms) == 1
    return forms[0]


def hidden_pairs(page: str, form: dict) -> list[tuple[str, str]]:
    """Return the ``(name, value)`` of the hidden inputs inside ``form``, in order."""
    return [
        (item["attrs"]["name"], item["attrs"]["value"])
        for item in parse_elements(page, "input")
        if item["attrs"].get("type") == "hidden"
        and any(attrs == form["attrs"] for _, attrs in item["ancestors"])
    ]


def test_filter_form_uses_the_compact_form_classes_keeping_the_htmx_attributes(
    new_client: ClientFactory, session: Session
):
    make_people(session)

    page = new_client().get(SETTINGS_PATH).text

    form = filter_form(page)
    assert has_class(form["attrs"], "c-form"), "filter form lacks class c-form"
    assert has_class(form["attrs"], "c-form--toolbar"), "filter form lacks class c-form--toolbar"
    assert form["attrs"]["action"] == SETTINGS_PATH
    for name, value in FILTER_HX.items():
        assert form["attrs"][name] == value


def test_filter_select_is_wrapped_by_a_field_label_bound_to_its_id(
    new_client: ClientFactory, session: Session
):
    make_people(session)

    page = new_client().get(SETTINGS_PATH).text

    labels = [
        item
        for item in parse_elements(page, "label")
        if item["attrs"].get("for") == "status-filter"
    ]
    assert len(labels) == 1
    assert has_class(labels[0]["attrs"], "c-field"), "status label lacks class c-field"
    selects = parse_elements(page, "select")
    assert len(selects) == 1
    assert selects[0]["attrs"]["name"] == "status"
    assert selects[0]["attrs"]["id"] == "status-filter"
    assert selects[0]["parent"] == ("label", labels[0]["attrs"])


def test_filter_keeps_the_hidden_sort_and_order_and_the_noscript_button(
    new_client: ClientFactory, session: Session
):
    make_people(session)

    page = new_client().get(SETTINGS_PATH, params=VIEW_PARAMS).text

    assert hidden_pairs(page, filter_form(page)) == [("sort", "account"), ("order", "desc")]
    assert "<noscript><button" in page
    assert "Filtrar</button></noscript>" in page


def test_filter_marks_the_chosen_status_option(new_client: ClientFactory, session: Session):
    make_people(session)

    page = new_client().get(SETTINGS_PATH, params={"status": "inactive"}).text

    assert INACTIVE_SELECTED in page
    assert page.count(" selected>") == 1


def test_row_forms_are_inline_forms_with_the_four_hidden_fields_of_the_view(
    new_client: ClientFactory, session: Session
):
    make_people(session)

    page = new_client().get(SETTINGS_PATH, params=VIEW_PARAMS).text

    forms = person_forms(page)
    assert len(forms) == 3
    for form in forms:
        attrs = form["attrs"]
        person_id = attrs["action"].rsplit("/", 1)[1]
        assert has_class(attrs, "c-inline-form"), "row form lacks class c-inline-form"
        assert attrs["hx-post"] == f"/settings/people/{person_id}"
        assert attrs["hx-target"] == "#people-grid"
        assert attrs["hx-swap"] == "outerHTML"
        pairs = hidden_pairs(page, form)
        assert [name for name, _ in pairs] == ["action", "status", "sort", "order"]
        assert pairs[1:] == [("status", "all"), ("sort", "account"), ("order", "desc")]


@pytest.mark.parametrize("headers", [{}, HTMX_HEADER], ids=["full-page", "htmx-partial"])
def test_row_action_value_matches_the_person_state(
    new_client: ClientFactory, session: Session, headers: dict[str, str]
):
    """Characterization: an active row posts ``deactivate`` and an inactive row ``activate``."""
    active = catalog.create_person(session, "Ana")
    inactive = catalog.create_person(session, "beto")
    catalog.deactivate_person(session, inactive.id)

    page = new_client().get(SETTINGS_PATH, params=VIEW_PARAMS, headers=headers).text

    actions = {
        form["attrs"]["action"]: dict(hidden_pairs(page, form))["action"]
        for form in person_forms(page)
    }
    assert actions == {
        PERSON_PATH.format(person_id=active.id): DEACTIVATE_ACTION,
        PERSON_PATH.format(person_id=inactive.id): ACTIVATE_ACTION,
    }


def test_row_buttons_are_small_secondary_buttons_with_the_action_text(
    new_client: ClientFactory, session: Session
):
    make_people(session)

    page = new_client().get(SETTINGS_PATH, params=VIEW_PARAMS).text

    buttons = [
        item
        for item in parse_elements(page, "button")
        if any(
            tag == "form" and attrs.get("action", "").startswith("/settings/people/")
            for tag, attrs in item["ancestors"]
        )
    ]
    assert len(buttons) == 3
    for button in buttons:
        assert button["attrs"]["type"] == "submit"
    assert page.count(">Desactivar</button>") == 2
    assert page.count(">Activar</button>") == 1


def test_row_buttons_are_soft_danger_when_active_and_soft_success_when_inactive(
    new_client: ClientFactory, session: Session
):
    make_people(session)

    page = new_client().get(SETTINGS_PATH, params=VIEW_PARAMS).text

    classes = {
        item["attrs"]["class"]
        for item in parse_elements(page, "button")
        if any(
            tag == "form" and "people" in attrs.get("action", "")
            for tag, attrs in item["ancestors"]
        )
    }
    assert classes == {
        "c-btn c-btn--danger-soft c-btn--sm",
        "c-btn c-btn--success-soft c-btn--sm",
    }
    assert 'c-btn--danger-soft c-btn--sm">Desactivar</button>' in page
    assert 'c-btn--success-soft c-btn--sm">Activar</button>' in page


@pytest.mark.parametrize("headers", [{}, HTMX_HEADER])
def test_action_column_header_and_cells_are_centered(
    new_client: ClientFactory, session: Session, headers: dict[str, str]
):
    make_people(session)

    page = new_client().get(SETTINGS_PATH, params=VIEW_PARAMS, headers=headers).text

    heads = parse_elements(page, "th")
    action_head = [head for head in heads if has_class(head["attrs"], "c-cell-center")]
    assert len(action_head) == 1
    assert ">Acción</th>" in page[page.index("c-cell-center") :]
    centered_cells = [
        cell for cell in parse_elements(page, "td") if has_class(cell["attrs"], "c-cell-center")
    ]
    assert len(centered_cells) == 3
    assert [cell["ancestors"][-1][0] for cell in centered_cells] == ["tr"] * 3


def test_htmx_partial_uses_the_same_classes_and_hidden_fields(
    new_client: ClientFactory, session: Session
):
    make_people(session)

    page = new_client().get(SETTINGS_PATH, params=VIEW_PARAMS, headers=HTMX_HEADER).text

    assert "<html" not in page
    assert has_class(filter_form(page)["attrs"], "c-form"), "filter form lacks class c-form"
    assert hidden_pairs(page, filter_form(page)) == [("sort", "account"), ("order", "desc")]
    forms = person_forms(page)
    assert len(forms) == 3
    for form in forms:
        assert has_class(form["attrs"], "c-inline-form"), "row form lacks class c-inline-form"
        pairs = hidden_pairs(page, form)
        assert [name for name, _ in pairs] == ["action", "status", "sort", "order"]
        assert pairs[1:] == [("status", "all"), ("sort", "account"), ("order", "desc")]


def test_htmx_post_response_uses_the_same_classes(
    new_client: ClientFactory, app_url: str, session: Session
):
    ana = catalog.create_person(session, "Ana")

    response = post_person(
        new_client(),
        app_url,
        ana.id,
        {"action": "deactivate", "status": "all", "sort": "name", "order": "asc"},
        htmx=True,
    )

    assert has_class(filter_form(response.text)["attrs"], "c-form"), "filter form lacks c-form"
    assert all(has_class(f["attrs"], "c-inline-form") for f in person_forms(response.text)), (
        "a row form lacks class c-inline-form"
    )


@pytest.mark.parametrize("headers", [{}, HTMX_HEADER], ids=["full-page", "htmx-partial"])
def test_tables_are_direct_children_of_the_table_wrap_and_use_c_table(
    new_client: ClientFactory, session: Session, headers: dict[str, str]
):
    make_people(session)

    page = new_client().get(SETTINGS_PATH, params=VIEW_PARAMS, headers=headers).text

    tables = parse_elements(page, "table")
    assert len(tables) == 1
    assert has_class(tables[0]["attrs"], "c-table")
    parent_tag, parent_attrs = tables[0]["parent"]
    assert parent_tag == "div"
    assert has_class(parent_attrs, "c-table-wrap")
    assert "overflow-auto" not in page


@pytest.mark.parametrize("headers", [{}, HTMX_HEADER], ids=["full-page", "htmx-partial"])
def test_only_inactive_people_rows_are_muted(
    new_client: ClientFactory, session: Session, headers: dict[str, str]
):
    make_people(session)

    page = new_client().get(SETTINGS_PATH, params=VIEW_PARAMS, headers=headers).text

    rows = {
        name: "text-muted" in classes.removeprefix(" class=").strip('"').split()
        for classes, name in re.findall(r"<tr((?: class=\"[^\"]*\")?)>\s*<td>([^<]*)</td>", page)
    }
    assert rows == {"Ana": False, "beto": True, "Ca": False}
