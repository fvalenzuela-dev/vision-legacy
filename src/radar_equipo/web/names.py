"""Display names of people for the web layer, shared by the screens."""

SHORT_NAME_MIN_WORDS = 3
PENULTIMATE_WORD = -2
WORD_SEPARATOR = " "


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
