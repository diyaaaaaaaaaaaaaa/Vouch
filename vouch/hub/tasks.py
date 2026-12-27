"""Whole tasks: creation, the lead's plan, the report, approval, probation and reviews."""

import sqlite3

from vouch.core.reputation.reviews import HiredJob, Review, validate_review
from vouch.hub import constants, controls, discovery, settle, steps, store
from vouch.hub.db import update
from vouch.hub.state import Hub, Refused, Reply, new_id


def _text(value: object, what: str, limit: int = constants.MAX_REASON) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise Refused(f"{what} must be 1 to {limit} characters of text", 400)
    return value.strip()


def _insert_task(
    hub: Hub, conn: sqlite3.Connection, case_id: str, state: str, lead: str | None, probation: bool
) -> str:
    task_id = new_id("task")
    conn.execute(
        "INSERT INTO tasks (task_id, task_type, case_id, state, lead_id, probation, created_ms,"
        " mode) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (task_id, hub.task_type_name, case_id, state, lead, int(probation), hub.clock(),
         controls.run_mode(conn)),
    )
    return task_id


def create_task(hub: Hub, conn: sqlite3.Connection, case_id: str | None) -> str:
    """The hub gives a new task to the top-ranked lead. No person picks agents."""
    case_id = case_id or hub.task_type["main_case"]
    if case_id not in hub.task_type["cases"]:
        raise Refused(f"unknown case '{case_id}'", 400)
    if controls.stop_all_is_on(conn):
        raise Refused("everything is stopped")
    task_id = _insert_task(hub, conn, case_id, "triage", None, False)
    candidates = discovery.rank(hub, conn, hub.lead_skill, task_id)
    if not candidates:
        raise Refused("no agent is eligible to lead: seed or finish probation first", 409)
    lead = candidates[0]["agent_id"]
    update(conn, "tasks", "task_id", task_id, lead_id=lead)
    discovery.record_choice(hub, conn, task_id, hub.lead_skill, candidates, lead,
                            "top ranked lead", "hub")
    steps.create_step(hub, conn, task_id, hub.lead_skill, lead, None, "offered")
    return task_id


def _led_task(
    conn: sqlite3.Connection, agent: sqlite3.Row, task_id: str, state: str
) -> sqlite3.Row:
    task = store.get_task(conn, task_id)
    if not task or task["lead_id"] != agent["agent_id"]:
        raise Refused("only this task's lead may do that", 404)
    if task["state"] != state:
        raise Refused(f"task is '{task['state']}', not '{state}'", 409)
    return task


def plan(hub: Hub, conn: sqlite3.Connection, agent: sqlite3.Row, body: dict) -> None:
    """The lead sends only skills, chosen agents and reasons. Never any task data."""
    if set(body) != {"task_id", "choices"} or not isinstance(body["choices"], list):
        raise Refused("a plan holds only task_id and choices", 400)
    task = _led_task(conn, agent, str(body["task_id"]), "planning")
    needed = steps.needed_skills(hub, conn, task["task_id"])
    choices = body["choices"]
    fields = {"skill", "agent_id", "reason"}
    if not all(isinstance(c, dict) and set(c) == fields for c in choices):
        raise Refused("each choice holds only skill, agent_id and reason", 400)
    if [c["skill"] for c in choices] != needed:
        raise Refused(f"the plan must hire exactly, in this order: {needed}", 400)

    # The worker and the verifier must belong to different owners.
    owners: dict[str, str] = {}
    for skill in hub.task_type["skill_order"][1:]:
        existing = steps.live_step(conn, task["task_id"], skill)
        if existing:
            owners[skill] = store.get_agent(conn, existing["agent_id"])["owner_id"]

    for choice in choices:
        skill = choice["skill"]
        reason = _text(choice["reason"], "reason")
        excluded = {owner for other, owner in owners.items() if other != skill}
        candidates = discovery.rank(hub, conn, skill, task["task_id"], excluded)
        picked = next((c for c in candidates if c["agent_id"] == choice["agent_id"]), None)
        if picked is None:
            raise Refused(f"that agent is not eligible for {skill} on this task", 409)
        if not picked["may_choose"]:
            raise Refused(f"that agent ranks more than {constants.CHOICE_MARGIN} below the top", 409)
        owners[skill] = picked["owner_id"]
        discovery.record_choice(hub, conn, task["task_id"], skill, candidates,
                                picked["agent_id"], reason, agent["agent_id"])
        state = "offered"
        if skill == hub.verifier_skill:
            worker = steps.live_step(conn, task["task_id"], hub.worker_skill)
            if worker is None or worker["state"] not in ("submitted", "done"):
                state = "waiting"  # there is no cause to verify yet
        steps.create_step(hub, conn, task["task_id"], skill, picked["agent_id"],
                          agent["agent_id"], state)
    update(conn, "tasks", "task_id", task["task_id"], state="working", lead_deadline_ms=None)


def report(hub: Hub, conn: sqlite3.Connection, agent: sqlite3.Row, body: dict) -> Reply:
    task = _led_task(conn, agent, str(body.get("task_id")), "reporting")
    text = _text(body.get("text"), "report", constants.MAX_TEXT)
    if steps.wrong_mode(task, body.get("mode")):
        return steps.flag_wrong_mode(hub, conn, agent["agent_id"], task, body.get("mode"))
    update(conn, "tasks", "task_id", task["task_id"], report=text, state="approval",
           lead_deadline_ms=None)
    hub.log(conn, agent["agent_id"], "report", "final report written", {"task_id": task["task_id"]})
    return Reply()


def give_up(hub: Hub, conn: sqlite3.Connection, agent: sqlite3.Row, body: dict) -> None:
    """A lead whose plan or report keeps being refused hands the task to a person."""
    task = store.get_task(conn, str(body.get("task_id")))
    waiting = {"planning": "plan", "reporting": "report"}
    if not task or task["lead_id"] != agent["agent_id"] or task["state"] not in waiting:
        raise Refused("you are not planning or reporting on that task", 404)
    steps.needs_person(hub, conn, task["task_id"],
                       f"the lead's {waiting[task['state']]} was refused twice")


def decide(hub: Hub, conn: sqlite3.Connection, task_id: str, approved: bool) -> None:
    """A person accepts or rejects the report. It changes no score."""
    task = store.get_task(conn, task_id)
    if not task or task["state"] != "approval":
        raise Refused("that task is not waiting for approval", 409)
    state = "approved" if approved else "rejected"
    update(conn, "tasks", "task_id", task_id, state=state)
    hub.log(conn, "operator", state, "final report reviewed by a person", {"task_id": task_id})


def issue_probation(hub: Hub, conn: sqlite3.Connection, agent_id: str) -> list[str]:
    """One small hub-issued task for every skill and case the agent has not done."""
    agent = store.get_agent(conn, agent_id)
    if not agent or agent["replaced_by"]:
        raise Refused("unknown agent", 404)
    controls.require_may_act(conn, agent)
    chain = store.chain_ids(conn, agent_id)
    marks = ", ".join("?" * len(chain))
    done = {
        (row["skill"], row["case_id"])
        for row in conn.execute(
            f"SELECT s.skill, t.case_id FROM steps s JOIN tasks t ON t.task_id = s.task_id "
            f"WHERE t.probation = 1 AND s.agent_id IN ({marks}) "
            "AND s.state IN ('offered', 'working', 'done')",
            chain,
        )
    }
    task_ids = []
    for skill in store.profile_of(agent)["skills"]:
        for case_id in hub.task_type["probation_cases"]:
            if (skill, case_id) not in done:
                task_id = _insert_task(hub, conn, case_id, "working", None, True)
                steps.create_step(hub, conn, task_id, skill, agent_id, None, "offered")
                task_ids.append(task_id)
    return task_ids


def review(hub: Hub, conn: sqlite3.Connection, agent: sqlite3.Row, body: dict) -> Reply:
    step = store.get_step(conn, str(body.get("job_id")))
    job = None
    if step and step["hired_by"]:  # hub-issued jobs have no hirer to review them
        job = HiredJob(
            step["step_id"],
            store.current_id(conn, step["hired_by"]),
            store.current_id(conn, step["agent_id"]),
            step["skill"],
            step["check_outcome"] is not None,
        )
    given = Review(
        agent["agent_id"],
        store.current_id(conn, str(body.get("reviewee_id"))),
        str(body.get("job_id")),
        step["skill"] if step else "",
        body.get("value"),
    )
    check = validate_review(given, job, store.load_reviews(conn))
    if check.identity_violation:
        settle.punish_identity(hub, conn, agent["agent_id"], "tried to review itself")
        return Reply(403, {"reason": check.reason})  # returned, so the penalty is kept
    if not check.ok:
        raise Refused(check.reason, 400)
    # Shown to people beside the score. It is never sent to another agent.
    reason = _text(body["reason"], "reason") if "reason" in body else ""
    record = [given.job_id, given.reviewer_id, given.reviewee_id, given.skill, given.value,
              reason]
    conn.execute("INSERT INTO reviews VALUES (?, ?, ?, ?, ?, ?)", record)
    hub.log(conn, agent["agent_id"], "review", "reviewed a hired job",
            {"job_id": given.job_id, "value": given.value, "review": record})
    return Reply()


def note_reused(hub: Hub, conn: sqlite3.Connection, agent: sqlite3.Row, body: dict) -> None:
    """A replaying agent says its recorded answer no longer matches the question."""
    task = store.get_task(conn, str(body.get("task_id")))
    part = conn.execute(
        "SELECT 1 FROM steps WHERE task_id = ? AND agent_id = ?",
        (str(body.get("task_id")), agent["agent_id"]),
    ).fetchone()
    if not task or task["mode"] != "replay" or not part:
        raise Refused("you are not replaying that task", 404)
    # Fixed words chosen here: nothing the agent wrote is shown.
    what = "scores" if body.get("what") == "scores" else "the question"
    changed = "scores have" if what == "scores" else "the question has"
    update(conn, "tasks", "task_id", task["task_id"],
           reused=f"Recorded answer reused; {changed} changed since recording.")
