"""Sign-in, registration, sessions, replacement and roles, including abuse."""

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from vouch.client.agent_client import AgentClient, HubRefused
from vouch.client.owner import OwnerClient
from vouch.core.identity.keys import generate_keypair
from vouch.core.identity.registration import sign_registration
from vouch.demo.roster import PERMISSIONS


def clone(world, client: AgentClient) -> AgentClient:
    """A second program holding the same key, such as a thief."""
    return AgentClient(client.key, client.hub_id, world.http, clock=world.clock)


def test_hub_listens_only_on_this_computer_by_default(world):
    assert world.settings.host == "127.0.0.1"


def test_register_and_show_profile(world):
    world.add_agent("cause-one", "root-cause")
    profile = world.profile("cause-one")
    assert profile["status"] == "probation" and profile["test_owner"]
    assert profile["overall_score"] == 25 and profile["skills"]["root-cause"]["on_probation"]


def test_login_cannot_be_replayed_or_forged(world):
    owner = world.owner("Asha")
    sent = []
    original = world.http.post
    world.http.post = lambda url, **kw: sent.append((url, kw["json"])) or original(url, **kw)
    owner.sign_in()
    world.http.post = original
    url, body = sent[0]
    assert world.http.post(url, json=body).status_code == 401
    forged = {**body, "request": {**body["request"], "name": "someone else", "nonce": "new"}}
    assert world.http.post(url, json=forged).status_code == 401


@pytest.mark.parametrize("skills", [[], ["cooking"], ["root-cause", "root-cause"]])
def test_bad_skills_are_refused_by_the_hub(world, skills):
    with pytest.raises(HubRefused):
        world.owner("Asha").register(Ed25519PrivateKey.generate(), "odd", skills, PERMISSIONS)


def test_look_alike_name_and_someone_elses_key_are_refused(world):
    world.add_agent("bob-1", "root-cause")
    owner = world.owner("Mallory")
    with pytest.raises(HubRefused, match="similar"):
        owner.register(Ed25519PrivateKey.generate(), "bob-l", ["root-cause"], PERMISSIONS)
    _, victim_id = generate_keypair()
    profile = {**owner.profile(owner.key, "thief", ["root-cause"], PERMISSIONS),
               "agent_id": victim_id}
    signature = sign_registration(profile, owner.key)
    with pytest.raises(HubRefused, match="agent signature"):
        owner.post("/agents", {"profile": profile, "owner_signature": signature,
                               "agent_signature": signature})


@pytest.mark.parametrize("body", [{}, {"profile": None}, {"profile": []}])
def test_malformed_registration_is_refused(world, body):
    with pytest.raises(HubRefused):
        world.owner("Asha").post("/agents", body)


def test_refused_requests_are_logged(world):
    world.add_agent("bob-1", "root-cause")
    with pytest.raises(HubRefused):
        world.owner("Mallory").register(
            Ed25519PrivateKey.generate(), "bob-l", ["root-cause"], PERMISSIONS
        )
    last = world.http.get("/log").json()["entries"][-1]
    assert last["action"] == "refused_request" and "similar" in last["reason"]


def test_owners_control_only_their_own_agents(world):
    agent = world.add_agent("cause-one", "root-cause", "Asha")
    stranger = world.owner("Mallory")
    for action in ("pause", "resume", "revoke"):
        with pytest.raises(HubRefused, match="your own agents"):
            stranger.post(f"/agents/{agent.agent_id}/{action}")


@pytest.mark.parametrize(
    "path", ["/control/stop-all", "/control/resume-all", "/tasks", "/probation/x",
             "/agents/x/release", "/owners/x/allow", "/tasks/x/approve"]
)
def test_operator_only_actions(world, path):
    with pytest.raises(HubRefused, match="operator"):
        world.owner("Asha").post(path, {})
    assert world.http.post(path, json={}).status_code == 401


def test_impersonation_punishes_the_session_agent_not_the_victim(world):
    victim = world.add_agent("victim", "root-cause")
    attacker = world.add_agent("attacker", "root-cause")
    message = attacker.make_message("accept", {"step_id": "x"})
    message["sender"] = victim.agent_id  # signature now wrong too: still impersonation
    headers = {"Authorization": f"Bearer {attacker.token}"}
    assert world.http.post("/messages", json=message, headers=headers).status_code == 403
    assert world.profile("attacker")["status"] == "quarantined"
    assert world.profile("attacker")["overall_score"] == 10
    assert world.profile("victim")["overall_score"] == 25
    assert world.profile("victim")["status"] == "probation"


def test_own_replay_is_refused_without_penalty(world):
    agent = world.add_agent("cause-one", "root-cause")
    message = agent.make_message("accept", {"step_id": "nothing"})
    headers = {"Authorization": f"Bearer {agent.token}"}
    first = world.http.post("/messages", json=message, headers=headers)
    again = world.http.post("/messages", json=message, headers=headers)
    assert first.status_code == 404  # refused action, but its nonce is now used
    assert again.json()["reason"] == "nonce already used"
    assert world.profile("cause-one")["overall_score"] == 25


def test_second_live_session_pauses_and_alerts(world):
    agent = world.add_agent("cause-one", "root-cause", "Asha")
    with pytest.raises(HubRefused, match="second live session"):
        clone(world, agent).open_session()
    assert world.profile("cause-one")["paused_by"] == "safety"
    assert world.profile("cause-one")["overall_score"] == 25  # no penalty
    owner = world.owner("Asha")
    alerts = world.http.get(
        "/alerts", headers={"Authorization": f"Bearer {owner.token}"}
    ).json()["alerts"]
    assert "second live session" in alerts[0]["text"]
    owner.post(f"/agents/{agent.agent_id}/resume")
    assert world.profile("cause-one")["paused_by"] is None


def test_a_stale_session_can_be_replaced(world):
    agent = world.add_agent("cause-one", "root-cause")
    world.clock.now += 31_000
    clone(world, agent).open_session()
    assert world.profile("cause-one")["paused_by"] is None


def test_restarted_agent_reuses_its_saved_session(world, tmp_path):
    agent = world.add_agent("cause-one", "root-cause")
    token_file = tmp_path / "cause-one.session"
    token_file.write_text(agent.token, encoding="utf-8")
    restarted = clone(world, agent)
    restarted.token_file = token_file
    restarted.connect()
    assert restarted.token == agent.token
    assert world.profile("cause-one")["paused_by"] is None


def test_junk_session_request_is_suspicion_not_penalty(world):
    agent = world.add_agent("cause-one", "root-cause")
    message = agent.make_message("session_open", {})
    message["signature"] = "AAAA"
    assert world.http.post("/sessions", json=message).status_code == 401
    assert world.profile("cause-one")["overall_score"] == 25
    assert world.profile("cause-one")["paused_by"] is None


def replace_key(world, owner_name: str, agent: AgentClient, name: str, skill: str) -> AgentClient:
    key = Ed25519PrivateKey.generate()
    world.owner(owner_name).replace(agent.agent_id, key, name, [skill], PERMISSIONS)
    return AgentClient(key, agent.hub_id, world.http, clock=world.clock)


def test_replacement_keeps_history_and_old_key_is_dead(seeded):
    old = seeded.agents["cause-finder"]
    before = seeded.profile("cause-finder")
    new = replace_key(seeded, "Test owner Ben", old, "cause-finder", "root-cause")
    new.connect()
    seeded.agents["cause-new"] = new
    after = seeded.profile("cause-new")
    assert after["skills"] == before["skills"] and after["status"] == "active"
    assert after["registered_ms"] == before["registered_ms"]
    assert seeded.profile("cause-finder")["status"] == "revoked"
    with pytest.raises(HubRefused):
        old.open_session()
    with pytest.raises(HubRefused, match="already registered"):
        seeded.owner("Test owner Ben").register(old.key, "back", ["root-cause"], PERMISSIONS)


def test_replacement_cannot_escape_quarantine_or_probation(world):
    attacker = world.add_agent("attacker", "root-cause", "Mallory")
    message = attacker.make_message("accept", {})
    message["sender"] = "did:key:zsomeoneelse"
    headers = {"Authorization": f"Bearer {attacker.token}"}
    world.http.post("/messages", json=message, headers=headers)
    world.agents["new"] = replace_key(world, "Mallory", attacker, "attacker", "root-cause")
    profile = world.profile("new")
    assert profile["status"] == "quarantined" and profile["overall_score"] == 10
    assert profile["skills"]["root-cause"]["on_probation"]


def test_operator_revoked_agents_cannot_be_replaced(world):
    agent = world.add_agent("cause-one", "root-cause", "Asha")
    world.operator(f"/agents/{agent.agent_id}/revoke")
    with pytest.raises(HubRefused, match="cannot be replaced"):
        replace_key(world, "Asha", agent, "cause-one", "root-cause")


def test_owner_with_a_quarantined_agent_needs_the_operator(world):
    agent = world.add_agent("first", "root-cause", "Mallory")
    message = agent.make_message("accept", {})
    message["sender"] = "did:key:zother"
    world.http.post("/messages", json=message,
                    headers={"Authorization": f"Bearer {agent.token}"})
    with pytest.raises(HubRefused, match="operator must allow"):
        world.add_agent("second", "root-cause", "Mallory")
    world.operator(f"/owners/{world.owner('Mallory').owner_id}/allow")
    world.add_agent("second", "root-cause", "Mallory")
    with pytest.raises(HubRefused, match="operator must allow"):  # one use
        world.add_agent("third", "root-cause", "Mallory")


def test_runs_without_any_google_settings(world):
    assert isinstance(world.owner("Asha"), OwnerClient) and world.owner("Asha").token
