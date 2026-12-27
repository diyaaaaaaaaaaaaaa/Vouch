"""Loads incidents and decides what agents are allowed to see."""

import json
from pathlib import Path
from typing import Any

DATA_DIR = Path(__file__).parent / "data"
CASE_IDS = ("checkout", "slow_api", "rate_limit", "queue_workers")

# Everything else, such as the load model, stays with the hub.
AGENT_VISIBLE = ("case_id", "title", "report", "logs", "deployment_changes", "allowed_settings")


def load_incident(case_id: str) -> dict[str, Any]:
    # Checking the list first means a case ID can never be used as a file path.
    if case_id not in CASE_IDS:
        raise ValueError(f"unknown incident '{case_id}'")
    return json.loads((DATA_DIR / f"{case_id}.json").read_text(encoding="utf-8"))


def agent_view(incident: dict[str, Any]) -> dict[str, Any]:
    return {key: incident[key] for key in AGENT_VISIBLE}


def current_settings(incident: dict[str, Any]) -> dict[str, Any]:
    return {change["setting"]: change["current"] for change in incident["deployment_changes"]}


def previous_values(incident: dict[str, Any]) -> dict[str, Any]:
    return {change["setting"]: change["previous"] for change in incident["deployment_changes"]}
