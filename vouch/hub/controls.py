"""The one gate every agent action passes through, and alerts for people."""

import sqlite3

from vouch.hub.state import Hub, Refused


def stop_all_is_on(conn: sqlite3.Connection) -> bool:
    row = conn.execute("SELECT value FROM settings WHERE name = 'stop_all'").fetchone()
    return bool(row) and row["value"] == "on"


def why_blocked(conn: sqlite3.Connection, agent: sqlite3.Row) -> str | None:
    if stop_all_is_on(conn):
        return "the operator has stopped everything"
    if agent["revoked_by"] or agent["replaced_by"]:
        return "this agent's key is revoked"
    if agent["quarantined"]:
        return "this agent is quarantined"
    if agent["paused_by"]:
        return "this agent is paused"
    return None


def require_may_act(conn: sqlite3.Connection, agent: sqlite3.Row) -> None:
    reason = why_blocked(conn, agent)
    if reason:
        raise Refused(reason)


def alert(
    hub: Hub,
    conn: sqlite3.Connection,
    text: str,
    agent_id: str | None = None,
    owner_id: str | None = None,
) -> None:
    """owner_id None means only the operator sees it."""
    conn.execute(
        "INSERT INTO alerts (owner_id, agent_id, text, at_ms) VALUES (?, ?, ?, ?)",
        (owner_id, agent_id, text, hub.clock()),
    )
    hub.log(conn, "hub", "alert", text, {"agent_id": agent_id})
