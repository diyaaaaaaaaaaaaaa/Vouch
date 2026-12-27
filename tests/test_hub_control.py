"""Human control, permits, forged orders, restarts and all-or-nothing saving."""

import json
import secrets
import sqlite3
import threading

import pytest

from vouch.client.agent_client import HubRefused
from vouch.core.identity.keys import generate_keypair, sign
from vouch.core.identity.messages import sign_message

LEAD, FINDER, RIVAL, KEEPER = "triage-lead", "cause-finder", "cause-rival", "verify-keeper"
ROOT = "root-cause"
ANSWER = {"cause_setting": "db_pool_size",
          "evidence": [{"line_id": "L06",
                        "quote": "All 5 database connections busy; requests are queueing"}]}


def working_finder(world) -> tuple[str, dict]:
    task_id = world.new_task()
    world.work(LEAD)
    return task_id, world.accept(FINDER)


def finder_score(world) -> float:
    return world.profile(FINDER)["skills"][ROOT]["score"]


def test_stop_all_refuses_everything_and_penalises_nobody(seeded):
    task_id, work = working_finder(seeded)
    seeded.operator("/control/stop-all")
    assert seeded.agents[FINDER].orders()[0]["type"] == "halt"
    with pytest.raises(HubRefused, match="stopped"):
        seeded.submit(FINDER, work, ANSWER)
    seeded.tick(10_000_000)  # frozen work does not expire
    with pytest.raises(AssertionError, match="stopped"):
        seeded.new_task()
    seeded.operator("/control/resume-all")
    fresh = seeded.order(FINDER, "work")
    seeded.submit(FINDER, fresh, ANSWER)
    assert finder_score(seeded) == 57.1
    assert seeded.step(task_id, ROOT)["attempt"] == 1


@pytest.mark.parametrize("who, penalised", [("owner", True), ("operator", False)])
@pytest.mark.parametrize("action", ["pause", "revoke"])
def test_pause_and_revoke_refuse_late_results(seeded, who, penalised, action):
    task_id, work = working_finder(seeded)
    path = f"/agents/{seeded.agents[FINDER].agent_id}/{action}"
    if who == "owner":
        seeded.owner("Test owner Ben").post(path)
    else:
        seeded.operator(path)
    with pytest.raises(HubRefused):
        seeded.submit(FINDER, work, ANSWER)
    step = [s for s in seeded.task(task_id)["steps"] if s["skill"] == ROOT][0]
    assert step["state"] == ("failed" if penalised else "released")
    assert (finder_score(seeded) < 57.1) is penalised
    seeded.work(LEAD, RIVAL, KEEPER)
    assert seeded.task(task_id)["state"] == "approval"


def test_owner_cannot_lift_the_operators_pause(seeded):
    agent_id = seeded.agents[FINDER].agent_id
    seeded.operator(f"/agents/{agent_id}/pause")
    with pytest.raises(HubRefused, match="only the operator"):
        seeded.owner("Test owner Ben").post(f"/agents/{agent_id}/resume")


def insist_on_a_wrong_cause(world) -> None:
    wrong = {**ANSWER, "cause_setting": "log_level"}
    world.submit(FINDER, world.accept(FINDER), wrong)
    world.work(KEEPER)
    world.submit(FINDER, world.order(FINDER, "work"), wrong)
    world.work(KEEPER)


def test_only_the_operator_releases_and_scores_stay(seeded):
    finder = seeded.agents[FINDER]
    seeded.new_task()
    seeded.work(LEAD)
    insist_on_a_wrong_cause(seeded)
    seeded.work(LEAD, RIVAL, KEEPER)

    # The finder now ranks too low, so it only gets another job if the rival says no.
    seeded.new_task()
    seeded.work(LEAD)
    step_id = seeded.order(RIVAL, "offer")["body"]["step_id"]
    seeded.agents[RIVAL].send("decline", {"step_id": step_id, "reason": "busy"})
    seeded.work(LEAD)
    insist_on_a_wrong_cause(seeded)
    assert seeded.profile(FINDER)["status"] == "quarantined"
    bad_score = finder_score(seeded)
    with pytest.raises(HubRefused, match="operator"):
        seeded.owner("Test owner Ben").post(f"/agents/{finder.agent_id}/release")
    seeded.operator(f"/agents/{finder.agent_id}/release")
    assert seeded.profile(FINDER)["status"] == "active"
    assert finder_score(seeded) == bad_score


def test_an_expired_permit_is_refused(seeded):
    _, work = working_finder(seeded)
    seeded.clock.now += 300_001  # before the timer has noticed
    with pytest.raises(HubRefused, match="expired"):
        seeded.submit(FINDER, work, ANSWER)


def test_another_agent_cannot_submit_your_job(seeded):
    _, work = working_finder(seeded)
    with pytest.raises(HubRefused, match="not your job"):
        seeded.submit(RIVAL, work, ANSWER)


def resign(world, order: dict, key=None) -> dict:
    fields = {k: v for k, v in order.items() if k != "signature"}
    return sign_message(fields, key or world.hub.key)


def test_agent_refuses_anything_the_hub_did_not_sign(seeded):
    working_finder(seeded)
    client = seeded.agents[FINDER]
    order = seeded.order(FINDER, "work")
    stranger, _ = generate_keypair()

    def reason(forged: dict) -> str:
        return client.check_order(forged).reason

    assert "not from the hub" in reason(resign(seeded, order, stranger))
    assert "bad signature" in reason({**order, "body": {**order["body"], "attempt": 9}})

    def altered(**changes) -> dict:
        return resign(seeded, {**order, "nonce": secrets.token_hex(16), "body": {**order["body"], **changes}})

    permit = {**order["body"]["permit"], "actions": ["everything"]}
    assert "permit is not signed" in reason(altered(permit=permit))
    forged_signature = sign("vouch-permit", permit, stranger)
    assert "permit is not signed" in reason(
        altered(permit=permit, permit_signature=forged_signature)
    )
    other = {**order, "recipient": seeded.agents[RIVAL].agent_id, "nonce": "other"}
    assert "another agent" in reason(resign(seeded, other))


def test_task_survives_a_hub_restart_midway(seeded):
    task_id, work = working_finder(seeded)
    seeded.submit(FINDER, work, ANSWER)
    hub_id = seeded.hub.hub_id
    seeded.hub.db.close()
    seeded.start()
    assert seeded.hub.hub_id == hub_id
    seeded.work()
    task = seeded.task(task_id)
    assert task["state"] == "approval" and len(task["steps"]) == 3  # nothing repeated
    assert seeded.http.get("/log/verify").json()["ok"]


def test_used_nonces_survive_a_restart(world):
    agent = world.add_agent("cause-one", "root-cause")
    message = agent.make_message("accept", {})
    headers = agent.delivery_headers(message)
    world.http.post("/messages", json=message, headers=headers)
    world.hub.db.close()
    world.start()
    again = world.http.post("/messages", json=message, headers=headers)
    assert again.json()["reason"] == "nonce already used"


def test_a_crash_leaves_nothing_half_saved(seeded, monkeypatch):
    task_id, work = working_finder(seeded)
    entries = len(seeded.http.get("/log").json()["entries"])
    client = seeded.agents[FINDER]
    message = client.make_message("submit", {
        "step_id": work["body"]["step_id"],
        "permit_id": work["body"]["permit"]["permit_id"],
        "output": ANSWER,
        "mode": "scripted",
    })

    def crash(*args, **kwargs):
        raise RuntimeError("power cut")

    headers = client.delivery_headers(message)
    with monkeypatch.context() as patch:
        patch.setattr("vouch.hub.steps._after_worker", crash)
        with pytest.raises(RuntimeError):
            seeded.http.post("/messages", json=message, headers=headers)
    assert seeded.step(task_id, ROOT)["state"] == "working"
    assert len(seeded.http.get("/log").json()["entries"]) == entries
    # The nonce was not burnt either, so the very same message now works.
    assert seeded.http.post("/messages", json=message, headers=headers).status_code == 200


def test_two_requests_cannot_both_take_one_job(seeded):
    seeded.new_task()
    seeded.work(LEAD)
    step_id = seeded.order(FINDER, "offer")["body"]["step_id"]
    client = seeded.agents[FINDER]
    messages = [client.make_message("accept", {"step_id": step_id}) for _ in range(8)]
    codes = []

    def post(message):
        headers = client.delivery_headers(message)
        codes.append(seeded.http.post("/messages", json=message, headers=headers).status_code)

    threads = [threading.Thread(target=post, args=(m,)) for m in messages]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(codes) == [200] + [409] * 7


def test_an_edited_database_row_is_detected(seeded):
    seeded.hub.db.close()
    conn = sqlite3.connect(seeded.settings.data_dir / "vouch.db")
    entry = json.loads(conn.execute("SELECT entry FROM activity_log WHERE idx = 3").fetchone()[0])
    entry["reason"] = "nothing happened"
    conn.execute("UPDATE activity_log SET entry = ? WHERE idx = 3", (json.dumps(entry),))
    conn.commit()
    conn.close()
    seeded.start()
    status = seeded.http.get("/log/verify").json()
    assert not status["ok"] and status["broken_index"] == 3


def test_deleted_log_ending_is_detected_by_the_saved_hash(seeded):
    seeded.hub.db.close()
    conn = sqlite3.connect(seeded.settings.data_dir / "vouch.db")
    conn.execute("DELETE FROM activity_log WHERE idx > 5")
    conn.commit()
    conn.close()
    seeded.start()
    assert not seeded.http.get("/log/verify").json()["ok"]


def test_read_endpoints_show_no_tokens_or_keys(seeded):
    seeded.new_task()
    seeded.work()
    token = seeded.agents[FINDER].token
    private = seeded.hub.key.private_bytes_raw().hex()
    for path in ["/agents", "/tasks", "/log", f"/tasks/{seeded.http.get('/tasks').json()['tasks'][-1]['task_id']}"]:
        text = seeded.http.get(path).text
        assert token not in text and "test-operator-token" not in text and private not in text


WRONG = {**ANSWER, "cause_setting": "log_level"}


@pytest.mark.parametrize("action", ["pause", "revoke"])
def test_an_owner_cannot_withdraw_an_answer_before_the_verdict(seeded, action):
    task_id, work = working_finder(seeded)
    seeded.submit(FINDER, work, WRONG)
    seeded.owner("Test owner Ben").post(f"/agents/{seeded.agents[FINDER].agent_id}/{action}")
    seeded.work(KEEPER)
    step = [s for s in seeded.task(task_id)["steps"] if s["skill"] == ROOT][0]
    assert step["check_outcome"] == "wrong_work"
    assert finder_score(seeded) == 40.0


def test_pausing_during_a_revision_does_not_swap_wrong_for_undelivered(seeded):
    task_id, work = working_finder(seeded)
    seeded.submit(FINDER, work, WRONG)
    seeded.work(KEEPER)
    seeded.owner("Test owner Ben").post(f"/agents/{seeded.agents[FINDER].agent_id}/pause")
    step = [s for s in seeded.task(task_id)["steps"] if s["skill"] == ROOT][0]
    assert step["check_outcome"] == "wrong_work"


@pytest.mark.parametrize("how", ["timeout", "bad_format", "ai_limit"])
def test_a_failed_revision_leaves_the_first_answer_to_be_judged(seeded, how):
    task_id, work = working_finder(seeded)
    seeded.submit(FINDER, work, WRONG)
    seeded.work(KEEPER)
    if how == "timeout":
        seeded.tick(300_001)
    elif how == "bad_format":
        for _ in range(2):
            seeded.submit(FINDER, seeded.order(FINDER, "work"), {})
    else:
        for _ in range(2):
            seeded.agents[FINDER].send("waiting", {"step_id": work["body"]["step_id"]})
    step = [s for s in seeded.task(task_id)["steps"] if s["skill"] == ROOT][0]
    assert step["check_outcome"] == "wrong_work"


def test_removing_the_root_cause_agent_takes_back_the_verifiers_offer(seeded):
    task_id, work = working_finder(seeded)
    seeded.submit(FINDER, work, ANSWER)  # the verifier now has an offer
    seeded.operator(f"/agents/{seeded.agents[FINDER].agent_id}/revoke")
    assert seeded.step(task_id, "fix-verification")["state"] == "waiting"
    seeded.work(LEAD, RIVAL, KEEPER)
    assert seeded.task(task_id)["state"] == "approval"


def test_probation_work_still_needs_the_owners_permission(world):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    from vouch.client.agent_client import AgentClient

    key = Ed25519PrivateKey.generate()
    world.owner("Asha").register(key, "no-rights", [ROOT], [])
    client = AgentClient(key, world.hub.hub_id, world.http, clock=world.clock)
    client.connect()
    world.operator(f"/probation/{client.agent_id}")
    step_id = client.orders()[0]["body"]["step_id"]
    with pytest.raises(HubRefused, match="not permitted"):
        client.send("accept", {"step_id": step_id})


@pytest.mark.parametrize("kind, body", [
    ("accept", {"step_id": {"a": 1}}),
    ("submit", {"step_id": [1]}),
    ("report", {"task_id": {"a": 1}}),
    ("plan", {"task_id": [], "choices": []}),
    ("review", {"job_id": {}, "reviewee_id": [], "value": {}}),
    ("nonsense", {}),
])
def test_odd_field_types_are_refused_not_crashed(world, kind, body):
    agent = world.add_agent("cause-one", ROOT)
    with pytest.raises(HubRefused) as refused:
        agent.send(kind, body)
    assert refused.value.status < 500
