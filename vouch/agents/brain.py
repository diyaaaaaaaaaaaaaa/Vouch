"""One question in, one JSON answer out: live from the AI, or replayed from a recording.

The mode is chosen when the program starts and never changes on its own.
"""

import hashlib
import json
import re
import time
from pathlib import Path


class AiUnavailable(Exception):
    """No answer can be had now. The agent stops; nothing is sent in its place."""


class AiLimit(AiUnavailable):
    """A short limit was hit, or the service is busy. Waiting may help."""

    def __init__(self, message: str, kind: str = "limit or busy service") -> None:
        super().__init__(message)
        self.kind = kind


class AiDailyLimit(AiUnavailable):
    """The day's free requests are used up. Waiting a few seconds cannot help."""


class MissingRecording(AiUnavailable):
    pass


def prompt_hash(system: str, prompt: str, schema: dict) -> str:
    text = json.dumps([system, prompt, schema], sort_keys=True)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class Memory:
    """How often each question was answered and sent, kept across restarts.

    A second identical question, such as after a re-plan, gets its own recording.
    """

    def __init__(self, path: Path) -> None:
        self.path = path
        saved = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        self.asked: dict[str, int] = saved.get("asked", {})
        self.answers: dict[str, dict] = saved.get("answers", {})  # by job, for a revision
        self._pending: set[str] = set()

    def number(self, key: str) -> int:
        self._pending.add(key)
        return self.asked.get(key, 0) + 1

    def discard(self) -> None:
        """The answer was refused: asking again is the same question number."""
        self._pending.clear()

    def sent(self) -> None:
        """Only answers that reached the hub are counted."""
        for key in self._pending:
            self.asked[key] = self.asked.get(key, 0) + 1
        self._pending.clear()
        saved = {"asked": self.asked, "answers": self.answers}
        self.path.write_text(json.dumps(saved), encoding="utf-8")


def recording_path(folder: Path, key: str, number: int) -> Path:
    # Keys hold names from the network, so nothing may climb out of the folder.
    safe = [re.sub(r"[^a-zA-Z0-9_+-]", "_", part) for part in key.split("/")]
    return folder.joinpath(*safe[:-1], f"{safe[-1]}-{number}.json")


class ReplayBrain:
    mode = "replay"

    def __init__(self, folder: Path, memory: Memory, pause: float = 0) -> None:
        """pause makes a replay slow enough to watch."""
        self.folder = folder
        self.memory = memory
        self.pause = pause
        self.task_id = ""
        self.changed: str | None = None  # set when a recording answers a changed question

    def start_task(self, task_id: str) -> None:
        self.task_id = task_id

    def ask(self, key: str, system: str, prompt: str, schema: dict) -> dict:
        # Counted per task, so a second task replays from the first recording again.
        number = self.memory.number(f"{self.task_id}|{key}")
        path = recording_path(self.folder, key, number)
        time.sleep(self.pause)
        if not path.exists():
            raise MissingRecording(f"no recorded answer at {path}. Record it in live mode.")
        saved = json.loads(path.read_text(encoding="utf-8"))
        if saved["prompt_sha256"] != prompt_hash(system, prompt, schema):
            self.changed = "scores" if "/plan-" in key else "question"
            print(f"Note: recorded answer reused; {key} has changed since recording")
        print(f"[REPLAY: recorded AI answer from {saved['model']}] {key}", flush=True)
        return saved["answer"]


class LiveBrain:
    mode = "live"
    changed: str | None = None

    def __init__(self, ai, memory: Memory, record_to: Path | None = None) -> None:
        """ai has .model and .ask_json(system, prompt, schema)."""
        self.ai = ai
        self.memory = memory
        self.record_to = record_to

    def start_task(self, task_id: str) -> None:
        """Live recordings are numbered across tasks, so there is nothing to reset."""

    def ask(self, key: str, system: str, prompt: str, schema: dict) -> dict:
        number = self.memory.number(key)
        answer = self.ai.ask_json(system, prompt, schema)
        print(f"[LIVE: {self.ai.model}] {key}", flush=True)
        if self.record_to:
            saved = {"model": self.ai.model,
                     "prompt_sha256": prompt_hash(system, prompt, schema), "answer": answer}
            self.ai.require_no_key(saved)  # a recording is committed, so check first
            path = recording_path(self.record_to, key, number)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(saved, indent=2), encoding="utf-8")
        return answer
