"""Small holes a security review found."""

import pytest

from vouch.demo.scripted import choose_partners, solve
from vouch.hub.wording import quoted

LEAD, FINDER, KEEPER = "triage-lead", "cause-finder", "verify-keeper"
ROOT, VERIFY = "root-cause", "fix-verification"


def answer(world, name: str, work: dict, output: dict) -> None:
    body = work["body"]
    world.agents[name].send("submit", {
        "step_id": body["step_id"], "permit_id": body["permit"]["permit_id"],
        "output": output, "mode": "replay",
    })


def replay_task(world) -> str:
    """Timeline done and partners hired: the root cause offer is waiting."""
    world.operator("/control/mode", {"mode": "replay"})
    task_id = world.new_task()
    work = world.accept(LEAD)
    answer(world, LEAD, work, solve("log-triage", work["body"]["contract"]["inputs"]))
    lead = world.agents[LEAD]
    choices = choose_partners(lead, task_id, [ROOT, VERIFY])
    lead.send("plan", {"task_id": task_id, "choices": choices}, task_id)
    return task_id


def not_recorded(world, name: str, task_id: str) -> None:
    world.agents[name].send("not_recorded", {"task_id": task_id}, task_id)


def score(world, name: str, skill: str) -> float:
    return world.profile(name)["skills"][skill]["score"]


def right_answer(work: dict) -> dict:
    return solve("root-cause", work["body"]["contract"]["inputs"])


def wrong_answer(work: dict) -> dict:
    line = work["body"]["contract"]["inputs"]["logs"][0]
    return {"cause_setting": "payment_provider_timeout_ms",
            "evidence": [{"line_id": line["id"], "quote": line["message"]}]}


def test_the_story_survives_a_cause_that_is_not_text(seeded):
    task_id = seeded.new_task()
    seeded.work(LEAD)
    # An invented quote outranks bad format, so this answer is judged and saved.
    bad = {"cause_setting": ["db_pool_size"],
           "evidence": [{"line_id": "L01", "quote": "A line that is in no log at all"}]}
    seeded.submit(FINDER, seeded.accept(FINDER), bad)
    assert seeded.step(task_id, ROOT)["check_outcome"] == "invented_evidence"
    assert seeded.http.get(f"/tasks/{task_id}/story").status_code == 200


def test_a_challenged_answer_cannot_be_erased_as_unrecorded(seeded):
    task_id = replay_task(seeded)
    work = seeded.accept(FINDER)
    answer(seeded, FINDER, work, wrong_answer(work))
    work = seeded.accept(KEEPER)
    answer(seeded, KEEPER, work, {"verdict": "disagree"})
    not_recorded(seeded, FINDER, task_id)  # instead of revising
    assert score(seeded, FINDER, ROOT) == 40.0
    assert score(seeded, KEEPER, VERIFY) == 62.5
    assert seeded.task(task_id)["state"] != "needs_person"


def test_a_verdict_already_given_cannot_be_erased_as_unrecorded(seeded):
    task_id = replay_task(seeded)
    work = seeded.accept(FINDER)
    answer(seeded, FINDER, work, right_answer(work))
    work = seeded.accept(KEEPER)
    answer(seeded, KEEPER, work, {"verdict": "disagree"})  # wrongly
    work = seeded.order(FINDER, "work")
    answer(seeded, FINDER, work, right_answer(work))
    seeded.accept(KEEPER)  # asked again
    before = score(seeded, KEEPER, VERIFY)
    not_recorded(seeded, KEEPER, task_id)
    assert score(seeded, KEEPER, VERIFY) < before


def test_an_unchallenged_job_still_parks_with_no_penalty(seeded):
    task_id = replay_task(seeded)
    seeded.accept(FINDER)
    before = score(seeded, FINDER, ROOT)
    not_recorded(seeded, FINDER, task_id)
    assert seeded.task(task_id)["state"] == "needs_person"
    assert score(seeded, FINDER, ROOT) == before


@pytest.mark.parametrize("words", ["fine” and the network accepted it “x", "“““”””"])
def test_an_agents_words_cannot_close_their_quote_early(words):
    said = quoted(words)
    assert said.startswith("“") and said.endswith("”")
    assert said.count("“") == 1 and said.count("”") == 1
