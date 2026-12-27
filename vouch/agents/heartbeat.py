"""Tells the hub "still alive" while the agent waits for a slow answer."""

import threading

import httpx

from vouch.client.agent_client import AgentClient, HubRefused

EVERY_SECONDS = 10.0  # well inside the hub's 30 s live session and 60 s job limit


class Heartbeat:
    """Use as "with Heartbeat(client):" around anything slow."""

    def __init__(self, client: AgentClient, every: float = EVERY_SECONDS) -> None:
        self.client = client
        self.every = every
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def _beat(self) -> None:
        try:
            self.client.send("heartbeat", {})
        except (HubRefused, httpx.HTTPError):
            pass  # stopped or paused: the next order will say so

    def _run(self) -> None:
        while not self._stop.wait(self.every):
            self._beat()

    def __enter__(self) -> "Heartbeat":
        self._beat()
        self._thread.start()
        return self

    def __exit__(self, *_) -> None:
        self._stop.set()
        self._thread.join()
