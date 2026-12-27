"""Inputs for hub-issued probation tasks, worked out by the simulation.

Nothing here reads answers.json: the cause is whichever change passes the hub's check.
"""

from typing import Any

from vouch.core.contracts import CheckOutcome
from vouch.incidents.catalog import load_incident, previous_values
from vouch.incidents.checks import check_cause

PROBATION_CASES = ("slow_api", "rate_limit", "queue_workers")
DECOY_CASE = "rate_limit"  # the verifier is handed a wrong cause here on purpose


def reference_timeline(incident: dict[str, Any]) -> list[dict[str, str]]:
    """The deployment and the first error."""
    logs = incident["logs"]
    deploy = next(line for line in logs if line["event"] == "deploy")
    error = next(line for line in logs if line["level"] == "ERROR")
    return [{"line_id": line["id"], "quote": line["message"]} for line in (deploy, error)]


def _changes_by_result(incident: dict[str, Any], passes: bool) -> str:
    return next(
        name for name in previous_values(incident)
        if (check_cause(incident, name).outcome is CheckOutcome.PASSED) is passes
    )


def probation_outputs(case_id: str, wrong_cause: bool) -> dict[str, dict[str, Any]]:
    """Stands in for the earlier agents' work, keyed by the skill that would do it."""
    incident = load_incident(case_id)
    timeline = reference_timeline(incident)
    cause = _changes_by_result(incident, passes=not wrong_cause)
    return {
        "log-triage": {"timeline": timeline},
        "root-cause": {"cause_setting": cause, "evidence": timeline[-1:]},
    }
