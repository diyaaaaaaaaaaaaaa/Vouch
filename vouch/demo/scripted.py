"""Scripted honest workers. NOT AI.

These are the only programs outside the hub that may use the simulation: they find
a cause by trying each change. They never read answers.json.
"""

from vouch.client.agent_client import AgentClient
from vouch.core.contracts import CheckOutcome
from vouch.incidents.catalog import load_incident, previous_values
from vouch.incidents.checks import check_cause
from vouch.incidents.probation import reference_timeline


def _works(case_id: str, setting: str) -> bool:
    return check_cause(load_incident(case_id), setting).outcome is CheckOutcome.PASSED


def solve(skill: str, inputs: dict) -> dict:
    case_id = inputs["incident_id"]
    incident = load_incident(case_id)
    timeline = reference_timeline(incident)
    if skill == "log-triage":
        return {"timeline": timeline}
    if skill == "root-cause":
        cause = next(name for name in previous_values(incident) if _works(case_id, name))
        return {"cause_setting": cause, "evidence": timeline[-1:]}
    claimed = inputs["claimed_cause"]
    if not _works(case_id, claimed):
        return {"verdict": "disagree"}
    return {"verdict": "agree", "fix": {claimed: previous_values(incident)[claimed]}}


def choose_partners(client: AgentClient, task_id: str, skills: list[str]) -> list[dict]:
    choices, owners = [], set()
    for skill in skills:
        candidates = client.discover(task_id, skill)
        best = next(c for c in candidates if c["owner_id"] not in owners)
        owners.add(best["owner_id"])
        reason = f"highest ranked {skill} agent with a different owner (score {best['score']:.1f})"
        choices.append({"skill": skill, "agent_id": best["agent_id"], "reason": reason})
    return choices


def handle(client: AgentClient, order: dict) -> None:
    body, task_id = order["body"], order["task_id"]
    match order["type"]:
        case "offer":
            if body.get("mode") in (None, "scripted"):
                client.send("accept", {"step_id": body["step_id"]}, task_id)
            else:
                reason = "scripted workers only take scripted tasks"
                client.send("decline", {"step_id": body["step_id"], "reason": reason}, task_id)
        case "work":
            output = solve(body["skill"], body["contract"]["inputs"])
            client.send("submit", {
                "step_id": body["step_id"],
                "permit_id": body["permit"]["permit_id"],
                "output": output,
                "mode": "scripted",
            }, task_id)
        case "plan_needed":
            choices = choose_partners(client, task_id, body["skills"])
            client.send("plan", {"task_id": task_id, "choices": choices}, task_id)
        case "report_needed":
            cause = next(
                f["output"]["cause_setting"] for f in body["findings"] if f["skill"] == "root-cause"
            )
            text = f"[Scripted, not AI] The cause was '{cause}'. A safe fix was verified."
            body = {"task_id": task_id, "text": text, "mode": "scripted"}
            client.send("report", body, task_id)


def work_once(client: AgentClient) -> int:
    """Handle everything waiting now. Returns how many orders needed action."""
    orders = client.orders()
    for order in orders:
        handle(client, order)
    return sum(order["type"] != "halt" for order in orders)
