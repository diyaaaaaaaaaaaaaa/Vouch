"""The only place the rest of Vouch is handed task-specific code."""

from typing import Any

from vouch.incidents.catalog import CASE_IDS
from vouch.incidents.checks import check_output
from vouch.incidents.contracts import SKILL_RULES, TASK_TYPE, build_contract
from vouch.incidents.probation import DECOY_CASE, PROBATION_CASES, probation_outputs
from vouch.incidents.story import story


def _is_objection(output: dict[str, Any]) -> bool:
    return output.get("verdict") == "disagree"


TASK_TYPES = {
    TASK_TYPE: {
        "check": check_output,
        "skills": SKILL_RULES,
        "case_input": "incident_id",  # which input names the problem being solved
        "skill_order": ("log-triage", "root-cause", "fix-verification"),  # lead, worker, verifier
        "build_contract": build_contract,
        "is_objection": _is_objection,
        "cases": CASE_IDS,
        "main_case": "checkout",
        "probation_cases": PROBATION_CASES,
        "decoy_case": DECOY_CASE,
        "probation_outputs": probation_outputs,
        "story": story,
        "noun": "incident",  # what one task is called in sentences for people
        "roles": {"log-triage": "lead", "root-cause": "cause finder",
                  "fix-verification": "verifier"},
    },
}
