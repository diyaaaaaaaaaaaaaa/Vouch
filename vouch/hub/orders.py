"""What an agent should do now, worked out from saved state.

There is no queue to lose: a restarted agent or hub simply asks again.
"""

import json
import sqlite3

from vouch.hub import controls, steps, store
from vouch.hub.state import Hub


def orders_for(hub: Hub, conn: sqlite3.Connection, agent: sqlite3.Row) -> list[dict]:
    agent_id = agent["agent_id"]
    blocked = controls.why_blocked(conn, agent)
    if blocked:
        return [hub.signed_order(agent_id, "halt", "", {"reason": blocked})]
    orders = []
    rows = conn.execute(
        "SELECT * FROM steps WHERE agent_id = ? AND state IN ('offered', 'working') ORDER BY rowid",
        (agent_id,),
    )
    for step in rows.fetchall():
        orders.append(_step_order(hub, conn, step))
    leading = conn.execute(
        "SELECT * FROM tasks WHERE lead_id = ? AND state IN ('planning', 'reporting')", (agent_id,)
    )
    for task in leading.fetchall():
        orders.append(_lead_order(hub, conn, task))
    return orders


def _step_order(hub: Hub, conn: sqlite3.Connection, step: sqlite3.Row) -> dict:
    mode = store.get_task(conn, step["task_id"])["mode"]
    body = {"step_id": step["step_id"], "skill": step["skill"], "mode": mode}
    if step["state"] == "offered":
        return hub.signed_order(step["agent_id"], "offer", step["task_id"], body)
    permit = json.loads(step["permit"])
    body |= {
        "contract": json.loads(step["contract"]),
        "permit": permit,
        "permit_signature": hub.sign_permit(permit),
        "attempt": step["attempt"],
        "revision": bool(step["revision"]),
    }
    return hub.signed_order(step["agent_id"], "work", step["task_id"], body)


def _listed_fields(hub: Hub, step: sqlite3.Row) -> dict:
    rules = hub.task_type["skills"][step["skill"]]
    listed = (*rules.required_output_fields, *rules.optional_output_fields)
    return {name: value for name, value in steps.output_of(step).items() if name in listed}


def _lead_order(hub: Hub, conn: sqlite3.Connection, task: sqlite3.Row) -> dict:
    task_id = task["task_id"]
    common = {"task_id": task_id, "mode": task["mode"], "round": task["lead_round"]}
    if task["state"] == "planning":
        body = common | {"skills": steps.needed_skills(hub, conn, task_id)}
        return hub.signed_order(task["lead_id"], "plan_needed", task_id, body)
    findings = [
        {"skill": step["skill"], "output": _listed_fields(hub, step), "check": step["check_reason"]}
        for step in store.steps_of(conn, task_id)
        if step["state"] == "done"
    ]
    # job_ids let the lead review the agents it hired.
    jobs = [
        {"job_id": step["step_id"], "agent_id": step["agent_id"], "skill": step["skill"]}
        for step in store.steps_of(conn, task_id)
        if step["check_outcome"] and step["hired_by"]
        and store.current_id(conn, step["hired_by"]) == task["lead_id"]  # only its hirer reviews
    ]
    body = common | {"findings": findings, "jobs": jobs}
    return hub.signed_order(task["lead_id"], "report_needed", task_id, body)
