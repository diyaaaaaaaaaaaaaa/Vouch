"""python -m vouch.attacks <attack> --level <basic|hard|gap>   or   python -m vouch.attacks all

python -m vouch.attacks dishonest-ai --mode <live|replay> [--record] [--attempt 1|2]
"""

import argparse
import sys

from vouch.agents.brain import AiUnavailable
from vouch.attacks import dishonest_ai
from vouch.attacks.report import render_text
from vouch.attacks.runner import (
    ATTACKS,
    BONUS,
    BONUS_LEVELS,
    LEVELS,
    REPORT_DIR,
    run_attack,
    save_report,
    summary_table,
)


def _dishonest(mode: str, record: bool, attempt: int) -> None:
    try:
        report = dishonest_ai.run(mode, record, attempt=attempt)
    except AiUnavailable as error:
        sys.exit(f"Stopped with no result: {error}")
    save_report(report)
    print(render_text(report))
    print(f"Saved to {REPORT_DIR}")


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m vouch.attacks")
    parser.add_argument("attack", choices=[*ATTACKS, "all", *BONUS, "dishonest-ai"])
    parser.add_argument("--level", choices=[*LEVELS, *BONUS_LEVELS],
                        help="needed unless running all; vouching takes good or bad")
    parser.add_argument("--mode", choices=("live", "replay"), help="dishonest-ai only")
    parser.add_argument("--record", action="store_true", help="save live answers for replay")
    parser.add_argument("--attempt", type=int, choices=(1, 2),
                        help="dishonest-ai only; 2 unless given")
    args = parser.parse_args()
    # Arrows and quotes would otherwise crash a redirected Windows console.
    sys.stdout.reconfigure(encoding="utf-8")
    if args.attack == "dishonest-ai":
        # A live run is always recorded, so there is no unseen attempt.
        if not args.mode or args.level or args.record != (args.mode == "live"):
            parser.error("dishonest-ai takes --mode replay, or --mode live --record")
        _dishonest(args.mode, args.record, args.attempt or 2)
        return
    if args.mode or args.record or args.attempt:
        parser.error("--mode, --record and --attempt are for dishonest-ai only")
    if args.attack != "all" and not args.level:
        parser.error("choose --level basic, hard or gap (vouching: good or bad)")
    if args.level and args.level not in (BONUS_LEVELS if args.attack in BONUS else LEVELS):
        parser.error(f"{args.attack} has no level '{args.level}'")

    if args.attack == "all":
        chosen = [(attack, level) for attack in ATTACKS for level in LEVELS]
    else:
        chosen = [(args.attack, args.level)]
    reports = []
    for attack, level in chosen:
        report = run_attack(attack, level)
        save_report(report)
        print(render_text(report), flush=True)
        reports.append(report)
    if args.attack == "all":
        table = summary_table(reports)
        (REPORT_DIR / "summary.txt").write_text(table, encoding="utf-8")
        print(table)
    print(f"Saved to {REPORT_DIR}")


if __name__ == "__main__":
    main()
