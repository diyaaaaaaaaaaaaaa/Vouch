"""The only place the task-neutral core is handed task-specific code."""

from vouch.incidents.checks import check_output
from vouch.incidents.contracts import SKILL_RULES, TASK_TYPE

TASK_TYPES = {
    TASK_TYPE: {
        "check": check_output,
        "skills": SKILL_RULES,
        "case_input": "incident_id",  # which input names the problem being solved
    },
}
