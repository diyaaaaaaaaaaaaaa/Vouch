"""End to end on this computer: hub and agents as separate processes over real HTTP."""

import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).parent.parent


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class Hub:
    def __init__(self, data_dir: Path) -> None:
        port = free_port()
        self.url = f"http://127.0.0.1:{port}"
        self.env = {
            **os.environ,
            "VOUCH_DATA_DIR": str(data_dir),
            "VOUCH_PORT": str(port),
            "VOUCH_HOST": "127.0.0.1",
            "VOUCH_OPERATOR_TOKEN": "",
        }
        self.process = None

    def start(self) -> None:
        self.process = subprocess.Popen(
            [sys.executable, "-m", "vouch.hub"], cwd=ROOT, env=self.env,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        )
        for _ in range(100):
            try:
                httpx.get(f"{self.url}/hub", timeout=1)
                return
            except httpx.TransportError:
                time.sleep(0.1)
        pytest.fail("the hub did not start")

    def stop(self) -> str:
        self.process.terminate()
        output, _ = self.process.communicate(timeout=10)
        return output

    def demo(self, *args: str) -> str:
        result = subprocess.run(
            [sys.executable, "-m", "vouch.demo", *args], cwd=ROOT, env=self.env,
            capture_output=True, text=True, timeout=120,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        return result.stdout


def test_seed_run_restart_approve_and_reset(tmp_path):
    hub = Hub(tmp_path / "data")
    hub.start()
    try:
        assert "Seeded" in hub.demo("seed")
        output = hub.stop()
        token = (tmp_path / "data" / "operator.token").read_text(encoding="utf-8")
        assert "operator.token" in output and token not in output

        hub.start()  # everything must still be there
        run = hub.demo("run")
        assert "Task state: approval" in run, run
        task_id = run.split("approve ")[-1].strip()
        hub.demo("approve", task_id)
        assert httpx.get(f"{hub.url}/tasks/{task_id}").json()["state"] == "approved"
        assert httpx.get(f"{hub.url}/log/verify").json()["ok"]
    finally:
        hub.stop()
    assert "Deleted" in hub.demo("reset")
    assert not (tmp_path / "data").exists()
