"""Stands in for Gemini in tests. It reads the prompt it is given, like a model would.

It may use the scripted solver: it is test code, never an agent.
"""

import json
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from vouch.demo.scripted import solve


def data_in(prompt: str) -> dict:
    return json.loads(re.search(r"<data>\n(.*?)\n</data>", prompt, re.S).group(1))


def answer(prompt: str) -> dict:
    data = data_in(prompt)
    if "building the timeline" in prompt:
        return solve("log-triage", data)
    if "root cause analyst" in prompt:
        return solve("root-cause", data)
    if "Your role: verifier" in prompt:
        output = solve("fix-verification", data)
        fix = [{"setting": k, "value": str(v)} for k, v in output.get("fix", {}).items()]
        return {"verdict": output["verdict"], "fix": fix}
    if "hiring partners" in prompt:
        choices, owners = [], set()
        for skill, candidates in sorted(data["candidates"].items(), reverse=True):
            best = next(c for c in candidates if c["owner"] not in owners)
            owners.add(best["owner"])
            choices.append({"skill": skill, "name": best["name"], "reason": "highest score"})
        return {"choices": choices}
    reviews = [{"agent": h["agent"], "value": 80, "reason": "checked work"} for h in data["hired"]]
    return {"text": "The pool was too small; restoring it was verified.", "reviews": reviews}


class FakeAI:
    """For agents run inside the test. "script" overrides answers one at a time."""

    model = "fake-model"

    def __init__(self) -> None:
        self.prompts: list[str] = []
        self.script: list = []  # answers or exceptions, used before the normal ones

    def ask_json(self, system: str, prompt: str, schema: dict) -> dict:
        self.prompts.append(prompt)
        if self.script:
            item = self.script.pop(0)
            if isinstance(item, Exception):
                raise item
            return item
        return answer(prompt)

    def require_no_key(self, data: object) -> None:
        pass


class FakeGemini:
    """A tiny local server that speaks just enough of the Interactions API."""

    def __init__(self) -> None:
        self.limit_after: int | None = None  # calls before it starts answering 429
        self.calls = 0
        self.limit_code = "rate_limit_exceeded"  # Google's name for the per-minute limit
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                body = json.loads(self.rfile.read(int(self.headers["content-length"])))
                fake.calls += 1
                if fake.limit_after is not None and fake.calls > fake.limit_after:
                    self.reply(429, {"error": {"code": fake.limit_code, "message": "used up"}})
                    return
                text = json.dumps(answer(body["input"]))
                self.reply(200, {
                    "id": "i", "status": "completed",
                    "created": "2026-12-01T00:00:00Z", "updated": "2026-12-01T00:00:00Z",
                    "steps": [{"type": "model_output",
                               "content": [{"type": "text", "text": text}]}],
                })

            def reply(self, status: int, data: dict) -> None:
                raw = json.dumps(data).encode()
                self.send_response(status)
                self.send_header("content-type", "application/json")
                self.send_header("content-length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def log_message(self, *args) -> None:
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self) -> None:
        self.server.shutdown()
