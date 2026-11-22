"""The ``tables.table`` macro: markup, escaping and header variants."""

from html_tree import has_class, parse_elements
from radar_equipo.web import routes_settings

IMPORT_TABLES = '{% import "components/tables.html" as tables %}'
SCRIPT_PAYLOAD = "<script>alert(1)</script>"
ESCAPED_PAYLOAD = "&lt;script&gt;alert(1)&lt;/script&gt;"
ROWS_BLOCK = "<tr><td>cell-one</td></tr>"


def render(source: str, **context: object) -> str:
    """Render ``source`` with the tables macro imported, on the real Jinja environment."""
    template = routes_settings.templates.env.from_string(IMPORT_TABLES + source)
    return template.render(**context)


def test_table_draws_a_wrap_div_with_the_table_inside():
    html = render('{% call tables.table(["Name"]) %}' + ROWS_BLOCK + "{% endcall %}")

    tables = parse_elements(html, "table")
    assert len(tables) == 1
    assert has_class(tables[0]["attrs"], "c-table")
    parent_tag, parent_attrs = tables[0]["parent"]
    assert parent_tag == "div"
    assert has_class(parent_attrs, "c-table-wrap")


def test_table_puts_the_headers_in_thead_and_the_call_content_in_tbody():
    html = render('{% call tables.table(["Name", "Age"]) %}' + ROWS_BLOCK + "{% endcall %}")

    heads = parse_elements(html, "th")
    assert [head["attrs"] for head in heads] == [{"scope": "col"}, {"scope": "col"}]
    assert all(head["ancestors"][-2][0] == "thead" for head in heads)
    assert '<th scope="col">Name</th>' in html
    cell = parse_elements(html, "td")[0]
    assert [tag for tag, _ in cell["ancestors"]][-3:] == ["table", "tbody", "tr"]
    assert "cell-one" in html


def test_table_without_headers_draws_no_thead():
    html = render("{% call tables.table() %}" + ROWS_BLOCK + "{% endcall %}")

    assert parse_elements(html, "thead") == []
    assert len(parse_elements(html, "tbody")) == 1
    assert "cell-one" in html


def test_table_escapes_text_headers():
    html = render("{% call tables.table([payload]) %}{% endcall %}", payload=SCRIPT_PAYLOAD)

    assert SCRIPT_PAYLOAD not in html
    assert ESCAPED_PAYLOAD in html


def test_pair_header_draws_a_link_with_its_attributes_escaped():
    headers = [("Name", {"href": "/x?a=1&b=2", "hx-get": '"><script>', "aria-label": "Sort"})]

    html = render("{% call tables.table(headers) %}{% endcall %}", headers=headers)

    link = parse_elements(html, "a")[0]
    assert link["attrs"] == {"href": "/x?a=1&b=2", "hx-get": '"><script>', "aria-label": "Sort"}
    assert link["parent"][0] == "th"
    assert "<script>" not in html
    assert ">Name</a>" in html


def test_pair_header_moves_aria_sort_to_the_th_and_keeps_it_off_the_link():
    headers = [
        ("Name", {"href": "/x", "aria-sort": "ascending"}),
        ("Age", {"href": "/y", "aria-sort": None}),
    ]

    html = render("{% call tables.table(headers) %}{% endcall %}", headers=headers)

    th_name, th_age = parse_elements(html, "th")
    assert th_name["attrs"] == {"scope": "col", "aria-sort": "ascending"}
    assert th_age["attrs"] == {"scope": "col"}
    assert all("aria-sort" not in link["attrs"] for link in parse_elements(html, "a"))


def test_pair_header_escapes_its_text():
    headers = [(SCRIPT_PAYLOAD, {"href": "/x"})]

    html = render("{% call tables.table(headers) %}{% endcall %}", headers=headers)

    assert SCRIPT_PAYLOAD not in html
    assert f">{ESCAPED_PAYLOAD}</a>" in html


def test_table_passes_extra_attributes_to_the_table_through_xmlattr():
    html = render(
        '{% call tables.table(["A"], attrs={"id": "t1", "data-x": quote}) %}{% endcall %}',
        quote='"><script>',
    )

    table = parse_elements(html, "table")[0]
    assert table["attrs"]["id"] == "t1"
    assert table["attrs"]["data-x"] == '"><script>'
    assert has_class(table["attrs"], "c-table")
    assert "<script>" not in html


def test_table_draws_the_caption_escaped_before_the_headers():
    html = render(
        '{% call tables.table(["A"], caption=payload) %}{% endcall %}', payload=SCRIPT_PAYLOAD
    )

    assert f"<caption>{ESCAPED_PAYLOAD}</caption>" in html
    assert html.index("<caption>") < html.index("<thead>")


def test_table_without_caption_draws_none():
    html = render('{% call tables.table(["A"]) %}{% endcall %}')

    assert parse_elements(html, "caption") == []


def test_mapping_header_draws_a_plain_th_with_its_class_and_escaped_text():
    headers = [{"text": SCRIPT_PAYLOAD, "class": "c-cell-center"}]

    html = render("{% call tables.table(headers) %}{% endcall %}", headers=headers)

    head = parse_elements(html, "th")[0]
    assert head["attrs"] == {"scope": "col", "class": "c-cell-center"}
    assert parse_elements(html, "a") == []
    assert SCRIPT_PAYLOAD not in html
    assert ESCAPED_PAYLOAD in html


def test_table_class_in_attrs_is_merged_into_a_single_class_attribute():
    html = render(
        '{% call tables.table(["A"], attrs={"class": quote, "id": "t1"}) %}{% endcall %}',
        quote='extra"><script>',
    )

    assert html.count('class="c-table ') == 1
    table = parse_elements(html, "table")[0]
    assert table["attrs"]["id"] == "t1"
    assert has_class(table["attrs"], "c-table")
    assert table["attrs"]["class"] == 'c-table extra"><script>'
    assert "<script>" not in html
