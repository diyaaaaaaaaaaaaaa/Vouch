"""Registration, key replacement, and what people may do to an agent."""

import json
import sqlite3

from vouch.core.identity.registration import verify_registration, verify_replacement
from vouch.core.identity.usernames import validate_username
from vouch.hub import controls, sessions, steps, store
from vouch.hub.auth import Actor
from vouch.hub.db import SqlNonceStore, update
from vouch.hub.state import Hub, Refused


def _known_ids(hub: Hub, conn: sqlite3.Connection) -> set[str]:
    """Every agent ID ever registered, plus the hub's, which no agent may take."""
    return {row["agent_id"] for row in conn.execute("SELECT agent_id FROM agents")} | {hub.hub_id}


def _known_skills(hub: Hub) -> set[str]:
    return set(hub.task_type["skills"])


def _known_permissions(hub: Hub) -> set[str]:
    return {action for rules in hub.task_type["skills"].values() for action in rules.allowed_actions}


def _insert(hub: Hub, conn: sqlite3.Connection, body: dict, registered_ms: int) -> None:
    profile = body["profile"]
    conn.execute(
        "INSERT INTO agents (agent_id, owner_id, name, profile, owner_signature,"
        " agent_signature, replaces, registered_ms) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (
            profile["agent_id"], profile["owner_id"], profile["name"], json.dumps(profile),
            body["owner_signature"], body["agent_signature"], profile.get("replaces"),
            registered_ms,
        ),
    )


def _require_signed_by_caller(actor: Actor, body: dict) -> None:
    profile = body.get("profile")
    if actor.role != "owner" or not isinstance(profile, dict):
        raise Refused("an owner must sign in and send a profile", 400)
    if profile.get("owner_id") != actor.owner_id:
        raise Refused("the profile names a different owner")


def register(hub: Hub, conn: sqlite3.Connection, actor: Actor, body: dict) -> str:
    _require_signed_by_caller(actor, body)
    result = verify_registration(
        body["profile"], body.get("owner_signature"), body.get("agent_signature"),
        hub.clock(), SqlNonceStore(conn), _known_ids(hub, conn), _known_skills(hub),
        _known_permissions(hub),
    )
    if not result.ok:
        raise Refused(result.reason, 400)
    name = body["profile"]["name"]
    names = [row["name"] for row in store.current_agents(conn)]
    name_check = validate_username(name, names)
    if not name_check.ok:
        raise Refused(name_check.reason, 400)
    _apply_quarantined_owner_rule(conn, actor.owner_id)
    _insert(hub, conn, body, hub.clock())
    agent_id = body["profile"]["agent_id"]
    hub.log(conn, actor.name, "register", f"registered {name}", {"agent_id": agent_id})
    return agent_id


def _apply_quarantined_owner_rule(conn: sqlite3.Connection, owner_id: str) -> None:
    """A quarantined agent's owner cannot simply start again with a fresh one."""
    quarantined = conn.execute(
        "SELECT 1 FROM agents WHERE owner_id = ? AND quarantined = 1 AND replaced_by IS NULL",
        (owner_id,),
    ).fetchone()
    if not quarantined:
        return
    owner = conn.execute("SELECT * FROM owners WHERE owner_id = ?", (owner_id,)).fetchone()
    if not owner["registration_allowed"]:
        raise Refused("you have a quarantined agent: the operator must allow another")
    update(conn, "owners", "owner_id", owner_id, registration_allowed=0)  # one use


def replace(hub: Hub, conn: sqlite3.Connection, actor: Actor, old_id: str, body: dict) -> str:
    """A new key for the same agent: history, standing and name all carry over."""
    _require_signed_by_caller(actor, body)
    old = _controlled_agent(conn, actor, old_id)
    if old["replaced_by"]:
        raise Refused("that agent was already replaced", 409)
    if old["revoked_by"] == "operator":
        raise Refused("the operator revoked this agent; it cannot be replaced")
    result = verify_replacement(
        body["profile"], body.get("owner_signature"), body.get("agent_signature"),
        hub.clock(), SqlNonceStore(conn), _known_ids(hub, conn), _known_skills(hub),
        _known_permissions(hub),
    )
    if not result.ok:
        raise Refused(result.reason, 400)
    profile = body["profile"]
    old_skills = set(store.profile_of(old)["skills"])
    if profile["replaces"] != old_id or profile["name"] != old["name"]:
        raise Refused("a replacement names the old ID and keeps its username", 400)
    if not old_skills <= set(profile["skills"]):
        raise Refused("a replacement cannot drop skills and the record that goes with them", 400)

    _insert(hub, conn, body, old["registered_ms"])
    new_id = profile["agent_id"]
    update(conn, "agents", "agent_id", new_id, quarantine_from=old["quarantine_from"],
           probation_issued=old["probation_issued"])
    controls.set_flags(hub, conn, new_id, paused_by=old["paused_by"],
                       quarantined=old["quarantined"])
    sessions.close_all(conn, old_id)
    update(conn, "agents", "agent_id", old_id, replaced_by=new_id)
    controls.set_flags(hub, conn, old_id, revoked_by=old["revoked_by"] or "owner")
    steps.move_tasks_to_new_key(hub, conn, old_id, new_id)  # before releasing the old ID
    steps.release_agent_steps(hub, conn, old_id, False, True, "replaced by its owner")
    hub.log(conn, actor.name, "replace_key", "owner approved a new key",
            {"old": old_id, "new": new_id})
    return new_id


def _controlled_agent(conn: sqlite3.Connection, actor: Actor, agent_id: str) -> sqlite3.Row:
    agent = store.get_agent(conn, agent_id)
    if not agent:
        raise Refused("unknown agent", 404)
    if actor.role != "operator" and agent["owner_id"] != actor.owner_id:
        raise Refused("you may only control your own agents")
    return agent


def pause(hub: Hub, conn: sqlite3.Connection, actor: Actor, agent_id: str) -> None:
    agent = _controlled_agent(conn, actor, agent_id)
    if agent["paused_by"] == "operator" and actor.role != "operator":
        raise Refused("the operator already paused this agent")
    controls.set_flags(hub, conn, agent_id, paused_by=actor.role)
    hub.log(conn, actor.name, "pause", "paused by a person", {"agent_id": agent_id})
    steps.release_agent_steps(hub, conn, agent_id, False, actor.role == "owner", "paused by owner")


def resume(hub: Hub, conn: sqlite3.Connection, actor: Actor, agent_id: str) -> None:
    agent = _controlled_agent(conn, actor, agent_id)
    if agent["paused_by"] == "operator" and actor.role != "operator":
        raise Refused("only the operator can lift the operator's pause")
    controls.set_flags(hub, conn, agent_id, paused_by=None)
    hub.log(conn, actor.name, "resume", "resumed by a person", {"agent_id": agent_id})


def revoke(hub: Hub, conn: sqlite3.Connection, actor: Actor, agent_id: str) -> None:
    agent = _controlled_agent(conn, actor, agent_id)
    if agent["revoked_by"] == "operator":
        raise Refused("already revoked by the operator", 409)
    controls.set_flags(hub, conn, agent_id, revoked_by=actor.role)
    sessions.close_all(conn, agent_id)
    hub.log(conn, actor.name, "revoke", "key revoked by a person", {"agent_id": agent_id})
    # An owner's revocation cannot withdraw work already handed in: it is still judged.
    owner = actor.role == "owner"
    steps.release_agent_steps(hub, conn, agent_id, not owner, owner, "revoked by owner")


def release(hub: Hub, conn: sqlite3.Connection, agent_id: str) -> None:
    """Operator only. Scores stay; only the 5-job quarantine window starts again."""
    agent = store.get_agent(conn, agent_id)
    if not agent or not agent["quarantined"]:
        raise Refused("that agent is not quarantined", 409)
    jobs_so_far = len(store.load_history(conn, agent).jobs)
    update(conn, "agents", "agent_id", agent_id, quarantine_from=jobs_so_far)
    controls.set_flags(hub, conn, agent_id, quarantined=0)
    hub.log(conn, "operator", "release", "released from quarantine", {"agent_id": agent_id})


def allow_owner(hub: Hub, conn: sqlite3.Connection, owner_id: str) -> None:
    if not conn.execute("SELECT 1 FROM owners WHERE owner_id = ?", (owner_id,)).fetchone():
        raise Refused("unknown owner", 404)
    update(conn, "owners", "owner_id", owner_id, registration_allowed=1)
    hub.log(conn, "operator", "allow_owner", "may register one more agent", {"owner": owner_id})


def set_stop_all(hub: Hub, conn: sqlite3.Connection, on: bool) -> None:
    was_on = controls.stop_all_is_on(conn)
    conn.execute("INSERT OR REPLACE INTO settings VALUES ('stop_all', ?)", ("on" if on else "off",))
    hub.log(conn, "operator", "stop_all" if on else "resume_all", "operator control")
    if was_on and not on:
        steps.restart_deadlines(hub, conn)
