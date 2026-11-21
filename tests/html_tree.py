"""Small HTML tree helpers shared by the web tests."""

from html.parser import HTMLParser


class ElementTree(HTMLParser):
    """Record, for every start tag, its attributes, its parent and its ancestors (with document indexes)."""

    VOID_TAGS = frozenset({"input", "meta", "link", "br", "img", "hr"})

    def __init__(self):
        super().__init__()
        self.stack: list[tuple[str, dict]] = []
        self.stack_indexes: list[int] = []
        self.elements: list[dict] = []

    def handle_starttag(self, tag, attrs):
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

    def handle_endtag(self, tag):
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index][0] == tag:
                del self.stack[index:]
                del self.stack_indexes[index:]
                return


def parse_elements(html: str, tag: str) -> list[dict]:
    """Return every element named ``tag`` with its parent and ancestors."""
    parser = ElementTree()
    parser.feed(html)
    return [element for element in parser.elements if element["tag"] == tag]


def has_class(attributes: dict, name: str) -> bool:
    """Whether the ``class`` attribute of an element contains ``name``."""
    return name in (attributes.get("class") or "").split()
