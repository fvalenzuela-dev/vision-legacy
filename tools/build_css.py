"""Compile the Tailwind CSS bundle and stamp it so stale builds are detectable.

The stamp is the first line of ``static/app.css``::

    /*! radar-css tailwind=<version> inputs=<sha256> output=<sha256> */

``inputs`` hashes the CSS source, every template and the Tailwind version; ``output`` hashes the
generated CSS below the stamp. A test recomputes both without running Tailwind.
"""

import hashlib
import os
import re
import subprocess
import sys
import tempfile
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import NamedTuple

TAILWIND_VERSION = "v4.3.5"
VERSION_ENV_VAR = "TAILWINDCSS_VERSION"

ROOT = Path(__file__).resolve().parent.parent
WEB_DIR = ROOT / "src" / "radar_equipo" / "web"
SOURCE_PATH = WEB_DIR / "styles" / "app.css"
TEMPLATES_DIR = WEB_DIR / "templates"
OUTPUT_PATH = WEB_DIR / "static" / "app.css"

STAMP_PREFIX = "/*! radar-css"
STAMP_PATTERN = re.compile(
    r"^/\*! radar-css tailwind=(?P<version>\S+) "
    r"inputs=(?P<inputs>[0-9a-f]{64}) output=(?P<output>[0-9a-f]{64}) \*/$"
)
INVALID_STAMP_MESSAGE = "Missing or malformed radar-css stamp"
STALE_HINT = (
    "static/app.css is stale: run `uv run python tools/build_css.py` and commit the result."
)
FIELD_SEPARATOR = b"\0"
LENGTH_BYTES = 8
HIDDEN_PREFIX = "."

Runner = Callable[[Sequence[str], Mapping[str, str]], None]


class Stamp(NamedTuple):
    """Values carried by the stamp line."""

    version: str
    inputs: str
    output: str


def is_tracked_candidate(path: Path, templates_dir: Path) -> bool:
    """Return whether ``path`` is a regular, non-hidden file under ``templates_dir``.

    Hidden files (``.DS_Store``) are ignored by git, so hashing them would break the stamp in a
    clean clone.

    Args:
        path: Candidate path found while walking the templates.
        templates_dir: Folder the templates live in; ``path`` must be inside it.

    Returns:
        True if the file counts toward the inputs hash.
    """
    relative = path.relative_to(templates_dir)
    return path.is_file() and not any(part.startswith(HIDDEN_PREFIX) for part in relative.parts)


def inputs_digest(source: Path, templates_dir: Path, version: str) -> str:
    """Hash the CSS source, all templates (path and content, sorted) and the version.

    Args:
        source: Path of the Tailwind source CSS.
        templates_dir: Folder whose files are all hashed.
        version: Tailwind version used to compile.

    Returns:
        Hex SHA-256 digest.
    """
    parts = [version.encode(), source.read_bytes()]
    for path in sorted(
        p for p in templates_dir.rglob("*") if is_tracked_candidate(p, templates_dir)
    ):
        parts.append(path.relative_to(templates_dir).as_posix().encode())
        parts.append(path.read_bytes())
    digest = hashlib.sha256()
    for part in parts:
        digest.update(len(part).to_bytes(LENGTH_BYTES, "big"))
        digest.update(part)
        digest.update(FIELD_SEPARATOR)
    return digest.hexdigest()


def stamp_line(version: str, inputs: str, output: str) -> str:
    """Return the stamp comment, newline included."""
    return f"{STAMP_PREFIX} tailwind={version} inputs={inputs} output={output} */\n"


def parse_stamp(text: str) -> Stamp:
    """Read the stamp from the first line of a compiled CSS file.

    Args:
        text: Full content of the compiled file.

    Returns:
        The stamped version and hashes.

    Raises:
        ValueError: If the first line is not a valid stamp.
    """
    match = STAMP_PATTERN.match(text.split("\n", 1)[0])
    if match is None:
        raise ValueError(INVALID_STAMP_MESSAGE)
    return Stamp(match["version"], match["inputs"], match["output"])


def run_tailwind(args: Sequence[str], env: Mapping[str, str]) -> None:
    """Run the Tailwind executable through ``pytailwindcss`` (downloads it on first use)."""
    subprocess.run([sys.executable, "-m", "pytailwindcss", *args], env=dict(env), check=True)


def build(
    runner: Runner = run_tailwind,
    source: Path = SOURCE_PATH,
    templates_dir: Path = TEMPLATES_DIR,
    output_path: Path = OUTPUT_PATH,
) -> Stamp:
    """Compile the CSS and write it, stamped, to ``output_path``.

    The compiler writes to a temporary file first, so a failure never leaves a half-written
    output.

    Args:
        runner: Executes Tailwind with the given arguments and environment.
        source: Tailwind source CSS.
        templates_dir: Templates Tailwind scans and the stamp hashes.
        output_path: Destination of the stamped CSS.

    Returns:
        The stamp written.
    """
    env = {**os.environ, VERSION_ENV_VAR: TAILWIND_VERSION}
    with tempfile.TemporaryDirectory() as tmp_dir:
        compiled = Path(tmp_dir) / "compiled.css"
        runner(["-i", str(source), "-o", str(compiled), "--minify"], env)
        body = compiled.read_bytes()
    stamp = Stamp(
        TAILWIND_VERSION,
        inputs_digest(source, templates_dir, TAILWIND_VERSION),
        hashlib.sha256(body).hexdigest(),
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(stamp_line(*stamp).encode() + body)
    return stamp


def main() -> None:
    """Build the bundle and print the pinned version."""
    stamp = build()
    print(f"Tailwind CSS {stamp.version} -> {OUTPUT_PATH.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
