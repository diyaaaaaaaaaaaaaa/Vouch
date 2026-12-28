"""Signed agent sessions. Two live sessions for one agent mean its key is shared."""

import secrets
import sqlite3

from vouch.core.identity.messages import verify_message
from vouch.hub import constants, controls, steps, store, tasks
from vouch.hub.auth import hash_token
from vouch.hub.db import SqlNonceStore, update
from vouch.hub.state import Hub, Refused, Reply


def open_session(hub: Hub, conn: sqlite3.Connection, message: dict) -> Reply:
    sender = message.get("sender")
    agent = store.get_agent(conn, sender) if isinstance(sender, str) else None
    if agent is None:
        raise Refused("unknown agent", 401)
    check = verify_message(message, sender, hub.clock(), SqlNonceStore(conn))
    right_kind = message.get("type") == "session_open" and message.get("recipient") == hub.hub_id
    if not check.ok or not right_kind:
        # Suspicion only: anyone can send junk in an agent's name. A person is told.
        reason = check.reason or "not a session request for this hub"
        controls.alert(hub, conn, f"refused session: {reason}",
                       agent_id=sender, owner_id=agent["owner_id"])
        return Reply(401, {"reason": reason})
    if agent["revoked_by"] or agent["replaced_by"]:
        raise Refused("this agent's key is revoked")

    live_since = hub.clock() - constants.LIVE_SESSION_MS
    live = conn.execute(
        "SELECT 1 FROM sessions WHERE agent_id = ? AND closed = 0 AND last_seen_ms >= ?",
        (sender, live_since),
    ).fetchone()
    close_all(conn, sender)
    if live:
        _pause_for_second_session(hub, conn, agent)
        return Reply(409, {"reason": "a second live session: the agent is now paused"})
    token = secrets.token_urlsafe(32)
    conn.execute(
        "INSERT INTO sessions (token_hash, agent_id, last_seen_ms) VALUES (?, ?, ?)",
        (hash_token(token), sender, hub.clock()),
    )
    hub.log(conn, sender, "session_open", "signed session opened")
    _issue_first_probation(hub, conn, agent)
    return Reply(200, {"token": token})


def _issue_first_probation(hub: Hub, conn: sqlite3.Connection, agent: sqlite3.Row) -> None:
    """A newly registered agent gets its probation without waiting for the operator."""
    if agent["probation_issued"] or controls.why_blocked(conn, agent):
        return  # if blocked now, the next session tries again
    tasks.issue_probation(hub, conn, agent["agent_id"])
    update(conn, "agents", "agent_id", agent["agent_id"], probation_issued=1)


def _pause_for_second_session(hub: Hub, conn: sqlite3.Connection, agent: sqlite3.Row) -> None:
    controls.set_flags(hub, conn, agent["agent_id"], paused_by="safety")
    controls.alert(hub, conn, "paused: a second live session used this agent's key",
                   agent_id=agent["agent_id"], owner_id=agent["owner_id"])
    # A safety pause never adds a penalty.
    steps.release_agent_steps(hub, conn, agent["agent_id"], False, False, "safety pause")


def close_all(conn: sqlite3.Connection, agent_id: str) -> None:
    conn.execute("UPDATE sessions SET closed = 1 WHERE agent_id = ?", (agent_id,))


def close_session(
    hub: Hub, conn: sqlite3.Connection, token: str, message: dict | None
) -> Reply:
    """A token alone must not end a session: a stolen one could silence a working agent."""
    row = conn.execute(
        "SELECT agent_id FROM sessions WHERE token_hash = ? AND closed = 0", (hash_token(token),)
    ).fetchone()
    if not row:
        raise Refused("no open session", 401)
    agent = store.get_agent(conn, row["agent_id"])
    signed = (
        isinstance(message, dict)
        and verify_message(message, row["agent_id"], hub.clock(), SqlNonceStore(conn)).ok
        and message["type"] == "session_close"
        and message["recipient"] == hub.hub_id
    )
    if not signed:
        reason = "closing a session needs a signature from the agent's own key"
        controls.alert(hub, conn, f"refused to close a session: {reason}",
                       agent_id=agent["agent_id"], owner_id=agent["owner_id"])
        return Reply(401, {"reason": reason})
    conn.execute("UPDATE sessions SET closed = 1 WHERE token_hash = ?", (hash_token(token),))
    return Reply()


def agent_for_token(hub: Hub, conn: sqlite3.Connection, token: str) -> sqlite3.Row:
    """Also notes that the session is still alive."""
    row = conn.execute(
        "SELECT * FROM sessions WHERE token_hash = ? AND closed = 0", (hash_token(token),)
    ).fetchone()
    if not row:
        raise Refused("no open session", 401)
    update(conn, "sessions", "token_hash", row["token_hash"], last_seen_ms=hub.clock())
    return store.get_agent(conn, row["agent_id"])
