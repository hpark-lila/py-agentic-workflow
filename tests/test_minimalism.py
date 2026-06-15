import re
from pathlib import Path


def test_agents_line_count_table_matches_core_files():
    agents = Path("AGENTS.md").read_text()
    rows = {
        match.group("file"): int(match.group("lines"))
        for match in re.finditer(
            r"\| `(?P<file>[^`]+\.py)` \| [^|]+ \| (?P<lines>\d+) \|",
            agents,
        )
    }
    actual = {file: _line_count(file) for file in _CORE_LINE_BUDGETS}

    assert {file: rows[file] for file in _CORE_LINE_BUDGETS} == actual


def test_core_files_stay_under_line_budget():
    over_budget = {
        file: {"lines": _line_count(file), "budget": budget}
        for file, budget in _CORE_LINE_BUDGETS.items()
        if _line_count(file) > budget
    }

    assert over_budget == {}


_CORE_LINE_BUDGETS = {
    "paw.py": 220,
    "api.py": 240,
    "prompt.py": 130,
    "sandbox.py": 150,
    "tools.py": 80,
}


def _line_count(path):
    return Path(path).read_text().count("\n")
