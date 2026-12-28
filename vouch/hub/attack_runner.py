"""Runs one attack at a time for the dashboard, as its own program.

The attacks use the task type, so the hub never imports them: it starts the same
command a person would, which builds a throwaway network and never touches this data.
"""

import json
import os
import subprocess
import sys
import threading
from pathlib import Path

from vouch.hub.config import ROOT
from vouch.hub.state import Refused

ATTACKS = ("impersonation", "fake-reviews", "bad-work")
LEVELS = ("basic", "hard", "gap")
# Every (attack, level) that may run, including the vouching demonstration.
RUNS = tuple((a, level) for a in ATTACKS for level in LEVELS) + (
    ("vouching", "good"), ("vouching", "bad"),
    # Only the recordings: a browser never spends the AI key.
    ("dishonest-ai", "attempt-1"), ("dishonest-ai", "attempt-2"),
)
RECORDINGS = {"attempt-1": "dishonest-ai-first-try", "attempt-2": "dishonest-ai"}
TIMEOUT_SECONDS = 180


class AttackRunner:
    def __init__(self, report_dir: Path) -> None:
        self.report_dir = report_dir
        self.running: dict | None = None
        self.error = ""
        self._lock = threading.Lock()

    def start(self, attack: object, level: object) -> None:
        if (attack, level) not in RUNS:
            raise Refused("unknown attack or level", 400)
        with self._lock:
            if self.running:
                raise Refused("an attack is already running; wait for it to finish", 409)
            self.running, self.error = {"attack": attack, "level": level}, ""
        threading.Thread(target=self._run, args=(attack, level), daemon=True).start()

    def _run(self, attack: str, level: str) -> None:
        env = {**os.environ, "VOUCH_REPORT_DIR": str(self.report_dir), "VOUCH_DEMO": ""}
        options = ["--level", level]
        if attack == "dishonest-ai":
            options = ["--mode", "replay", "--attempt", level.removeprefix("attempt-")]
        command = [sys.executable, "-m", "vouch.attacks", attack, *options]
        try:
            subprocess.run(command, cwd=ROOT, env=env, check=True, timeout=TIMEOUT_SECONDS,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except (subprocess.SubprocessError, OSError):
            self.error = "The attack did not finish. Run it in a terminal to see why."
        finally:
            self.running = None

    def state(self) -> dict:
        results = {}
        for attack, level in RUNS:
            path = self.report_dir / f"{attack}-{level}.json"
            if path.exists():
                report = json.loads(path.read_text(encoding="utf-8"))
                report["finished_ms"] = int(path.stat().st_mtime * 1000)
                results[f"{attack}/{level}"] = report
        replays = Path(os.environ.get("VOUCH_REPLAY_DIR") or ROOT / "replay")
        recorded = {name: (replays / folder).is_dir() for name, folder in RECORDINGS.items()}
        return {"running": self.running, "error": self.error, "results": results,
                "recorded": recorded}
