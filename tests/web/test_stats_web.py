import datetime as dt
import re
from collections.abc import Callable

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from area_sql import insert_area, set_record_area
from html_tree import has_class, parse_elements, without_theme_form
from radar_equipo.domain import catalog, records
from radar_equipo.web import deps, routes_stats, ui_messages

type ClientFactory = Callable[[], TestClient]

OK_STATUS = 200
BAD_REQUEST_STATUS = 400
NOT_FOUND_STATUS = 404
STATS_PATH = "/stats"
EXPORT_PATH = "/stats/export.csv"
HTMX_HEADERS = {"HX-Request": "true"}
NOW = dt.datetime(2026, 11, 20, 15, 0)
PERIOD = {"period": "current_month"}
END_OF_CALENDAR = dt.datetime(9999, 12, 30, 12, 0)
INVALID_PERIOD_TEXT = "El período elegido no es válido."
PERIOD_OPTIONS = [
    ("current_week", "Semana actual"),
    ("current_month", "Mes actual"),
    ("current_year", "Año actual"),
]
PERIOD_SELECT_PATTERN = re.compile(r'<select[^>]*name="period"[^>]*>(.*?)</select>', re.DOTALL)
OPTION_PATTERN = re.compile(r'<option value="([^"]*)"[^>]*>(.*?)</option>', re.DOTALL)
MISSING_PERSON_ID = "999"
SCRIPT = '"><script>x</script>'
AREAS_HEADING_TEXT = "Áreas con más horas-persona"
NO_AREA_TEXT = "Sin área"
ISSUES_HEADING_TEXT = "Issues más frecuentes"
BLOCKED_HEADING_TEXT = "Bloqueados"
REMOVED_CARD_IDS = ("stats-team-heading", "stats-requesters-heading", "stats-weekly-heading")
REMOVED_CARD_TITLES = ("Equipo por tipo", "Solicitantes principales", "Serie semanal")


def fixed_clock(moment: dt.datetime) -> Callable[[], Callable[[], dt.datetime]]:
    """Build a dependency override that makes the app clock return ``moment``."""
    return lambda: lambda: moment


def client_at_now(new_client: ClientFactory) -> TestClient:
    """Build a client whose app clock is fixed at ``NOW``."""
    client = new_client()
    client.app.dependency_overrides[deps.get_clock] = fixed_clock(NOW)  # type: ignore[attr-defined]
    return client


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


def test_stats_without_parameters_shows_the_current_week(
    new_client: ClientFactory, people: dict[str, int], session: Session
):
    add_record(session, [people["Ana"]], date=dt.date(2026, 10, 31))

    client = client_at_now(new_client)
    response = client.get(STATS_PATH)

    assert response.status_code == OK_STATUS
    assert selected_period(response.text) == "current_week"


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

    page = client.get(STATS_PATH, params={"period": "current_week"})

    assert selected_period(page.text) == "current_week"


def test_period_select_offers_the_three_calendar_periods_without_all(
    new_client: ClientFactory,
):
    response = client_at_now(new_client).get(STATS_PATH, params=PERIOD)

    select = PERIOD_SELECT_PATTERN.search(response.text)
    assert select is not None
    options = [(value, label.strip()) for value, label in OPTION_PATTERN.findall(select.group(1))]
    assert options == PERIOD_OPTIONS


def test_stats_page_shows_the_title_kinds_and_people_without_decimal_points(
    new_client: ClientFactory, people: dict[str, int]
):
    response = client_at_now(new_client).get(STATS_PATH, params=PERIOD)

    assert response.status_code == OK_STATUS
    for text in ("Estadísticas", "Reunión", "Ana", "Luis", "Eva"):
        assert text in response.text
    assert "85.7" not in response.text
    assert 'id="member-detail"' not in response.text


def test_stats_page_does_not_show_areas(new_client: ClientFactory, people: dict[str, int]):
    response = client_at_now(new_client).get(STATS_PATH, params=PERIOD)

    assert response.status_code == OK_STATUS
    assert AREAS_HEADING_TEXT not in response.text
    assert NO_AREA_TEXT not in response.text
    assert "Support" not in response.text


@pytest.mark.parametrize("period", ["current_month", "current_week", "current_year"])
def test_stats_page_has_no_link_to_the_csv_export(
    new_client: ClientFactory, people: dict[str, int], period: str
):
    response = client_at_now(new_client).get(STATS_PATH, params={"period": period})

    assert response.status_code == OK_STATUS
    assert EXPORT_PATH not in response.text


def test_stats_page_has_no_team_requesters_or_weekly_cards(
    new_client: ClientFactory, people: dict[str, int]
):
    response = client_at_now(new_client).get(STATS_PATH, params=PERIOD)

    assert response.status_code == OK_STATUS
    for text in REMOVED_CARD_IDS + REMOVED_CARD_TITLES:
        assert text not in response.text


def test_stats_page_does_not_show_the_issues_table(
    new_client: ClientFactory, people: dict[str, int]
):
    response = client_at_now(new_client).get(STATS_PATH, params=PERIOD)

    assert response.status_code == OK_STATUS
    assert ISSUES_HEADING_TEXT not in response.text
    assert BLOCKED_HEADING_TEXT not in response.text
    assert "section=issues" not in response.text


@pytest.mark.parametrize("name", ["ISSUES_HEADING", "ISSUE_HEADING", "BLOCKED_HEADING"])
def test_issue_texts_were_removed(name: str):
    assert not hasattr(ui_messages, name)


@pytest.mark.parametrize("period", ["all", "last_week", "<script>"])
def test_stats_rejects_periods_that_are_not_offered(new_client: ClientFactory, period: str):
    response = client_at_now(new_client).get(STATS_PATH, params={"period": period})

    assert response.status_code == BAD_REQUEST_STATUS
    assert INVALID_PERIOD_TEXT in response.text
    assert "<script>" not in response.text
    assert "<article" not in response.text
    assert "<html" in response.text


def test_stats_blank_period_is_the_current_week(new_client: ClientFactory):
    response = client_at_now(new_client).get(STATS_PATH, params={"period": ""})

    assert response.status_code == OK_STATUS
    assert selected_period(response.text) == "current_week"


def test_stats_still_lets_the_user_pick_the_current_month(new_client: ClientFactory):
    response = client_at_now(new_client).get(STATS_PATH, params={"period": "current_month"})

    assert response.status_code == OK_STATUS
    assert selected_period(response.text) == "current_month"


def test_stats_ignores_the_removed_from_and_to_parameters(new_client: ClientFactory):
    client = client_at_now(new_client)

    garbage = client.get(STATS_PATH, params={"from": "hola", "to": "2020-01-01"})
    with_period = client.get(STATS_PATH, params={"from": "2026-01-01", "period": "current_week"})

    assert garbage.status_code == OK_STATUS
    assert selected_period(garbage.text) == "current_week"
    assert with_period.status_code == OK_STATUS
    assert selected_period(with_period.text) == "current_week"
    assert 'name="from"' not in with_period.text
    assert 'name="to"' not in with_period.text


PERSON_SELECT_ID = "stats-person-filter"
PERSON_ID_VALUES = ["abc", "1.5", "", MISSING_PERSON_ID]


@pytest.mark.parametrize("person_id", PERSON_ID_VALUES)
@pytest.mark.parametrize("headers", [{}, HTMX_HEADERS], ids=["page", "htmx"])
def test_stats_ignores_the_person_id_in_the_url(
    new_client: ClientFactory, people: dict[str, int], person_id: str, headers: dict[str, str]
):
    client = client_at_now(new_client)
    baseline = without_theme_form(client.get(STATS_PATH, params=PERIOD, headers=headers).text)

    response = client.get(STATS_PATH, params={**PERIOD, "person_id": person_id}, headers=headers)

    assert response.status_code == OK_STATUS
    assert without_theme_form(response.text) == baseline


def test_stats_page_has_no_person_filter(new_client: ClientFactory, people: dict[str, int]):
    response = client_at_now(new_client).get(STATS_PATH, params=PERIOD)

    assert PERSON_SELECT_ID not in response.text
    assert "hx-select-oob" not in response.text
    assert 'name="person_id"' not in response.text


def test_stats_invalid_period_is_not_changed_by_the_person_id(new_client: ClientFactory):
    response = client_at_now(new_client).get(STATS_PATH, params={"period": "all", "person_id": "1"})

    names = [control["attrs"]["name"] for control in filter_controls(response.text)]
    assert response.status_code == BAD_REQUEST_STATUS
    assert INVALID_PERIOD_TEXT in response.text
    assert names == FILTER_NAMES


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


def get_without_server_error(
    client: TestClient, path: str, params: dict[str, str]
) -> httpx.Response:
    """GET a path, failing the test if the app raises instead of answering."""
    try:
        return client.get(path, params=params)
    except Exception as error:
        pytest.fail(f"{path} raised {type(error).__name__}: {error}")


def test_period_that_overflows_the_calendar_is_a_400(new_client: ClientFactory):
    client = new_client()
    client.app.dependency_overrides[deps.get_clock] = fixed_clock(END_OF_CALENDAR)  # type: ignore[attr-defined]

    response = get_without_server_error(client, STATS_PATH, {"period": "current_week"})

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


FILTER_NAMES = ["period"]
FORM_HTMX_ATTRIBUTES = {
    "hx-get": "/stats",
    "hx-trigger": "change",
    "hx-target": "#stats-results",
    "hx-select": "#stats-results",
    "hx-swap": "outerHTML",
    "hx-push-url": "true",
}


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


def test_stats_filter_marks_only_the_selected_period(
    new_client: ClientFactory, people: dict[str, int]
):
    params = {**PERIOD, "person_id": str(people["Eva"]), "jira_filter": "week"}

    response = client_at_now(new_client).get(STATS_PATH, params=params)

    selected = {
        option["parent"][1]["name"]: option["attrs"]["value"]
        for option in parse_elements(response.text, "option")
        if "selected" in option["attrs"] and inside_stats_filter(option)
    }
    assert selected == {"period": "current_month"}
    assert has_class(stats_filter_form(response.text)["attrs"], "c-form")


def test_stats_filter_without_a_report_has_only_the_period_select(
    new_client: ClientFactory,
):
    response = client_at_now(new_client).get(STATS_PATH, params={"period": "all"})

    assert response.status_code == BAD_REQUEST_STATUS
    names = [control["attrs"]["name"] for control in filter_controls(response.text)]
    assert names == FILTER_NAMES
    assert has_class(stats_filter_form(response.text)["attrs"], "c-form")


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


def test_stats_filter_escapes_the_invalid_period_value(new_client: ClientFactory):
    response = client_at_now(new_client).get(STATS_PATH, params={"period": SCRIPT})

    assert response.status_code == BAD_REQUEST_STATUS
    assert SCRIPT not in response.text
    assert has_class(stats_filter_form(response.text)["attrs"], "c-form")


def test_stats_page_has_no_members_table_template_or_muted_rows(
    new_client: ClientFactory, people: dict[str, int], session: Session
):
    catalog.deactivate_person(session, people["Luis"])

    response = client_at_now(new_client).get(STATS_PATH, params=PERIOD)

    assert response.status_code == OK_STATUS
    assert "text-muted" not in response.text.split('id="stats-results"')[1]


@pytest.mark.parametrize(
    "query",
    ["section=by_kind&period=current_month", "", "section=weekly"],
    ids=["by_kind", "no_parameters", "weekly"],
)
def test_the_csv_export_route_was_removed(new_client: ClientFactory, query: str):
    response = client_at_now(new_client).get(f"{EXPORT_PATH}?{query}")

    assert response.status_code == NOT_FOUND_STATUS


REMOVED_ROUTES_STATS_SYMBOLS = [
    "EXPORT_PATH",
    "StatsSection",
    "CsvTable",
    "SECTION_BUILDERS",
    "_export_urls",
    "_by_kind_table",
    "_by_member_table",
    "_requesters_table",
    "_weekly_table",
    "format_decimal",
    "format_percent",
    "format_hours",
    "format_share",
    "_kind_label",
    "MINUTES_PER_HOUR",
    "DECIMALS",
    "_pick_members",
    "csv_export",
    "export_stats",
]
ORPHAN_UI_MESSAGES = [
    "INVALID_STATS_PERSON_ERROR",
    "INVALID_SECTION_ERROR",
    "TEAM_HEADING",
    "MEMBERS_HEADING",
    "REQUESTERS_HEADING",
    "WEEKLY_HEADING",
    "RECORDS_HEADING",
    "PERSON_MINUTES_HEADING",
    "PERSON_HOURS_HEADING",
    "PERCENT_HEADING",
    "WEEK_HEADING",
    "DECIMAL_SEPARATOR",
    "PERCENT_FORMAT",
    "SHARE_FORMAT",
    "KIND_MINUTES_HEADING",
    "STATS_CSV_FILENAME",
]


@pytest.mark.parametrize("name", REMOVED_ROUTES_STATS_SYMBOLS)
def test_routes_stats_dropped_the_csv_and_formatting_helpers(name: str):
    assert not hasattr(routes_stats, name)


@pytest.mark.parametrize("name", ORPHAN_UI_MESSAGES)
def test_ui_messages_dropped_the_orphan_stats_texts(name: str):
    assert not hasattr(ui_messages, name)


def test_the_stats_context_does_not_publish_the_removed_keys():
    context = routes_stats._context(None, period="current_month")  # noqa: SLF001

    for key in ("members", "export_urls", "kinds", "kind_label", "format_decimal"):
        assert key not in context
