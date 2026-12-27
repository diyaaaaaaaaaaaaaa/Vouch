"""What each order asks for: build the question, check the answer, shape the output."""

from collections.abc import Callable

from vouch.agents import prompts, schemas, selfcheck

# Asks the AI. Given a problem check, asks once more if the first answer fails it.
Think = Callable[[str, str, dict, Callable[[dict], str]], dict]


def _picked(item: object, fields: tuple[str, ...]) -> object:
    """Only the fields the task lists: anything else would be refused."""
    if not isinstance(item, dict):
        return item
    return {name: item[name] for name in fields if name in item}


def _citations(items: object) -> object:
    if not isinstance(items, list):
        return items
    return [_picked(item, ("line_id", "quote")) for item in items]


def _fix_value(rule: dict, value: object) -> object:
    """The schema asks for text; number settings must go back to numbers."""
    text = str(value).strip()
    if "min" in rule and text.lstrip("-").isdigit():
        return int(text)
    return text


def _verifier_output(answer: dict, allowed: dict) -> dict:
    output = _picked(answer, ("verdict",))
    if output.get("verdict") == "agree":
        changes = answer.get("fix") if isinstance(answer.get("fix"), list) else []
        output["fix"] = {
            c["setting"]: _fix_value(allowed.get(c["setting"], {}), c.get("value"))
            for c in changes if isinstance(c, dict) and isinstance(c.get("setting"), str)
        }
    return output


def work(think: Think, body: dict, previous: dict | None) -> dict:
    """One job: returns the output to submit."""
    skill, contract = body["skill"], body["contract"]
    data, goal = contract["inputs"], contract["goal"]
    logs = data["logs"]
    settings = [change["setting"] for change in data["deployment_changes"]]

    if skill == "log-triage":
        def shape(answer):
            return {"timeline": _citations(answer.get("timeline"))}
        prompt, schema = prompts.triage(goal, data), schemas.triage()
        def problem(answer):
            return selfcheck.timeline(shape(answer), logs)
    elif skill == "root-cause":
        def shape(answer):
            return {**_picked(answer, ("cause_setting",)),
                    "evidence": _citations(answer.get("evidence"))}
        prompt, schema = prompts.root_cause(goal, data), schemas.root_cause(settings)
        if body["revision"]:
            prompt += prompts.revision(previous)
        def problem(answer):
            return selfcheck.root_cause(shape(answer), logs, settings)
    else:
        allowed = data["allowed_settings"]
        def shape(answer):
            return _verifier_output(answer, allowed)
        prompt, schema = prompts.verifier(goal, data), schemas.verifier(list(allowed))
        def problem(answer):
            return selfcheck.verifier(shape(answer))

    kind = f"{skill}-revision" if body["revision"] else skill
    return shape(think(kind, prompt, schema, problem))


def plan(think: Think, skills: list[str], found: dict[str, list[dict]]) -> list[dict]:
    """found holds the discovery results by skill. Returns the choices for the hub."""
    letters: dict[str, str] = {}  # owner IDs differ per computer; recordings must not
    candidates = {}
    for skill in skills:
        candidates[skill] = [
            {
                **{name: c[name] for name in ("name", "score", "skill_score", "pass_rate",
                                              "availability", "current_jobs", "may_choose")},
                "owner": letters.setdefault(c["owner_id"], f"owner-{len(letters) + 1}"),
            }
            for c in found[skill]
        ]
    names = [c["name"] for skill in skills for c in candidates[skill]]
    answer = think(
        f"plan-{'+'.join(skills)}",
        prompts.plan(skills, {"candidates": candidates}),
        schemas.plan(skills, names),
        lambda answer: selfcheck.plan(answer.get("choices"), skills, candidates),
    )
    ids = {(skill, c["name"]): c["agent_id"] for skill in skills for c in found[skill]}
    return [
        {
            "skill": choice.get("skill"),
            "agent_id": ids.get((choice.get("skill"), choice.get("name")), ""),
            "reason": str(choice.get("reason", ""))[:300],
        }
        for choice in answer.get("choices", []) if isinstance(choice, dict)
    ]


def report(think: Think, findings: list[dict], jobs: list[dict]) -> tuple[str, list[dict]]:
    """jobs carry the hired agents' names. Returns the report text and the reviews."""
    hired = [{"agent": job["name"], "skill": job["skill"]} for job in jobs]
    names = [job["name"] for job in jobs]
    answer = think(
        "report",
        prompts.report({"findings": findings, "hired": hired}),
        schemas.report(names),
        lambda answer: selfcheck.report(answer, names),
    )
    by_name = {job["name"]: job for job in jobs}
    reviews = []
    for given in answer.get("reviews", []):
        job = by_name.pop(given.get("agent"), None) if isinstance(given, dict) else None
        if job:
            reviews.append({
                "job_id": job["job_id"], "reviewee_id": job["agent_id"],
                "value": given.get("value"), "reason": str(given.get("reason", ""))[:300],
            })
    return str(answer.get("text", ""))[:4000], reviews
