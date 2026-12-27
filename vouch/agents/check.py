"""Is the key there, and does one tiny call work?

python -m vouch.agents.check          reads .env and calls nothing
python -m vouch.agents.check --call   makes one tiny live call
"""

import argparse
import os
import sys

from vouch.hub.config import ROOT, load_env_file


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m vouch.agents.check")
    parser.add_argument("--call", action="store_true")
    args = parser.parse_args()
    load_env_file(ROOT / ".env")

    from vouch.agents.gemini import DEFAULT_MODEL, Gemini

    present = bool(os.environ.get("GEMINI_API_KEY"))
    print(f"GEMINI_API_KEY: {'present (not shown)' if present else 'MISSING'}")
    print(f"Model: {os.environ.get('GEMINI_MODEL') or DEFAULT_MODEL}")
    if not present:
        sys.exit("Add GEMINI_API_KEY=... to .env")
    if not args.call:
        return

    from vouch.agents.brain import AiUnavailable

    schema = {"type": "object", "properties": {"ok": {"type": "boolean"}}, "required": ["ok"]}
    try:
        answer = Gemini.from_environment().ask_json(
            "Answer only with JSON.", "Set ok to true.", schema
        )
    except AiUnavailable as error:
        sys.exit(f"Live call failed: {error}")
    print(f"Live call worked. Answer: {answer}")


if __name__ == "__main__":
    main()
