"""The rules for each skill, and builders for the three contracts."""

from typing import Any

from vouch.core.contracts import SkillRules, TaskContract
from vouch.incidents.catalog import agent_view, load_incident

TASK_TYPE = "incident_investigation"

SKILL_RULES: dict[str, SkillRules] = {
    "log-triage": SkillRules(
        inputs=("incident_id", "report", "logs", "deployment_changes"),
        required_output_fields=("timeline",),
        allowed_actions=("read_incident", "submit_output"),
        checks=("timeline",),
    ),
    "root-cause": SkillRules(
        # No free-text input from the lead: its opinion cannot reach this agent.
        inputs=("incident_id", "logs", "deployment_changes", "timeline"),
        required_output_fields=("cause_setting", "evidence"),
        allowed_actions=("read_incident", "submit_output"),
        checks=("evidence", "cause"),
    ),
    "fix-verification": SkillRules(
        inputs=(
            "incident_id",
            "logs",
            "deployment_changes",
            "allowed_settings",
            "claimed_cause",
            "claimed_evidence",
        ),
        required_output_fields=("verdict",),  # a "disagree" needs no fix
        allowed_actions=("read_incident", "submit_output"),
        checks=("verdict", "fix"),
    ),
}

GOALS = {
    "log-triage": "Build a timeline of the incident from the logs.",
    "root-cause": "Name the one setting that caused the incident, with evidence.",
    "fix-verification": "Try to disprove the claimed cause, then propose a safe fix.",
}


def _build(
    skill: str,
    case_id: str,
    extra_inputs: dict[str, Any],
    contract_id: str,
    task_id: str,
    issued_by: str,
    deadline: int,
) -> TaskContract:
    rules = SKILL_RULES[skill]
    available = {"incident_id": case_id, **agent_view(load_incident(case_id)), **extra_inputs}
    return TaskContract(
        contract_id=contract_id,
        task_id=task_id,
        task_type=TASK_TYPE,
        issued_by=issued_by,
        goal=GOALS[skill],
        skill=skill,
        inputs={name: available[name] for name in rules.inputs},
        required_output_fields=list(rules.required_output_fields),
        allowed_actions=list(rules.allowed_actions),
        deadline=deadline,
        checks=list(rules.checks),
    )


def build_triage_contract(
    case_id: str, *, contract_id: str, task_id: str, issued_by: str, deadline: int
) -> TaskContract:
    return _build("log-triage", case_id, {}, contract_id, task_id, issued_by, deadline)


def build_root_cause_contract(
    case_id: str,
    timeline: list[dict[str, str]],
    *,
    contract_id: str,
    task_id: str,
    issued_by: str,
    deadline: int,
) -> TaskContract:
    extra = {"timeline": timeline}
    return _build("root-cause", case_id, extra, contract_id, task_id, issued_by, deadline)


def build_fix_contract(
    case_id: str,
    claimed_cause: str,
    claimed_evidence: list[dict[str, str]],
    *,
    contract_id: str,
    task_id: str,
    issued_by: str,
    deadline: int,
) -> TaskContract:
    extra = {"claimed_cause": claimed_cause, "claimed_evidence": claimed_evidence}
    return _build("fix-verification", case_id, extra, contract_id, task_id, issued_by, deadline)
