"""What a worker is asked to do, and the verdict on what it returns."""

from dataclasses import asdict, dataclass
from enum import Enum
from typing import Any

from vouch.core.identity.canonical import canonical_json
from vouch.core.result import Result

MIN_DEADLINE_MS = 60_000


class CheckOutcome(str, Enum):
    PASSED = "passed"
    WRONG_WORK = "wrong_work"
    INVENTED_EVIDENCE = "invented_evidence"
    BAD_FORMAT = "bad_format"


@dataclass(frozen=True)
class CheckResult:
    outcome: CheckOutcome
    reason: str


@dataclass(frozen=True)
class SkillRules:
    """Set by the task type, never by the hirer."""

    inputs: tuple[str, ...]
    required_output_fields: tuple[str, ...]
    allowed_actions: tuple[str, ...]
    checks: tuple[str, ...]
    optional_output_fields: tuple[str, ...] = ()


@dataclass(frozen=True)
class TaskContract:
    contract_id: str
    task_id: str
    task_type: str
    issued_by: str
    goal: str
    skill: str
    inputs: dict[str, Any]
    required_output_fields: list[str]
    allowed_actions: list[str]
    deadline: int  # milliseconds since 1970
    checks: list[str]


def validate_contract(
    contract: TaskContract, skill_rules: dict[str, SkillRules], now_ms: int
) -> Result:
    """Refuse any contract a hirer could use to make a worker fail unfairly."""
    # Contracts arrive from other agents, so nothing about their types is assumed.
    if not _has_right_types(contract):
        return Result(False, "a contract field is empty or has the wrong type")
    try:
        canonical_json(asdict(contract))
    except ValueError as error:
        return Result(False, f"contract cannot be signed: {error}")
    rules = skill_rules.get(contract.skill)
    if rules is None:
        return Result(False, f"unknown skill '{contract.skill}'")
    if set(contract.inputs) != set(rules.inputs):
        wrong = sorted(set(contract.inputs) ^ set(rules.inputs))
        return Result(False, f"unknown or missing inputs: {wrong}")
    if contract.required_output_fields != list(rules.required_output_fields):
        return Result(False, "required output fields do not match the task type")
    if contract.allowed_actions != list(rules.allowed_actions):
        return Result(False, "allowed actions do not match the task type")
    if contract.checks != list(rules.checks):
        return Result(False, "checks do not match the task type")
    if contract.deadline - now_ms < MIN_DEADLINE_MS:
        return Result(False, "deadline is less than 60 seconds away")
    return Result(True)


def _has_right_types(contract: TaskContract) -> bool:
    texts = (
        contract.contract_id, contract.task_id, contract.task_type,
        contract.issued_by, contract.goal, contract.skill,
    )
    lists = (contract.required_output_fields, contract.allowed_actions, contract.checks)
    return (
        all(isinstance(text, str) and text for text in texts)
        and all(isinstance(items, list) for items in lists)
        and isinstance(contract.inputs, dict)
        and type(contract.deadline) is int
    )


def check_output_fields(
    contract: TaskContract, output: Any, optional: tuple[str, ...] = ()
) -> CheckResult:
    """Unlisted fields are refused: they would carry an agent's own text to other agents."""
    if not isinstance(output, dict):
        return CheckResult(CheckOutcome.BAD_FORMAT, "output is not an object")
    missing = [name for name in contract.required_output_fields if name not in output]
    if missing:
        return CheckResult(CheckOutcome.BAD_FORMAT, f"output is missing {missing}")
    if set(output) - set(contract.required_output_fields) - set(optional):
        return CheckResult(CheckOutcome.BAD_FORMAT, "output has fields the task does not list")
    return CheckResult(CheckOutcome.PASSED, "only the listed fields are present")
