"""A task is never stranded, or left with a lead that cannot act."""

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from test_hub_tasks import FINDER, KEEPER, LEAD, ROOT, TRIAGE, VERIFY, cite, reach_root_cause
from vouch.client.agent_client import AgentClient, HubRefused
from vouch.demo.roster import PERMISSIONS

SECOND = "second-lead"
PHASES = ("triage", "planning", "working", "reporting")


def reach(world, phase: str) -> str:
    """A new task, stopped while it is in the given state."""
    if phase in ("triage", "planning"):
        task_id = world.new_task()
        work = world.accept(LEAD)
        if phase == "planning":
            world.submit(LEAD, work, {"timeline": cite("L03", "L07")})
    else:
        task_id = reach_root_cause(world)
        if phase == "reporting":
            world.work(FINDER, KEEPER)
    assert world.task(task_id)["state"] == phase
    return task_id


def act_on_lead(world, action: str) -> None:
    """By the operator, so there is no penalty."""
    world.operator(f"/agents/{world.agents[LEAD].agent_id}/{action}")


def replace_lead(world) -> None:
    key = Ed25519PrivateKey.generate()
    world.owner("Test owner Asha").replace(
        world.agents[LEAD].agent_id, key, LEAD, [TRIAGE], PERMISSIONS
    )
    client = AgentClient(key, world.hub.hub_id, world.http, clock=world.clock)
    client.connect()
    world.agents[LEAD] = client


def others_work(world) -> None:
    world.work(*[name for name in world.agents if name != LEAD])


def jobs_done(world, task_id: str, skill: str) -> int:
    steps = world.task(task_id)["steps"]
    return sum(s["skill"] == skill and s["state"] == "done" for s in steps)


def assert_finished_once(world, task_id: str) -> None:
    assert world.task(task_id)["state"] == "approval"
    for skill in (TRIAGE, ROOT, VERIFY):
        assert jobs_done(world, task_id, skill) == 1


@pytest.mark.parametrize("phase", PHASES)
def test_pausing_the_only_lead_waits_for_a_person_then_carries_on(seeded, phase):
    task_id = reach(seeded, phase)
    act_on_lead(seeded, "pause")
    assert seeded.task(task_id)["state"] == "needs_person"
    others_work(seeded)  # work already given out is still judged and saved
    if phase == "working":
        assert jobs_done(seeded, task_id, VERIFY) == 1
    act_on_lead(seeded, "resume")
    assert seeded.task(task_id)["state"] == "needs_person"  # only a person moves it
    seeded.operator(f"/tasks/{task_id}/continue")
    seeded.work()
    assert_finished_once(seeded, task_id)


@pytest.mark.parametrize("phase", PHASES)
def test_revoking_the_only_lead_never_leaves_it_in_charge(seeded, phase):
    task_id = reach(seeded, phase)
    act_on_lead(seeded, "revoke")
    others_work(seeded)
    assert seeded.task(task_id)["state"] == "needs_person"
    assert seeded.operator(f"/tasks/{task_id}/continue")["state"] == "needs_person"
    if phase == "working":
        assert jobs_done(seeded, task_id, ROOT) == jobs_done(seeded, task_id, VERIFY) == 1


@pytest.mark.parametrize("action", ["pause", "revoke"])
@pytest.mark.parametrize("phase", PHASES)
def test_another_lead_takes_over(seeded, phase, action):
    task_id = reach(seeded, phase)
    seeded.add_agent(SECOND, TRIAGE, "Test owner Fay")
    seeded.probation(SECOND)
    act_on_lead(seeded, action)
    others_work(seeded)
    assert_finished_once(seeded, task_id)
    assert seeded.task(task_id)["lead_id"] == seeded.agents[SECOND].agent_id


@pytest.mark.parametrize("phase", PHASES)
def test_a_replaced_lead_keeps_its_task(seeded, phase):
    task_id = reach(seeded, phase)
    replace_lead(seeded)
    assert seeded.task(task_id)["lead_id"] == seeded.agents[LEAD].agent_id
    assert seeded.task(task_id)["state"] == phase
    seeded.work()
    assert_finished_once(seeded, task_id)
    assert seeded.profile(LEAD)["skills"][TRIAGE]["failed"] == 0


def test_a_replaced_lead_keeps_a_task_that_waits_for_a_person(seeded):
    task_id = reach(seeded, "planning")
    act_on_lead(seeded, "pause")
    replace_lead(seeded)  # the new key is still paused
    assert seeded.task(task_id)["state"] == "needs_person"
    assert seeded.task(task_id)["lead_id"] == seeded.agents[LEAD].agent_id
    act_on_lead(seeded, "resume")
    seeded.operator(f"/tasks/{task_id}/continue")
    seeded.work()
    assert_finished_once(seeded, task_id)


def test_only_the_operator_continues_a_waiting_task(seeded):
    task_id = reach(seeded, "planning")
    with pytest.raises(AssertionError, match="not waiting for a person"):
        seeded.operator(f"/tasks/{task_id}/continue")
    act_on_lead(seeded, "pause")
    with pytest.raises(HubRefused):
        seeded.owner("Test owner Asha").post(f"/tasks/{task_id}/continue")
    assert seeded.task(task_id)["state"] == "needs_person"
