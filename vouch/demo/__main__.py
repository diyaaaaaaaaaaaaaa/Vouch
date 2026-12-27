"""Demo commands: python -m vouch.demo seed | run | approve <task> | reset

The hub must be running for every command except reset.
"""

import argparse
import shutil
import subprocess
import sys
import time

import httpx
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from vouch.client.agent_client import AgentClient, HubRefused, read_reply
from vouch.client.owner import OwnerClient
from vouch.demo.roster import PERMISSIONS, ROSTER
from vouch.demo.scripted import work_once
from vouch.hub.config import Settings, load_settings

FINISHED = ("approval", "approved", "rejected", "needs_person", "cancelled")
TIMEOUT_SECONDS = 90


def connect(settings: Settings) -> httpx.Client:
    http = httpx.Client(base_url=f"http://{settings.host}:{settings.port}", timeout=10)
    try:
        http.get("/hub")
    except httpx.TransportError:
        sys.exit("The hub is not running. Start it with: python -m vouch.hub")
    return http


def load_key(settings: Settings, file_name: str) -> Ed25519PrivateKey:
    """Demo keys live on the client side, in data/client. *.key is never committed."""
    folder = settings.data_dir / "client"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{file_name}.key"
    if not path.exists():
        path.write_bytes(Ed25519PrivateKey.generate().private_bytes_raw())
    return Ed25519PrivateKey.from_private_bytes(path.read_bytes())


def agent_client(settings: Settings, http: httpx.Client, name: str) -> AgentClient:
    hub_id = (settings.data_dir / "hub_id.txt").read_text(encoding="utf-8").strip()
    token_file = settings.data_dir / "client" / f"{name}.session"
    client = AgentClient(load_key(settings, name), hub_id, http, token_file)
    client.connect()
    return client


def operator_post(settings: Settings, http: httpx.Client, path: str, body: dict | None = None):
    token = settings.operator_token or (
        settings.data_dir / "operator.token"
    ).read_text(encoding="utf-8").strip()
    headers = {"Authorization": f"Bearer {token}"}
    return read_reply(http.post(path, json=body, headers=headers))


def seed(settings: Settings, http: httpx.Client) -> None:
    """Register five agents and let them earn their first reputation on probation tasks."""
    if http.get("/agents").json()["agents"]:
        sys.exit("Already seeded. Stop the hub, then: python -m vouch.demo reset")
    clients = []
    for name, skill, owner_name in ROSTER:
        owner = OwnerClient(load_key(settings, f"owner-{name}"), http, owner_name)
        owner.sign_in()
        agent_id = owner.register(load_key(settings, name), name, [skill], PERMISSIONS)
        operator_post(settings, http, f"/probation/{agent_id}")
        clients.append(agent_client(settings, http, name))
    while sum(work_once(client) for client in clients):
        pass
    for client in clients:
        client.close()
    for agent in http.get("/agents").json()["agents"]:
        print(f"  {agent['profile']['name']:<14} {agent['status']:<9} {agent['overall_score']}")
    print("Seeded. Every score above comes from checked probation jobs.")


def worker(settings: Settings, http: httpx.Client, name: str, task_id: str) -> None:
    """One agent as its own program, until the task stops needing agents."""
    client = agent_client(settings, http, name)
    deadline = time.monotonic() + TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        try:
            work_once(client)
        except HubRefused as refused:
            print(f"  {name}: refused by the hub: {refused.reason}")
        if http.get(f"/tasks/{task_id}").json()["state"] in FINISHED:
            break
        time.sleep(0.2)
    client.close()


def run(settings: Settings, http: httpx.Client, case_id: str) -> None:
    """Create a task and start the five scripted agents as separate processes."""
    task_id = operator_post(settings, http, "/tasks", {"case_id": case_id})["task_id"]
    print(f"Task {task_id} created. Starting five scripted agents (not AI)...")
    workers = [
        subprocess.Popen([sys.executable, "-m", "vouch.demo", "worker", name, "--task", task_id])
        for name, _, _ in ROSTER
    ]
    for process in workers:
        process.wait(timeout=TIMEOUT_SECONDS + 30)
    task = http.get(f"/tasks/{task_id}").json()
    names = {
        a["profile"]["agent_id"]: a["profile"]["name"]
        for a in http.get("/agents").json()["agents"]
    }
    for step in task["steps"]:
        print(f"  {step['skill']:<17} {names[step['agent_id']]:<14} {step['state']:<7} "
              f"{step['check_reason'] or ''}")
    if task["report"]:
        print(f"Report (not verified): {task['report']['text']}")
    print(f"Task state: {task['state']}")
    if task["state"] == "approval":
        print(f"Approve with: python -m vouch.demo approve {task_id}")


def reset(settings: Settings) -> None:
    try:
        httpx.get(f"http://{settings.host}:{settings.port}/hub", timeout=2)
        sys.exit("Stop the hub first (Ctrl+C in its window).")
    except httpx.TransportError:
        pass
    # Only remove a folder that is clearly a Vouch data folder.
    if not (settings.data_dir / "vouch.db").exists():
        print("Nothing to reset.")
        return
    shutil.rmtree(settings.data_dir)
    print(f"Deleted {settings.data_dir}")


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m vouch.demo")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("seed")
    commands.add_parser("reset")
    commands.add_parser("run").add_argument("--case", default="checkout")
    commands.add_parser("approve").add_argument("task_id")
    worker_command = commands.add_parser("worker")
    worker_command.add_argument("name")
    worker_command.add_argument("--task", required=True)
    args = parser.parse_args()

    settings = load_settings()
    if args.command == "reset":
        reset(settings)
        return
    http = connect(settings)
    if args.command == "seed":
        seed(settings, http)
    elif args.command == "run":
        run(settings, http, args.case)
    elif args.command == "approve":
        operator_post(settings, http, f"/tasks/{args.task_id}/approve")
        print("Approved.")
    else:
        worker(settings, http, args.name, args.task)


if __name__ == "__main__":
    main()
