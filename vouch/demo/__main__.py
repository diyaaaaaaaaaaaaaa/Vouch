"""Demo commands: python -m vouch.demo seed | run | approve <task> | reset

The hub must be running for every command except reset.
"""

import argparse
import shutil
import subprocess
import sys
import time

import httpx
from vouch.client.agent_client import HubRefused
from vouch.client.local import (
    agent_client,
    load_key,
    operator_post,
    wait_for_agent_client,
)
from vouch.client.owner import OwnerClient
from vouch.demo.roster import PERMISSIONS, ROSTER
from vouch.demo.scripted import handle, work_once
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


def operate(settings: Settings, http: httpx.Client, path: str, body: dict | None = None) -> dict:
    return operator_post(settings.data_dir, http, path, body, settings.operator_token)


def seed(settings: Settings, http: httpx.Client) -> None:
    """Register five agents and let them earn their first reputation on probation tasks."""
    if http.get("/agents").json()["agents"]:
        sys.exit("Already seeded. Stop the hub, then: python -m vouch.demo reset")
    operate(settings, http, "/control/mode", {"mode": "scripted"})
    clients = []
    for name, skill, owner_name in ROSTER:
        owner = OwnerClient(load_key(settings.data_dir, f"owner-{name}"), http, owner_name)
        owner.sign_in()
        agent_id = owner.register(load_key(settings.data_dir, name), name, [skill], PERMISSIONS)
        operate(settings, http, f"/probation/{agent_id}")
        clients.append(agent_client(settings.data_dir, http, name))
    while sum(work_once(client) for client in clients):
        pass
    for client in clients:
        client.close()
    for agent in http.get("/agents").json()["agents"]:
        print(f"  {agent['profile']['name']:<14} {agent['status']:<9} {agent['overall_score']}")
    print("Seeded. Every score above comes from checked probation jobs.")


def worker(settings: Settings, http: httpx.Client, name: str, task_id: str) -> None:
    """One agent as its own program, until the task stops needing agents."""
    client = agent_client(settings.data_dir, http, name)
    deadline = time.monotonic() + TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        try:
            work_once(client)
            if http.get(f"/tasks/{task_id}").json()["state"] in FINISHED:
                break
        except HubRefused as refused:
            print(f"  {name}: refused by the hub: {refused.reason}")
        except httpx.TransportError:
            pass  # the hub is restarting: wait for it
        time.sleep(0.2)
    client.close()


def _is_watched(http: httpx.Client, order: dict) -> bool:
    """A person watches real tasks; probation runs at full speed so the start is quick."""
    return not http.get(f"/tasks/{order['task_id']}").json().get("probation")


def serve(settings: Settings, http: httpx.Client, name: str, pace: float) -> None:
    """One scripted agent that stays running for the dashboard, slow enough to watch."""
    try:
        client = wait_for_agent_client(settings.data_dir, http, name)
    except HubRefused as refused:
        print(f"  {name}: the hub will not let it in: {refused.reason}")
        return
    said = ""
    while True:
        try:
            for order in client.orders():
                if order["type"] != "halt":
                    if _is_watched(http, order):
                        time.sleep(pace)
                    handle(client, order)
        except HubRefused as refused:
            if refused.reason != said:  # a revoked agent is refused on every ask
                said = refused.reason
                print(f"  {name}: refused by the hub: {said}", flush=True)
        except httpx.TransportError:
            pass  # the hub is restarting: wait for it
        time.sleep(0.5)


def run(settings: Settings, http: httpx.Client, case_id: str) -> None:
    """Create a task and start the five scripted agents as separate processes."""
    operate(settings, http, "/control/mode", {"mode": "scripted"})
    task_id = operate(settings, http, "/tasks", {"case_id": case_id})["task_id"]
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
    serve_command = commands.add_parser("serve")
    serve_command.add_argument("name")
    serve_command.add_argument("--pace", type=float, default=1.5)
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
        operate(settings, http, f"/tasks/{args.task_id}/approve")
        print("Approved.")
    elif args.command == "serve":
        serve(settings, http, args.name, args.pace)
    else:
        worker(settings, http, args.name, args.task)


if __name__ == "__main__":
    main()
