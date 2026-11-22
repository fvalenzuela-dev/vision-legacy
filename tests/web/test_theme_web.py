import re

import pytest
from fastapi.testclient import TestClient
from test_layout_web import PAGES, at_rule_body, compiled_css, one_rule

from html_tree import has_class, parse_elements
from radar_equipo import app as app_module
from radar_equipo.web import routes_records, routes_settings, routes_theme
from radar_equipo.web import ui_messages as ui

THEME_PATH = "/theme"
SYNC_PATH = "/settings/jira/sync"
ORIGIN = {"Origin": "http://127.0.0.1:8000"}
YEAR_SECONDS = "31536000"
SCRIPT_PAYLOAD = '"><script>alert(1)</script>'
THEME_ICONS = {"system", "light", "dark"}
MALICIOUS_NEXT = [
    "//evil.com",
    "https://evil.com",
    "/\\evil.com",
    "/\t/evil.com",
    "javascript:alert(1)",
    "evil.com",
    "%2F%2Fevil.com",
    "/%5Cevil.com",
    "",
]


def post_theme(client, data=None, headers=None):
    return client.post(
        THEME_PATH, data=data or {}, headers=headers or ORIGIN, follow_redirects=False
    )


def cookie_value(response):
    assert response.status_code == 303
    match = re.match(r"theme=([^;]*)", response.headers["set-cookie"])
    assert match is not None
    return match.group(1)


def html_tag(html):
    return re.search(r"<html[^>]*>", html).group(0)


def test_post_without_cookie_redirects_with_light_theme_cookie(new_client):
    client = new_client()

    response = post_theme(client)

    assert response.status_code == 303
    set_cookie = response.headers["set-cookie"]
    assert cookie_value(response) == "light"
    assert "HttpOnly" in set_cookie
    assert "SameSite=lax" in set_cookie
    assert "Path=/" in set_cookie
    assert f"Max-Age={YEAR_SECONDS}" in set_cookie
    assert "secure" not in set_cookie.lower()


def test_three_posts_in_a_row_cycle_light_dark_system(new_client):
    client = new_client()

    values = [cookie_value(post_theme(client)) for _ in range(3)]

    assert values == ["light", "dark", "system"]


def test_post_with_unknown_cookie_counts_as_system(new_client):
    client = new_client()
    client.cookies.set("theme", "bogus")

    response = post_theme(client)

    assert cookie_value(response) == "light"


def test_post_redirects_to_next_with_its_query(new_client):
    client = new_client()

    response = post_theme(client, data={"next": "/records?kind=meeting"})

    assert response.status_code == 303
    assert response.headers["location"] == "/records?kind=meeting"


@pytest.mark.parametrize("value", MALICIOUS_NEXT)
def test_post_redirects_to_root_when_next_is_not_local(new_client, value):
    client = new_client()

    response = post_theme(client, data={"next": value})

    assert response.status_code == 303
    assert response.headers["location"] == "/"


def test_post_without_next_redirects_to_root_and_ignores_referer(new_client):
    client = new_client()
    headers = {**ORIGIN, "Referer": "https://evil.com/"}

    response = post_theme(client, headers=headers)

    assert response.status_code == 303
    assert response.headers["location"] == "/"


def test_post_without_origin_is_forbidden_and_sets_no_cookie(new_client):
    client = new_client()

    response = post_theme(client, headers={"Host": "127.0.0.1:8000"})

    assert response.status_code == 403
    assert "set-cookie" not in response.headers


def test_post_with_foreign_origin_is_forbidden(new_client):
    client = new_client()

    response = post_theme(client, headers={"Origin": "https://evil.com"})

    assert response.status_code == 403
    assert "set-cookie" not in response.headers


def test_get_theme_is_not_allowed(new_client):
    client = new_client()

    response = client.get(THEME_PATH)

    assert response.status_code == 405


def test_post_works_without_session_factory():
    client = TestClient(app_module.create_app(port=8000), base_url="http://127.0.0.1:8000")

    response = post_theme(client)

    assert response.status_code == 303
    assert cookie_value(response) == "light"


@pytest.mark.parametrize(
    ("cookie", "expected"),
    [
        (None, None),
        ("system", None),
        ("bogus", None),
        ("light", "light"),
        ("dark", "dark"),
    ],
)
def test_html_has_data_theme_only_for_light_and_dark(new_client, cookie, expected):
    client = new_client()
    if cookie is not None:
        client.cookies.set("theme", cookie)

    tag = html_tag(client.get("/records").text)

    if expected is None:
        assert tag == '<html lang="es">'
    else:
        assert tag == f'<html lang="es" data-theme="{expected}">'


def test_malicious_cookie_never_reaches_the_page(new_client):
    client = new_client()
    client.cookies.set("theme", SCRIPT_PAYLOAD)

    html = client.get("/records").text

    assert html_tag(html) == '<html lang="es">'
    assert "<script>alert(1)" not in html
    assert "alert(1)" not in html


@pytest.mark.parametrize(
    ("cookie", "icon"),
    [(None, "system"), ("light", "light"), ("dark", "dark")],
)
def test_button_shows_icon_and_label_of_the_current_theme(new_client, cookie, icon):
    client = new_client()
    if cookie is not None:
        client.cookies.set("theme", cookie)

    html = client.get("/records").text

    buttons = parse_elements(html, "button")
    toggle = [b for b in buttons if "c-theme-toggle" in (b["attrs"].get("class") or "")]
    assert len(toggle) == 1
    attrs = toggle[0]["attrs"]
    assert attrs["aria-label"] == ui.THEME_TOGGLE_LABELS[icon]
    assert attrs["title"] == ui.THEME_TOGGLE_LABELS[icon]
    assert attrs["type"] == "submit"
    svgs = [s for s in parse_elements(html, "svg") if s["attrs"].get("data-icon") in THEME_ICONS]
    assert [s["attrs"].get("data-icon") for s in svgs] == [icon]
    assert svgs[0]["attrs"]["aria-hidden"] == "true"
    assert svgs[0]["attrs"]["stroke"] == "currentColor"


def test_form_posts_to_theme_without_htmx_and_carries_current_url(new_client):
    client = new_client()

    html = client.get("/records", params={"kind": "meeting"}).text

    forms = [f for f in parse_elements(html, "form") if f["attrs"].get("action") == THEME_PATH]
    assert len(forms) == 1
    assert forms[0]["attrs"]["method"] == "post"
    assert not any(name.startswith("hx-") for name in forms[0]["attrs"])
    hidden = [
        i
        for i in parse_elements(html, "input")
        if i["attrs"].get("name") == "next" and i["attrs"].get("type") == "hidden"
    ]
    assert [h["attrs"]["value"] for h in hidden] == ["/records?kind=meeting"]


def test_next_value_is_escaped(new_client):
    client = new_client()

    html = client.get("/records", params={"x": SCRIPT_PAYLOAD}).text

    assert "<script>alert(1)" not in html
    values = [
        i["attrs"]["value"]
        for i in parse_elements(html, "input")
        if i["attrs"].get("name") == "next"
    ]
    assert [v.startswith("/records?x=") for v in values] == [True]


@pytest.mark.parametrize("path", PAGES)
def test_every_page_has_the_theme_button(new_client, path):
    client = new_client()

    html = client.get(path).text

    assert f'action="{THEME_PATH}"' in html
    assert "c-theme-toggle" in html


def test_records_htmx_partial_has_no_theme_button(new_client):
    client = new_client()

    html = client.get("/records", headers={"HX-Request": "true"}).text

    assert "c-theme-toggle" not in html
    assert "<html" not in html


def test_other_routes_do_not_know_about_the_theme():
    import pathlib

    web = pathlib.Path(__file__).parents[2] / "src" / "radar_equipo" / "web"

    offenders = [
        p.name
        for p in web.glob("routes_*.py")
        if p.name != "routes_theme.py" and "theme" in p.read_text().lower()
    ]

    assert offenders == []


def next_values(html):
    return [
        i["attrs"]["value"]
        for i in parse_elements(html, "input")
        if i["attrs"].get("name") == "next"
    ]


def test_page_answering_a_post_does_not_send_its_url_as_next(new_jira_client):
    client = new_jira_client(configured=False)

    response = client.post(SYNC_PATH, data={}, headers=ORIGIN, follow_redirects=False)

    assert next_values(response.text) == ["/"]


def test_theme_icon_is_chosen_with_theme_choice_globals():
    for templates in (routes_settings.templates, routes_records.templates):
        assert templates.env.globals["ThemeChoice"] is routes_theme.ThemeChoice


LINKS = ".c-app-header nav ul:nth-of-type(2) a"
NAV = ".c-app-header>nav"
SM_MEDIA = "(min-width:36rem)"
PADDING_PATTERN = re.compile(r"padding:\s*([\d.]+)rem ([\d.]+)rem")
MARGIN_PATTERN = re.compile(r"margin:\s*-([\d.]+)rem -([\d.]+)rem")
HEX_PATTERN = re.compile(r"#[0-9a-fA-F]{3,8}\b")
CURRENT = LINKS + "[aria-current=page]"


def test_menu_nav_is_a_three_column_grid_from_the_small_breakpoint():
    body = one_rule(at_rule_body(compiled_css(), SM_MEDIA), NAV)

    assert "display:grid" in body
    assert "grid-template-columns:1fr auto 1fr" in body
    assert "align-items:center" in body


def test_menu_title_is_at_the_start_and_theme_button_at_the_end():
    css = at_rule_body(compiled_css(), SM_MEDIA)

    assert "justify-self:start" in one_rule(css, NAV + ">ul:first-of-type")
    assert "justify-self:end" in one_rule(css, NAV + ">ul:nth-of-type(3)")


def test_menu_links_have_compact_padding_and_rounded_corners():
    body = one_rule(compiled_css(), LINKS)

    assert PADDING_PATTERN.search(body)
    assert "border-radius:" in body


def test_menu_link_hover_uses_the_selection_background_without_changing_weight():
    body = one_rule(compiled_css(), LINKS + ":hover")

    assert "var(--c-selected)" in body
    assert "font-weight" not in body


def test_menu_current_link_is_highlighted_with_selection_tokens_and_a_bottom_bar():
    body = one_rule(compiled_css(), CURRENT)

    assert "background-color:var(--c-selected)" in body
    assert "color:var(--c-selected-foreground)" in body
    assert "font-weight:600" in body
    assert "inset 0 -2px 0 var(--c-primary)" in body


def test_menu_current_link_keeps_a_visible_focus_ring_next_to_the_bottom_bar():
    body = one_rule(compiled_css(), CURRENT + ":focus-visible")

    assert "inset 0 -2px 0 var(--c-primary)" in body
    assert "0 0 0 2px var(--c-focus)" in body


def test_menu_other_links_do_not_override_the_focus_ring():
    css = compiled_css()

    bodies = [one_rule(css, LINKS), one_rule(css, LINKS + ":hover")]

    assert not any("box-shadow" in body for body in bodies)


def test_menu_link_margin_cancels_its_padding_to_align_with_the_title():
    body = one_rule(compiled_css(), LINKS)

    padding = PADDING_PATTERN.search(body)
    margin = MARGIN_PATTERN.search(body)

    assert padding
    assert margin
    assert margin.groups() == padding.groups()


def test_menu_link_rules_use_no_fixed_colors():
    css = compiled_css()
    bodies = [one_rule(css, LINKS + suffix) for suffix in ("", ":hover", "[aria-current=page]")]

    assert not any(HEX_PATTERN.search(body) for body in bodies)


def test_theme_toggle_is_styled_with_tokens_in_the_compiled_bundle():
    body = one_rule(compiled_css(), ".c-theme-toggle")

    assert "var(--c-border)" in body
    assert not HEX_PATTERN.search(body)


@pytest.mark.parametrize("cookie", [None, "light", "dark"])
def test_button_has_the_toggle_class_and_no_pico_button_modifiers(new_client, cookie):
    client = new_client()
    if cookie is not None:
        client.cookies.set("theme", cookie)

    html = client.get("/records").text

    toggle = [b for b in parse_elements(html, "button") if has_class(b["attrs"], "c-theme-toggle")]
    assert len(toggle) == 1
    assert not has_class(toggle[0]["attrs"], "secondary")
    assert not has_class(toggle[0]["attrs"], "outline")


def test_post_with_referer_and_without_next_redirects_to_root(new_client):
    client = new_client()
    headers = {**ORIGIN, "Referer": "http://127.0.0.1:8000/records"}

    response = post_theme(client, headers=headers)

    assert response.headers["location"] == "/"


def test_post_accepts_an_encoded_slash_in_the_query(new_client):
    client = new_client()

    response = post_theme(client, data={"next": "/records?q=%2F"})

    assert response.headers["location"] == "/records?q=%2F"


def test_post_rejects_an_encoded_slash_in_the_path(new_client):
    client = new_client()

    response = post_theme(client, data={"next": "/%2Fevil.com?q=1"})

    assert response.headers["location"] == "/"
