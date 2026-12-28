"""The one function that runs an attack, for the command line and later the dashboard."""

import json
import os
from pathlib import Path

from vouch.attacks import bad_work, fake_reviews, impersonation, vouching
from vouch.attacks.report import render_text
from vouch.attacks.world import ROOT, World

ATTACKS = {
    "impersonation": impersonation,
    "fake-reviews": fake_reviews,
    "bad-work": bad_work,
}
LEVELS = ("basic", "hard", "gap")
# A demonstration run the same way, but not an attack and not part of "all".
BONUS = {"vouching": vouching}
BONUS_LEVELS = ("good", "bad")
REPORT_DIR = Path(os.environ.get("VOUCH_REPORT_DIR") or ROOT / "attack_reports")


def run_attack(attack: str, level: str) -> dict:
    """Run one attack or bonus demo on a fresh network and return its report."""
    if attack in ATTACKS and level in LEVELS:
        module = ATTACKS[attack]
    elif attack in BONUS and level in BONUS_LEVELS:
        module = BONUS[attack]
    else:
        raise ValueError(f"unknown attack or level: {attack} {level}")
    with World() as world:
        return getattr(module, level)(world)


def save_report(report: dict, folder: Path = REPORT_DIR) -> Path:
    """Writes <attack>-<level>.json and .txt; returns the text file."""
    folder.mkdir(parents=True, exist_ok=True)
    stem = f"{report['attack']}-{report['level']}"
    (folder / f"{stem}.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    text_file = folder / f"{stem}.txt"
    text_file.write_text(render_text(report), encoding="utf-8")
    return text_file


def _points(records: dict) -> str:
    return "; ".join(
        f"{name} {r['before']['overall']:.1f} → {r['after']['overall']:.1f}"
        for name, r in records.items()
        if r["before"] != r["after"]
    ) or "no change"


def summary_table(reports: list[dict]) -> str:
    header = f"{'attack':<14}{'level':<7}{'result':<23}{'score changes'}"
    rows = [
        f"{r['attack']:<14}{r['level']:<7}{r['result']:<23}"
        f"{_points({**r['attackers'], **r['honest']})}"
        for r in reports
    ]
    return "\n".join([header, "-" * len(header), *rows]) + "\n"
