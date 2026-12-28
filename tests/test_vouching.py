"""Vouching: who may back a newcomer, what it gives, and what it costs."""

import pytest

from test_hub_tasks import FINDER, KEEPER, RIVAL, ROOT, VERIFY
from vouch.client.agent_client import HubRefused
from vouch.core.reputation import constants, vouching
from vouch.core.reputation.standing import History, Job, JobOutcome
from vouch.demo.scripted import solve

NEW = "newcomer"
BEFORE, AFTER = 57.1, 40.0  # the voucher, with three passes, then one "bad" more


def newcomer(world, name: str = NEW, owner: str | None = None, skill: str = ROOT) -> None:
    world.add_agent(name, skill, owner)  # connecting gets it its probation offers


def vouch(world, voucher: str, name: str = NEW, skill: str = ROOT) -> None:
    world.agents[voucher].send("vouch", {
        "newcomer_id": world.agents[name].agent_id, "skill": skill, "reason": "I know its work",
    })


def profile(world, name: str) -> dict:
    return world.profile(name)


def on_probation(world, name: str = NEW) -> bool:
    return profile(world, name)["skills"][ROOT]["on_probation"]


def score(world, name: str) -> float:
    return profile(world, name)["skills"][ROOT]["score"]


def send_as(world, sender: str, claimed: str, kind: str, body: dict) -> int:
    """One agent sends a message naming another, through its own session."""
    client = world.agents[sender]
    message = client.make_message(kind, body)
    message["sender"] = world.agents[claimed].agent_id
    headers = client.delivery_headers(message)
    return world.http.post("/messages", json=message, headers=headers).status_code


def one_job(world, how: str = "right", name: str = NEW) -> None:
    work = world.accept(name)
    inputs = work["body"]["contract"]["inputs"]
    output = solve(ROOT, inputs)
    if how == "wrong":
        output["cause_setting"] = next(
            change["setting"] for change in inputs["deployment_changes"]
            if change["setting"] != output["cause_setting"]
        )
    if how == "invented":
        output["evidence"] = [{"line_id": "L01", "quote": "this was never logged anywhere"}]
    world.submit(name, work, output)


def states(world) -> list[str]:
    with world.hub.db.transaction() as conn:
        return [row["state"] for row in conn.execute("SELECT state FROM vouches ORDER BY seq")]


# The benefit

def test_a_backed_newcomer_leaves_probation_after_one_pass_and_gets_no_points(seeded):
    newcomer(seeded)
    newcomer(seeded, "unbacked")
    before = score(seeded, NEW), score(seeded, FINDER)
    vouch(seeded, FINDER)
    assert (score(seeded, NEW), score(seeded, FINDER)) == before  # the vouch adds nothing
    assert on_probation(seeded)
    one_job(seeded)
    one_job(seeded, name="unbacked")
    assert not on_probation(seeded) and on_probation(seeded, "unbacked")
    assert score(seeded, NEW) == score(seeded, "unbacked") == 40.0
    assert profile(seeded, NEW)["status"] == "probation"  # not proven any sooner
    assert [v["name"] for v in profile(seeded, NEW)["vouchers"]] == [FINDER]


# Who may vouch

def test_an_unproven_agent_may_not_vouch(seeded):
    newcomer(seeded)
    newcomer(seeded, "other")
    with pytest.raises(HubRefused, match="active, proven"):
        vouch(seeded, "other")


def test_the_voucher_needs_a_score_of_55_in_that_skill(seeded):
    newcomer(seeded)
    newcomer(seeded, "tester", skill=VERIFY)
    with pytest.raises(HubRefused, match="score of 55"):
        vouch(seeded, FINDER, "tester", VERIFY)  # proven, but not at this skill


def test_the_voucher_must_have_another_owner_and_cannot_be_the_newcomer(seeded):
    newcomer(seeded, owner="Test owner Ben")  # also owns cause-finder
    with pytest.raises(HubRefused, match="different owners"):
        vouch(seeded, FINDER)
    with pytest.raises(HubRefused, match="vouch for themselves"):
        vouch(seeded, FINDER, FINDER)
    assert states(seeded) == []


def test_one_newcomer_per_voucher_and_one_voucher_per_newcomer(seeded):
    newcomer(seeded)
    newcomer(seeded, "second")
    vouch(seeded, FINDER)
    with pytest.raises(HubRefused, match="already backing"):
        vouch(seeded, FINDER, "second")
    with pytest.raises(HubRefused, match="already had a voucher"):
        vouch(seeded, RIVAL)
    vouch(seeded, RIVAL, "second")
    assert states(seeded) == ["open", "open"]


def test_only_a_newcomer_with_no_jobs_in_the_skill_can_be_backed(seeded):
    newcomer(seeded)
    one_job(seeded)
    with pytest.raises(HubRefused, match="no jobs yet"):
        vouch(seeded, FINDER)
    with pytest.raises(HubRefused, match="no jobs yet"):
        vouch(seeded, RIVAL, FINDER)  # an established agent is no newcomer


def test_the_voucher_must_sign_with_its_own_key(seeded):
    newcomer(seeded)
    body = {"newcomer_id": seeded.agents[NEW].agent_id, "skill": ROOT, "reason": "r"}
    assert send_as(seeded, KEEPER, FINDER, "vouch", body) == 403
    assert states(seeded) == []


# The risk

@pytest.mark.parametrize("how", ["wrong", "invented"])
def test_bad_work_costs_the_voucher_once(seeded, how):
    newcomer(seeded)
    vouch(seeded, FINDER)
    assert score(seeded, FINDER) == BEFORE
    one_job(seeded, how)
    assert score(seeded, FINDER) == AFTER and states(seeded) == ["penalised"]
    assert on_probation(seeded) and profile(seeded, NEW)["vouchers"] == []
    one_job(seeded, how)
    assert score(seeded, FINDER) == AFTER  # only once


def test_a_penalty_takes_the_shorter_probation_away(seeded):
    newcomer(seeded)
    vouch(seeded, FINDER)
    one_job(seeded)
    assert not on_probation(seeded)
    one_job(seeded, "wrong")
    assert on_probation(seeded) and score(seeded, FINDER) == AFTER


def test_late_delivery_costs_the_voucher_nothing(seeded):
    newcomer(seeded)
    vouch(seeded, FINDER)
    seeded.accept(NEW)
    seeded.tick(61_000)
    seeded.tick(61_000)
    assert profile(seeded, NEW)["skills"][ROOT]["failed"] == 1
    assert score(seeded, FINDER) == BEFORE and states(seeded) == ["open"]


def test_the_vouch_ends_after_three_jobs_and_frees_the_voucher(seeded):
    newcomer(seeded)
    vouch(seeded, FINDER)
    for _ in range(constants.VOUCH_WINDOW_JOBS):
        one_job(seeded)
    assert states(seeded) == ["completed"] and not on_probation(seeded)
    newcomer(seeded, "next")
    vouch(seeded, FINDER, "next")
    assert states(seeded) == ["completed", "open"]


def test_the_window_is_the_first_three_jobs():
    assert vouching.state_after_job(3, JobOutcome.PASSED) == vouching.COMPLETED
    assert vouching.state_after_job(3, JobOutcome.WRONG_WORK) == vouching.PENALISED
    assert vouching.state_after_job(2, JobOutcome.NOT_DELIVERED) == vouching.OPEN


def test_identity_abuse_by_the_newcomer_costs_the_voucher(seeded):
    newcomer(seeded)
    vouch(seeded, FINDER)
    assert send_as(seeded, NEW, KEEPER, "heartbeat", {}) == 403
    assert score(seeded, FINDER) == AFTER and states(seeded) == ["penalised"]


@pytest.mark.parametrize("action", ["pause", "revoke"])
def test_the_voucher_cannot_escape_the_penalty(seeded, action):
    newcomer(seeded)
    vouch(seeded, FINDER)
    with pytest.raises(HubRefused, match="unknown message type"):
        seeded.agents[FINDER].send("unvouch", {})
    seeded.operator(f"/agents/{seeded.agents[FINDER].agent_id}/{action}")
    one_job(seeded, "wrong")
    assert score(seeded, FINDER) == AFTER


# The record

def test_vouches_are_logged_and_checked_against_the_log(seeded):
    newcomer(seeded)
    vouch(seeded, FINDER)
    one_job(seeded, "wrong")
    assert seeded.http.get("/log/verify").json()["ok"]
    said = [e["text"] for e in seeded.http.get("/log").json()["entries"]
            if e["action"].startswith("vouch")]
    assert said[0].startswith("cause-finder vouched for newcomer as cause finder")
    assert "cause-finder lost points for vouching for newcomer" in said[1]
    history = seeded.http.get(f"/agents/{seeded.agents[FINDER].agent_id}/history").json()
    penalty = history["changes"][-1]
    assert (penalty["kind"], round(penalty["before"], 1), round(penalty["after"], 1)) == (
        "vouch_penalty", BEFORE, AFTER
    )
    with seeded.hub.db.transaction() as conn:
        conn.execute("UPDATE vouches SET state = 'completed'")  # hide the penalty
    records = seeded.http.get("/log/verify").json()["records"]
    assert not records["ok"] and records["reason"].startswith("vouches")


def test_a_low_score_or_a_quarantined_newcomer_is_refused_by_the_rules():
    proven = History("v", "a", [
        Job(str(n), ROOT, str(n), JobOutcome.PASSED, True) for n in range(3)
    ])
    fresh = History("n", "b")
    assert vouching.validate_vouch(proven, fresh, ROOT, 55.0, 0, False).ok
    assert not vouching.validate_vouch(proven, fresh, ROOT, 54.9, 0, False).ok
    fresh.quarantined = True
    assert not vouching.validate_vouch(proven, fresh, ROOT, 60.0, 0, False).ok
