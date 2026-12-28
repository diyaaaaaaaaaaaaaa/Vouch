"""Read-only views for people and, later, the dashboard. No tokens, no keys."""

import json
import sqlite3

from vouch.core.activity_log import verify_log
from vouch.core.reputation.reviews import review_adjustment
from vouch.core.reputation.scoring import confidence, overall_score, score_for_skill
from vouch.core.reputation.standing import JobOutcome, on_probation, status
from vouch.hub import constants, controls, store, vouching, wording
from vouch.hub.audit import check_records
from vouch.hub.db import read_log
from vouch.hub.state import Hub, Refused


def reviews_of(conn: sqlite3.Connection, where: str, value: str) -> list[dict]:
    """The reason is the reviewer's own words, checked by nobody."""
    rows = conn.execute(
        "SELECT r.job_id, r.reviewer_id, r.reviewee_id, r.skill, r.value, r.reason,"
        " s.task_id, j.counted AS job_counted FROM reviews r"
        " JOIN steps s ON s.step_id = r.job_id JOIN jobs j ON j.job_id = r.job_id"
        f" WHERE {where} ORDER BY r.rowid",  # "where" is our own text, never a request's
        (value,),
    )
    return [{**dict(row), "job_counted": bool(row["job_counted"])} for row in rows]


def _review_points(conn: sqlite3.Connection, shown: list[dict]) -> dict[str, float]:
    """Job ID to how far its review moved that skill, on top of the reviews before it."""
    histories, reviews = store.load_histories(conn), store.load_reviews(conn)
    place = {review.job_id: number for number, review in enumerate(reviews)}
    points = {}
    for row in shown:
        number = place[row["job_id"]]
        review = reviews[number]
        history = histories[review.reviewee_id]
        before, after = (
            review_adjustment(history, review.skill, reviews[:count], histories)
            for count in (number, number + 1)
        )
        points[row["job_id"]] = round(after - before, 4)
    return points


def agent_view(conn: sqlite3.Connection, agent_id: str) -> dict:
    row = store.get_agent(conn, agent_id)
    if not row:
        raise Refused("unknown agent", 404)
    histories = store.load_histories(conn)
    reviews = store.load_reviews(conn)
    # An old ID shows the record of the key that replaced it.
    history = histories[store.current_id(conn, agent_id)]
    profile = store.profile_of(row)
    owner = conn.execute(
        "SELECT * FROM owners WHERE owner_id = ?", (row["owner_id"],)
    ).fetchone()
    skills = {}
    for skill in profile["skills"]:
        jobs = [job for job in history.jobs if job.counted and job.skill == skill]
        passed = sum(job.outcome is JobOutcome.PASSED for job in jobs)
        skills[skill] = {
            "score": round(score_for_skill(history, skill, reviews, histories), 1),
            "confidence": round(confidence(len(jobs)), 2),
            "on_probation": on_probation(history, skill),
            "passed": passed,
            "failed": len(jobs) - passed,
        }
    return {
        "profile": profile,  # the owner-signed part, exactly as signed
        "owner_signature": row["owner_signature"],
        "agent_signature": row["agent_signature"],
        "owner_name": owner["name"],
        "test_owner": bool(owner["is_test"]),
        "status": "revoked" if row["revoked_by"] else status(history).value,
        "overall_score": round(overall_score(history, reviews, histories), 1),
        "skills": skills,
        "uncounted_passes": sum(not job.counted for job in history.jobs),
        "reviews_received": [
            review for old_id in store.chain_ids(conn, store.current_id(conn, agent_id))
            for review in reviews_of(conn, "r.reviewee_id = ?", old_id)
        ],
        "registered_ms": row["registered_ms"],
        "paused_by": row["paused_by"],
        "revoked_by": row["revoked_by"],
        "replaces": row["replaces"],
        "replaced_by": row["replaced_by"],
        "vouchers": vouching.shown_for(conn, store.current_id(conn, agent_id)),
    }


def all_agents(conn: sqlite3.Connection) -> list[dict]:
    return [agent_view(conn, row["agent_id"]) for row in store.current_agents(conn)]


def all_tasks(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        "SELECT task_id, case_id, state, lead_id, probation, created_ms, mode, note"
        " FROM tasks ORDER BY rowid"
    )
    return [dict(row) for row in rows]


def task_view(conn: sqlite3.Connection, task_id: str) -> dict:
    task = store.get_task(conn, task_id)
    if not task:
        raise Refused("unknown task", 404)
    shown = ("step_id", "skill", "agent_id", "hired_by", "state", "attempt",
             "check_outcome", "check_reason", "mode")
    steps = [
        {
            **{name: step[name] for name in shown},
            "contract": json.loads(step["contract"]) if step["contract"] else None,
            "signed_output": json.loads(step["output"]) if step["output"] else None,
        }
        for step in store.steps_of(conn, task_id)
    ]
    runs = conn.execute("SELECT * FROM discovery_runs WHERE task_id = ? ORDER BY seq", (task_id,))
    reviews = reviews_of(conn, "s.task_id = ?", task_id)
    return {
        "task_id": task_id,
        "case_id": task["case_id"],
        "state": task["state"],
        "lead_id": task["lead_id"],
        "probation": bool(task["probation"]),
        "mode": task["mode"],  # live, replay or scripted, fixed at creation
        "note": task["note"],  # why it needs a person, in the hub's own words
        "reused": task["reused"],
        "created_ms": task["created_ms"],
        "reviews": reviews,
        "review_points": _review_points(conn, reviews),
        # Written by the lead and checked by nobody, so it is labelled as such.
        "report": {"text": task["report"], "verified": False} if task["report"] else None,
        "steps": steps,
        "choices": [
            {**dict(run), "candidates": json.loads(run["candidates"]),
             "top_choice": bool(run["top_choice"])}
            for run in runs
        ],
    }


def log_status(hub: Hub, conn: sqlite3.Connection) -> dict:
    """Two separate questions: is the log chain whole, and do the tables match it?"""
    entries = read_log(conn)
    chain = verify_log(entries, hub.db.saved_log_head())
    records = check_records(conn, entries)
    return {
        "ok": chain.ok and records.ok,
        "reason": chain.reason,  # about the log chain only
        "broken_index": chain.broken_index,
        "records": {"ok": records.ok, "reason": records.reason},
    }


def log_view(hub: Hub, conn: sqlite3.Connection, after: int) -> list[dict]:
    """Entries newer than "after", each with a sentence for people beside the saved fields."""
    words = wording.Words(hub, conn)
    return [
        entry | {"text": words.sentence(entry)}
        for entry in read_log(conn) if entry["index"] > after
    ]


def status_view(hub: Hub, conn: sqlite3.Connection) -> dict:
    """What every page needs: the mode, stop-all, and which agents are running."""
    since = hub.clock() - constants.LIVE_SESSION_MS
    rows = conn.execute(
        "SELECT DISTINCT agent_id FROM sessions WHERE closed = 0 AND last_seen_ms >= ?", (since,)
    )
    mode = controls.run_mode(conn)
    if hub.settings.view:  # a restarted hub's mode says nothing about how the copy was made
        tasks = [task for task in all_tasks(conn) if not task["probation"] and task["mode"]]
        mode = tasks[-1]["mode"] if tasks else "unknown"
    return {
        "view": hub.settings.view,
        "mode": mode,
        "stop_all": controls.stop_all_is_on(conn),
        "demo": hub.settings.demo,
        "online": [row["agent_id"] for row in rows],
    }


def history_view(conn: sqlite3.Connection, agent_id: str) -> list[dict]:
    """Every change to an agent's score, oldest first, taken from the log."""
    if not store.get_agent(conn, agent_id):
        raise Refused("unknown agent", 404)
    ids = set(store.chain_ids(conn, store.current_id(conn, agent_id)))
    changes = []
    for entry in read_log(conn):
        details = entry["details"]
        base = {"index": entry["index"], "time_ms": entry["time_ms"], "reason": entry["reason"]}
        if entry["action"] == "check" and details["job"][1] in ids:
            step = store.get_step(conn, details["step_id"])
            changes.append(base | {
                "kind": "job", "task_id": step["task_id"] if step else None,
                "skill": details["job"][2], "case_id": details["job"][3],
                "outcome": details["outcome"], "counted": details["counted"],
                "before": details["score_before"], "after": details["score_after"],
            })
        elif (entry["action"] == "vouch_end" and details["agent_id"] in ids
              and details["state"] == "penalised"):
            changes.append(base | {"kind": "vouch_penalty", "skill": details["skill"],
                                   "before": details["score_before"],
                                   "after": details["score_after"]})
        elif entry["action"] == "identity_violation" and details["agent_id"] in ids:
            changes.append(base | {"kind": "identity_violation"})
        elif entry["action"] == "review" and details["review"][2] in ids:
            changes.append(base | {"kind": "review", "value": details["value"],
                                   "reviewer_id": details["review"][1]})
    return changes


def story_view(hub: Hub, conn: sqlite3.Connection, task_id: str) -> dict:
    """The problem, what code measured, and this task's log entries in order."""
    task = store.get_task(conn, task_id)
    if not task:
        raise Refused("unknown task", 404)
    steps = store.steps_of(conn, task_id)
    step_ids = {step["step_id"] for step in steps}
    events = [
        entry for entry in read_log(conn)
        if entry["details"].get("task_id") == task_id or entry["details"].get("step_id") in step_ids
    ]
    # Only judged work is measured, so reading this cannot test an unsent answer.
    claims, fix = [], None
    for step in steps:
        if step["state"] in ("done", "failed") and step["output"]:
            output = json.loads(step["output"])["body"]["output"]
            if step["skill"] == hub.worker_skill:
                claims.append(output)
            elif step["skill"] == hub.verifier_skill and step["state"] == "done":
                fix = output
    claims += [e["details"]["claim"] for e in events if e["action"] == "revision"
               and "claim" in e["details"] and task["state"] in ("reporting", "approval",
                                                                 "approved", "rejected")]
    return hub.task_type["story"](task["case_id"], claims, fix) | {"events": events}
