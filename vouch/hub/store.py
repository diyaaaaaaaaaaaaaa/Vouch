"""Reads rows and turns them into the core's History and Review objects."""

import json
import sqlite3

from vouch.core.reputation import vouching
from vouch.core.reputation.reviews import Review
from vouch.core.reputation.standing import History, Job, JobOutcome


def get_agent(conn: sqlite3.Connection, agent_id: str) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM agents WHERE agent_id = ?", (agent_id,)).fetchone()


def current_agents(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """Agents that have not been replaced by a new key."""
    return conn.execute("SELECT * FROM agents WHERE replaced_by IS NULL").fetchall()


def current_id(conn: sqlite3.Connection, agent_id: str) -> str:
    """Follow replacements to the ID in use now."""
    row = get_agent(conn, agent_id)
    while row and row["replaced_by"]:
        row = get_agent(conn, row["replaced_by"])
    return row["agent_id"] if row else agent_id


def chain_ids(conn: sqlite3.Connection, agent_id: str) -> list[str]:
    """This ID and every ID it replaced."""
    ids = []
    row = get_agent(conn, agent_id)
    while row:
        ids.append(row["agent_id"])
        row = get_agent(conn, row["replaces"]) if row["replaces"] else None
    return ids


def profile_of(row: sqlite3.Row) -> dict:
    return json.loads(row["profile"])


def load_history(conn: sqlite3.Connection, row: sqlite3.Row) -> History:
    """A replacement keeps everything its old IDs did, good and bad."""
    ids = chain_ids(conn, row["agent_id"])
    marks = ", ".join("?" * len(ids))
    jobs = conn.execute(f"SELECT * FROM jobs WHERE agent_id IN ({marks}) ORDER BY seq", ids)
    violations = conn.execute(
        f"SELECT skill FROM identity_violations WHERE agent_id IN ({marks}) ORDER BY seq", ids
    )
    backed = conn.execute(
        f"SELECT skill FROM vouches WHERE newcomer_id IN ({marks}) AND state != ?",
        (*ids, vouching.PENALISED),
    )
    paid_for = conn.execute(
        f"SELECT skill FROM vouches WHERE voucher_id IN ({marks}) AND state = ?",
        (*ids, vouching.PENALISED),
    )
    return History(
        backed_skills=[v["skill"] for v in backed],
        vouch_penalties=[v["skill"] for v in paid_for],
        agent_id=row["agent_id"],
        owner_id=row["owner_id"],
        jobs=[
            Job(j["job_id"], j["skill"], j["case_id"], JobOutcome(j["outcome"]), bool(j["counted"]))
            for j in jobs
        ],
        identity_violations=[v["skill"] for v in violations],
        paused=row["paused_by"] is not None,
        quarantined=bool(row["quarantined"]),
        revoked=row["revoked_by"] is not None,
        quarantine_from=row["quarantine_from"],
    )


def load_histories(conn: sqlite3.Connection) -> dict[str, History]:
    return {row["agent_id"]: load_history(conn, row) for row in current_agents(conn)}


def load_reviews(conn: sqlite3.Connection) -> list[Review]:
    return [
        Review(
            current_id(conn, r["reviewer_id"]),
            current_id(conn, r["reviewee_id"]),
            r["job_id"],
            r["skill"],
            r["value"],
        )
        for r in conn.execute("SELECT * FROM reviews ORDER BY rowid")
    ]


def get_task(conn: sqlite3.Connection, task_id: str) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM tasks WHERE task_id = ?", (task_id,)).fetchone()


def get_step(conn: sqlite3.Connection, step_id: str) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM steps WHERE step_id = ?", (step_id,)).fetchone()


def steps_of(conn: sqlite3.Connection, task_id: str) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM steps WHERE task_id = ? ORDER BY rowid", (task_id,)
    ).fetchall()
