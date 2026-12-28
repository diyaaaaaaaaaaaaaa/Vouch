"""Start the hub and the five AI agents for one stage, then stop them cleanly.

python -m vouch.run probation --mode live --record
python -m vouch.run checkout  --mode replay
python -m vouch.run dashboard --mode replay      (or scripted, or live)
python -m vouch.run view      --data data        (read-only, on a copy)

If the AI stops answering, everything is frozen with no penalty. Run the same
command again to carry on: the hub has saved every finished step.
"""

import argparse
import os
import subprocess
import sys
import time

import httpx

from vouch.agents.__main__ import EXIT_AI_DAILY_LIMIT, EXIT_AI_LIMIT
from vouch.client.agent_client import HubRefused, read_reply
from vouch.client.local import client_folder, load_key, operator_post
from vouch.client.owner import OwnerClient
from vouch.demo.roster import PERMISSIONS, ROSTER
from vouch.hub.config import ROOT, Settings, load_settings

STAGE_TIMEOUT_SECONDS = 20 * 60
FINISHED = ("approval", "approved", "rejected", "cancelled")
# Ctrl+C then reaches only the launcher, which still needs the hub to freeze the work.
OWN_GROUP = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)


class Network:
    """The launcher's view of the hub, using only what the operator and owners can do."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        url = f"http://{settings.host}:{settings.port}"
        self.http = httpx.Client(base_url=url, timeout=20)
        self.hub: subprocess.Popen | None = None

    def get(self, path: str) -> dict:
        return read_reply(self.http.get(path))

    def operate(self, path: str, body: dict | None = None) -> dict:
        return operator_post(
            self.settings.data_dir, self.http, path, body, self.settings.operator_token
        )

    def start_hub(self) -> None:
        """Uses a hub that is already running; otherwise starts one."""
        if self._answers():
            return
        self.hub = subprocess.Popen(
            [sys.executable, "-m", "vouch.hub"], cwd=ROOT, creationflags=OWN_GROUP
        )
        for _ in range(150):
            if self._answers():
                return
            time.sleep(0.1)
        sys.exit("The hub did not start.")

    def _answers(self) -> bool:
        try:
            self.http.get("/hub", timeout=2)
        except httpx.TransportError:
            return False
        return True

    def stop_hub(self) -> None:
        if self.hub:
            self.hub.terminate()
            self.hub.wait(timeout=10)

    def agents(self) -> dict[str, dict]:
        return {a["profile"]["name"]: a for a in self.get("/agents")["agents"]}

    def register_roster(self) -> None:
        known = self.agents()
        for name, skill, owner_name in ROSTER:
            if name in known:
                continue
            key = load_key(self.settings.data_dir, f"owner-{name}")
            owner = OwnerClient(key, self.http, owner_name)
            owner.sign_in()
            owner.register(load_key(self.settings.data_dir, name), name, [skill], PERMISSIONS)

    def tasks(self, probation: bool) -> list[dict]:
        return [t for t in self.get("/tasks")["tasks"] if bool(t["probation"]) is probation]


# What each stage needs, and how it knows it is done

def prepare_probation(network: Network) -> None:
    """Agents that failed a probation task earlier are given it again."""
    issued = {s["agent_id"] for t in network.tasks(True)
              for s in network.get(f"/tasks/{t['task_id']}")["steps"]}
    waiting = any(t["state"] == "working" for t in network.tasks(True))
    for agent in network.agents().values():
        agent_id = agent["profile"]["agent_id"]
        unfinished = any(skill["on_probation"] for skill in agent["skills"].values())
        if not waiting and agent_id in issued and unfinished and agent["status"] in (
            "probation", "active"
        ):
            network.operate(f"/probation/{agent_id}")


def probation_done(network: Network) -> bool:
    tasks = network.tasks(True)
    if any(t["state"] == "working" for t in tasks):
        return False
    started = {s["agent_id"] for t in tasks
               for s in network.get(f"/tasks/{t['task_id']}")["steps"]}
    return {a["profile"]["agent_id"] for a in network.agents().values()} <= started


def checkout_task(network: Network, mode: str) -> str:
    """Carries on an unfinished task of this mode rather than starting another."""
    unfinished = [t for t in network.tasks(False)
                  if t["case_id"] == "checkout" and t["state"] not in FINISHED
                  and t["mode"] in (None, mode)]
    if not unfinished:
        return network.operate("/tasks", {"case_id": "checkout"})["task_id"]
    task = unfinished[-1]
    if task["state"] == "needs_person":
        network.operate(f"/tasks/{task['task_id']}/continue")
    print(f"Carrying on task {task['task_id']}")
    return task["task_id"]


# Running

def start_agents(mode: str, record: bool) -> dict[str, subprocess.Popen]:
    extra = ["--record"] if record else []
    return {
        name: subprocess.Popen(
            [sys.executable, "-m", "vouch.agents", name, "--mode", mode, *extra],
            cwd=ROOT, creationflags=OWN_GROUP,
        )
        for name, _, _ in ROSTER
    }


def wait_for(done, processes: dict[str, subprocess.Popen]) -> int:
    """0 when done, an agent's exit code if one stopped, or -1 on timeout."""
    deadline = time.monotonic() + STAGE_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        for process in processes.values():
            if process.poll() is not None:
                return process.returncode or 1
        try:
            if done():
                return 0
        except httpx.TransportError:
            pass  # a hub run separately is restarting
        time.sleep(0.5)
    return -1


def stop_agents(processes: dict[str, subprocess.Popen]) -> None:
    for process in processes.values():
        process.terminate()
    for process in processes.values():
        process.wait(timeout=10)


def freeze(network: Network, why: int) -> None:
    """Stop all: nothing expires and nobody is penalised until the next run."""
    network.operate("/control/stop-all")
    (client_folder(network.settings.data_dir) / "frozen").write_text("yes", encoding="utf-8")
    cause = {EXIT_AI_LIMIT: "the per-minute AI limit or a busy service did not clear",
             EXIT_AI_DAILY_LIMIT: "the daily free AI limit is used up (resets at midnight Pacific)",
             -1: "it was interrupted or took too long"}
    print(f"\nSTOPPED: {cause.get(why, 'an agent stopped; see its message above')}.")
    print("Work is frozen with no penalty. Run the same command again to carry on.")


def unfreeze(network: Network) -> None:
    marker = client_folder(network.settings.data_dir) / "frozen"
    if marker.exists():  # only undo a stop this launcher made, never a person's
        network.operate("/control/resume-all")
        marker.unlink()


def show_standings(network: Network) -> None:
    for name, agent in network.agents().items():
        skills = ", ".join(
            f"{skill} {s['score']}{' (still on probation)' if s['on_probation'] else ''}"
            for skill, s in agent["skills"].items()
        )
        print(f"  {name:<14} {agent['status']:<12} {skills}")


def show_task(network: Network, task_id: str) -> None:
    task = network.get(f"/tasks/{task_id}")
    names = {a["profile"]["agent_id"]: name for name, a in network.agents().items()}
    print(f"\nTask {task_id}: {task['state']}   mode: {task['mode']}")
    for step in task["steps"]:
        print(f"  {step['skill']:<17} {names.get(step['agent_id'], '?'):<14} "
              f"{step['state']:<8} {step['check_reason'] or ''}")
    for review in task["reviews"]:
        weight = "" if review["job_counted"] else " (repeat work: no weight)"
        print(f"  review of {names.get(review['reviewee_id'])}: {review['value']}{weight}: "
              f"{review['reason']}")
    if task["report"]:
        print(f"Report (not verified): {task['report']['text']}")


def run_stage(network: Network, stage: str, mode: str, record: bool) -> int:
    network.operate("/control/mode", {"mode": mode})  # before any task is created
    network.register_roster()
    unfreeze(network)
    task_id = ""
    if stage == "probation":
        prepare_probation(network)

        def done() -> bool:
            return probation_done(network)
    else:
        task_id = checkout_task(network, mode)

        def done() -> bool:
            state = network.get(f"/tasks/{task_id}")["state"]
            return state in FINISHED or state == "needs_person"

    processes = start_agents(mode, record)
    try:
        result = wait_for(done, processes)
    except KeyboardInterrupt:
        result = -1
    finally:
        stop_agents(processes)
    if result:
        freeze(network, result)
        return 1
    show_task(network, task_id) if task_id else show_standings(network)
    return 0


def _open_dashboard(parser: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    from vouch.dashboard import run_dashboard, run_view  # it imports this module

    if args.record:
        parser.error("recording stays a terminal command: probation or checkout")
    if args.stage == "view":
        if not args.data:
            parser.error("view needs --data <folder>")
        run_view(args.data, not args.no_browser)
    elif args.mode not in ("live", "replay", "scripted"):
        parser.error("dashboard needs --mode replay, scripted or live")
    else:
        run_dashboard(args.mode, args.data, not args.no_browser, args.fresh)


def main() -> None:
    settings = load_settings()
    default_mode = os.environ.get("VOUCH_MODE", "").lower() or None
    parser = argparse.ArgumentParser(prog="python -m vouch.run")
    parser.add_argument("stage", choices=("probation", "checkout", "dashboard", "view"))
    parser.add_argument("--mode", choices=("live", "replay", "scripted"), default=default_mode)
    parser.add_argument("--record", action="store_true", help="save live answers for replay")
    parser.add_argument("--data", help="data folder for dashboard, or the folder to view")
    parser.add_argument("--fresh", action="store_true", help="start the dashboard empty")
    parser.add_argument("--no-browser", action="store_true", help="only print the address")
    args = parser.parse_args()
    if args.stage in ("dashboard", "view"):
        _open_dashboard(parser, args)
        return
    if args.mode not in ("live", "replay") or (args.record and args.mode != "live"):
        parser.error("--mode is live or replay, and only live answers can be recorded")
    if args.mode == "live" and not os.environ.get("GEMINI_API_KEY"):
        sys.exit("GEMINI_API_KEY is not set: put it in .env")

    label = "LIVE AI" if args.mode == "live" else "REPLAY of recorded AI answers"
    print(f"=== {args.stage}: {label}{' (recording)' if args.record else ''} ===", flush=True)
    network = Network(settings)
    network.start_hub()
    try:
        status = run_stage(network, args.stage, args.mode, args.record)
    except HubRefused as refused:
        sys.exit(f"The hub refused: {refused.reason}")
    finally:
        network.stop_hub()
    sys.exit(status)


if __name__ == "__main__":
    main()
