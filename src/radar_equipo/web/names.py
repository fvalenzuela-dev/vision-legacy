"""Display names of people for the web layer, shared by the screens."""

from collections import Counter
from collections.abc import Sequence

SHORT_NAME_MIN_WORDS = 3
PENULTIMATE_WORD = -2
WORD_SEPARATOR = " "
UNIQUE_COUNT = 1


def short_person_name(full_name: str) -> str:
    """Shorten a person name to first name and surname for a tab label.

    With three or more words it keeps the first and the penultimate one (``Fernando Andrés
    Valenzuela Soto`` becomes ``Fernando Valenzuela``); with fewer it keeps them all. Repeated
    and surrounding spaces are collapsed.
    """
    words = full_name.split()
    if len(words) < SHORT_NAME_MIN_WORDS:
        return WORD_SEPARATOR.join(words)
    return f"{words[0]}{WORD_SEPARATOR}{words[PENULTIMATE_WORD]}"


def short_person_labels(full_names: Sequence[str]) -> list[str]:
    """Write the short label of each person, using the full name where short names collide.

    Short names are compared ignoring case. A person whose short name is also the short name of
    another one gets the full name (with spaces collapsed) so nobody picks the wrong person.

    Args:
        full_names: Full names of the people to label, in display order.

    Returns:
        One label per name, in the same order.
    """
    short_names = [short_person_name(name) for name in full_names]
    counts = Counter(short.casefold() for short in short_names)
    return [
        short if counts[short.casefold()] == UNIQUE_COUNT else WORD_SEPARATOR.join(name.split())
        for name, short in zip(full_names, short_names, strict=True)
    ]
