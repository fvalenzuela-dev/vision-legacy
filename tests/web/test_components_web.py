import re
from html.parser import HTMLParser
from pathlib import Path

import pytest

from radar_equipo.web import routes_settings

COMPONENTS_CSS = Path(routes_settings.__file__).parent / "static" / "components.css"
IMPORT_FORMS = '{% import "components/forms.html" as forms %}'
SCRIPT_PAYLOAD = "<script>alert(1)</script>"
QUOTE_PAYLOAD = '"><script>alert(1)</script>'
FIXED_COLOR_PATTERN = re.compile(r"#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\(")
FUNCTIONAL_COLOR_PATTERN = re.compile(r"rgba?\(|hsla?\(")
HEX_PATTERN = re.compile(r"#[0-9a-fA-F]{3,8}\b")
PALETTE_MARKER = "/* Palette"
DECLARATION_PATTERN = re.compile(r"([\w-]+)\s*:\s*([^;{}]+);")
PALETTE_VARIABLE_PREFIXES = ("--pico-", "--c-")
CLASS_SELECTOR_PATTERN = re.compile(r"\.([A-Za-z_][\w-]*)")
LEGACY_CLASSES = {"error", "notice", "inactive"}
BUTTON_GROUP_ONCLICK = "this.form.elements[this.dataset.target].value = this.dataset.value"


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


def test_field_escapes_textarea_value_placeholder_and_id():
    html = render(
        "{{ forms.field(label='t', name='a', control='textarea', value=payload) }}"
        "{{ forms.field(label='p', name='b', placeholder=payload) }}"
        "{{ forms.field(label='i', name='c', id=payload) }}",
        payload=QUOTE_PAYLOAD,
    )

    assert "<script>" not in html
    assert html.count("&lt;script&gt;") >= 4


def test_field_escapes_the_textarea_placeholder():
    html = render(
        "{{ forms.field(label='t', name='a', control='textarea', placeholder=payload) }}",
        payload=QUOTE_PAYLOAD,
    )

    assert "<script>" not in html
    assert 'placeholder="&#34;&gt;&lt;script&gt;' in html


def test_field_attrs_value_with_quotes_round_trips_as_one_attribute():
    html = render(
        "{{ forms.field(label='x', name='a', attrs={'data-x': payload}) }}", payload=QUOTE_PAYLOAD
    )

    assert tags_of(html, "input")[0]["data-x"] == QUOTE_PAYLOAD
    assert not tags_of(html, "script")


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
    assert PALETTE_MARKER in css
    rules, palette = css.split(PALETTE_MARKER, 1)
    assert not FIXED_COLOR_PATTERN.findall(rules)
    assert HEX_PATTERN.findall(palette)
    assert not FUNCTIONAL_COLOR_PATTERN.findall(palette)
    for name, value in DECLARATION_PATTERN.findall(palette):
        if HEX_PATTERN.search(value):
            assert name.startswith(PALETTE_VARIABLE_PREFIXES)


def test_components_stylesheet_prefixes_new_classes_with_c(new_client):
    css = new_client().get("/static/components.css").text

    new_classes = set(CLASS_SELECTOR_PATTERN.findall(css)) - LEGACY_CLASSES
    assert new_classes
    assert all(name.startswith("c-") for name in new_classes)


KIND_OPTIONS = '[("meeting","Reunión"),("emergency","Emergencia")]'
PEOPLE_OPTIONS = '[(1,"Ana"),(2,"Bea"),(3,"Carla")]'
SHORTCUTS = '[(15,"15 min"),(60,"1 h")]'


def tags_with_parent(html: str, name: str) -> list[tuple[dict, dict]]:
    """Return ``(attrs, parent attrs)`` for each ``name`` start tag."""

    class Tree(HTMLParser):
        def __init__(self):
            super().__init__()
            self.stack: list[dict] = []
            self.found: list[tuple[dict, dict]] = []

        def handle_starttag(self, tag, attrs):
            attributes = dict(attrs)
            if tag == name:
                self.found.append((attributes, self.stack[-1] if self.stack else {}))
            if tag not in ("input", "br"):
                self.stack.append(attributes)

        def handle_endtag(self, tag):
            if tag not in ("input", "br") and self.stack:
                self.stack.pop()

    tree = Tree()
    tree.feed(html)
    return tree.found


def test_segmented_renders_radios_inside_option_labels():
    html = render(
        f"{{{{ forms.segmented('Tipo', 'kind', {KIND_OPTIONS},"
        " selected='emergency', required=true) }}"
    )

    assert '<fieldset class="c-segmented">' in html
    assert "<legend>Tipo</legend>" in html
    radios = tags_with_parent(html, "input")
    assert [attrs["name"] for attrs, _ in radios] == ["kind", "kind"]
    assert all(attrs["type"] == "radio" and "required" in attrs for attrs, _ in radios)
    assert all(parent["class"] == "c-segmented__option" for _, parent in radios)
    assert '<input type="radio" name="kind" value="emergency" checked required>' in html
    assert "checked" not in next(attrs for attrs, _ in radios if attrs["value"] == "meeting")


def test_segmented_without_selection_checks_nothing():
    html = render(f'{{{{ forms.segmented("Tipo", "kind", {KIND_OPTIONS}) }}}}')

    assert not [attrs for attrs in tags_of(html, "input") if "checked" in attrs]
    assert not [attrs for attrs in tags_of(html, "input") if "required" in attrs]


def test_chips_render_checkboxes_inside_chip_labels():
    html = render(
        f'{{{{ forms.chips("Personas", "person_ids", {PEOPLE_OPTIONS}, selected=["1","3"]) }}}}'
    )

    assert '<fieldset class="c-chips c-chips--4">' in html
    boxes = tags_with_parent(html, "input")
    assert [attrs["name"] for attrs, _ in boxes] == ["person_ids"] * 3
    assert all(attrs["type"] == "checkbox" for attrs, _ in boxes)
    assert all(parent["class"] == "c-chip" for _, parent in boxes)
    assert 'value="1" checked' in html
    assert 'value="3" checked' in html
    assert "checked" not in next(attrs for attrs, _ in boxes if attrs["value"] == "2")


def test_chips_compare_selected_values_as_text():
    html = render(f'{{{{ forms.chips("P", "person_ids", {PEOPLE_OPTIONS}, selected=[1]) }}}}')

    assert 'value="1" checked' in html
    assert len([attrs for attrs in tags_of(html, "input") if "checked" in attrs]) == 1


def test_chips_empty_options_show_the_empty_text_only():
    html = render('{{ forms.chips("P", "person_ids", [], empty_text="No hay personas activas.") }}')

    assert "<p>No hay personas activas.</p>" in html
    assert not tags_of(html, "input")


def test_chips_empty_options_without_empty_text_show_no_paragraph():
    html = render('{{ forms.chips("P", "person_ids", []) }}')

    assert not tags_of(html, "p")
    assert not tags_of(html, "input")


def test_chips_columns_set_the_modifier_class():
    html = render(f'{{{{ forms.chips("P", "person_ids", {PEOPLE_OPTIONS}, columns=2) }}}}')

    assert '<fieldset class="c-chips c-chips--2">' in html


def test_button_group_renders_shortcut_buttons_with_a_constant_onclick():
    html = render(
        f'{{{{ forms.button_group("Duraciones frecuentes", {SHORTCUTS}, target="duration_min") }}}}'
    )

    assert '<div role="group" class="c-button-group" aria-label="Duraciones frecuentes">' in html
    buttons = tags_of(html, "button")
    assert [button["data-value"] for button in buttons] == ["15", "60"]
    for button in buttons:
        assert button["type"] == "button"
        assert button["class"] == "secondary outline"
        assert button["data-target"] == "duration_min"
    assert {button["onclick"] for button in buttons} == {BUTTON_GROUP_ONCLICK}


def test_selection_macros_escape_every_received_text():
    html = render(
        "{{ forms.segmented(payload, 'k', [('v', payload)]) }}"
        "{{ forms.chips(payload, 'p', [('v', payload)]) }}"
        "{{ forms.button_group(payload, [('v', payload)], target=payload) }}",
        payload=SCRIPT_PAYLOAD,
    )

    assert "<script>" not in html
    assert "&lt;script&gt;" in html
    assert "alert(1)" not in "".join(button["onclick"] for button in tags_of(html, "button"))


def test_components_stylesheet_highlights_selection_with_has():
    css = COMPONENTS_CSS.read_text()

    for selector in (".c-segmented__option", ".c-chip"):
        rules = [rule for rule in css.split("}") if selector in rule.split("{")[0]]
        assert any(":has(" in rule.split("{")[0] for rule in rules), selector
    assert ":has(:checked)" in css
    assert ":has(:focus-visible)" in css
