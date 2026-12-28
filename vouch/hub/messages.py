"""Every agent action arrives here, so the identity checks happen in one place."""

import sqlite3

from vouch.core.identity.messages import is_delivered_by, verify_message
from vouch.hub import constants, controls, sessions, settle, steps, tasks, vouching
from vouch.hub.db import SqlNonceStore
from vouch.hub.state import Hub, Refused, Reply


def _dispatch(hub: Hub, conn: sqlite3.Connection, agent: sqlite3.Row, message: dict) -> Reply:
    body = message["body"]
    step_id = str(body.get("step_id"))
    match message["type"]:
        case "accept":
            steps.accept(hub, conn, agent, step_id)
        case "decline":
            steps.decline(hub, conn, agent, step_id, str(body.get("reason"))[:constants.MAX_REASON])
        case "submit":
            return steps.submit(hub, conn, agent, body, message)
        case "waiting":
            if "task_id" in body:
                steps.lead_waiting_on_ai(hub, conn, agent, str(body["task_id"]))
            else:
                steps.waiting_on_ai(hub, conn, agent, step_id)
        case "heartbeat":
            steps.heartbeat(hub, conn, agent)
        case "plan":
            tasks.plan(hub, conn, agent, body)
        case "report":
            return tasks.report(hub, conn, agent, body)
        case "not_recorded":
            steps.not_recorded(hub, conn, agent, str(body.get("task_id")))
        case "reused_recording":
            tasks.note_reused(hub, conn, agent, body)
        case "give_up":
            tasks.give_up(hub, conn, agent, body)
        case "vouch":
            vouching.give(hub, conn, agent, body)
        case "review":
            return tasks.review(hub, conn, agent, body)
        case _:
            raise Refused("unknown message type", 400)
    return Reply()


def handle_message(
    hub: Hub, conn: sqlite3.Connection, token: str, message: dict, delivery: str
) -> Reply:
    """The nonce, the change and the log entry are saved together or not at all."""
    agent = sessions.agent_for_token(hub, conn, token)
    agent_id = agent["agent_id"]
    # A token alone proves nothing, so nobody is penalised without this signature.
    if not is_delivered_by(message, delivery, agent_id):
        reason = "no valid delivery signature from this session's agent"
        controls.alert(hub, conn, f"{reason}: its session token may be stolen",
                       agent_id=agent_id, owner_id=agent["owner_id"])
        return Reply(401, {"reason": reason})
    check = verify_message(message, agent_id, hub.clock(), SqlNonceStore(conn))
    if check.impersonation:
        settle.punish_identity(hub, conn, agent_id, check.reason)
        return Reply(403, {"reason": check.reason})
    if not check.ok:
        hub.log(conn, agent_id, "refused_message", check.reason)
        return Reply(400, {"reason": check.reason})

    # A savepoint lets a refused action be undone while its nonce stays used.
    conn.execute("SAVEPOINT action")
    try:
        if message["recipient"] != hub.hub_id:
            raise Refused("message is not addressed to this hub", 400)
        controls.require_may_act(conn, agent)
        reply = _dispatch(hub, conn, agent, message)
    except Refused as refused:
        conn.execute("ROLLBACK TO action")
        hub.log(conn, agent_id, "refused_action", refused.reason, {"type": message["type"]})
        reply = Reply(refused.status, {"reason": refused.reason})
    conn.execute("RELEASE action")
    return reply
