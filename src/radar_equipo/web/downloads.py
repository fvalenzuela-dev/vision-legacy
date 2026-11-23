"""Headers shared by the file downloads of the web layer."""

CONTENT_DISPOSITION_HEADER = "Content-Disposition"
ATTACHMENT_TEMPLATE = 'attachment; filename="{filename}"'


def attachment_headers(filename: str) -> dict[str, str]:
    """Return the headers that make the browser download a response as ``filename``.

    Args:
        filename: Name of the downloaded file; it must not contain double quotes.

    Returns:
        A mapping with the ``Content-Disposition`` attachment header.
    """
    return {CONTENT_DISPOSITION_HEADER: ATTACHMENT_TEMPLATE.format(filename=filename)}
