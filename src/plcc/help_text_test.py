"""Check the --help text of every installed plcc-* command."""

import re
from importlib.metadata import distribution

import pytest

DESCRIPTION_COLUMN = 28

# plcc-version parses no arguments, so it has no help text.
WITHOUT_HELP = {"plcc-version"}

COMMANDS = {
    entry.name: entry
    for entry in distribution("plcc-ng").entry_points
    if entry.group == "console_scripts" and entry.name not in WITHOUT_HELP
}

# Required options, then [options], then positional arguments.
USAGE_FORM = re.compile(r"plcc-\S+( --[\w-]+=\S+)* \[options\]( \[?[A-Z].*)?")


@pytest.fixture(params=sorted(COMMANDS))
def command(request):
    return request.param


@pytest.fixture
def help_text(command, capsys):
    with pytest.raises(SystemExit) as exc:
        COMMANDS[command].load()(["--help"])
    assert not exc.value.code
    return capsys.readouterr().out


def _usage_lines(text):
    body = text.split("Usage:\n", 1)[1].split("\n\n", 1)[0]
    return [line.strip() for line in body.splitlines()]


def _description_columns(text):
    """Yield (line, column) for each line holding option description text."""
    in_option = False
    for line in text.split("Usage:\n", 1)[1].splitlines():
        indent = len(line) - len(line.lstrip())
        if line.lstrip().startswith("-"):
            in_option = True
            same_line = re.match(r" *-.*?\S {2,}(?=\S)", line)
            if same_line:
                yield line, same_line.end()
        elif in_option and indent > 4:
            yield line, indent
        else:
            in_option = False


def test_option_descriptions_start_in_one_column(help_text):
    columns = list(_description_columns(help_text))
    assert columns
    assert [c for c in columns if c[1] != DESCRIPTION_COLUMN] == []


def test_usage_line_has_the_common_form(command, help_text):
    [usage] = _usage_lines(help_text)
    assert usage.split()[0] == command
    assert USAGE_FORM.fullmatch(usage)
    assert "[-v" not in usage


def test_v_is_described(help_text):
    assert re.search(r"^    -v  ", help_text, re.M)
