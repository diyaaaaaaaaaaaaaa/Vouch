"""python -m vouch.run dashboard --mode replay|scripted|live, and vouch.run view.

The dashboard keeps its own data folder, so it never writes over another run.
"""

import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import webbrowser
from pathlib import Path

from vouch.agents.__main__ import EXIT_AI_DAILY_LIMIT, EXIT_AI_LIMIT
from vouch.demo.roster import ROSTER
from vouch.hub.config import ROOT, Settings, load_settings
from vouch.run import OWN_GROUP, Network, freeze, prepare_probation, unfreeze

PROTECTED = ROOT / "data"  # holds real runs; the dashboard only ever copies it
HOMES = ROOT / "dashboard-data"
PACE_SECONDS = "1.5"  # slow enough to watch a replay happen
SCRIPTED_PACE_SECONDS = "3"  # slow enough to pause an agent in the middle of a task


def free_port(preferred: int) -> int:
    for port in (preferred, 0):  # 0 lets Windows pick
        with socket.socket() as sock:
            try:
                sock.bind(("127.0.0.1", port))
            except OSError:
                continue
            return sock.getsockname()[1]
    sys.exit("No free port.")


def data_folder(mode: str, chosen: str | None, fresh: bool) -> Path:
    folder = Path(chosen).resolve() if chosen else HOMES / mode
    if folder == PROTECTED or PROTECTED in folder.parents:
        sys.exit("The dashboard does not write to data/. To look at it, run:\n"
                 "  .\\.venv\\Scripts\\python -m vouch.run view --data data")
    if fresh:
        if HOMES not in folder.parents:  # only ever delete what the dashboard made
            sys.exit("--fresh only clears folders under dashboard-data/")
        shutil.rmtree(folder, ignore_errors=True)
    return folder


def use(folder: Path, demo: bool, view: bool = False) -> Settings:
    """Settings for this run. Set in the environment, so child programs match."""
    port = free_port(load_settings().port)
    os.environ.update({
        "VOUCH_DATA_DIR": str(folder), "VOUCH_HOST": "127.0.0.1", "VOUCH_PORT": str(port),
        "VOUCH_OPERATOR_TOKEN": "", "VOUCH_DEMO": "1" if demo else "", "VOUCH_VIEW": "1" if view else "",
        "VOUCH_REPLAY_PAUSE": PACE_SECONDS,
    })
    return load_settings()


def agent_command(mode: str, name: str) -> list[str]:
    if mode == "scripted":
        return [sys.executable, "-m", "vouch.demo", "serve", name, "--pace", SCRIPTED_PACE_SECONDS]
    return [sys.executable, "-m", "vouch.agents", name, "--mode", mode]


def announce(address: str, title: str, open_browser: bool) -> None:
    line = "=" * 60
    print(f"\n{line}\n  {title}\n  Open:  {address}\n  Stop:  Ctrl+C in this window\n{line}\n",
          flush=True)
    if open_browser:
        webbrowser.open(address)


def watch(network: Network, processes: dict[str, subprocess.Popen]) -> None:
    """Runs until Ctrl+C. An agent that stops is reported; the hub keeps serving."""
    while network.hub is not None and network.hub.poll() is None:
        for name, process in list(processes.items()):
            code = process.poll()
            if code is None:
                continue
            del processes[name]
            print(f"{name} has stopped; see its message above.", flush=True)
            if code in (EXIT_AI_LIMIT, EXIT_AI_DAILY_LIMIT):
                freeze(network, code)  # nothing expires and nobody is penalised
        time.sleep(1)


def run_dashboard(mode: str, chosen: str | None, open_browser: bool, fresh: bool) -> None:
    if mode == "live" and not os.environ.get("GEMINI_API_KEY"):
        load_settings()  # reads .env
        if not os.environ.get("GEMINI_API_KEY"):
            sys.exit("GEMINI_API_KEY is not set: put it in .env, or use --mode replay")
    network = Network(use(data_folder(mode, chosen, fresh), demo=True))
    network.start_hub()
    processes: dict[str, subprocess.Popen] = {}
    try:
        network.operate("/control/mode", {"mode": mode})  # before any task is created
        network.register_roster()
        unfreeze(network)
        prepare_probation(network)
        processes = {
            name: subprocess.Popen(agent_command(mode, name), cwd=ROOT, creationflags=OWN_GROUP)
            for name, _, _ in ROSTER
        }
        labels = {"live": "LIVE AI", "replay": "REPLAY of recorded AI answers",
                  "scripted": "SCRIPTED, not AI"}
        address = f"http://127.0.0.1:{network.settings.port}/#/task"
        announce(address, f"Vouch dashboard: {labels[mode]}", open_browser)
        watch(network, processes)
    except KeyboardInterrupt:
        pass
    finally:
        for process in processes.values():
            process.terminate()
        network.stop_hub()


def run_view(chosen: str, open_browser: bool) -> None:
    """Looks at a copy of a data folder: no agents, no new tasks, no controls."""
    source = Path(chosen).resolve()
    if not (source / "vouch.db").exists():
        sys.exit(f"{source} holds no Vouch data.")
    with tempfile.TemporaryDirectory(prefix="vouch-view-", ignore_cleanup_errors=True) as temp:
        copy = Path(temp) / "data"
        # The agents' private keys and sessions are not needed to look, so stay behind.
        shutil.copytree(source, copy, ignore=shutil.ignore_patterns("client", "operator.token"))
        network = Network(use(copy, demo=False, view=True))
        network.start_hub()
        try:
            address = f"http://127.0.0.1:{network.settings.port}/#/task"
            announce(address, "Vouch: read-only view of a COPY of your run", open_browser)
            watch(network, {})
        except KeyboardInterrupt:
            pass
        finally:
            network.stop_hub()
