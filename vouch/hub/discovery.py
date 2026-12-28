"""Ranks eligible agents for a skill and keeps the numbers behind each choice."""

import json
import sqlite3

from vouch.core.reputation.scoring import score_for_skill
from vouch.core.reputation.standing import History, JobOutcome, on_probation
from vouch.hub import constants, store
from vouch.hub.state import Hub


def pass_rate(history: History) -> float:
    recent = [job for job in history.jobs if job.counted][-constants.PASS_RATE_WINDOW:]
    if not recent:
        return constants.NO_JOBS_PASS_RATE
    return 100 * sum(job.outcome is JobOutcome.PASSED for job in recent) / len(recent)


def current_jobs(conn: sqlite3.Connection, agent_id: str) -> int:
    return conn.execute(
        "SELECT COUNT(*) FROM steps WHERE agent_id = ? AND state IN ('offered', 'working')",
        (agent_id,),
    ).fetchone()[0]


def _already_tried(conn: sqlite3.Connection, task_id: str, skill: str) -> set[str]:
    rows = conn.execute(
        "SELECT agent_id FROM steps WHERE task_id = ? AND skill = ? "
        "AND state IN ('failed', 'declined')",
        (task_id, skill),
    )
    return {store.current_id(conn, row["agent_id"]) for row in rows}


def _lead_of(conn: sqlite3.Connection, task_id: str) -> str | None:
    task = store.get_task(conn, task_id)
    if not task or not task["lead_id"]:
        return None
    return store.current_id(conn, task["lead_id"])


def _is_eligible(hub: Hub, agent: sqlite3.Row, history: History, skill: str) -> bool:
    profile = store.profile_of(agent)
    needed = set(hub.task_type["skills"][skill].allowed_actions)
    return (
        skill in profile["skills"]
        and needed <= set(profile["permissions"])
        and not (agent["paused_by"] or agent["quarantined"] or agent["revoked_by"])
        # Probation agents get only the small tasks the hub issues.
        and not on_probation(history, skill)
    )


def rank(
    hub: Hub,
    conn: sqlite3.Connection,
    skill: str,
    task_id: str,
    excluded_owners: set[str] | None = None,
) -> list[dict]:
    """Best first. may_choose marks who is close enough to the top to be hired."""
    histories = store.load_histories(conn)
    reviews = store.load_reviews(conn)
    tried = _already_tried(conn, task_id, skill)
    lead = None if skill == hub.lead_skill else _lead_of(conn, task_id)
    candidates = []
    for agent in store.current_agents(conn):
        history = histories[agent["agent_id"]]
        if agent["agent_id"] == lead:  # it would be judging, and reviewing, itself
            continue
        if agent["agent_id"] in tried or agent["owner_id"] in (excluded_owners or set()):
            continue
        if not _is_eligible(hub, agent, history, skill):
            continue
        jobs = current_jobs(conn, agent["agent_id"])
        skill_points = score_for_skill(history, skill, reviews, histories)
        rate = pass_rate(history)
        availability = 100 / (1 + jobs)
        total = (
            constants.RANK_SKILL_SCORE * skill_points
            + constants.RANK_PASS_RATE * rate
            + constants.RANK_AVAILABILITY * availability
        )
        candidates.append({
            "agent_id": agent["agent_id"],
            "name": agent["name"],
            "owner_id": agent["owner_id"],
            "score": round(total, 4),
            "skill_score": round(skill_points, 4),
            "pass_rate": round(rate, 4),
            "availability": round(availability, 4),
            "current_jobs": jobs,
            "registered_ms": agent["registered_ms"],
        })
    candidates.sort(key=lambda c: (-c["score"], c["current_jobs"], c["registered_ms"]))
    for candidate in candidates:
        candidate["may_choose"] = (
            candidates[0]["score"] - candidate["score"] <= constants.CHOICE_MARGIN
        )
    return candidates


def record_choice(
    hub: Hub,
    conn: sqlite3.Connection,
    task_id: str,
    skill: str,
    candidates: list[dict],
    chosen_id: str,
    reason: str,
    chooser: str,
) -> None:
    top = chosen_id == candidates[0]["agent_id"]
    conn.execute(
        "INSERT INTO discovery_runs (task_id, skill, at_ms, candidates, chosen_id, reason,"
        " top_choice) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (task_id, skill, hub.clock(), json.dumps(candidates), chosen_id, reason, int(top)),
    )
    action = "choose_top_ranked" if top else "choose_not_top_ranked"
    details = {"task_id": task_id, "skill": skill, "chosen": chosen_id, "candidates": candidates}
    hub.log(conn, chooser, action, reason, details)
