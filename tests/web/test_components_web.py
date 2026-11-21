import re
from html.parser import HTMLParser

import pytest

from radar_equipo.web import routes_settings

IMPORT_FORMS = '{% import "components/forms.html" as forms %}'
SCRIPT_PAYLOAD = "<script>alert(1)</script>"
QUOTE_PAYLOAD = '"><script>alert(1)</script>'
FIXED_COLOR_PATTERN = re.compile(r"#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\(")
CLASS_SELECTOR_PATTERN = re.compile(r"\.([A-Za-z_][\w-]*)")
LEGACY_CLASSES = {"error", "notice", "inactive"}


class Collector(HTMLParser):
    """Collect start tags with their attributes, in document order."""

    def __init__(self):
        super().__init__()
        self.tags: list[tuple[str, dict]] = []

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))


def render(source: str, **context) -> str:
    """Render ``source`` with the forms macros imported, on the real Jinja environment."""
    template = routes_settings.templates.env.from_string(IMPORT_FORMS + source)
    return template.render(**context)


def tags_of(html: str, name: str) -> list[dict]:
    parser = Collector()
    parser.feed(html)
    return [attrs for tag, attrs in parser.tags if tag == name]


def compact(html: str) -> str:
    return re.sub(r">\s+<", "><", html.strip())


def test_field_wraps_an_input_in_a_label_without_for_or_id():
    html = render('{{ forms.field(label="Fecha", name="date", type="date", value="2026-11-21") }}')

    assert '<label class="c-field">' in html
    assert "Fecha" in html
    assert '<input type="date" name="date" value="2026-11-21">' in html
    assert "for=" not in html
    assert "id=" not in html


def test_field_with_id_links_label_and_control():
    html = render('{{ forms.field(label="Estado", name="status", id="status-filter") }}')

    assert tags_of(html, "label")[0]["for"] == "status-filter"
    assert tags_of(html, "input")[0]["id"] == "status-filter"


def test_field_width_adds_modifier_class():
    html = render('{{ forms.field(label="Duración", name="d", width="narrow") }}')

    assert '<label class="c-field c-field--narrow">' in html


def test_field_required_and_placeholder_reach_the_control():
    html = render('{{ forms.field(label="X", name="x", required=true, placeholder="Opcional") }}')

    control = tags_of(html, "input")[0]
    assert "required" in control
    assert control["placeholder"] == "Opcional"


def test_field_defaults_have_no_required_nor_placeholder():
    html = render('{{ forms.field(label="X", name="x") }}')

    control = tags_of(html, "input")[0]
    assert "required" not in control
    assert "placeholder" not in control


def test_field_textarea_renders_rows_and_value():
    html = render(
        '{{ forms.field(label="D", control="textarea", name="description", rows=3, value="hola") }}'
    )

    assert '<textarea name="description" rows="3">hola</textarea>' in html


def test_field_select_renders_options_and_marks_selected():
    html = render(
        '{{ forms.field(label="E", control="select", name="status", id="status-filter",'
        ' options=[("all","Todas"),("inactive","Solo inactivas")], value="all") }}'
    )

    assert '<select name="status" id="status-filter"' in html
    assert '<option value="all" selected>Todas</option>' in html
    assert '<option value="inactive">Solo inactivas</option>' in html


def test_field_select_matches_selected_as_text():
    html = render(
        '{{ forms.field(label="P", control="select", name="p",'
        ' options=[("", "Todas"), ("7", "Ana")], value=7) }}'
    )

    assert '<option value="7" selected>Ana</option>' in html
    assert '<option value="" selected>' not in html


def test_field_select_with_none_selects_the_empty_option():
    html = render(
        '{{ forms.field(label="P", control="select", name="p",'
        ' options=[("", "Todas"), ("7", "Ana")], value=none) }}'
    )

    assert '<option value="" selected>Todas</option>' in html
    assert '<option value="7">Ana</option>' in html


def test_field_attrs_reach_the_control():
    html = render(
        '{{ forms.field(label="P", name="p", attrs={"hx-get": "/stats", "hx-trigger": "change"}) }}'
    )

    assert 'hx-get="/stats" hx-trigger="change"' in html


@pytest.mark.parametrize("payload", [SCRIPT_PAYLOAD, QUOTE_PAYLOAD])
def test_field_escapes_label_value_option_text_and_attrs(payload):
    html = render(
        "{{ forms.field(label=payload, name='a', value=payload, attrs={'data-x': payload}) }}"
        "{{ forms.field(label='s', control='select', name='b', options=[('v', payload)]) }}",
        payload=payload,
    )

    assert "<script>" not in html
    assert "&lt;script&gt;" in html


def test_field_rejects_invalid_attribute_names():
    with pytest.raises(ValueError):
        render('{{ forms.field(label="X", name="x", attrs={"a b": "x"}) }}')


def test_field_row_defaults_to_auto_layout_and_wraps_content():
    html = render("{% call forms.field_row() %}<b>hi</b>{% endcall %}")

    assert compact(html) == '<div class="c-row c-row--auto"><b>hi</b></div>'


def test_field_row_split_layout():
    html = render('{% call forms.field_row("split") %}x{% endcall %}')

    assert '<div class="c-row c-row--split">' in html


def test_actions_wraps_its_content():
    html = render("{% call forms.actions() %}<button>Ok</button>{% endcall %}")

    assert compact(html) == '<div class="c-actions"><button>Ok</button></div>'


def test_hidden_fields_render_one_input_per_pair():
    html = render('{{ forms.hidden_fields([("sort","account"),("order","desc")]) }}')

    assert compact(html) == (
        '<input type="hidden" name="sort" value="account">'
        '<input type="hidden" name="order" value="desc">'
    )


def test_hidden_fields_with_empty_list_render_nothing():
    html = render("{{ forms.hidden_fields([]) }}")

    assert html.strip() == ""


def test_hidden_fields_escape_values():
    html = render("{{ forms.hidden_fields([('a', payload)]) }}", payload=QUOTE_PAYLOAD)

    assert "<script>" not in html


def test_components_stylesheet_is_served_as_css(new_client):
    response = new_client().get("/static/components.css")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/css")


def test_components_stylesheet_keeps_legacy_classes_and_has_no_fixed_colors(new_client):
    css = new_client().get("/static/components.css").text

    for name in LEGACY_CLASSES:
        assert f".{name} " in css
    assert not FIXED_COLOR_PATTERN.findall(css)


def test_components_stylesheet_prefixes_new_classes_with_c(new_client):
    css = new_client().get("/static/components.css").text

    new_classes = set(CLASS_SELECTOR_PATTERN.findall(css)) - LEGACY_CLASSES
    assert new_classes
    assert all(name.startswith("c-") for name in new_classes)
