import hashlib
import tomllib
from collections.abc import Mapping, Sequence
from pathlib import Path

import build_css
import pytest

SOURCE_TEXT = '@import "tailwindcss" source(none);\n'
CSS_TEXT = ".a{color:red}\n"
VERSION = "v4.0.0"


def make_templates(root: Path, files: Sequence[tuple[str, str]]) -> Path:
    for name, content in files:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    return root


@pytest.fixture
def source(tmp_path: Path) -> Path:
    path = tmp_path / "app.css"
    path.write_text(SOURCE_TEXT, encoding="utf-8")
    return path


@pytest.fixture
def templates(tmp_path: Path) -> Path:
    return make_templates(tmp_path / "templates", [("a.html", "<a>"), ("components/b.html", "<b>")])


def test_inputs_digest_is_stable(source: Path, templates: Path):
    first = build_css.inputs_digest(source, templates, VERSION)
    second = build_css.inputs_digest(source, templates, VERSION)

    assert first == second
    assert len(first) == 64


def test_inputs_digest_changes_when_a_template_changes(source: Path, templates: Path):
    before = build_css.inputs_digest(source, templates, VERSION)

    (templates / "a.html").write_text("<a >", encoding="utf-8")

    assert build_css.inputs_digest(source, templates, VERSION) != before


def test_inputs_digest_changes_when_the_source_changes(source: Path, templates: Path):
    before = build_css.inputs_digest(source, templates, VERSION)

    source.write_text(SOURCE_TEXT + " ", encoding="utf-8")

    assert build_css.inputs_digest(source, templates, VERSION) != before


def test_inputs_digest_changes_when_the_version_changes(source: Path, templates: Path):
    before = build_css.inputs_digest(source, templates, VERSION)

    after = build_css.inputs_digest(source, templates, "v4.0.1")

    assert after != before


def test_inputs_digest_ignores_creation_order(tmp_path: Path, source: Path):
    files = [("a.html", "<a>"), ("z.html", "<z>"), ("m/c.html", "<c>")]
    first = make_templates(tmp_path / "first", files)
    second = make_templates(tmp_path / "second", list(reversed(files)))

    assert build_css.inputs_digest(source, first, VERSION) == build_css.inputs_digest(
        source, second, VERSION
    )


def test_inputs_digest_changes_when_a_template_is_renamed(tmp_path: Path, source: Path):
    first = make_templates(tmp_path / "first", [("a.html", "<a>")])
    second = make_templates(tmp_path / "second", [("renamed.html", "<a>")])

    assert build_css.inputs_digest(source, first, VERSION) != build_css.inputs_digest(
        source, second, VERSION
    )


def test_parse_stamp_returns_the_stamped_values():
    line = build_css.stamp_line(VERSION, "a" * 64, "b" * 64)

    stamp = build_css.parse_stamp(line + CSS_TEXT)

    assert stamp.version == VERSION
    assert stamp.inputs == "a" * 64
    assert stamp.output == "b" * 64


@pytest.mark.parametrize(
    "text",
    [
        CSS_TEXT,
        "",
        "/*! radar-css tailwind=v4.0.0 inputs=abc */\n.a{}",
        "/*! radar-css tailwind=v4.0.0 inputs=NOTHEX output=abc */\n.a{}",
    ],
)
def test_parse_stamp_rejects_missing_or_malformed_stamps(text: str):
    with pytest.raises(ValueError, match=build_css.INVALID_STAMP_MESSAGE):
        build_css.parse_stamp(text)


class RecordingRunner:
    """Fake runner that writes a CSS file where ``-o`` points."""

    def __init__(self) -> None:
        self.args: list[str] = []
        self.env: Mapping[str, str] = {}

    def __call__(self, args: Sequence[str], env: Mapping[str, str]) -> None:
        self.args = list(args)
        self.env = env
        Path(args[args.index("-o") + 1]).write_text(CSS_TEXT, encoding="utf-8")


def test_build_writes_the_stamped_css(tmp_path: Path, source: Path, templates: Path):
    output = tmp_path / "out" / "app.css"
    runner = RecordingRunner()

    build_css.build(runner, source=source, templates_dir=templates, output_path=output)

    text = output.read_text(encoding="utf-8")
    stamp = build_css.parse_stamp(text)
    assert text.endswith(CSS_TEXT)
    assert stamp.version == build_css.TAILWIND_VERSION
    assert stamp.inputs == build_css.inputs_digest(source, templates, build_css.TAILWIND_VERSION)
    assert stamp.output == hashlib.sha256(CSS_TEXT.encode()).hexdigest()


def test_build_passes_the_pinned_version_and_flags(tmp_path: Path, source: Path, templates: Path):
    runner = RecordingRunner()

    build_css.build(
        runner, source=source, templates_dir=templates, output_path=tmp_path / "out" / "app.css"
    )

    assert "--minify" in runner.args
    assert runner.args[runner.args.index("-i") + 1] == str(source)
    assert "-o" in runner.args
    assert runner.env["TAILWINDCSS_VERSION"] == build_css.TAILWIND_VERSION


def test_build_leaves_no_output_when_the_runner_fails(
    tmp_path: Path, source: Path, templates: Path
):
    output = tmp_path / "out" / "app.css"

    def failing_runner(args: Sequence[str], env: Mapping[str, str]) -> None:
        Path(args[args.index("-o") + 1]).write_text("partial", encoding="utf-8")
        raise RuntimeError("boom")

    with pytest.raises(RuntimeError, match="boom"):
        build_css.build(failing_runner, source=source, templates_dir=templates, output_path=output)

    assert not output.exists()
    assert list(output.parent.glob("*")) == []


def test_repo_stamp_is_up_to_date():
    text = build_css.OUTPUT_PATH.read_text(encoding="utf-8")
    stamp = build_css.parse_stamp(text)
    body = text.split("\n", 1)[1]

    inputs = build_css.inputs_digest(build_css.SOURCE_PATH, build_css.TEMPLATES_DIR, stamp.version)
    output = hashlib.sha256(body.encode()).hexdigest()

    assert stamp.version == build_css.TAILWIND_VERSION
    assert inputs == stamp.inputs, build_css.STALE_HINT
    assert output == stamp.output, build_css.STALE_HINT


def test_coverage_measures_the_tools_folder():
    pyproject = tomllib.loads((build_css.ROOT / "pyproject.toml").read_text(encoding="utf-8"))

    sources = pyproject["tool"]["coverage"]["run"]["source"]

    assert "tools" in sources


def test_inputs_digest_ignores_hidden_files(source: Path, templates: Path):
    before = build_css.inputs_digest(source, templates, VERSION)

    (templates / ".DS_Store").write_bytes(b"\x00junk")
    (templates / "components" / ".hidden.html").write_text("<x>", encoding="utf-8")

    assert build_css.inputs_digest(source, templates, VERSION) == before
