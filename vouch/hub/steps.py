"""The life of one job: offered, accepted, submitted, retried or reassigned."""

import json
import sqlite3
from dataclasses import asdict

from vouch.core.contracts import CheckOutcome, CheckResult, TaskContract, validate_contract
from vouch.core.reputation.standing import JobOutcome, final_outcome, is_proven
from vouch.hub import constants, controls, discovery, settle, store
from vouch.hub.db import flush_repeats, update
from vouch.hub.state import Hub, Refused, Reply, new_id

OPEN_STATES = ("waiting", "offered", "working", "submitted")
ACTIVE_TASK_STATES = ("triage", "planning", "working", "reporting")


def live_step(conn: sqlite3.Connection, task_id: str, skill: str) -> sqlite3.Row | None:
    """The step of this skill that is in progress or finished well."""
    for step in reversed(store.steps_of(conn, task_id)):
        if step["skill"] == skill and step["state"] in (*OPEN_STATES, "done"):
            return step
    return None


def _proven_now(conn: sqlite3.Connection, hirer_id: str | None) -> int | None:
    """Saved with the job, so pausing the hirer later cannot cancel honest credit."""
    if not hirer_id:
        return None
    return int(is_proven(store.load_histories(conn)[store.current_id(conn, hirer_id)]))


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
        "INSERT INTO steps (step_id, task_id, skill, agent_id, hired_by, state, deadline_ms,"
        " hirer_proven) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (step_id, task_id, skill, agent_id, hired_by, state, deadline,
         _proven_now(conn, hired_by)),
    )
    hub.log(conn, "hub", "offer" if state == "offered" else "hire", f"{skill} job",
            {"task_id": task_id, "step_id": step_id, "agent_id": agent_id})
    return step_id


def output_of(step: sqlite3.Row) -> dict:
    """The output exactly as the agent signed it."""
    return json.loads(step["output"])["body"]["output"]


def listed_output(hub: Hub, step: sqlite3.Row) -> dict:
    """Only the fields the task type lists."""
    rules = hub.task_type["skills"][step["skill"]]
    listed = (*rules.required_output_fields, *rules.optional_output_fields)
    return {name: value for name, value in output_of(step).items() if name in listed}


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
    update(conn, "steps", "step_id", step_id, permit=json.dumps(permit), deadline_ms=deadline,
           heard_ms=hub.clock())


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


def heartbeat(hub: Hub, conn: sqlite3.Connection, agent: sqlite3.Row) -> None:
    """Not logged: it changes no work, and arrives every few seconds."""
    conn.execute(
        "UPDATE steps SET heard_ms = ? WHERE agent_id = ? AND state = 'working'",
        (hub.clock(), agent["agent_id"]),
    )


def wrong_mode(task: sqlite3.Row, mode: object) -> bool:
    """A task saved before tasks had modes accepts any."""
    return bool(task["mode"]) and mode != task["mode"]


def flag_wrong_mode(
    hub: Hub, conn: sqlite3.Connection, agent_id: str, task: sqlite3.Row, mode: object
) -> Reply:
    """Returned, not raised, so the alert and any reassignment are saved."""
    sent = mode if mode in constants.MODES else "nothing valid"  # never echo agent text
    reason = f"refused work labelled {sent} on a {task['mode']} task"
    controls.alert(hub, conn, reason, agent_id=agent_id)
    return Reply(409, {"reason": reason})


def _refuse_mode(
    hub: Hub, conn: sqlite3.Connection, task: sqlite3.Row, step: sqlite3.Row, mode: object
) -> Reply:
    """The job goes to someone else. A wrong label is no proof of bad work: no penalty."""
    reply = flag_wrong_mode(hub, conn, step["agent_id"], task, mode)
    if _is_revising(step):
        stand_by_original(hub, conn, step)
    else:
        _drop(hub, conn, step, "declined")
    return reply


def submit(
    hub: Hub, conn: sqlite3.Connection, agent: sqlite3.Row, body: dict, message: dict
) -> Reply:
    step = _own_step(conn, agent, body.get("step_id"), "working")
    permit = json.loads(step["permit"])
    if body.get("permit_id") != permit["permit_id"] or hub.clock() > permit["expires"]:
        raise Refused("no valid permit for this job: it is wrong or has expired")
    if "submit_output" not in permit["actions"]:
        raise Refused("the permit does not allow submitting")
    task = store.get_task(conn, step["task_id"])
    if wrong_mode(task, body.get("mode")):
        return _refuse_mode(hub, conn, task, step, body.get("mode"))
    update(conn, "steps", "step_id", step["step_id"], mode=task["mode"])

    result = hub.task_type["check"](contract_of(step), body.get("output"))
    hub.log(conn, agent["agent_id"], "submit", "submitted work", {"step_id": step["step_id"]})
    if result.outcome is CheckOutcome.BAD_FORMAT:
        failed_delivery(hub, conn, step, result)
        return Reply()

    update(conn, "steps", "step_id", step["step_id"], state="submitted",
           output=json.dumps(message), earlier=None)
    step = store.get_step(conn, step["step_id"])
    task = store.get_task(conn, step["task_id"])
    if result.outcome is CheckOutcome.INVENTED_EVIDENCE:
        _reject_invented(hub, conn, step, result)  # never forwarded, never revised
    elif task["probation"] or step["skill"] == hub.lead_skill:
        _settle_at_once(hub, conn, task, step, result)
    elif step["skill"] == hub.worker_skill:
        _after_worker(hub, conn, task)
    else:
        _after_verifier(hub, conn, task, step)
    return Reply()


def _reject_invented(
    hub: Hub, conn: sqlite3.Connection, step: sqlite3.Row, result: CheckResult
) -> None:
    released = settle.record(hub, conn, step, JobOutcome.INVENTED_EVIDENCE, result.reason)
    _replace(hub, conn, store.get_step(conn, step["step_id"]))
    if released:
        release_agent_steps(hub, conn, released, True, False, "quarantined")


def _settle_at_once(
    hub: Hub, conn: sqlite3.Connection, task: sqlite3.Row, step: sqlite3.Row, result: CheckResult
) -> None:
    """Probation jobs and the lead's timeline do not wait for a verifier."""
    outcome = JobOutcome(result.outcome.value)
    released = settle.record(hub, conn, step, outcome, result.reason)
    if task["probation"]:
        update(conn, "tasks", "task_id", task["task_id"], state="done")
    elif outcome is JobOutcome.PASSED:
        move_on(hub, conn, task["task_id"])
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
        _ask_for_new_verdict(hub, conn, verifier)


def _ask_for_new_verdict(hub: Hub, conn: sqlite3.Connection, step: sqlite3.Row) -> None:
    """Offered, so an offline verifier holds no job. Its first verdict is kept aside."""
    earlier = json.dumps({"contract": step["contract"], "output": step["output"]})
    update(conn, "steps", "step_id", step["step_id"], state="offered", attempt=1, extended=0,
           deadline_ms=hub.clock() + constants.OFFER_MS, earlier=earlier, contract=None,
           permit=None, output=None)
    hub.log(conn, "hub", "offer", "the cause was revised: a new verdict is asked for",
            {"task_id": step["task_id"], "step_id": step["step_id"],
             "agent_id": step["agent_id"]})
    if controls.why_blocked(conn, store.get_agent(conn, step["agent_id"])):
        _drop(hub, conn, store.get_step(conn, step["step_id"]), "released")


def _judge_earlier(hub: Hub, conn: sqlite3.Connection, step: sqlite3.Row, ended: str) -> None:
    """No new verdict is coming, so the one already handed in is judged against the claim it
    was given. Not answering again adds no penalty. The revised cause needs another verifier.

    ended says how the second request finished; "declined" also stops it being asked again.
    """
    earlier = json.loads(step["earlier"])
    update(conn, "steps", "step_id", step["step_id"], contract=earlier["contract"],
           output=earlier["output"], earlier=None)
    step = store.get_step(conn, step["step_id"])
    result = hub.task_type["check"](contract_of(step), output_of(step))
    released = settle.record(hub, conn, step, JobOutcome(result.outcome.value), result.reason)
    if result.outcome is CheckOutcome.PASSED:
        update(conn, "steps", "step_id", step["step_id"], state=ended)
    move_on(hub, conn, step["task_id"])
    if released:
        release_agent_steps(hub, conn, released, True, False, "quarantined")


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
        # The revision overwrites the first answer, so the log keeps what was challenged.
        claim = listed_output(hub, worker)
        update(conn, "tasks", "task_id", task["task_id"], revised=1)
        update(conn, "steps", "step_id", worker["step_id"], state="working", revision=1, attempt=1)
        issue_permit(hub, conn, worker["step_id"], hub.clock() + constants.WORK_MS)
        hub.log(conn, "hub", "revision", "the verifier objected", {
            "task_id": task["task_id"], "step_id": worker["step_id"], "claim": claim,
        })
        return
    settle.finalize(hub, conn, task["task_id"])


def failed_delivery(
    hub: Hub,
    conn: sqlite3.Connection,
    step: sqlite3.Row,
    result: CheckResult | None,
    silence: str = "nothing arrived before the deadline",
) -> None:
    """Crash, timeout or bad format: one retry, then someone else gets the job."""
    reason = result.reason if result else silence
    outcome = final_outcome(result.outcome if result else None, step["attempt"])
    if outcome is not None and _is_revising(step):
        stand_by_original(hub, conn, step)
        return
    if outcome is not None and step["earlier"]:
        _judge_earlier(hub, conn, step, "declined")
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


def lead_waiting_on_ai(
    hub: Hub, conn: sqlite3.Connection, agent: sqlite3.Row, task_id: str
) -> None:
    """The lead's planning and report have no job, so their one extension is here."""
    task = store.get_task(conn, task_id)
    if not task or task["lead_id"] != agent["agent_id"] or not task["lead_deadline_ms"]:
        raise Refused("you are not planning or reporting on that task", 404)
    if task["lead_extended"]:
        return  # the deadline then raises the usual silent-lead alert
    update(conn, "tasks", "task_id", task_id, lead_extended=1,
           lead_deadline_ms=task["lead_deadline_ms"] + constants.AI_LIMIT_EXTENSION_MS)
    hub.log(conn, agent["agent_id"], "ai_limit", "lead deadline extended once",
            {"task_id": task_id})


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
    elif step["attempt"] > 1:  # it already failed once, so this counts as not delivered
        failed_delivery(hub, conn, step, None, "no answer: the AI limit was hit after a failed try")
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
    if step["earlier"]:
        _judge_earlier(hub, conn, step, state)
        return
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
        update(conn, "tasks", "task_id", task["task_id"], revised=0)
        # A verdict on work that no longer exists must be given again.
        verifier = live_step(conn, task["task_id"], hub.verifier_skill)
        if verifier and verifier["state"] in ("offered", "working", "submitted"):
            update(conn, "steps", "step_id", verifier["step_id"], state="waiting",
                   output=None, contract=None, permit=None, deadline_ms=None, earlier=None)
    move_on(hub, conn, task["task_id"])


def needed_skills(hub: Hub, conn: sqlite3.Connection, task_id: str) -> list[str]:
    hired = hub.task_type["skill_order"][1:]
    return [skill for skill in hired if live_step(conn, task_id, skill) is None]


def hired_owners(hub: Hub, conn: sqlite3.Connection, task_id: str) -> dict[str, str]:
    """Who owns the worker and verifier already hired, by skill."""
    owners = {}
    for skill in hub.task_type["skill_order"][1:]:
        step = live_step(conn, task_id, skill)
        if step:
            owners[skill] = store.get_agent(conn, step["agent_id"])["owner_id"]
    return owners


def _plan_exists(
    hub: Hub, conn: sqlite3.Connection, task_id: str, needed: list[str], owners: dict[str, str]
) -> bool:
    """Can every needed job go to a choosable agent, with a different owner for each?"""
    if not needed:
        return True
    skill, rest = needed[0], needed[1:]
    excluded = {owner for other, owner in owners.items() if other != skill}
    return any(
        _plan_exists(hub, conn, task_id, rest, owners | {skill: candidate["owner_id"]})
        for candidate in discovery.rank(hub, conn, skill, task_id, excluded)
        if candidate["may_choose"]
    )


def needs_person(hub: Hub, conn: sqlite3.Connection, task_id: str, why: str) -> None:
    update(conn, "tasks", "task_id", task_id, state="needs_person", lead_deadline_ms=None,
           note=why)
    controls.alert(hub, conn, f"task {task_id} needs a person: {why}")


def lead_can_act(conn: sqlite3.Connection, task: sqlite3.Row) -> bool:
    lead = store.get_agent(conn, task["lead_id"])
    return not (
        lead["paused_by"] or lead["quarantined"] or lead["revoked_by"] or lead["replaced_by"]
    )


def _set_state(hub: Hub, conn: sqlite3.Connection, task: sqlite3.Row, state: str) -> None:
    if task["state"] == state:
        return  # keep the running deadline
    waits_for_lead = state in ("planning", "reporting")
    deadline = hub.clock() + constants.LEAD_MS if waits_for_lead else None
    update(conn, "tasks", "task_id", task["task_id"], state=state, lead_deadline_ms=deadline)
    if waits_for_lead:  # a new round: a new question for the lead, with its own extension
        update(conn, "tasks", "task_id", task["task_id"], lead_extended=0,
               lead_round=task["lead_round"] + 1)


def move_on(hub: Hub, conn: sqlite3.Connection, task_id: str) -> None:
    """Work out from the saved steps what a task waits for next.

    A task that needs a person stays that way until the operator continues it.
    """
    task = store.get_task(conn, task_id)
    if task["probation"] or task["state"] not in ACTIVE_TASK_STATES:
        return
    timeline = live_step(conn, task_id, hub.lead_skill)
    if not lead_can_act(conn, task) or timeline is None:
        hire_next_lead(hub, conn, task_id)
        return
    if timeline["state"] != "done":
        _set_state(hub, conn, task, "triage")
        return
    needed = needed_skills(hub, conn, task_id)
    for skill in needed:
        if not discovery.rank(hub, conn, skill, task_id):
            needs_person(hub, conn, task_id, f"no eligible agent for {skill}")
            return
    if needed and not _plan_exists(hub, conn, task_id, needed, hired_owners(hub, conn, task_id)):
        needs_person(hub, conn, task_id,
                     "no valid plan: the worker and the verifier would have the same owner")
        return
    if needed:
        _set_state(hub, conn, task, "planning")
        return
    hired = hub.task_type["skill_order"][1:]
    finished = all(live_step(conn, task_id, skill)["state"] == "done" for skill in hired)
    _set_state(hub, conn, task, "reporting" if finished else "working")


def hire_next_lead(hub: Hub, conn: sqlite3.Connection, task_id: str) -> None:
    """The hub, not an agent, chooses leads: top ranked and able to act."""
    task = store.get_task(conn, task_id)
    if task["state"] not in ACTIVE_TASK_STATES:
        return
    candidates = discovery.rank(hub, conn, hub.lead_skill, task_id)
    if not candidates:
        needs_person(hub, conn, task_id, "no eligible lead")
        return
    lead_id = candidates[0]["agent_id"]
    # "working" for a moment, so move_on starts a fresh deadline for the new lead.
    update(conn, "tasks", "task_id", task_id, lead_id=lead_id, state="working",
           lead_deadline_ms=None)
    discovery.record_choice(hub, conn, task_id, hub.lead_skill, candidates, lead_id,
                            "top ranked eligible lead", "hub")
    if live_step(conn, task_id, hub.lead_skill) is None:
        update(conn, "tasks", "task_id", task_id, state="triage")
        create_step(hub, conn, task_id, hub.lead_skill, lead_id, None, "offered")
    else:
        move_on(hub, conn, task_id)


def continue_task(hub: Hub, conn: sqlite3.Connection, task_id: str) -> None:
    """The operator's way out of "needs_person". Finished steps are not repeated."""
    task = store.get_task(conn, task_id)
    if not task or task["state"] != "needs_person":
        raise Refused("that task is not waiting for a person", 409)
    if controls.stop_all_is_on(conn):
        raise Refused("everything is stopped")
    # Agents that only missed or turned down an offer may be asked again.
    conn.execute(
        "UPDATE steps SET state = 'released' WHERE task_id = ? AND state = 'declined'", (task_id,)
    )
    update(conn, "tasks", "task_id", task_id, state="working", note=None)
    hub.log(conn, "operator", "continue_task", "a person asked to carry on", {"task_id": task_id})
    hire_next_lead(hub, conn, task_id)


def move_tasks_to_new_key(hub: Hub, conn: sqlite3.Connection, old_id: str, new_id: str) -> None:
    """A replaced lead keeps its tasks, including a timeline it has not delivered yet."""
    tasks = conn.execute(
        "SELECT task_id FROM tasks WHERE lead_id = ? AND probation = 0 "
        "AND state IN ('triage', 'planning', 'working', 'reporting', 'needs_person')",
        (old_id,),
    ).fetchall()
    for task in tasks:
        task_id = task["task_id"]
        update(conn, "tasks", "task_id", task_id, lead_id=new_id)
        timeline = live_step(conn, task_id, hub.lead_skill)
        if timeline and timeline["state"] in ("offered", "working"):
            # Same state, attempt and deadline: a new key is no fresh start.
            update(conn, "steps", "step_id", timeline["step_id"], agent_id=new_id)
            if timeline["state"] == "working":
                issue_permit(hub, conn, timeline["step_id"], timeline["deadline_ms"])
        move_on(hub, conn, task_id)  # picks someone else if the new key cannot act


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
        elif penalise and step["state"] == "working" and not step["earlier"]:
            settle.record(hub, conn, step, JobOutcome.NOT_DELIVERED, why)
            _replace(hub, conn, step)
        else:
            if include_submitted:  # work of an agent caught cheating is thrown away
                update(conn, "steps", "step_id", step["step_id"], earlier=None)
                step = store.get_step(conn, step["step_id"])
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
    # A fresh start: each job may ask for AI time again.
    conn.execute("UPDATE steps SET extended = 0 WHERE state IN ('offered', 'working')")
    conn.execute("UPDATE tasks SET lead_extended = 0")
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
    """Called by the background timer. No job expires while everything is stopped."""
    flush_repeats(conn, hub.clock())
    if controls.stop_all_is_on(conn):
        return
    now = hub.clock()
    silent_since = now - constants.HEARTBEAT_TIMEOUT_MS
    overdue = conn.execute(
        "SELECT step_id FROM steps WHERE (state IN ('offered', 'working') AND deadline_ms < ?)"
        " OR (state = 'working' AND heard_ms < ?)",
        (now, silent_since),
    ).fetchall()
    for row in overdue:
        # Read again: handling an earlier one may have changed this step.
        step = store.get_step(conn, row["step_id"])
        if step["state"] not in ("offered", "working"):
            continue
        late = step["deadline_ms"] < now
        silent = step["state"] == "working" and step["heard_ms"] < silent_since
        if not (late or silent):
            continue
        if step["state"] == "offered":
            _drop(hub, conn, step, "declined")
        elif _is_revising(step):
            stand_by_original(hub, conn, step)
        elif late:
            failed_delivery(hub, conn, step, None)
        else:
            seconds = constants.HEARTBEAT_TIMEOUT_MS // 1000
            failed_delivery(hub, conn, step, None, f"no heartbeat for {seconds} seconds")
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


NOT_RECORDED = ("This path was not recorded. Start a new task, or use scripted mode to "
                "explore freely.")


def not_recorded(hub: Hub, conn: sqlite3.Connection, agent: sqlite3.Row, task_id: str) -> None:
    """A replay has no answer for this step. Park that task only; nobody is penalised."""
    task = store.get_task(conn, task_id)
    holds = conn.execute(
        "SELECT 1 FROM steps WHERE task_id = ? AND agent_id = ? AND state = 'working'",
        (task_id, agent["agent_id"]),
    ).fetchone()
    leads = task and task["lead_id"] == agent["agent_id"] and task["state"] in (
        "planning", "reporting")
    # Only replays may be parked, so no agent can use this to stall a live task.
    if not task or task["mode"] != "replay" or not (holds or leads):
        raise Refused("you have nothing to replay on that task", 404)
    own = next((s for s in store.steps_of(conn, task_id)
                if s["agent_id"] == agent["agent_id"] and s["state"] == "working"), None)
    # An answer already challenged, or a verdict already given, is judged, never erased.
    if own and _is_revising(own):
        stand_by_original(hub, conn, own)
        return
    if own and own["earlier"]:
        _judge_earlier(hub, conn, own, "released")
        return
    for step in store.steps_of(conn, task_id):
        if step["state"] in OPEN_STATES:
            update(conn, "steps", "step_id", step["step_id"], state="released")
            hub.log(conn, "hub", "job_removed", "released", {"step_id": step["step_id"]})
    needs_person(hub, conn, task_id, NOT_RECORDED)
