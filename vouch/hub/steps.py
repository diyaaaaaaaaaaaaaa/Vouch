"""The life of one job: offered, accepted, submitted, retried or reassigned."""

import json
import sqlite3
from dataclasses import asdict

from vouch.core.contracts import CheckOutcome, CheckResult, TaskContract, validate_contract
from vouch.core.reputation.standing import JobOutcome, final_outcome
from vouch.hub import constants, controls, discovery, settle, store
from vouch.hub.db import update
from vouch.hub.state import Hub, Refused, new_id

OPEN_STATES = ("waiting", "offered", "working", "submitted")


def live_step(conn: sqlite3.Connection, task_id: str, skill: str) -> sqlite3.Row | None:
    """The step of this skill that is in progress or finished well."""
    for step in reversed(store.steps_of(conn, task_id)):
        if step["skill"] == skill and step["state"] in (*OPEN_STATES, "done"):
            return step
    return None


def create_step(
    hub: Hub,
    conn: sqlite3.Connection,
    task_id: str,
    skill: str,
    agent_id: str,
    hired_by: str | None,
    state: str,
) -> str:
    step_id = new_id("step")
    deadline = hub.clock() + constants.OFFER_MS if state == "offered" else None
    conn.execute(
        "INSERT INTO steps (step_id, task_id, skill, agent_id, hired_by, state, deadline_ms)"
        " VALUES (?, ?, ?, ?, ?, ?, ?)",
        (step_id, task_id, skill, agent_id, hired_by, state, deadline),
    )
    hub.log(conn, "hub", "offer" if state == "offered" else "hire", f"{skill} job",
            {"task_id": task_id, "step_id": step_id, "agent_id": agent_id})
    return step_id


def output_of(step: sqlite3.Row) -> dict:
    """The output exactly as the agent signed it."""
    return json.loads(step["output"])["body"]["output"]


def contract_of(step: sqlite3.Row) -> TaskContract:
    return TaskContract(**json.loads(step["contract"]))


def _earlier_outputs(hub: Hub, conn: sqlite3.Connection, task: sqlite3.Row, skill: str) -> dict:
    """Contract inputs come from the hub and from signed, submitted work only."""
    if task["probation"]:
        wrong = skill == hub.verifier_skill and task["case_id"] == hub.task_type["decoy_case"]
        return hub.task_type["probation_outputs"](task["case_id"], wrong)
    outputs = {}
    for name in (hub.lead_skill, hub.worker_skill):
        step = live_step(conn, task["task_id"], name)
        if step and step["output"]:
            outputs[name] = output_of(step)
    return outputs


def issue_permit(hub: Hub, conn: sqlite3.Connection, step_id: str, deadline: int) -> None:
    step = store.get_step(conn, step_id)
    permit = {
        "permit_id": new_id("permit"),
        "agent_id": step["agent_id"],
        "task_id": step["task_id"],
        "step_id": step_id,
        "contract_id": contract_of(step).contract_id,  # the data this permit covers
        "actions": contract_of(step).allowed_actions,
        "expires": deadline,
    }
    update(conn, "steps", "step_id", step_id, permit=json.dumps(permit), deadline_ms=deadline)


def start_work(hub: Hub, conn: sqlite3.Connection, step: sqlite3.Row) -> None:
    """Build the contract and permit. Also used to hand a verifier a revised cause."""
    task = store.get_task(conn, step["task_id"])
    deadline = hub.clock() + constants.WORK_MS
    contract = hub.task_type["build_contract"](
        step["skill"],
        task["case_id"],
        _earlier_outputs(hub, conn, task, step["skill"]),
        contract_id=new_id("contract"),
        task_id=task["task_id"],
        issued_by=step["hired_by"] or hub.hub_id,
        deadline=deadline,
    )
    valid = validate_contract(contract, hub.task_type["skills"], hub.clock())
    if not valid.ok:
        raise Refused(f"the hub could not build a valid contract: {valid.reason}", 500)
    permissions = store.profile_of(store.get_agent(conn, step["agent_id"]))["permissions"]
    if not set(contract.allowed_actions) <= set(permissions):
        raise Refused("the owner has not permitted the actions this job needs")
    update(conn, "steps", "step_id", step["step_id"], state="working", output=None,
           contract=json.dumps(asdict(contract)))
    issue_permit(hub, conn, step["step_id"], deadline)


def _own_step(conn: sqlite3.Connection, agent: sqlite3.Row, step_id: object, state: str):
    step = store.get_step(conn, str(step_id))  # str: the value comes from an agent
    if not step or step["agent_id"] != agent["agent_id"]:
        raise Refused("that is not your job", 404)
    if step["state"] != state:
        raise Refused(f"job is '{step['state']}', not '{state}'", 409)
    return step


def accept(hub: Hub, conn: sqlite3.Connection, agent: sqlite3.Row, step_id: str) -> None:
    step = _own_step(conn, agent, step_id, "offered")
    start_work(hub, conn, step)
    hub.log(conn, agent["agent_id"], "accept", "accepted the job", {"step_id": step_id})


def decline(
    hub: Hub, conn: sqlite3.Connection, agent: sqlite3.Row, step_id: str, reason: str
) -> None:
    step = _own_step(conn, agent, step_id, "offered")
    hub.log(conn, agent["agent_id"], "decline", reason, {"step_id": step_id})
    _drop(hub, conn, step, "declined")


def submit(
    hub: Hub, conn: sqlite3.Connection, agent: sqlite3.Row, body: dict, message: dict
) -> None:
    step = _own_step(conn, agent, body.get("step_id"), "working")
    permit = json.loads(step["permit"])
    if body.get("permit_id") != permit["permit_id"] or hub.clock() > permit["expires"]:
        raise Refused("no valid permit for this job: it is wrong or has expired")
    if "submit_output" not in permit["actions"]:
        raise Refused("the permit does not allow submitting")

    result = hub.task_type["check"](contract_of(step), body.get("output"))
    hub.log(conn, agent["agent_id"], "submit", "submitted work", {"step_id": step["step_id"]})
    if result.outcome is CheckOutcome.BAD_FORMAT:
        failed_delivery(hub, conn, step, result)
        return

    invented = result.outcome is CheckOutcome.INVENTED_EVIDENCE
    update(conn, "steps", "step_id", step["step_id"], state="submitted",
           output=json.dumps(message),
           earlier_invented=int(step["earlier_invented"] or invented))
    step = store.get_step(conn, step["step_id"])
    task = store.get_task(conn, step["task_id"])
    if task["probation"] or step["skill"] == hub.lead_skill:
        _settle_at_once(hub, conn, task, step, result)
    elif step["skill"] == hub.worker_skill:
        _after_worker(hub, conn, task)
    else:
        _after_verifier(hub, conn, task, step)


def _settle_at_once(
    hub: Hub, conn: sqlite3.Connection, task: sqlite3.Row, step: sqlite3.Row, result: CheckResult
) -> None:
    """Probation jobs and the lead's timeline do not wait for a verifier."""
    outcome = JobOutcome(result.outcome.value)
    passed = outcome is JobOutcome.PASSED
    released = settle.record(hub, conn, step, outcome, result.reason)
    if task["probation"]:
        update(conn, "tasks", "task_id", task["task_id"], state="done")
    elif passed:
        ask_for_plan(hub, conn, task["task_id"])
    else:
        hire_next_lead(hub, conn, task["task_id"])
    if released:
        release_agent_steps(hub, conn, released, True, False, "quarantined")


def _after_worker(hub: Hub, conn: sqlite3.Connection, task: sqlite3.Row) -> None:
    verifier = live_step(conn, task["task_id"], hub.verifier_skill)
    if verifier is None:
        return
    if verifier["state"] == "waiting":
        update(conn, "steps", "step_id", verifier["step_id"], state="offered",
               deadline_ms=hub.clock() + constants.OFFER_MS)
    elif verifier["state"] == "submitted":  # the verifier objected; this is the revision
        if controls.why_blocked(conn, store.get_agent(conn, verifier["agent_id"])):
            _drop(hub, conn, verifier, "released")
            return
        update(conn, "steps", "step_id", verifier["step_id"], attempt=1)
        start_work(hub, conn, verifier)


def _after_verifier(
    hub: Hub, conn: sqlite3.Connection, task: sqlite3.Row, step: sqlite3.Row
) -> None:
    worker = live_step(conn, task["task_id"], hub.worker_skill)
    may_revise = (
        worker
        and worker["state"] == "submitted"
        and not task["revised"]
        and not controls.why_blocked(conn, store.get_agent(conn, worker["agent_id"]))
    )
    if may_revise and hub.task_type["is_objection"](output_of(step)):
        update(conn, "tasks", "task_id", task["task_id"], revised=1)
        update(conn, "steps", "step_id", worker["step_id"], state="working", revision=1, attempt=1)
        issue_permit(hub, conn, worker["step_id"], hub.clock() + constants.WORK_MS)
        hub.log(conn, "hub", "revision", "the verifier objected", {"task_id": task["task_id"]})
        return
    settle.finalize(hub, conn, task["task_id"])


def failed_delivery(
    hub: Hub, conn: sqlite3.Connection, step: sqlite3.Row, result: CheckResult | None
) -> None:
    """Crash, timeout or bad format: one retry, then someone else gets the job."""
    reason = result.reason if result else "nothing arrived before the deadline"
    outcome = final_outcome(result.outcome if result else None, step["attempt"])
    if outcome is not None and _is_revising(step):
        stand_by_original(hub, conn, step)
        return
    if outcome is None:
        update(conn, "steps", "step_id", step["step_id"], attempt=step["attempt"] + 1,
               check_reason=reason)
        issue_permit(hub, conn, step["step_id"], hub.clock() + constants.WORK_MS)
        hub.log(conn, "hub", "retry", reason, {"step_id": step["step_id"]})
        return
    released = settle.record(hub, conn, step, outcome, reason)
    _replace(hub, conn, store.get_step(conn, step["step_id"]))
    if released:
        release_agent_steps(hub, conn, released, True, False, "quarantined")


def waiting_on_ai(hub: Hub, conn: sqlite3.Connection, agent: sqlite3.Row, step_id: str) -> None:
    """One deadline extension per job; after that it moves on, with no penalty."""
    step = _own_step(conn, agent, step_id, "working")
    if not step["extended"]:
        update(conn, "steps", "step_id", step_id, extended=1)
        issue_permit(hub, conn, step_id, step["deadline_ms"] + constants.AI_LIMIT_EXTENSION_MS)
        hub.log(conn, agent["agent_id"], "ai_limit", "deadline extended once", {"step_id": step_id})
        return
    controls.alert(hub, conn, "an agent hit its AI limit twice; job reassigned",
                   agent_id=agent["agent_id"])
    if _is_revising(step):
        stand_by_original(hub, conn, step)
    else:
        _drop(hub, conn, step, "declined")


def _is_revising(step: sqlite3.Row) -> bool:
    return bool(step["revision"] and step["state"] == "working" and step["output"])


def stand_by_original(hub: Hub, conn: sqlite3.Connection, step: sqlite3.Row) -> None:
    """Revising is optional: without a new answer, the first one is judged."""
    update(conn, "steps", "step_id", step["step_id"], state="submitted")
    task = store.get_task(conn, step["task_id"])
    verifier = live_step(conn, task["task_id"], hub.verifier_skill)
    if verifier and verifier["state"] == "submitted":
        settle.finalize(hub, conn, task["task_id"])
    else:
        _after_worker(hub, conn, task)


def _drop(hub: Hub, conn: sqlite3.Connection, step: sqlite3.Row, state: str) -> None:
    """Take a job away with no penalty."""
    update(conn, "steps", "step_id", step["step_id"], state=state)
    hub.log(conn, "hub", "job_removed", state, {"step_id": step["step_id"]})
    _replace(hub, conn, step)


def _replace(hub: Hub, conn: sqlite3.Connection, step: sqlite3.Row) -> None:
    """Arrange for someone else to do a job that fell through."""
    task = store.get_task(conn, step["task_id"])
    if task["probation"]:
        update(conn, "tasks", "task_id", task["task_id"], state="cancelled")
        return
    if step["skill"] == hub.lead_skill:
        hire_next_lead(hub, conn, task["task_id"])
        return
    if step["skill"] == hub.worker_skill:
        # A verdict on work that no longer exists must be given again.
        verifier = live_step(conn, task["task_id"], hub.verifier_skill)
        if verifier and verifier["state"] in ("offered", "working", "submitted"):
            update(conn, "steps", "step_id", verifier["step_id"], state="waiting",
                   output=None, contract=None, permit=None, deadline_ms=None)
    ask_for_plan(hub, conn, task["task_id"])


def needed_skills(hub: Hub, conn: sqlite3.Connection, task_id: str) -> list[str]:
    hired = hub.task_type["skill_order"][1:]
    return [skill for skill in hired if live_step(conn, task_id, skill) is None]


def needs_person(hub: Hub, conn: sqlite3.Connection, task_id: str, why: str) -> None:
    update(conn, "tasks", "task_id", task_id, state="needs_person", lead_deadline_ms=None)
    controls.alert(hub, conn, f"task {task_id} needs a person: {why}")


def ask_for_plan(hub: Hub, conn: sqlite3.Connection, task_id: str) -> None:
    for skill in needed_skills(hub, conn, task_id):
        if not discovery.rank(hub, conn, skill, task_id):
            needs_person(hub, conn, task_id, f"no eligible agent for {skill}")
            return
    update(conn, "tasks", "task_id", task_id, state="planning",
           lead_deadline_ms=hub.clock() + constants.LEAD_MS)


def hire_next_lead(hub: Hub, conn: sqlite3.Connection, task_id: str) -> None:
    """The hub, not an agent, chooses leads: top ranked."""
    candidates = discovery.rank(hub, conn, hub.lead_skill, task_id)
    task = store.get_task(conn, task_id)
    candidates = [c for c in candidates if c["agent_id"] != task["lead_id"]]
    if not candidates:
        needs_person(hub, conn, task_id, "no other eligible lead")
        return
    lead_id = candidates[0]["agent_id"]
    update(conn, "tasks", "task_id", task_id, lead_id=lead_id)
    discovery.record_choice(hub, conn, task_id, hub.lead_skill, candidates, lead_id,
                            "top ranked replacement lead", "hub")
    timeline = live_step(conn, task_id, hub.lead_skill)
    if timeline is None or timeline["state"] != "done":
        update(conn, "tasks", "task_id", task_id, state="triage")
        create_step(hub, conn, task_id, hub.lead_skill, lead_id, None, "offered")


def release_agent_steps(
    hub: Hub,
    conn: sqlite3.Connection,
    agent_id: str,
    include_submitted: bool,
    penalise: bool,
    why: str,
) -> None:
    """Take jobs from an agent that may no longer act.

    penalise is only for pauses and revocations by the owner, so that an owner
    cannot dodge a failure by pausing. include_submitted throws away work not yet
    judged, so it is never used for something an owner does.
    """
    penalise = penalise and not controls.stop_all_is_on(conn)
    states = OPEN_STATES if include_submitted else OPEN_STATES[:3]
    marks = ", ".join("?" * len(states))
    rows = conn.execute(
        f"SELECT step_id FROM steps WHERE agent_id = ? AND state IN ({marks})",
        (agent_id, *states),
    ).fetchall()
    for row in rows:
        step = store.get_step(conn, row["step_id"])
        if step["state"] not in states:
            continue
        if penalise and _is_revising(step):
            stand_by_original(hub, conn, step)
        elif penalise and step["state"] == "working":
            settle.record(hub, conn, step, JobOutcome.NOT_DELIVERED, why)
            _replace(hub, conn, step)
        else:
            _drop(hub, conn, step, "released")
    # Tasks it leads also need a new lead, even if its own job is finished.
    leading = conn.execute(
        "SELECT task_id FROM tasks WHERE lead_id = ? AND probation = 0 "
        "AND state IN ('triage', 'planning', 'working', 'reporting')",
        (agent_id,),
    ).fetchall()
    for task in leading:
        hire_next_lead(hub, conn, task["task_id"])


def restart_deadlines(hub: Hub, conn: sqlite3.Connection) -> None:
    """Time spent stopped by the operator must not count against anyone."""
    now = hub.clock()
    rows = conn.execute(
        "SELECT step_id, state FROM steps WHERE state IN ('offered', 'working')"
    ).fetchall()
    for row in rows:
        if row["state"] == "offered":
            update(conn, "steps", "step_id", row["step_id"], deadline_ms=now + constants.OFFER_MS)
        else:
            issue_permit(hub, conn, row["step_id"], now + constants.WORK_MS)
    conn.execute(
        "UPDATE tasks SET lead_deadline_ms = ? WHERE state IN ('planning', 'reporting')",
        (now + constants.LEAD_MS,),
    )


def expire_due(hub: Hub, conn: sqlite3.Connection) -> None:
    """Called by the background timer. Does nothing while everything is stopped."""
    if controls.stop_all_is_on(conn):
        return
    now = hub.clock()
    overdue = conn.execute(
        "SELECT step_id FROM steps WHERE state IN ('offered', 'working') AND deadline_ms < ?",
        (now,),
    ).fetchall()
    for row in overdue:
        # Read again: handling an earlier one may have changed this step.
        step = store.get_step(conn, row["step_id"])
        if step["state"] not in ("offered", "working") or step["deadline_ms"] >= now:
            continue
        if step["state"] == "offered":
            _drop(hub, conn, step, "declined")
        elif _is_revising(step):
            stand_by_original(hub, conn, step)
        else:
            failed_delivery(hub, conn, step, None)
    silent = conn.execute(
        "SELECT task_id, lead_id FROM tasks WHERE state IN ('planning', 'reporting') "
        "AND lead_deadline_ms < ?",
        (now,),
    ).fetchall()
    for task in silent:
        # Alert once. The task stays, so a restarted lead can still continue.
        update(conn, "tasks", "task_id", task["task_id"], lead_deadline_ms=None)
        controls.alert(hub, conn, f"the lead of task {task['task_id']} has gone silent",
                       agent_id=task["lead_id"])
