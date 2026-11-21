"""Small HTML tree helpers shared by the web tests."""

import re
from html.parser import HTMLParser

type Attributes = dict[str, str | None]
type Element = dict[str, object]


class ElementTree(HTMLParser):
    """Record each start tag with its attributes, parent and ancestors (and their indexes)."""

    VOID_TAGS = frozenset({"input", "meta", "link", "br", "img", "hr"})

    def __init__(self) -> None:
        super().__init__()
        self.stack: list[tuple[str, Attributes]] = []
        self.stack_indexes: list[int] = []
        self.elements: list[Element] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        parent = self.stack[-1] if self.stack else (None, {})
        self.elements.append(
            {
                "tag": tag,
                "attrs": attributes,
                "parent": parent,
                "ancestors": list(self.stack),
                "ancestor_indexes": list(self.stack_indexes),
            }
        )
        if tag not in self.VOID_TAGS:
            self.stack.append((tag, attributes))
            self.stack_indexes.append(len(self.elements) - 1)

    def handle_endtag(self, tag: str) -> None:
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index][0] == tag:
                del self.stack[index:]
                del self.stack_indexes[index:]
                return


def parse_elements(html: str, tag: str) -> list[Element]:
    """Return every element named ``tag`` with its parent and ancestors."""
    parser = ElementTree()
    parser.feed(html)
    return [element for element in parser.elements if element["tag"] == tag]


def has_class(attributes: Attributes, name: str) -> bool:
    """Whether the ``class`` attribute of an element contains ``name``."""
    return name in (attributes.get("class") or "").split()


THEME_FORM_PATTERN = re.compile(r'<form method="post" action="/theme".*?</form>', re.DOTALL)


def without_theme_form(html: str) -> str:
    """Return ``html`` without the menu form of the theme button (it echoes the page URL)."""
    return THEME_FORM_PATTERN.sub("", html)
