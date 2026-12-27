"""The core must stay task-neutral."""

import ast
import re
import subprocess
import sys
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


VOUCH = CORE.parent
# Only the scripted demo workers may touch the simulation.
NO_INCIDENT_CODE = sorted([*(VOUCH / "hub").rglob("*.py"), *(VOUCH / "client").rglob("*.py")])


@pytest.mark.parametrize("path", NO_INCIDENT_CODE, ids=lambda path: path.name)
def test_hub_and_client_do_not_import_incident_code(path):
    assert not [n for n in imported_names(path) if n.startswith("vouch.incidents")]


def test_importing_the_client_loads_no_incident_code():
    code = (
        "import sys, vouch.client.agent_client, vouch.client.owner;"
        "print([m for m in sys.modules if m.startswith('vouch.incidents')])"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], cwd=VOUCH.parent, capture_output=True, text=True, check=True
    )
    assert result.stdout.strip() == "[]"


AGENT_FILES = sorted([*(VOUCH / "agents").rglob("*.py"), VOUCH / "run.py"])


@pytest.mark.parametrize("path", AGENT_FILES, ids=lambda path: path.name)
def test_agents_cannot_reach_the_simulation_or_the_answers(path):
    """Only the size limits are shared, so an agent's own check can match the hub's."""
    reached = [n for n in imported_names(path)
               if n.startswith(("vouch.incidents", "vouch.demo.scripted", "vouch.task_types"))]
    assert all(n.startswith("vouch.incidents.limits") for n in reached), reached


ATTACK_FILES = sorted((VOUCH / "attacks").rglob("*.py"))


@pytest.mark.parametrize("path", ATTACK_FILES, ids=lambda path: path.name)
def test_attacks_take_no_shortcut_into_the_hub(path):
    banned = ("vouch.hub", "vouch.incidents")
    assert not [n for n in imported_names(path) if n.startswith(banned)]
