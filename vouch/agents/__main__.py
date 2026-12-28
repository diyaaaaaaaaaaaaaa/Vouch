"""One AI agent as its own program: python -m vouch.agents <name> --mode live|replay"""

import argparse
import os
import sys
from pathlib import Path

import httpx

from vouch.agents.brain import (
    AiDailyLimit,
    AiLimit,
    AiUnavailable,
    LiveBrain,
    Memory,
    ReplayBrain,
)
from vouch.agents.loop import LIMIT_WAITS, Agent, run_forever
from vouch.client.agent_client import HubRefused
from vouch.client.local import client_folder, wait_for_agent_client
from vouch.hub.config import ROOT, load_settings

EXIT_AI_LIMIT = 3
EXIT_AI_UNAVAILABLE = 4
EXIT_AI_DAILY_LIMIT = 5
EXIT_REFUSED = 6  # such as a revoked key


def exit_code(error: AiUnavailable) -> int:
    if isinstance(error, AiDailyLimit):
        return EXIT_AI_DAILY_LIMIT
    return EXIT_AI_LIMIT if isinstance(error, AiLimit) else EXIT_AI_UNAVAILABLE


def replay_folder() -> Path:
    return Path(os.environ.get("VOUCH_REPLAY_DIR") or ROOT / "replay")


def limit_waits() -> tuple[float, ...]:
    """Seconds to wait after each limit reply, such as "20,40,60"."""
    text = os.environ.get("VOUCH_LIMIT_WAITS")
    return tuple(float(part) for part in text.split(",")) if text else LIMIT_WAITS


def live_ai():
    """The real Gemini, with the key from .env."""
    load_settings()  # reads .env
    from vouch.agents.gemini import Gemini  # replay needs no AI library or key

    return Gemini.from_environment()


def build_brain(mode: str, record: bool, memory: Memory):
    if mode == "replay":
        pause = float(os.environ.get("VOUCH_REPLAY_PAUSE") or 0)
        return ReplayBrain(replay_folder(), memory, pause)
    from vouch.agents.gemini import Gemini  # replay needs no AI library or key

    return LiveBrain(Gemini.from_environment(), memory, replay_folder() if record else None)


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m vouch.agents")
    parser.add_argument("name")
    parser.add_argument("--mode", choices=("live", "replay"), required=True)
    parser.add_argument("--record", action="store_true", help="save live answers for replay")
    args = parser.parse_args()

    settings = load_settings()
    http = httpx.Client(base_url=f"http://{settings.host}:{settings.port}", timeout=20)
    memory = Memory(client_folder(settings.data_dir) / f"{args.name}.asked.json")
    try:
        brain = build_brain(args.mode, args.record, memory)
        client = wait_for_agent_client(settings.data_dir, http, args.name)
        run_forever(Agent(args.name, client, brain, limit_waits=limit_waits()))
    except AiUnavailable as error:
        daily = "the daily free limit is used up: " if isinstance(error, AiDailyLimit) else ""
        print(f"{args.name}: stopping: {daily}{error}", flush=True)
        sys.exit(exit_code(error))
    except HubRefused as refused:
        print(f"{args.name}: the hub will not let it in: {refused.reason}", flush=True)
        sys.exit(EXIT_REFUSED)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
