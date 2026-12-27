"""The rules for each skill, and builders for the three contracts."""

from typing import Any

from vouch.core.contracts import SkillRules, TaskContract
from vouch.incidents.catalog import agent_view, load_incident
from vouch.incidents.limits import MAX_EVIDENCE_ITEMS, MAX_TIMELINE_ITEMS, MIN_QUOTE_LENGTH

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
        required_output_fields=("verdict",),
        optional_output_fields=("fix",),  # a "disagree" has none
        allowed_actions=("read_incident", "submit_output"),
        checks=("verdict", "fix"),
    ),
}

GOALS = {
    "log-triage": (
        "Build a timeline of the incident from the logs, in time order, including the "
        f"deployment and the first error. At most {MAX_TIMELINE_ITEMS} items. Each item is "
        f"a line_id and an exact quote of {MIN_QUOTE_LENGTH} characters or more."
    ),
    "root-cause": (
        "Name the one setting that caused the incident, with evidence. At most "
        f"{MAX_EVIDENCE_ITEMS} items, each a line_id and an exact quote of "
        f"{MIN_QUOTE_LENGTH} characters or more."
    ),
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


def build_contract(
    skill: str, case_id: str, outputs: dict[str, dict[str, Any]], **ids: Any
) -> TaskContract:
    """outputs holds earlier signed work by skill. The hub supplies it, never an agent."""
    if skill == "log-triage":
        return build_triage_contract(case_id, **ids)
    if skill == "root-cause":
        return build_root_cause_contract(case_id, outputs["log-triage"]["timeline"], **ids)
    found = outputs["root-cause"]
    return build_fix_contract(case_id, found["cause_setting"], found["evidence"], **ids)
