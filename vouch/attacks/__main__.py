"""python -m vouch.attacks <attack> --level <basic|hard|gap>   or   python -m vouch.attacks all"""

import argparse
import sys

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


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m vouch.attacks")
    parser.add_argument("attack", choices=[*ATTACKS, "all", *BONUS])
    parser.add_argument("--level", choices=[*LEVELS, *BONUS_LEVELS],
                        help="needed unless running all; vouching takes good or bad")
    args = parser.parse_args()
    # Arrows and quotes would otherwise crash a redirected Windows console.
    sys.stdout.reconfigure(encoding="utf-8")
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
