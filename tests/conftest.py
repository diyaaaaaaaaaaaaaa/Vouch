"""A hub with a fake clock and real signed clients, shared by the hub tests."""

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient

from vouch.client.agent_client import AgentClient
from vouch.client.owner import OwnerClient
from vouch.demo.roster import PERMISSIONS, ROSTER
from vouch.demo.scripted import work_once
from vouch.hub import steps
from vouch.hub.app import create_app
from vouch.hub.config import Settings
from vouch.hub.state import Hub

OPERATOR = "test-operator-token"


@pytest.fixture(autouse=True)
def never_the_real_ai(monkeypatch):
    """Tests and the programs they start never see the real key or reach Google.

    Real environment variables win over .env, so the .env values cannot apply.
    """
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key-for-tests")
    monkeypatch.setenv("GEMINI_MODEL", "fake-model")
    monkeypatch.setenv("GEMINI_BASE_URL", "http://127.0.0.1:9")  # nothing listens there
    monkeypatch.setenv("VOUCH_MODE", "")


class Clock:
    def __init__(self) -> None:
        self.now = 1_800_000_000_000

    def __call__(self) -> int:
        return self.now


class World:
    def __init__(self, data_dir) -> None:
        self.clock = Clock()
        self.settings = Settings(data_dir=data_dir, operator_token=OPERATOR)
        self.agents: dict[str, AgentClient] = {}
        self.owners: dict[str, OwnerClient] = {}
        self.start()

    def start(self) -> None:
        """Also used to restart the hub on the same data."""
        self.hub = Hub(self.settings, clock=self.clock)
        self.http = TestClient(create_app(self.hub))
        for client in [*self.agents.values(), *self.owners.values()]:
            client.http = self.http

    def operator(self, path: str, body: dict | None = None, status: int = 200) -> dict:
        headers = {"Authorization": f"Bearer {OPERATOR}"}
        response = self.http.post(path, json=body, headers=headers)
        assert response.status_code == status, response.text
        return response.json()

    def owner(self, name: str) -> OwnerClient:
        if name not in self.owners:
            owner = OwnerClient(Ed25519PrivateKey.generate(), self.http, name, self.clock)
            owner.sign_in()
            self.owners[name] = owner
        return self.owners[name]

    def add_agent(self, name: str, skill: str, owner_name: str | None = None) -> AgentClient:
        key = Ed25519PrivateKey.generate()
        self.owner(owner_name or f"owner of {name}").register(key, name, [skill], PERMISSIONS)
        client = AgentClient(key, self.hub.hub_id, self.http, clock=self.clock)
        client.connect()
        self.agents[name] = client
        return client

    def probation(self, *names: str) -> None:
        for name in names:
            self.operator(f"/probation/{self.agents[name].agent_id}")
        self.work(*names)

    def seed(self) -> None:
        for name, skill, owner_name in ROSTER:
            self.add_agent(name, skill, owner_name)
        self.probation(*[name for name, _, _ in ROSTER])

    def work(self, *names: str) -> None:
        """Let scripted agents act until none has anything left to do."""
        names = names or tuple(self.agents)
        while sum(work_once(self.agents[name]) for name in names):
            pass

    def tick(self, milliseconds: int) -> None:
        self.clock.now += milliseconds
        with self.hub.db.transaction() as conn:
            steps.expire_due(self.hub, conn)

    def new_task(self) -> str:
        return self.operator("/tasks", {})["task_id"]

    def task(self, task_id: str) -> dict:
        return self.http.get(f"/tasks/{task_id}").json()

    def profile(self, name: str) -> dict:
        return self.http.get(f"/agents/{self.agents[name].agent_id}").json()

    def name_of(self, agent_id: str) -> str:
        return next(n for n, c in self.agents.items() if c.agent_id == agent_id)

    def step(self, task_id: str, skill: str) -> dict:
        """The newest step for a skill."""
        return [s for s in self.task(task_id)["steps"] if s["skill"] == skill][-1]

    def order(self, name: str, kind: str) -> dict:
        return next(o for o in self.agents[name].orders() if o["type"] == kind)

    def accept(self, name: str) -> dict:
        """Accept the waiting offer and return the work order."""
        offer = self.order(name, "offer")
        self.agents[name].send("accept", {"step_id": offer["body"]["step_id"]})
        return self.order(name, "work")

    def submit(self, name: str, work: dict, output) -> dict:
        body = work["body"]
        return self.agents[name].send("submit", {
            "step_id": body["step_id"],
            "permit_id": body["permit"]["permit_id"],
            "output": output,
            "mode": "scripted",
        })


@pytest.fixture
def world(tmp_path):
    return World(tmp_path / "data")


@pytest.fixture
def seeded(world):
    world.seed()
    return world
