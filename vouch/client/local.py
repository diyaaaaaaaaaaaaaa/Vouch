"""Where programs on this computer keep their keys and find the hub."""

import time
from pathlib import Path

import httpx
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from vouch.client.agent_client import AgentClient, read_reply


def client_folder(data_dir: Path) -> Path:
    folder = data_dir / "client"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def load_key(data_dir: Path, file_name: str) -> Ed25519PrivateKey:
    """Made on first use and kept on this side only. *.key is never committed."""
    path = client_folder(data_dir) / f"{file_name}.key"
    if not path.exists():
        path.write_bytes(Ed25519PrivateKey.generate().private_bytes_raw())
    return Ed25519PrivateKey.from_private_bytes(path.read_bytes())


def agent_client(data_dir: Path, http: httpx.Client, name: str) -> AgentClient:
    """The named agent, signed in. Its session is saved so a restart reuses it."""
    hub_id = (data_dir / "hub_id.txt").read_text(encoding="utf-8").strip()
    token_file = client_folder(data_dir) / f"{name}.session"
    client = AgentClient(load_key(data_dir, name), hub_id, http, token_file)
    client.connect()
    return client


def operator_post(
    data_dir: Path, http: httpx.Client, path: str, body: dict | None = None, token: str = ""
) -> dict:
    token = token or (data_dir / "operator.token").read_text(encoding="utf-8").strip()
    headers = {"Authorization": f"Bearer {token}"}
    return read_reply(http.post(path, json=body, headers=headers))


def wait_for_agent_client(
    data_dir: Path, http: httpx.Client, name: str, pause: float = 1.0
) -> AgentClient:
    """For long-running agents: a hub that is not up yet is waited for."""
    while True:
        try:
            return agent_client(data_dir, http, name)
        except httpx.TransportError:
            time.sleep(pause)
