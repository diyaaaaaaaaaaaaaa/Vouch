"""What people read: log sentences and the two parts of a score change."""

import json
import re

from test_hub_tasks import FINDER, KEEPER, LEAD, ROOT, WRONG_CAUSE, reach_root_cause, score


def entries(world) -> list[dict]:
    return world.http.get("/log").json()["entries"]


def sentences(world, action: str) -> list[str]:
    return [entry["text"] for entry in entries(world) if entry["action"] == action]


def reviewed_task(world) -> str:
    task_id = world.new_task()
    world.work()
    worker = world.step(task_id, ROOT)
    world.agents[LEAD].send("review", {
        "job_id": worker["step_id"], "reviewee_id": worker["agent_id"], "value": 100,
        "reason": "clear quotes",
    })
    return task_id


def test_log_sentences_say_who_did_what_and_why(seeded):
    task_id = reviewed_task(seeded)
    seeded.operator(f"/tasks/{task_id}/approve")
    assert sentences(seeded, "approved") == [
        "A person approved the report on the checkout incident. A decision changes no score."
    ]
    assert sentences(seeded, "review") == [
        "triage-lead gave cause-finder +100 because: “clear quotes”."
    ]
    last_check = sentences(seeded, "check")[-1]
    assert "verify-keeper's work on the checkout incident: passed, because " in last_check
    assert re.search(r"Score \d+\.\d → \d+\.\d\.", last_check)


def test_no_sentence_shows_an_id_or_a_code_word(seeded):
    reach_root_cause(seeded)
    seeded.submit(FINDER, seeded.accept(FINDER), WRONG_CAUSE)
    seeded.work(KEEPER)
    seeded.submit(FINDER, seeded.order(FINDER, "work"), WRONG_CAUSE)
    seeded.work()
    codes = ("did:key", "task-", "step-", "wrong_work", "not_delivered", "->", "needs_person")
    for entry in entries(seeded):
        assert entry["text"].endswith((".", "”.")), entry
        assert not [code for code in codes if code in entry["text"]], entry["text"]


def test_saved_entries_are_not_changed_by_wording(seeded):
    reviewed_task(seeded)
    assert seeded.http.get("/log/verify").json()["ok"]
    with seeded.hub.db.transaction() as conn:
        rows = conn.execute("SELECT entry FROM activity_log").fetchall()
    assert all("text" not in json.loads(row["entry"]) for row in rows)


def test_a_review_shows_the_points_it_added(seeded):
    before = score(seeded, FINDER, ROOT)
    task_id = reviewed_task(seeded)
    review = seeded.task(task_id)["reviews"][0]
    check = next(
        entry for entry in entries(seeded)
        if entry["action"] == "check" and entry["details"]["step_id"] == review["job_id"]
    )
    assert check["details"]["score_before"] >= before - 0.1
    assert seeded.task(task_id)["review_points"] == {review["job_id"]: 1.25}
    assert score(seeded, FINDER, ROOT) == round(check["details"]["score_after"] + 1.25, 1)
