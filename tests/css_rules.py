"""Helpers that read the minified, compiled Tailwind bundle (`static/app.css`) in web tests."""

import re
from pathlib import Path

COMPILED_CSS = (
    Path(__file__).resolve().parents[1] / "src" / "radar_equipo" / "web" / "static" / "app.css"
)
RULE_PATTERN = re.compile(r"([^{}@]+)\{([^{}]*)\}")
COMBINATOR_PATTERN = re.compile(r"\s*>\s*")
SM_MEDIA = "(min-width:36rem)"


def compiled_css() -> str:
    """Return the compiled Tailwind bundle the browser receives."""
    return COMPILED_CSS.read_text(encoding="utf-8")


def normalize_selector(selector: str) -> str:
    """Drop quotes and the spaces around ``>`` so selectors compare after minification."""
    return COMBINATOR_PATTERN.sub(">", selector.replace('"', "").strip())


def media_spans(css: str, prelude: str) -> list[tuple[int, int]]:
    """Return the (start, end) offsets of the content of every ``@media`` block with ``prelude``."""
    spans = []
    for match in re.finditer(r"@media[^{]*" + re.escape(prelude) + r"[^{]*\{", css):
        depth, index = 1, match.end()
        while depth:
            depth += {"{": 1, "}": -1}.get(css[index], 0)
            index += 1
        spans.append((match.end(), index - 1))
    return spans


def at_rule_body(css: str, prelude: str) -> str:
    """Return the text inside every ``@media`` block whose prelude contains ``prelude``."""
    return "".join(css[start:end] for start, end in media_spans(css, prelude))


def strip_at_rule(css: str, prelude: str) -> str:
    """Return ``css`` without the content of the ``@media`` blocks with ``prelude``."""
    for start, end in reversed(media_spans(css, prelude)):
        css = css[:start] + css[end:]
    return css


def rule_bodies(css: str, selector: str) -> list[str]:
    """Return the declarations of every rule whose selector list contains ``selector``."""
    wanted = normalize_selector(selector)
    return [
        body
        for selectors, body in RULE_PATTERN.findall(css)
        if wanted in [normalize_selector(item) for item in selectors.split(",")]
    ]


def one_rule(css: str, selector: str) -> str:
    """Return the joined declarations of the rules for ``selector`` (fails if there is none)."""
    bodies = rule_bodies(css, selector)
    assert bodies, selector
    return ";".join(bodies)
