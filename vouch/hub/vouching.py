"""Saves vouches and settles them when the newcomer's work is judged."""

import sqlite3

from vouch.core.reputation import vouching as rules
from vouch.core.reputation.scoring import score_for_skill
from vouch.core.reputation.standing import JobOutcome
from vouch.hub import constants, store
from vouch.hub.db import update
from vouch.hub.state import Hub, Refused


def _of(conn: sqlite3.Connection, column: str, agent_id: str) -> list[sqlite3.Row]:
    """Vouches where this agent, under any of its keys, is the voucher or the newcomer."""
    ids = store.chain_ids(conn, agent_id)
    marks = ", ".join("?" * len(ids))
    return conn.execute(
        f"SELECT * FROM vouches WHERE {column} IN ({marks}) ORDER BY seq", ids
    ).fetchall()


def give(hub: Hub, conn: sqlite3.Connection, agent: sqlite3.Row, body: dict) -> None:
    """The voucher's own signed message. There is deliberately no way to withdraw it."""
    if set(body) != {"newcomer_id", "skill", "reason"}:
        raise Refused("a vouch holds only newcomer_id, skill and reason", 400)
    skill, reason = body["skill"], body["reason"]
    if not isinstance(reason, str) or not 0 < len(reason.strip()) <= constants.MAX_REASON:
        raise Refused(f"reason must be 1 to {constants.MAX_REASON} characters of text", 400)
    newcomer_id = store.current_id(conn, str(body["newcomer_id"]))
    newcomer = store.get_agent(conn, newcomer_id)
    if not newcomer or skill not in store.profile_of(newcomer)["skills"]:
        raise Refused("there is no such newcomer with that skill", 404)

    histories = store.load_histories(conn)
    voucher = histories[agent["agent_id"]]
    result = rules.validate_vouch(
        voucher,
        histories[newcomer_id],
        skill,
        score_for_skill(voucher, skill, store.load_reviews(conn), histories),
        sum(row["state"] == rules.OPEN for row in _of(conn, "voucher_id", agent["agent_id"])),
        any(row["skill"] == skill for row in _of(conn, "newcomer_id", newcomer_id)),
    )
    if not result.ok:
        raise Refused(result.reason, 409)
    record = [agent["agent_id"], newcomer_id, skill, reason.strip()]
    conn.execute(
        "INSERT INTO vouches (voucher_id, newcomer_id, skill, reason, state)"
        " VALUES (?, ?, ?, ?, ?)",
        (*record, rules.OPEN),
    )
    hub.log(conn, agent["agent_id"], "vouch", reason.strip(),
            {"agent_id": newcomer_id, "skill": skill, "vouch": record})


def after_job(
    hub: Hub, conn: sqlite3.Connection, newcomer_id: str, skill: str, outcome: JobOutcome
) -> None:
    for vouch in _of(conn, "newcomer_id", newcomer_id):
        if vouch["skill"] == skill and vouch["state"] == rules.OPEN:
            history = store.load_histories(conn)[store.current_id(conn, newcomer_id)]
            jobs = sum(job.skill == skill for job in history.jobs)
            state = rules.state_after_job(jobs, outcome)
            if state != rules.OPEN:
                why = ("the newcomer's work was rejected" if state == rules.PENALISED
                       else "the newcomer finished its first jobs without a penalty")
                _end(hub, conn, vouch, state, why)


def after_identity_abuse(hub: Hub, conn: sqlite3.Connection, newcomer_id: str) -> None:
    for vouch in _of(conn, "newcomer_id", newcomer_id):
        if vouch["state"] == rules.OPEN:
            _end(hub, conn, vouch, rules.PENALISED, "the newcomer was proven to abuse identity")


def _voucher_score(conn: sqlite3.Connection, voucher_id: str, skill: str) -> float:
    histories = store.load_histories(conn)
    history = histories[voucher_id]
    return round(score_for_skill(history, skill, store.load_reviews(conn), histories), 4)


def _end(
    hub: Hub, conn: sqlite3.Connection, vouch: sqlite3.Row, state: str, why: str
) -> None:
    voucher_id = store.current_id(conn, vouch["voucher_id"])
    before = _voucher_score(conn, voucher_id, vouch["skill"])
    update(conn, "vouches", "seq", vouch["seq"], state=state)
    hub.log(conn, "hub", "vouch_end", why, {
        "agent_id": voucher_id,
        "newcomer_id": vouch["newcomer_id"],
        "skill": vouch["skill"],
        "state": state,
        "score_before": before,
        "score_after": _voucher_score(conn, voucher_id, vouch["skill"]),
    })


def shown_for(conn: sqlite3.Connection, agent_id: str) -> list[dict]:
    """Who stands behind this agent now, for its card."""
    return [
        {"skill": row["skill"], "state": row["state"],
         "agent_id": store.current_id(conn, row["voucher_id"]),
         "name": store.get_agent(conn, row["voucher_id"])["name"]}
        for row in _of(conn, "newcomer_id", agent_id)
        if row["state"] != rules.PENALISED
    ]
