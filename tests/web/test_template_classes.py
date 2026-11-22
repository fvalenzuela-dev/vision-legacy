"""Class rules of the templates already migrated to Tailwind, and the pages that render them."""

import datetime as dt
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from conftest import ClientFactory, JiraClientFactory
from css_rules import compiled_css
from radar_equipo.domain import catalog, records

TEMPLATES_DIR = Path(__file__).resolve().parents[2] / "src" / "radar_equipo" / "web" / "templates"
MIGRATED_TEMPLATES = [
    "settings.html",
    "settings_people.html",
    "records_list.html",
    "records_table.html",
    "record_form.html",
]
COLOR_CHECKED_TEMPLATES = [
    *MIGRATED_TEMPLATES,
    "base.html",
    "components/forms.html",
    "components/icons.html",
]
MIGRATED_PAGES = ["/settings", "/records", "/records/new"]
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


def class_tokens(source: str) -> list[str]:
    """Return every class name of the ``class`` attributes, including Jinja string literals."""
    tokens: list[str] = []
    for value in CLASS_ATTRIBUTE_PATTERN.findall(source):
        for expression in JINJA_EXPRESSION_PATTERN.findall(value):
            for single, double in JINJA_STRING_PATTERN.findall(expression):
                tokens.extend((single or double).split())
        tokens.extend(JINJA_EXPRESSION_PATTERN.sub(" ", value).split())
    return tokens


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
    }

    assert components
    for component in sorted(components):
        pattern = rf"\.{re.escape(component)}(?![\w-])"
        assert re.search(pattern, css), f"{component} is not defined in app.css"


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


@pytest.mark.parametrize("name", ["settings_people.html", "records_table.html"])
def test_data_tables_are_drawn_by_the_tables_macro(name: str):
    source = template_source(name)

    assert '{% import "components/tables.html" as tables %}' in source
    assert "{% call tables.table(" in source
    assert "<table" not in source
