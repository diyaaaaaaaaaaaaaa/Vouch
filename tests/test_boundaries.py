"""The core must stay task-neutral."""

import ast
import re
from pathlib import Path

import pytest

CORE = Path(__file__).parent.parent / "vouch" / "core"
CORE_FILES = sorted(CORE.rglob("*.py"))
BANNED_IMPORTS = ("vouch.incidents", "vouch.task_types")
BANNED_WORDS = ("checkout", "incidents?", "databases?", "db_pool")
# Whole words only: "CheckOutcome" must not count as "checkout".
BANNED = re.compile(rf"(?<![a-z])({'|'.join(BANNED_WORDS)})(?![a-z])")


def imported_names(path: Path) -> list[str]:
    names = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names += [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            # Relative imports would hide the full name, so core may not use them.
            assert node.level == 0, f"relative import in {path.name}"
            names += [node.module] + [f"{node.module}.{alias.name}" for alias in node.names]
    return names


def test_there_are_core_files_to_check():
    assert len(CORE_FILES) > 10


@pytest.mark.parametrize("path", CORE_FILES, ids=lambda path: path.name)
def test_core_does_not_import_task_code(path):
    assert not [name for name in imported_names(path) if name.startswith(BANNED_IMPORTS)]


@pytest.mark.parametrize("path", CORE_FILES, ids=lambda path: path.name)
def test_core_does_not_mention_task_things(path):
    text = path.read_text(encoding="utf-8").lower()
    assert not BANNED.findall(text)


def test_the_word_check_catches_what_it_should():
    assert BANNED.findall("load_incident checkout db_pool_size databases")
    assert not BANNED.findall("checkoutcome")
