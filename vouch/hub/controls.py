"""The one gate every agent action passes through, and alerts for people."""

import sqlite3

from vouch.hub import constants
from vouch.hub.db import update
from vouch.hub.state import Hub, Refused


def stop_all_is_on(conn: sqlite3.Connection) -> bool:
    row = conn.execute("SELECT value FROM settings WHERE name = 'stop_all'").fetchone()
    return bool(row) and row["value"] == "on"


def run_mode(conn: sqlite3.Connection) -> str:
    row = conn.execute("SELECT value FROM settings WHERE name = 'mode'").fetchone()
    return row["value"] if row else constants.DEFAULT_MODE


def set_run_mode(hub: Hub, conn: sqlite3.Connection, mode: object) -> None:
    """Only the operator calls this. Tasks already created keep their mode."""
    if mode not in constants.MODES:
        raise Refused(f"mode must be one of {', '.join(constants.MODES)}", 400)
    conn.execute("INSERT OR REPLACE INTO settings (name, value) VALUES ('mode', ?)", (mode,))
    hub.log(conn, "operator", "set_mode", f"new tasks are {mode}")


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
    """owner_id None means only the operator sees it.

    A repeat becomes a count, so a stolen token cannot bury other alerts.
    The log still records every occurrence.
    """
    repeat = conn.execute(
        "UPDATE alerts SET count = count + 1, at_ms = ? "
        "WHERE owner_id IS ? AND agent_id IS ? AND text = ?",
        (hub.clock(), owner_id, agent_id, text),
    )
    if not repeat.rowcount:
        conn.execute(
            "INSERT INTO alerts (owner_id, agent_id, text, at_ms) VALUES (?, ?, ?, ?)",
            (owner_id, agent_id, text, hub.clock()),
        )
    hub.log(conn, "hub", "alert", text, {"agent_id": agent_id})


def set_flags(hub: Hub, conn: sqlite3.Connection, agent_id: str, **values: object) -> None:
    """Pause, quarantine and revoke state, logged so /log/verify can compare it."""
    update(conn, "agents", "agent_id", agent_id, **values)
    hub.log(conn, "hub", "agent_state", "agent state changed",
            {"agent_id": agent_id, "set": values})
