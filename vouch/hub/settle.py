"""Turns check results into reputation. The only place jobs and penalties are recorded."""

import sqlite3

from vouch.core.contracts import CheckOutcome
from vouch.core.reputation.scoring import score_for_skill
from vouch.core.reputation.standing import JobOutcome, apply_identity_violation, record_job
from vouch.hub import controls, steps, store, vouching
from vouch.hub.db import update
from vouch.hub.state import Hub


def record(
    hub: Hub, conn: sqlite3.Connection, step: sqlite3.Row, outcome: JobOutcome, reason: str
) -> str | None:
    """Save one job result. Returns the agent's ID if this result quarantined it."""
    task = store.get_task(conn, step["task_id"])
    worker_id = store.current_id(conn, step["agent_id"])
    histories = store.load_histories(conn)
    reviews = store.load_reviews(conn)
    worker = histories[worker_id]
    was_quarantined = worker.quarantined
    issuer = None  # None means the hub gave the job
    if step["hired_by"]:
        issuer = histories.get(store.current_id(conn, step["hired_by"]))

    before = score_for_skill(worker, step["skill"], reviews, histories)
    proven = step["hirer_proven"]
    job = record_job(worker, step["step_id"], step["skill"], task["case_id"], outcome, issuer,
                     None if proven is None else bool(proven))
    conn.execute(
        "INSERT INTO jobs (job_id, agent_id, skill, case_id, outcome, counted)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        (job.job_id, step["agent_id"], job.skill, job.case_id, outcome.value, int(job.counted)),
    )
    passed = outcome is JobOutcome.PASSED
    update(conn, "steps", "step_id", step["step_id"], state="done" if passed else "failed",
           check_outcome=outcome.value, check_reason=reason)
    hub.log(conn, "hub", "check", reason, {
        "step_id": step["step_id"],
        "job": [job.job_id, step["agent_id"], job.skill, job.case_id, outcome.value,
                int(job.counted)],
        "agent_id": worker_id,
        "outcome": outcome.value,
        "counted": job.counted,
        "score_before": round(before, 4),
        "score_after": round(score_for_skill(worker, step["skill"], reviews, histories), 4),
    })
    vouching.after_job(hub, conn, worker_id, step["skill"], outcome)
    if worker.quarantined and not was_quarantined:
        controls.set_flags(hub, conn, worker_id, quarantined=1)
        row = store.get_agent(conn, worker_id)
        controls.alert(hub, conn, "quarantined after repeated bad results",
                       agent_id=worker_id, owner_id=row["owner_id"])
        return worker_id
    return None


def finalize(hub: Hub, conn: sqlite3.Connection, task_id: str) -> None:
    """The final verdict is in: check cause and fix separately, then move the task on."""
    worker = steps.live_step(conn, task_id, hub.worker_skill)
    verifier = steps.live_step(conn, task_id, hub.verifier_skill)
    to_release = []

    if worker["state"] == "submitted":  # already settled if only the verifier was replaced
        result = hub.task_type["check"](steps.contract_of(worker), steps.output_of(worker))
        to_release.append(
            record(hub, conn, worker, JobOutcome(result.outcome.value), result.reason)
        )
    verdict = hub.task_type["check"](steps.contract_of(verifier), steps.output_of(verifier))
    to_release.append(
        record(hub, conn, verifier, JobOutcome(verdict.outcome.value), verdict.reason)
    )

    worker_passed = steps.live_step(conn, task_id, hub.worker_skill) is not None
    if not worker_passed:
        # A new worker gets its own chance to revise, and needs a new verdict.
        update(conn, "tasks", "task_id", task_id, revised=0)
        if verdict.outcome is CheckOutcome.PASSED:
            update(conn, "steps", "step_id", verifier["step_id"], state="superseded")
    steps.move_on(hub, conn, task_id)
    for agent_id in filter(None, to_release):
        steps.release_agent_steps(hub, conn, agent_id, True, False, "quarantined")


def punish_identity(hub: Hub, conn: sqlite3.Connection, agent_id: str, reason: str) -> None:
    """For proven impersonation or self-review only."""
    agent_id = store.current_id(conn, agent_id)
    row = store.get_agent(conn, agent_id)
    skills = store.profile_of(row)["skills"]
    history = store.load_history(conn, row)
    apply_identity_violation(history, skills)
    conn.executemany(
        "INSERT INTO identity_violations (agent_id, skill) VALUES (?, ?)",
        [(agent_id, skill) for skill in skills],
    )
    controls.set_flags(hub, conn, agent_id, quarantined=1)
    hub.log(conn, "hub", "identity_violation", reason, {"agent_id": agent_id, "skills": skills})
    vouching.after_identity_abuse(hub, conn, agent_id)
    controls.alert(hub, conn, f"proven identity abuse: {reason}",
                   agent_id=agent_id, owner_id=row["owner_id"])
    steps.release_agent_steps(hub, conn, agent_id, True, False, "quarantined")
    _warn_about_siblings(hub, conn, row)


def _warn_about_siblings(hub: Hub, conn: sqlite3.Connection, abuser: sqlite3.Row) -> None:
    """Suspicion, not proof: a person is told and nobody else is penalised."""
    names = [
        row["name"] for row in store.current_agents(conn)
        if row["owner_id"] == abuser["owner_id"] and row["agent_id"] != abuser["agent_id"]
    ]
    if names:
        controls.alert(
            hub, conn,
            f"the owner of '{abuser['name']}' also has these agents: {', '.join(sorted(names))}",
            agent_id=abuser["agent_id"],
        )
