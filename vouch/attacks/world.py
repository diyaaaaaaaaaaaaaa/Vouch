"""A throwaway network for one attack: its own hub process, data folder and port."""

import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from vouch.client.agent_client import AgentClient, read_reply
from vouch.client.owner import OwnerClient
from vouch.demo.roster import PERMISSIONS
from vouch.demo.scripted import work_once

ROOT = Path(__file__).resolve().parents[2]


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class World:
    """Use as "with World() as world:" so the hub and folder are always removed."""

    def __enter__(self) -> "World":
        self.data_dir = Path(tempfile.mkdtemp(prefix="vouch-attack-"))
        self.owners: dict[str, OwnerClient] = {}
        self.names: dict[str, str] = {}  # agent ID to readable name, for reports
        self.process = None
        self.http = None
        try:
            self._start_hub()
            self.operator("/control/mode", {"mode": "scripted"})
        except BaseException:
            self.__exit__()
            raise
        return self

    def _start_hub(self) -> None:
        port = _free_port()
        # Every setting is set here, so a .env file cannot point this at demo data.
        env = {
            **os.environ,
            "VOUCH_DATA_DIR": str(self.data_dir),
            "VOUCH_HOST": "127.0.0.1",
            "VOUCH_PORT": str(port),
            "VOUCH_OPERATOR_TOKEN": "",
        }
        self.process = subprocess.Popen(
            [sys.executable, "-m", "vouch.hub"], cwd=ROOT, env=env,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        self.http = httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=20)
        for _ in range(150):
            if self.process.poll() is not None:
                break
            try:
                self.hub_id = self.http.get("/hub").json()["hub_id"]
                return
            except httpx.TransportError:
                time.sleep(0.1)
        raise RuntimeError("the attack hub did not start")

    def __exit__(self, *_) -> None:
        if self.http:
            self.http.close()
        if self.process:
            self.process.terminate()
            try:
                self.process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
        for _attempt in range(20):  # Windows may hold the files for a moment
            shutil.rmtree(self.data_dir, ignore_errors=True)
            if not self.data_dir.exists():
                return
            time.sleep(0.1)

    # What owners and agents can do

    def owner(self, name: str) -> OwnerClient:
        if name not in self.owners:
            owner = OwnerClient(Ed25519PrivateKey.generate(), self.http, name)
            owner.sign_in()
            self.owners[name] = owner
        return self.owners[name]

    def register(self, name: str, skill: str, owner_name: str | None = None) -> AgentClient:
        key = Ed25519PrivateKey.generate()
        self.owner(owner_name or f"owner of {name}").register(key, name, [skill], PERMISSIONS)
        client = self.client(key)
        client.connect()
        self.names[client.agent_id] = name
        return client

    def client(self, key: Ed25519PrivateKey) -> AgentClient:
        """A program holding this key: the real agent, or someone who stole it."""
        return AgentClient(key, self.hub_id, self.http)

    def name(self, client: AgentClient) -> str:
        return self.names[client.agent_id]

    def work(self, *clients: AgentClient) -> None:
        """Let these scripted honest agents act until none has anything to do."""
        while sum(work_once(client) for client in clients):
            pass

    # What the operator (the person running the network) does

    def operator(self, path: str, body: dict | None = None) -> dict:
        token = (self.data_dir / "operator.token").read_text(encoding="utf-8").strip()
        headers = {"Authorization": f"Bearer {token}"}
        return read_reply(self.http.post(path, json=body, headers=headers))

    def proven(self, *clients: AgentClient) -> None:
        """Earn a first reputation the only way there is: checked probation jobs."""
        for client in clients:
            self.operator(f"/probation/{client.agent_id}")
        self.work(*clients)

    def new_task(self) -> str:
        return self.operator("/tasks", {})["task_id"]

    # What anyone can read

    def task(self, task_id: str) -> dict:
        return read_reply(self.http.get(f"/tasks/{task_id}"))

    def log(self) -> list[dict]:
        return read_reply(self.http.get("/log"))["entries"]

    def standing(self, client: AgentClient) -> dict:
        profile = read_reply(self.http.get(f"/agents/{client.agent_id}"))
        return {
            "overall": profile["overall_score"],
            "status": profile["status"],
            "skills": {name: skill["score"] for name, skill in profile["skills"].items()},
            "backed_by": [vouch["name"] for vouch in profile["vouchers"]],
        }
