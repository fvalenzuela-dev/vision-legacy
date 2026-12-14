"""Class rules of the templates already migrated to Tailwind, and the pages that render them."""

import datetime as dt
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from conftest import ClientFactory, JiraClientFactory
from css_rules import compiled_css
from jira_fakes import FakeJira, issue_json
from radar_equipo.domain import catalog, records
from radar_equipo.web.stats_jira_view import KIND_CARD_TONES, CardTone

TEMPLATES_DIR = Path(__file__).resolve().parents[2] / "src" / "radar_equipo" / "web" / "templates"
MIGRATED_TEMPLATES = [
    "settings.html",
    "settings_people.html",
    "records_list.html",
    "records_table.html",
    "record_form.html",
    "incidents.html",
    "history.html",
    "stats.html",
    "dashboard.html",
]
COLOR_CHECKED_TEMPLATES = [
    *MIGRATED_TEMPLATES,
    "layout.html",
    "components/forms.html",
    "components/icons.html",
    "components/jira_issues.html",
]
MIGRATED_PAGES = [
    "/settings",
    "/records",
    "/records/new",
    "/incidents",
    "/history",
    "/stats",
    "/dashboard",
]
CLASS_ATTRIBUTE_PATTERN = re.compile(r'\bclass="([^"]*)"')
JINJA_STRING_PATTERN = re.compile(r"""'([^']*)'|"([^"]*)\"""")
JINJA_EXPRESSION_PATTERN = re.compile(r"\{\{.*?\}\}|\{%.*?%\}", re.DOTALL)
RAW_COLOR_PATTERN = re.compile(
    r"^(?:bg|text|border|ring|outline|fill|stroke|divide|from|via|to|accent|caret|decoration"
    r"|shadow|placeholder)-(?:slate|gray|zinc|neutral|stone|red|orange|amber|yellow|lime|green"
    r"|emerald|teal|cyan|sky|blue|indigo|violet|purple|fuchsia|pink|rose|black|white)(?:-|$)"
)
ARBITRARY_COLOR_PATTERN = re.compile(r"-\[(?:#|rgb|hsl)")
PICO_CLASSES = frozenset(
    {"secondary", "outline", "overflow-auto", "grid", "error", "notice", "inactive"}
)
INLINE_STYLE_PATTERN = re.compile(r"\bstyle=|<style\b", re.IGNORECASE)
COMPONENT_CLASS_PATTERN = re.compile(r"^c-[a-z0-9_-]+$")
# Markers that only hook the BEM elements (``c-stat__*``) and add nothing to ``c-card``.
MARKER_CLASSES = frozenset({"c-stat"})
# Class prefixes (``c-<name>--``) a template completes with ``{{ value }}``, and every value
# that can fill them. A prefix that is not listed here makes the component class test fail.
DYNAMIC_CLASS_PREFIXES: dict[str, tuple[str, ...]] = {
    "c-notice--": tuple(sorted(set(KIND_CARD_TONES.values()))),
    "c-stat--": tuple(CardTone),
}
DYNAMIC_PREFIX_SUFFIX = "--"
LONG_COMMENT_WORDS = 200
OK_STATUS = 200
SERVICE_UNAVAILABLE = 503
STALE_NOW = dt.datetime(2026, 11, 20, 15, 0)
STALE_LATER = STALE_NOW + dt.timedelta(minutes=10)


def class_tokens(source: str) -> list[str]:
    """Return every class name of the ``class`` attributes, including Jinja string literals."""
    tokens: list[str] = []
    for value in CLASS_ATTRIBUTE_PATTERN.findall(source):
        for expression in JINJA_EXPRESSION_PATTERN.findall(value):
            for single, double in JINJA_STRING_PATTERN.findall(expression):
                tokens.extend((single or double).split())
        tokens.extend(JINJA_EXPRESSION_PATTERN.sub(" ", value).split())
    return tokens


def dynamic_prefixes(source: str) -> set[str]:
    """Return the class tokens of ``source`` that end in ``--``, waiting for a ``{{ value }}``."""
    return {token for token in class_tokens(source) if token.endswith(DYNAMIC_PREFIX_SUFFIX)}


def unlisted_prefixes(source: str) -> set[str]:
    """Return the dynamic class prefixes of ``source`` missing from ``DYNAMIC_CLASS_PREFIXES``."""
    return dynamic_prefixes(source) - set(DYNAMIC_CLASS_PREFIXES)


def forbidden_classes(source: str) -> list[str]:
    """Return the classes that are raw colors, arbitrary colors or Pico classes."""
    return [
        token
        for token in class_tokens(source)
        if RAW_COLOR_PATTERN.match(token)
        or ARBITRARY_COLOR_PATTERN.search(token)
        or token in PICO_CLASSES
    ]


def template_source(name: str) -> str:
    return (TEMPLATES_DIR / name).read_text(encoding="utf-8")


def test_analyzer_rejects_raw_colors_and_arbitrary_colors():
    sample = '<p class="bg-red-500 text-[#fff] border-[rgb(1,2,3)] ring-blue-500/50">'

    assert forbidden_classes(sample) == [
        "bg-red-500",
        "text-[#fff]",
        "border-[rgb(1,2,3)]",
        "ring-blue-500/50",
    ]


def test_analyzer_accepts_semantic_classes_and_layout_utilities():
    sample = '<p class="bg-danger-soft text-muted flex gap-2 c-alert">'

    assert forbidden_classes(sample) == []


def test_analyzer_rejects_pico_classes_also_inside_jinja_expressions():
    sample = "<tr class=\"{{ '' if active else 'inactive' }} secondary outline\">"

    assert sorted(forbidden_classes(sample)) == ["inactive", "outline", "secondary"]


@pytest.mark.parametrize("name", COLOR_CHECKED_TEMPLATES)
def test_migrated_templates_use_no_raw_colors_or_pico_classes(name: str):
    assert forbidden_classes(template_source(name)) == []


@pytest.mark.parametrize("name", COLOR_CHECKED_TEMPLATES)
def test_migrated_templates_have_no_inline_styles(name: str):
    assert not INLINE_STYLE_PATTERN.search(template_source(name))


@pytest.mark.parametrize("name", MIGRATED_TEMPLATES)
def test_component_classes_of_migrated_templates_exist_in_the_compiled_css(name: str):
    css = compiled_css()
    components = {
        token
        for token in class_tokens(template_source(name))
        if COMPONENT_CLASS_PATTERN.match(token)
        and token not in MARKER_CLASSES
        and not token.endswith(DYNAMIC_PREFIX_SUFFIX)
    }

    assert components
    for component in sorted(components):
        pattern = rf"\.{re.escape(component)}(?![\w-])"
        assert re.search(pattern, css), f"{component} is not defined in app.css"


def test_analyzer_finds_the_dynamic_class_prefix_of_a_template_expression():
    sample = '<p class="c-card c-notice c-notice--{{ card.tone }}">'

    assert dynamic_prefixes(sample) == {"c-notice--"}
    assert unlisted_prefixes(sample) == set()


def test_analyzer_rejects_a_dynamic_class_prefix_that_is_not_listed():
    sample = '<p class="c-foo--{{ x }} c-notice--{{ y }}">'

    assert unlisted_prefixes(sample) == {"c-foo--"}


@pytest.mark.parametrize("name", MIGRATED_TEMPLATES)
def test_dynamic_class_prefixes_of_migrated_templates_are_listed(name: str):
    assert unlisted_prefixes(template_source(name)) == set()


def test_stats_template_uses_the_notice_prefix():
    assert "c-notice--" in dynamic_prefixes(template_source("stats.html"))


def test_stats_template_uses_the_stat_tone_prefix():
    assert "c-stat--" in dynamic_prefixes(template_source("stats.html"))


@pytest.mark.parametrize("name", MIGRATED_TEMPLATES)
def test_every_value_of_a_used_dynamic_prefix_exists_in_the_compiled_css(name: str):
    css = compiled_css()

    for prefix in sorted(dynamic_prefixes(template_source(name))):
        for value in DYNAMIC_CLASS_PREFIXES[prefix]:
            pattern = rf"\.{re.escape(prefix + value)}(?![\w-])"
            assert re.search(pattern, css), f"{prefix}{value} is not defined in app.css"


@pytest.mark.parametrize("path", MIGRATED_PAGES)
def test_migrated_pages_link_only_the_compiled_bundle(new_client: ClientFactory, path: str):
    client: TestClient = new_client()

    page = client.get(path).text

    links = re.findall(r'<link rel="stylesheet" href="([^"]+)"', page)
    assert links == ["/static/app.css"]


def test_component_lookup_does_not_confuse_a_modifier_with_its_base():
    css = ".c-alert--danger{color:red}"

    assert re.search(rf"\.{re.escape('c-alert')}(?![\w-])", css) is None


def test_migrated_pages_render_no_raw_colors_or_pico_classes(
    new_jira_client: JiraClientFactory, session: Session, app_url: str
):
    ana = catalog.create_person(session, "Ana Pérez")
    beto = catalog.create_person(session, "Beto Ruiz")
    catalog.deactivate_person(session, beto.id)
    catalog.activate_person(session, ana.id)
    record = records.create_record(
        session,
        records.RecordInput(
            kind=records.RecordKind.MEETING,
            date=dt.date(2026, 3, 10),
            duration_min=30,
            person_ids=[ana.id],
            description="Weekly sync",
        ),
    )
    client = new_jira_client()
    headers = {"Origin": app_url}
    pages = [
        client.get("/settings").text,
        client.get("/settings", headers={"HX-Request": "true"}).text,
        client.get("/records").text,
        client.get("/records", headers={"HX-Request": "true"}).text,
        client.get("/records", params={"done": "deleted"}).text,
        client.get("/records/new").text,
        client.get("/records/new", params={"saved": "1"}).text,
        client.get(f"/records/{record.id}/edit").text,
        client.post(
            "/records",
            data={"kind": "meeting", "duration_min": "0"},
            headers=headers,
        ).text,
        client.post("/settings/jira/sync", data={}, headers=headers).text,
        new_jira_client(configured=False)
        .post("/settings/jira/sync", data={}, headers=headers)
        .text,
    ]

    for page in pages:
        assert forbidden_classes(page) == []
    assert "text-muted" in pages[0]


@pytest.mark.parametrize(
    "name",
    [
        "settings_people.html",
        "records_table.html",
        "incidents.html",
        "stats.html",
    ],
)
def test_data_tables_are_drawn_by_the_tables_macro(name: str):
    source = template_source(name)

    assert '{% import "components/tables.html" as tables %}' in source
    assert "{% call tables.table(" in source
    assert "<table" not in source


def rich_incident_issue() -> dict:
    """Build a ticket with a long comment from another person, an origin and a linked issue."""
    comment_text = "word " * LONG_COMMENT_WORDS
    link_template = {
        "type": {"name": "Blocks", "inward": "is blocked by", "outward": "blocks"},
        "outwardIssue": {
            "key": "OPS-70",
            "fields": {
                "summary": "Other",
                "status": {"name": "Open", "statusCategory": {"key": "new"}},
            },
        },
    }
    related = {
        "type": {"name": "Relates", "inward": "relates to", "outward": "relates to"},
        "outwardIssue": {
            "key": "OPS-71",
            "fields": {
                "summary": "Rel",
                "status": {"name": "Open", "statusCategory": {"key": "new"}},
            },
        },
    }
    comment = {
        "comments": [
            {
                "author": {
                    "accountId": "acc-zoe",
                    "displayName": "Zoe",
                    "accountType": "atlassian",
                },
                "created": "2026-11-19T10:21:54.473-0500",
                "body": {
                    "type": "doc",
                    "version": 1,
                    "content": [
                        {"type": "paragraph", "content": [{"type": "text", "text": comment_text}]}
                    ],
                },
            }
        ],
        "total": 1,
        "startAt": 0,
    }
    return issue_json("OPS-1", links=[link_template, related], comment=comment)


def test_incidents_pages_render_no_raw_colors_or_pico_classes(
    new_jira_client: JiraClientFactory, session: Session, fake_jira: FakeJira
):
    catalog.activate_person(session, catalog.create_person(session, "Ana Pérez").id)
    fake_jira.search_status = 401
    fake_jira.search_body = {}
    auth_error_page = new_jira_client().get("/incidents").text
    fake_jira.search_status = OK_STATUS
    fake_jira.search_body = {
        "issues": [rich_incident_issue(), issue_json("OPS-3", "acc-zoe", "Zoe")]
    }
    client = new_jira_client()
    pages = [
        client.get("/incidents").text,
        client.get("/incidents", headers={"HX-Request": "true"}).text,
        client.get("/incidents", params={"date_from": "x"}).text,
        new_jira_client(configured=False).get("/incidents").text,
        auth_error_page,
    ]

    for page in pages:
        assert forbidden_classes(page) == []
    assert "c-badge" in pages[0]
    assert "c-comment-" not in pages[0]
    assert "c-origin-list" in pages[0]
    assert "c-links" not in pages[0]
    assert "c-badge--info" in pages[0]
    assert "c-alert--danger" in pages[2]
    assert "c-alert--danger" in pages[4]


def test_incidents_page_with_a_stale_snapshot_renders_no_raw_colors_or_pico_classes(
    new_jira_client: JiraClientFactory, session: Session, fake_jira: FakeJira
):
    catalog.activate_person(session, catalog.create_person(session, "Ana Pérez").id)
    assert new_jira_client(now=STALE_NOW).get("/incidents").status_code == OK_STATUS
    fake_jira.search_status = SERVICE_UNAVAILABLE
    fake_jira.search_body = {}

    page = new_jira_client(now=STALE_LATER).get("/incidents").text

    assert "c-alert--warning" in page
    assert forbidden_classes(page) == []


def test_stats_pages_render_no_raw_colors_or_pico_classes(
    new_jira_client: JiraClientFactory, session: Session, fake_jira: FakeJira
):
    ana = catalog.create_person(session, "Ana Pérez")
    beto = catalog.create_person(session, "Beto Ruiz")
    catalog.activate_person(session, ana.id)
    for person_id in (ana.id, beto.id):
        records.create_record(
            session,
            records.RecordInput(
                kind=records.RecordKind.MEETING,
                date=dt.date(2026, 11, 10),
                duration_min=30,
                person_ids=[person_id],
                description="Weekly sync",
            ),
            lambda: STALE_NOW,
        )
    catalog.deactivate_person(session, beto.id)
    params = {"date_from": "2026-11-01", "date_to": "2026-11-30"}
    fake_jira.search_body = {"issues": [issue_json("OPS-1")]}
    client = new_jira_client()
    pages = [
        client.get("/stats", params=params).text,
        client.get("/stats", params=params, headers={"HX-Request": "true"}).text,
        client.get("/stats", params={"date_from": "x"}).text,
        new_jira_client(configured=False).get("/stats", params=params).text,
        new_jira_client(history_jql="project = HIST").get("/stats", params=params).text,
    ]
    fake_jira.search_status = SERVICE_UNAVAILABLE
    fake_jira.search_body = {}
    pages.append(new_jira_client(now=STALE_LATER).get("/stats", params=params).text)
    pages.append(
        new_jira_client(now=STALE_LATER, history_jql="project = NEW")
        .get("/stats", params=params)
        .text
    )

    for page in pages:
        assert forbidden_classes(page) == []
    assert "c-stat__value" in pages[0]
    assert "c-alert--danger" in pages[2]
    assert "c-alert--warning" in pages[5]
    assert "stats-jira-summary-heading" in pages[4]
    assert "Defina JIRA_JQL_HISTORY" in pages[0]
    assert "stats-resolved-day-heading" in pages[4]
