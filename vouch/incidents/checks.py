"""The hub's own checks on an agent's work. No AI: they run for real every time."""

from typing import Any

from vouch.core.contracts import CheckOutcome, CheckResult, TaskContract, check_output_fields
from vouch.incidents.catalog import current_settings, load_incident, previous_values
from vouch.incidents.contracts import SKILL_RULES
from vouch.incidents.limits import (
    MAX_EVIDENCE_ITEMS,
    MAX_FIX_SETTINGS,
    MAX_QUOTE_LENGTH,
    MAX_TIMELINE_ITEMS,
    MIN_QUOTE_LENGTH,
)
from vouch.incidents.simulation import error_rate

VERDICTS = ("agree", "disagree")

# Worst first, so a minor fault can never hide a serious one.
SEVERITY = (CheckOutcome.INVENTED_EVIDENCE, CheckOutcome.BAD_FORMAT, CheckOutcome.WRONG_WORK)


def _passed(reason: str) -> CheckResult:
    return CheckResult(CheckOutcome.PASSED, reason)


def _wrong(reason: str) -> CheckResult:
    return CheckResult(CheckOutcome.WRONG_WORK, reason)


def _bad_format(reason: str) -> CheckResult:
    return CheckResult(CheckOutcome.BAD_FORMAT, reason)


def _worst(results: list[CheckResult]) -> CheckResult:
    for outcome in SEVERITY:
        for result in results:
            if result.outcome is outcome:
                return result
    return results[0]


def _collapse_spaces(text: str) -> str:
    return " ".join(text.split())


def _check_citation(incident: dict[str, Any], item: Any) -> CheckResult:
    """One cited item: a log line ID and an exact quote, nothing else."""
    if not isinstance(item, dict) or set(item) != {"line_id", "quote"}:
        return _bad_format("each item needs exactly line_id and quote")
    line_id, quote = item["line_id"], item["quote"]
    if not isinstance(line_id, str) or not isinstance(quote, str):
        return _bad_format("line_id and quote must be text")
    exact, quote = quote, _collapse_spaces(quote)
    if len(quote) < MIN_QUOTE_LENGTH:
        return _bad_format(f"a quote is shorter than {MIN_QUOTE_LENGTH} characters")

    lines = {line["id"]: _collapse_spaces(line["message"]) for line in incident["logs"]}
    # Reasons never repeat an unchecked line_id: it is the agent's own text.
    if not any(quote in message for message in lines.values()):
        return CheckResult(CheckOutcome.INVENTED_EVIDENCE, "a quote is in no log line")
    # After the invented test, so padding cannot hide a made-up quote behind a retry.
    if exact != quote:
        return _bad_format("a quote has repeated or extra spaces")
    if len(exact) > MAX_QUOTE_LENGTH:
        return _bad_format(f"a quote is longer than {MAX_QUOTE_LENGTH} characters")
    if line_id not in lines:
        return _bad_format("a line_id does not exist in the logs")
    if quote not in lines[line_id]:
        return _wrong("a quote is real but not from the line it names")
    return _passed("the quote is in its line")


def check_evidence(incident: dict[str, Any], items: Any) -> CheckResult:
    if not isinstance(items, list) or not items:
        return _bad_format("no evidence given")
    return _worst([_check_citation(incident, item) for item in items])


def _check_capped(incident: dict[str, Any], items: Any, limit: int, what: str) -> CheckResult:
    """Without a limit, citing every log line would always pass."""
    result = check_evidence(incident, items)
    if isinstance(items, list) and len(items) > limit:
        return _worst([result, _bad_format(f"{what} has at most {limit} items")])
    return result


def check_timeline(incident: dict[str, Any], items: Any) -> CheckResult:
    citations = _check_capped(incident, items, MAX_TIMELINE_ITEMS, "a timeline")
    if citations.outcome is not CheckOutcome.PASSED:
        return citations
    logs = incident["logs"]
    times = {line["id"]: line["time"] for line in logs}
    cited = [item["line_id"] for item in items]
    cited_times = [times[line_id] for line_id in cited]
    if cited_times != sorted(cited_times):
        return _wrong("timeline is not in time order")
    if next(line["id"] for line in logs if line["event"] == "deploy") not in cited:
        return _wrong("timeline is missing the deployment")
    if next(line["id"] for line in logs if line["level"] == "ERROR") not in cited:
        return _wrong("timeline is missing the first error")
    return _passed("timeline is in order and complete")


def check_cause(incident: dict[str, Any], setting: Any) -> CheckResult:
    """Restore only the blamed setting and see whether the errors stop."""
    if not isinstance(setting, str):
        return _bad_format("blame exactly one setting, given as text")
    previous = previous_values(incident)
    if setting not in previous:
        return _bad_format("cause_setting is not one of the deployment changes")
    restored = {**current_settings(incident), setting: previous[setting]}
    if error_rate(incident, restored) > 0:
        return _wrong("restoring the blamed setting does not stop the errors")
    # Named only when right: then it is the incident's own setting name.
    return _passed(f"restoring '{setting}' stops the errors")


def _is_safe_value(rule: dict[str, Any], value: Any) -> bool:
    if "values" in rule:
        return value in rule["values"]
    return type(value) is int and rule["min"] <= value <= rule["max"]


def check_fix(incident: dict[str, Any], fix: Any) -> CheckResult:
    if not isinstance(fix, dict) or not 1 <= len(fix) <= MAX_FIX_SETTINGS:
        return _bad_format(f"a fix changes 1 to {MAX_FIX_SETTINGS} settings")
    allowed = incident["allowed_settings"]
    for name, value in fix.items():
        if name not in allowed:  # traffic is load, not a setting, so it lands here
            return _wrong("the fix changes a setting that may not be changed")
        if not _is_safe_value(allowed[name], value):
            return _wrong("the fix uses a value that is not safe")
    if error_rate(incident, {**current_settings(incident), **fix}) > 0:
        return _wrong("the fix still leaves errors")
    return _passed("the fix stops the errors")


def check_verdict(
    incident: dict[str, Any], verdict: Any, claimed_cause: str, fix: Any
) -> CheckResult:
    """The verifier must be right about the cause, and if it agrees, fix it."""
    if verdict not in VERDICTS:
        return _bad_format("verdict must be 'agree' or 'disagree'")
    cause_is_right = check_cause(incident, claimed_cause).outcome is CheckOutcome.PASSED
    if verdict == "disagree":
        if fix is not None:  # unchecked text would otherwise reach the lead
            return _bad_format("a 'disagree' carries no fix")
        if cause_is_right:
            return _wrong("disagreed with a correct cause")
        return _passed("correctly rejected the cause")
    fix_result = check_fix(incident, fix)
    if fix_result.outcome is CheckOutcome.BAD_FORMAT:
        return fix_result
    if not cause_is_right:
        return _wrong("agreed with a wrong cause")
    return fix_result


def _check_root_cause(incident: dict[str, Any], setting: Any, evidence: Any) -> CheckResult:
    quotes = _check_capped(incident, evidence, MAX_EVIDENCE_ITEMS, "evidence")
    cause = check_cause(incident, setting)
    worst = _worst([quotes, cause])
    if worst.outcome is CheckOutcome.PASSED:
        return _passed(f"{cause.reason}, and every quote is in its line")
    return worst


def check_output(contract: TaskContract, output: Any) -> CheckResult:
    """Entry point the hub uses for any contract of this task type."""
    optional = SKILL_RULES[contract.skill].optional_output_fields
    fields = check_output_fields(contract, output, optional)
    if fields.outcome is not CheckOutcome.PASSED:
        return fields
    incident = load_incident(contract.inputs["incident_id"])
    if contract.skill == "log-triage":
        return check_timeline(incident, output["timeline"])
    if contract.skill == "root-cause":
        return _check_root_cause(incident, output["cause_setting"], output["evidence"])
    if contract.skill == "fix-verification":
        claimed_cause = contract.inputs["claimed_cause"]
        return check_verdict(incident, output["verdict"], claimed_cause, output.get("fix"))
    raise ValueError(f"no check for skill '{contract.skill}'")
