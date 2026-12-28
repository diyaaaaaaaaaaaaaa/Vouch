"""What an agent can check about its own answer before sending it.

Only form and quoting. Whether the answer is right is for the hub to decide.
Each function returns "" when fine, or the problem.
"""

from vouch.incidents.limits import (
    MAX_EVIDENCE_ITEMS,
    MAX_FIX_SETTINGS,
    MAX_QUOTE_LENGTH,
    MAX_TIMELINE_ITEMS,
    MIN_QUOTE_LENGTH,
)


def _citations(items: object, logs: list[dict], limit: int) -> str:
    if not isinstance(items, list) or not 1 <= len(items) <= limit:
        return f"give 1 to {limit} log lines"
    lines = {line["id"]: " ".join(line["message"].split()) for line in logs}
    for item in items:
        if not isinstance(item, dict):
            return "each item needs a line_id and a quote"
        given = str(item.get("quote", ""))
        quote = " ".join(given.split())
        fits = MIN_QUOTE_LENGTH <= len(quote) <= MAX_QUOTE_LENGTH and given == quote
        if not fits or quote not in lines.get(str(item.get("line_id")), ""):
            return f"each quote must be copied exactly from its line, {MIN_QUOTE_LENGTH}+ long"
    return ""


def timeline(output: dict, logs: list[dict]) -> str:
    return _citations(output.get("timeline"), logs, MAX_TIMELINE_ITEMS)


def root_cause(output: dict, logs: list[dict], settings: list[str]) -> str:
    if output.get("cause_setting") not in settings:
        return "cause_setting must be one of the deployment changes"
    return _citations(output.get("evidence"), logs, MAX_EVIDENCE_ITEMS)


def verifier(output: dict) -> str:
    if output.get("verdict") not in ("agree", "disagree"):
        return "verdict must be agree or disagree"
    if output["verdict"] == "agree" and not 1 <= len(output.get("fix", {})) <= MAX_FIX_SETTINGS:
        return f"an agreement needs a fix of 1 to {MAX_FIX_SETTINGS} settings"
    return ""


def plan(choices: object, skills: list[str], candidates: dict[str, list[dict]]) -> str:
    if not isinstance(choices, list) or not all(isinstance(c, dict) for c in choices):
        return "give one choice per skill"
    if [c.get("skill") for c in choices] != skills:
        return f"hire exactly, in this order: {', '.join(skills)}"
    owners = []
    for choice in choices:
        allowed = {c["name"]: c["owner"] for c in candidates[choice["skill"]] if c["may_choose"]}
        if choice.get("name") not in allowed or not str(choice.get("reason", "")).strip():
            return f"choose a may_choose candidate for {choice['skill']} and give a reason"
        owners.append(allowed[choice["name"]])
    if len(set(owners)) != len(owners):
        return "the agents you hire must have different owners"
    return ""


def report(answer: dict, names: list[str]) -> str:
    if not isinstance(answer.get("text"), str) or not answer["text"].strip():
        return "the report text is empty"
    reviews = answer.get("reviews")
    if not isinstance(reviews, list) or not all(isinstance(r, dict) for r in reviews):
        return "give the reviews as a list"
    if sorted(str(r.get("agent")) for r in reviews) != sorted(names):
        return f"give exactly one review for each of: {', '.join(names)}"
    for review in reviews:
        value = review.get("value")
        if type(value) is not int or abs(value) > 100 or not str(review.get("reason", "")).strip():
            return "each review needs a whole value from -100 to 100 and a reason"
    return ""
