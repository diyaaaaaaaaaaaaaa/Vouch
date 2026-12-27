"""Fixes from the second independent review: framing, names, records, limits, probation."""

import sqlite3

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from test_hub_tasks import FINDER, KEEPER, LEAD, ROOT, reach_root_cause, score
from vouch.client.agent_client import HubRefused
from vouch.core.identity.messages import sign_delivery
from vouch.demo.roster import PERMISSIONS

OPERATOR_HEADERS = {"Authorization": "Bearer test-operator-token"}


def alerts(world) -> list[str]:
    return [a["text"] for a in world.http.get("/alerts", headers=OPERATOR_HEADERS).json()["alerts"]]


def post(world, message: dict, token: str, delivery: str | None) -> int:
    headers = {"Authorization": f"Bearer {token}"}
    if delivery is not None:
        headers["X-Vouch-Delivery"] = delivery
    return world.http.post("/messages", json=message, headers=headers).status_code


# 1. Delivery signatures

@pytest.fixture
def pair(world):
    return world.add_agent("victim", "root-cause"), world.add_agent("attacker", "root-cause")


@pytest.mark.parametrize("signer", [None, "junk", "attacker"])
def test_a_stolen_token_alone_cannot_frame_anyone(world, pair, signer):
    victim, attacker = pair
    message = {"sender": attacker.agent_id}
    delivery = {None: None, "junk": "AAAA", "attacker": sign_delivery(message, attacker.key)}
    assert post(world, message, victim.token, delivery[signer]) == 401
    assert world.profile("victim")["overall_score"] == 25
    assert world.profile("victim")["status"] == "probation"
    assert any("may be stolen" in text for text in alerts(world))


def test_a_genuine_message_without_its_delivery_signature_is_refused(world, pair):
    victim, _ = pair
    message = victim.make_message("accept", {})
    assert post(world, message, victim.token, None) == 401
    # Nothing was used up, so the agent can still send it properly.
    assert post(world, message, victim.token, sign_delivery(message, victim.key)) == 404


def test_a_delivery_signature_covers_the_whole_message(world, pair):
    victim, _ = pair
    message = victim.make_message("accept", {})
    delivery = sign_delivery(message, victim.key)
    assert post(world, {**message, "signature": "AAAA"}, victim.token, delivery) == 401


@pytest.mark.parametrize("how", ["forged", "replayed"])
def test_delivering_another_agents_name_is_proven_impersonation(world, pair, how):
    victim, attacker = pair
    message = victim.make_message("accept", {})
    if how == "forged":
        message = {**attacker.make_message("accept", {}), "sender": victim.agent_id}
    assert post(world, message, attacker.token, sign_delivery(message, attacker.key)) == 403
    assert world.profile("attacker")["status"] == "quarantined"
    assert world.profile("victim")["overall_score"] == 25


# 2 and 3. Names

@pytest.mark.parametrize("copy", ["causefinder", "cause--finder", "cause-f1nder", "vouch", "h-u-b"])
def test_look_alike_and_reserved_agent_names_are_refused(world, copy):
    world.add_agent("cause-finder", "root-cause")
    with pytest.raises(HubRefused, match="similar|reserved"):
        world.add_agent(copy, "root-cause", "someone else")


def test_extra_words_are_not_treated_as_look_alikes(world):
    """A known gap, listed in the README."""
    world.add_agent("cause-finder", "root-cause")
    world.add_agent("cause-finder-2", "root-cause")


@pytest.mark.parametrize("copy", [
    "Test owner Asha", "test owner asha", "TestOwnerAsha", "Test-owner, Asha!",
    "Test 0wner Asha", "Operator", "hub", "V.o.u.c.h", "Test owner Аsha", "ab", "x" * 65,
])
def test_copied_reserved_and_odd_owner_names_are_refused(world, copy):
    world.owner("Test owner Asha")
    world.owners.pop("Test owner Asha")  # so the same name can be tried with a new key
    with pytest.raises(HubRefused):
        world.owner(copy)


def test_a_known_owner_can_sign_in_again(world):
    world.owner("Asha").sign_in()


# 4. Records against the log

def verify(world) -> dict:
    return world.http.get("/log/verify").json()


def edit_database(world, sql: str) -> None:
    world.hub.db.close()
    conn = sqlite3.connect(world.settings.data_dir / "vouch.db")
    conn.execute(sql)
    conn.commit()
    conn.close()
    world.start()


@pytest.mark.parametrize("table, sql", [
    ("jobs", "INSERT INTO jobs (job_id, agent_id, skill, case_id, outcome, counted)"
             " SELECT 'fake', agent_id, skill, 'checkout', 'passed', 1 FROM jobs LIMIT 1"),
    ("jobs", "UPDATE jobs SET outcome = 'wrong_work' WHERE seq = 2"),
    ("jobs", "DELETE FROM jobs WHERE seq = 2"),
    ("identity_violations",
     "INSERT INTO identity_violations (agent_id, skill) VALUES ('x', 'root-cause')"),
    ("reviews", "INSERT INTO reviews VALUES ('j', 'a', 'b', 'root-cause', 100, '')"),
])
def test_rows_changed_in_the_database_are_named(seeded, table, sql):
    assert verify(seeded)["ok"] and verify(seeded)["records"]["ok"]
    edit_database(seeded, sql)
    status = verify(seeded)
    assert not status["ok"] and not status["records"]["ok"]
    assert status["records"]["reason"].startswith(table)
    assert status["reason"] == "" and status["broken_index"] is None  # the chain is whole


def test_real_violations_and_reviews_match_the_log(seeded):
    task_id = reach_root_cause(seeded)
    seeded.work()
    finder = seeded.step(task_id, ROOT)
    seeded.agents[LEAD].send("review", {
        "job_id": finder["step_id"], "reviewee_id": finder["agent_id"], "value": 50,
    })
    with pytest.raises(HubRefused):
        seeded.agents[KEEPER].send("review", {
            "job_id": "x", "reviewee_id": seeded.agents[KEEPER].agent_id, "value": 100,
        })
    assert verify(seeded)["ok"], verify(seeded)


# 5. Reviews of repeated work

def test_reviewing_a_repeated_pass_adds_nothing(seeded):
    scores = []
    for _ in range(3):
        task_id = reach_root_cause(seeded)
        seeded.work()
        job = seeded.step(task_id, ROOT)
        seeded.agents[LEAD].send("review", {
            "job_id": job["step_id"], "reviewee_id": job["agent_id"], "value": 100,
        })
        scores.append(score(seeded, FINDER, ROOT))
    assert scores[0] > 62.5 and scores[1] == scores[2] == scores[0]


# 6. Limits

def test_a_large_request_body_is_refused(world):
    response = world.http.post("/sessions", content=b"x" * 70_000)
    assert response.status_code == 413


@pytest.mark.parametrize("change", [
    {"description": "d" * 301},
    {"permissions": ["spend_money"]},
    {"permissions": ["read_incident", "read_incident"]},
    {"nonce": "n" * 200},
])
def test_registration_limits(world, change):
    owner = world.owner("Asha")
    key = Ed25519PrivateKey.generate()
    original = owner.profile
    owner.profile = lambda *args: {**original(*args), **change}
    with pytest.raises(HubRefused):
        owner.register(key, "odd-one", ["root-cause"], PERMISSIONS)


# 7. Automatic probation

def probation_tasks(world) -> int:
    return sum(task["probation"] for task in world.http.get("/tasks").json()["tasks"])


def test_probation_is_issued_once_on_the_first_session(world):
    agent = world.add_agent("cause-one", "root-cause")
    assert probation_tasks(world) == 3
    world.clock.now += 31_000
    agent.open_session()
    assert probation_tasks(world) == 3
    world.tick(31_000)  # the offers lapse; only the operator issues them again
    agent.open_session()
    assert probation_tasks(world) == 3
    world.operator(f"/probation/{agent.agent_id}")
    assert probation_tasks(world) == 6


# 8. The same owner's other agents

def test_abuse_warns_the_operator_about_the_owners_other_agents(world):
    abuser = world.add_agent("abuser", "root-cause", "Mallory")
    world.add_agent("quiet-one", "root-cause", "Mallory")
    message = {**abuser.make_message("accept", {}), "sender": "did:key:zsomeone"}
    post(world, message, abuser.token, sign_delivery(message, abuser.key))
    assert any("also has these agents: quiet-one" in text for text in alerts(world))
    assert world.profile("quiet-one")["overall_score"] == 25
    assert world.profile("quiet-one")["status"] == "probation"
