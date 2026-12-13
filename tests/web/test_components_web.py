import re
from html.parser import HTMLParser
from pathlib import Path

import pytest

from css_rules import RULE_PATTERN
from radar_equipo.web import routes_settings

IMPORT_FORMS = '{% import "components/forms.html" as forms %}'
SCRIPT_PAYLOAD = "<script>alert(1)</script>"
QUOTE_PAYLOAD = '"><script>alert(1)</script>'
FIXED_COLOR_PATTERN = re.compile(r"#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\(|oklch\(|color-mix")
CLASS_SELECTOR_PATTERN = re.compile(r"\.([A-Za-z_][\w-]*)")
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


def test_app_stylesheet_is_served_as_css(new_client):
    response = new_client().get("/static/app.css")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/css")


def test_app_stylesheet_component_rules_have_no_fixed_colors(new_client):
    css = new_client().get("/static/app.css").text

    component_bodies = [body for selectors, body in RULE_PATTERN.findall(css) if ".c-" in selectors]
    assert component_bodies
    assert not any(FIXED_COLOR_PATTERN.search(body) for body in component_bodies)


def test_app_stylesheet_prefixes_its_component_classes_with_c(new_client):
    css = new_client().get("/static/app.css").text

    component_selectors = " ".join(
        selectors for selectors, _ in RULE_PATTERN.findall(css) if ".c-" in selectors
    )
    new_classes = {
        name
        for name in CLASS_SELECTOR_PATTERN.findall(component_selectors)
        if name.startswith("c-")
    }
    assert {"c-field", "c-btn", "c-segmented", "c-chip", "c-row"} <= new_classes
    assert all(re.fullmatch(r"c-[a-z0-9_-]+", name) for name in new_classes)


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


def test_chips_auto_columns_set_the_auto_modifier_class():
    html = render(f'{{{{ forms.chips("P", "person_ids", {PEOPLE_OPTIONS}, columns="auto") }}}}')

    assert '<fieldset class="c-chips c-chips--auto">' in html


def test_button_group_renders_shortcut_buttons_with_a_constant_onclick():
    html = render(
        f'{{{{ forms.button_group("Duraciones frecuentes", {SHORTCUTS}, target="duration_min") }}}}'
    )

    assert '<div role="group" class="c-button-group" aria-label="Duraciones frecuentes">' in html
    buttons = tags_of(html, "button")
    assert [button["data-value"] for button in buttons] == ["15", "60"]
    for button in buttons:
        assert button["type"] == "button"
        assert button["class"] == "c-btn c-btn--secondary"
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


TAB_ITEMS = '[("a","Uno","p1"),("b","Dos","p2"),("c","Tres","p3")]'
TABS_CALL = (
    '{% call(payload) forms.tabs("Responsable", "t", ITEMS) %}<i>{{ payload }}</i>{% endcall %}'
)


def render_tabs(items: str = TAB_ITEMS, legend: str = "Responsable") -> str:
    source = TABS_CALL.replace("ITEMS", items).replace('"Responsable"', f'"{legend}"')
    return render(source)


def test_tabs_render_fieldset_legend_and_radio_label_panel_per_item():
    html = render_tabs()

    assert tags_of(html, "fieldset") == [{"class": "c-tabs"}]
    assert "<legend>Responsable</legend>" in html
    radios = tags_of(html, "input")
    assert [(r["type"], r["name"], r["id"], r["value"]) for r in radios] == [
        ("radio", "t", "t-a", "a"),
        ("radio", "t", "t-b", "b"),
        ("radio", "t", "t-c", "c"),
    ]
    assert all(r["class"] == "c-tabs__radio" for r in radios)
    labels = tags_of(html, "label")
    assert [(lb["class"], lb["for"], lb["id"]) for lb in labels] == [
        ("c-tabs__tab", "t-a", "t-a-tab"),
        ("c-tabs__tab", "t-b", "t-b-tab"),
        ("c-tabs__tab", "t-c", "t-c-tab"),
    ]
    panels = tags_of(html, "div")
    assert [(p["class"], p["role"], p["aria-labelledby"]) for p in panels] == [
        ("c-tabs__panel", "region", "t-a-tab"),
        ("c-tabs__panel", "region", "t-b-tab"),
        ("c-tabs__panel", "region", "t-c-tab"),
    ]


def test_tabs_texts_and_order_are_radio_label_panel():
    html = compact(render_tabs())

    assert re.findall(r"<label[^>]*>([^<]*)</label>", html) == ["Uno", "Dos", "Tres"]
    assert re.findall(r"<i>([^<]*)</i>", html) == ["p1", "p2", "p3"]
    pattern = r'<input[^>]*id="t-a"[^>]*><label[^>]*>Uno</label><div[^>]*><i>p1</i></div>'
    assert re.search(pattern, html)
    assert html.index('id="t-a"') < html.index('id="t-b"')


def test_tabs_only_first_radio_is_checked():
    radios = tags_of(render_tabs(), "input")

    assert ["checked" in radio for radio in radios] == [True, False, False]


def render_selected_tabs(selected: str) -> str:
    source = (
        '{% call(payload) forms.tabs("Responsable", "t", ITEMS, selected=SELECTED) %}'
        "<i>{{ payload }}</i>{% endcall %}"
    )
    return render(source.replace("ITEMS", TAB_ITEMS).replace("SELECTED", f'"{selected}"'))


def test_tabs_selected_marks_only_the_requested_radio():
    radios = tags_of(render_selected_tabs("b"), "input")

    assert ["checked" in radio for radio in radios] == [False, True, False]


def test_tabs_selected_that_does_not_exist_marks_the_first_radio():
    radios = tags_of(render_selected_tabs("zz"), "input")

    assert ["checked" in radio for radio in radios] == [True, False, False]


def test_tabs_single_item_is_checked():
    radios = tags_of(render_tabs('[("a","Uno","p1")]'), "input")

    assert len(radios) == 1
    assert "checked" in radios[0]


def test_tabs_without_items_render_nothing():
    html = render_tabs("[]")

    assert html.strip() == ""
    assert "fieldset" not in html


def test_tabs_with_an_empty_generator_render_nothing():
    source = '{% call(payload) forms.tabs("Responsable", "t", items) %}{{ payload }}{% endcall %}'

    html = render(source, items=(item for item in []))

    assert "fieldset" not in html


def test_tabs_with_a_generator_render_every_item():
    source = '{% call(payload) forms.tabs("Responsable", "t", items) %}{{ payload }}{% endcall %}'

    html = render(source, items=((str(index), "L", "P") for index in range(2)))

    assert len(tags_of(html, "input")) == 2


def test_tabs_escape_legend_label_key_and_payload():
    source = '{% call(payload) forms.tabs(legend, "t", items) %}<i>{{ payload }}</i>{% endcall %}'
    items = [(QUOTE_PAYLOAD, SCRIPT_PAYLOAD, SCRIPT_PAYLOAD)]

    html = render(source, legend=SCRIPT_PAYLOAD, items=items)

    assert "<script>" not in html
    assert "alert(1)</script>" not in html
    escaped = "&lt;script&gt;alert(1)&lt;/script&gt;"
    assert f"<legend>{escaped}</legend>" in html
    assert f">{escaped}</label>" in html
    assert f"<i>{escaped}</i>" in html
    assert tags_of(html, "input")[0]["value"] == QUOTE_PAYLOAD


def test_tabs_html_has_no_script_handlers_or_htmx():
    html = render_tabs()

    assert "onclick" not in html
    assert "<script" not in html
    assert "hx-" not in html


def test_button_defaults_to_a_primary_submit_button():
    html = render('{{ forms.button("Guardar") }}')

    assert html.strip() == '<button type="submit" class="c-btn c-btn--primary">Guardar</button>'


def test_button_takes_variant_size_and_type():
    html = render('{{ forms.button("Eliminar", variant="danger", size="sm", type="button") }}')

    attrs = tags_of(html, "button")[0]
    assert attrs == {"type": "button", "class": "c-btn c-btn--danger c-btn--sm"}


def test_button_renders_extra_attributes():
    source = '{{ forms.button("Ir", attrs={"formaction": "/x", "formmethod": "post"}) }}'

    attrs = tags_of(render(source), "button")[0]

    assert attrs["formaction"] == "/x"
    assert attrs["formmethod"] == "post"
    assert attrs["class"] == "c-btn c-btn--primary"


def test_button_escapes_text_and_attributes():
    source = '{{ forms.button(payload, attrs={"data-x": quote}) }}'

    html = render(source, payload=SCRIPT_PAYLOAD, quote=QUOTE_PAYLOAD)

    assert "<script>" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;</button>" in html
    assert tags_of(html, "button")[0]["data-x"] == QUOTE_PAYLOAD


@pytest.mark.parametrize(
    ("kind", "role"),
    [("danger", "alert"), ("warning", "alert"), ("success", "status"), ("info", "status")],
)
def test_alert_is_a_paragraph_with_its_kind_class_and_role(kind, role):
    html = render("{{ forms.alert(kind, 'Falló') }}", kind=kind)

    assert html.strip() == f'<p class="c-alert c-alert--{kind}" role="{role}">Falló</p>'


def test_alert_escapes_the_text():
    html = render("{{ forms.alert('danger', payload) }}", payload=SCRIPT_PAYLOAD)

    assert "<script>" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;</p>" in html


@pytest.mark.parametrize("kind", ["otro", "primary", "", "Danger"])
def test_alert_with_an_unknown_kind_renders_nothing(kind):
    html = render("{{ forms.alert(kind, 'x') }}", kind=kind)

    assert html.strip() == ""


IMPORT_ICONS = '{% import "components/icons.html" as icons %}'
ICONS_TEMPLATE = Path(routes_settings.__file__).parent / "templates" / "components" / "icons.html"
ICON_NAMES = [
    "pencil",
    "trash",
    "download",
    "list",
    "alert",
    "chart",
    "gear",
    "radar",
    "book",
    "check",
    "check-circle",
    "x-circle",
    "message",
    "dashboard",
]
UNKNOWN_ICON_NAMES = [
    "refresh",
    "",
    "Pencil",
    "unknown",
    None,
    SCRIPT_PAYLOAD,
    "List",
    "radar ",
    "settings",
]
HEX_COLOR_PATTERN = re.compile(r"#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\(")


def render_icon(name) -> str:
    """Render ``icons.icon(name)`` on the real Jinja environment."""
    template = routes_settings.templates.env.from_string(IMPORT_ICONS + "{{ icons.icon(name) }}")
    return template.render(name=name)


@pytest.mark.parametrize("name", ICON_NAMES)
def test_icon_draws_a_decorative_stroke_svg(name):
    html = render_icon(name)

    svgs = tags_of(html, "svg")
    assert len(svgs) == 1
    attrs = svgs[0]
    assert attrs["data-icon"] == name
    assert attrs["class"] == "c-icon"
    assert attrs["aria-hidden"] == "true"
    assert attrs["focusable"] == "false"
    assert attrs["viewbox"] == "0 0 24 24"
    assert attrs["width"] == "1em"
    assert attrs["height"] == "1em"
    assert attrs["fill"] == "none"
    assert attrs["stroke"] == "currentColor"
    assert tags_of(html, "path")


def test_icons_differ_from_each_other():
    drawings = [re.sub(r"data-icon=\"\w+\"", "", render_icon(name)) for name in ICON_NAMES]

    assert all(drawing.strip() for drawing in drawings)
    assert len(set(drawings)) == len(ICON_NAMES)


@pytest.mark.parametrize("name", UNKNOWN_ICON_NAMES)
def test_icon_with_an_unknown_name_draws_nothing(name):
    assert render_icon(name).strip() == ""


def test_icons_template_has_no_fixed_colors_and_strokes_use_current_color():
    source = ICONS_TEMPLATE.read_text()

    assert not HEX_COLOR_PATTERN.search(source)
    assert "currentColor" in source
    assert 'stroke="' not in source.replace('stroke="currentColor"', "")


REFRESH_ICON_CALL = 'icon("refresh"'


def test_no_template_uses_the_refresh_icon():
    templates = ICONS_TEMPLATE.parents[1].rglob("*.html")

    offenders = [
        path.name
        for path in templates
        if path != ICONS_TEMPLATE and REFRESH_ICON_CALL in path.read_text()
    ]

    assert offenders == []


def test_button_with_an_icon_draws_it_before_the_text():
    source = '{{ forms.button("Eliminar", variant="danger-soft", size="sm", icon="trash") }}'

    html = compact(render(source))

    button = tags_of(html, "button")[0]
    assert button["class"] == "c-btn c-btn--danger-soft c-btn--sm"
    assert re.search(r'<button [^>]*><svg [^>]*data-icon="trash".*</svg>Eliminar</button>', html)


def test_button_with_an_unknown_icon_keeps_only_the_text():
    html = render('{{ forms.button("Ir", icon="unknown") }}')

    assert "<svg" not in html
    assert html.strip() == '<button type="submit" class="c-btn c-btn--primary">Ir</button>'


def test_button_with_an_icon_still_escapes_the_text():
    html = render('{{ forms.button(payload, icon="trash") }}', payload=SCRIPT_PAYLOAD)

    assert "<script>" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;</button>" in html
    assert tags_of(html, "svg")[0]["data-icon"] == "trash"


def test_checkbox_renders_a_chip_label_around_a_checked_box():
    html = render('{{ forms.checkbox("Incluir cerrados", "include_closed", checked=true) }}')

    boxes = tags_with_parent(html, "input")
    assert len(boxes) == 1
    attrs, parent = boxes[0]
    assert parent["class"] == "c-chip"
    assert attrs["type"] == "checkbox"
    assert attrs["name"] == "include_closed"
    assert attrs["value"] == "on"
    assert "checked" in attrs
    assert "Incluir cerrados" in html


def test_checkbox_without_checked_does_not_carry_the_attribute():
    html = render('{{ forms.checkbox("Incluir cerrados", "include_closed") }}')

    assert "checked" not in tags_of(html, "input")[0]


def test_checkbox_escapes_its_label_and_attrs():
    html = render(
        "{{ forms.checkbox(payload, 'c', attrs={'data-x': payload}) }}", payload=QUOTE_PAYLOAD
    )

    assert "<script>" not in html
    assert tags_of(html, "input")[0]["data-x"] == QUOTE_PAYLOAD
