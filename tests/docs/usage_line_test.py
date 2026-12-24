"""Assert the usage line on each command's page is the command's own."""

import re
from importlib.metadata import distribution
from pathlib import Path

import pytest

PAGES = Path(__file__).resolve().parents[2] / "docs" / "cli" / "commands"

COMMANDS = {
    entry.name: entry
    for entry in distribution("plcc-ng").entry_points
    if entry.group == "console_scripts"
}

# plcc-version parses no arguments, so it has no help text to compare with.
DOCUMENTED = sorted(
    page.stem for page in PAGES.glob("plcc-*.md") if page.stem != "plcc-version"
)


@pytest.mark.parametrize("name", DOCUMENTED)
def test_usage_line_matches_the_command(name, capsys):
    page = (PAGES / f"{name}.md").read_text(encoding="utf-8")
    documented = re.search(r"^## Usage\n+```text\n(.*?)\n```", page, re.M | re.S)
    assert documented, f"{name}.md has no usage block"

    with pytest.raises(SystemExit):
        COMMANDS[name].load()(["--help"])
    help_text = capsys.readouterr().out
    usage = help_text.split("Usage:\n", 1)[1].split("\n\n", 1)[0].strip()
    assert documented.group(1) == usage
