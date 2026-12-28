"""What a person is shown about an incident: the problem and what the simulation measured."""

from typing import Any

from vouch.incidents.catalog import current_settings, load_incident, previous_values
from vouch.incidents.simulation import error_rate


def story(case_id: str, claims: list[dict], fix_output: dict | None) -> dict[str, Any]:
    """claims are judged root cause answers; fix_output is the accepted verifier answer."""
    incident = load_incident(case_id)
    broken = current_settings(incident)
    previous = previous_values(incident)
    fix = (fix_output or {}).get("fix")
    causes = [claim.get("cause_setting") for claim in claims]
    return {
        "title": incident["title"],
        "report": incident["report"],
        "logs": incident["logs"],
        "changes": incident["deployment_changes"],
        "error_before": error_rate(incident, broken),
        # What errors would be if only the blamed setting were put back.
        "restoring": {
            cause: error_rate(incident, broken | {cause: previous[cause]})
            for cause in causes if isinstance(cause, str) and cause in previous
        },
        "fix": fix,
        "error_after": error_rate(incident, broken | fix) if fix else None,
    }
