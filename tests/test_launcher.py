"""python -m vouch.run end to end: real processes, and a fake Gemini on this computer."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from fake_ai import FakeGemini
from test_processes import ROOT, free_port


@pytest.fixture
def machine(tmp_path, monkeypatch):
    server = FakeGemini()
    data, replay = tmp_path / "data", tmp_path / "replay"
    for name, value in {
        "VOUCH_DATA_DIR": str(data), "VOUCH_REPLAY_DIR": str(replay),
        "VOUCH_PORT": str(free_port()), "VOUCH_HOST": "127.0.0.1",
        "VOUCH_OPERATOR_TOKEN": "", "GEMINI_BASE_URL": server.url,
    }.items():
        monkeypatch.setenv(name, value)

    def run(*args: str, code: int = 0) -> str:
        result = subprocess.run(
            [sys.executable, "-m", *args], cwd=ROOT, env=dict(os.environ),
            capture_output=True, text=True, timeout=180,
        )
        assert result.returncode == code, result.stdout + result.stderr
        return result.stdout

    yield server, data, replay, run
    server.close()


def test_record_stop_at_the_limit_carry_on_then_replay(machine, monkeypatch):
    monkeypatch.setenv("VOUCH_LIMIT_WAITS", "0.1")
    server, data, replay, run = machine
    probation = run("vouch.run", "probation", "--mode", "live", "--record")
    assert server.calls == 15 and "still on probation" not in probation

    # The limit is hit after the timeline: stop cleanly, then carry on.
    server.limit_after = server.calls + 2
    stopped = run("vouch.run", "checkout", "--mode", "live", "--record", code=1)
    assert "frozen with no penalty" in stopped
    server.limit_after = None
    finished = run("vouch.run", "checkout", "--mode", "live", "--record")
    assert "Carrying on task" in finished and ": approval" in finished
    assert "review of" in finished and "mode: live" in finished

    recordings = list(replay.rglob("*.json"))
    assert len(recordings) == 20
    assert all("fake-key" not in path.read_text(encoding="utf-8") for path in recordings)

    calls = server.calls
    run("vouch.demo", "reset")
    run("vouch.run", "probation", "--mode", "replay")
    replayed = run("vouch.run", "checkout", "--mode", "replay")
    assert ": approval" in replayed and "mode: replay" in replayed
    assert server.calls == calls  # not one call


def test_a_daily_limit_stops_at_once(machine, monkeypatch):
    monkeypatch.setenv("VOUCH_LIMIT_WAITS", "600")  # waiting at all would time the test out
    server, _, _, run = machine
    server.limit_after, server.limit_code = 0, "quota_exceeded"
    stopped = run("vouch.run", "probation", "--mode", "live", code=1)
    assert "daily free AI limit is used up" in stopped and "waiting" not in stopped
    assert "fake-key" not in stopped


def test_a_run_needs_a_mode(machine):
    *_, run = machine
    run("vouch.run", "probation", code=2)
