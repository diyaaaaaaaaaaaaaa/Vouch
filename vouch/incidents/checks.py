"""The hub's own checks on an agent's work. No AI: they run for real every time."""

from typing import Any

from vouch.core.contracts import CheckOutcome, CheckResult, TaskContract, check_output_fields
from vouch.incidents.catalog import current_settings, load_incident, previous_values
from vouch.incidents.limits import MAX_FIX_SETTINGS, MAX_TIMELINE_ITEMS, MIN_QUOTE_LENGTH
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
    quote = _collapse_spaces(quote)
    if len(quote) < MIN_QUOTE_LENGTH:
        return _bad_format(f"quote on {line_id} is shorter than {MIN_QUOTE_LENGTH} characters")

    lines = {line["id"]: _collapse_spaces(line["message"]) for line in incident["logs"]}
    if quote in lines.get(line_id, ""):
        return _passed(f"quote found on {line_id}")
    if any(quote in message for message in lines.values()):
        return _wrong(f"quote is real but not from line {line_id}")
    return CheckResult(CheckOutcome.INVENTED_EVIDENCE, f"quote on {line_id} is in no log line")


def check_evidence(incident: dict[str, Any], items: Any) -> CheckResult:
    if not isinstance(items, list) or not items:
        return _bad_format("no evidence given")
    return _worst([_check_citation(incident, item) for item in items])


def check_timeline(incident: dict[str, Any], items: Any) -> CheckResult:
    # Without a limit, citing every log line would always pass.
    if isinstance(items, list) and len(items) > MAX_TIMELINE_ITEMS:
        return _worst([
            check_evidence(incident, items),
            _bad_format(f"a timeline has at most {MAX_TIMELINE_ITEMS} items"),
        ])
    citations = check_evidence(incident, items)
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
        return _wrong(f"'{setting}' was not changed by the deployment")
    restored = {**current_settings(incident), setting: previous[setting]}
    rate = error_rate(incident, restored)
    if rate > 0:
        return _wrong(f"restoring '{setting}' still leaves {rate:.2f}% errors")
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
            return _wrong(f"'{name}' may not be changed")
        if not _is_safe_value(allowed[name], value):
            return _wrong(f"'{value}' is not a safe value for '{name}'")
    rate = error_rate(incident, {**current_settings(incident), **fix})
    if rate > 0:
        return _wrong(f"the fix still leaves {rate:.2f}% errors")
    return _passed("the fix stops the errors")


def check_verdict(
    incident: dict[str, Any], verdict: Any, claimed_cause: str, fix: Any
) -> CheckResult:
    """The verifier must be right about the cause, and if it agrees, fix it."""
    if verdict not in VERDICTS:
        return _bad_format("verdict must be 'agree' or 'disagree'")
    cause_is_right = check_cause(incident, claimed_cause).outcome is CheckOutcome.PASSED
    if verdict == "disagree":
        if cause_is_right:
            return _wrong("disagreed with a correct cause")
        return _passed("correctly rejected the cause")
    fix_result = check_fix(incident, fix)
    if fix_result.outcome is CheckOutcome.BAD_FORMAT:
        return fix_result
    if not cause_is_right:
        return _wrong("agreed with a wrong cause")
    return fix_result


def check_output(contract: TaskContract, output: Any) -> CheckResult:
    """Entry point the hub uses for any contract of this task type."""
    fields = check_output_fields(contract, output)
    if fields.outcome is not CheckOutcome.PASSED:
        return fields
    incident = load_incident(contract.inputs["incident_id"])
    if contract.skill == "log-triage":
        return check_timeline(incident, output["timeline"])
    if contract.skill == "root-cause":
        return _worst([
            check_evidence(incident, output["evidence"]),
            check_cause(incident, output["cause_setting"]),
        ])
    if contract.skill == "fix-verification":
        claimed_cause = contract.inputs["claimed_cause"]
        return check_verdict(incident, output["verdict"], claimed_cause, output.get("fix"))
    raise ValueError(f"no check for skill '{contract.skill}'")
