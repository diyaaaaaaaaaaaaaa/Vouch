"""Only the operator sets the run mode, so no agent can use it against another."""

import sqlite3

import pytest

from test_hub_control import ANSWER, FINDER, LEAD, working_finder
from vouch.client.agent_client import HubRefused
from vouch.hub.db import Database

TRIAGE, ROOT = "log-triage", "root-cause"

HEADERS = {"Authorization": "Bearer test-operator-token"}


def alerts(world) -> list[dict]:
    return world.http.get("/alerts", headers=HEADERS).json()["alerts"]


def set_mode(world, mode: str) -> None:
    world.operator("/control/mode", {"mode": mode})


def lead_job(world) -> tuple[str, dict]:
    task_id = world.new_task()
    return task_id, world.accept(LEAD)


def submit(world, name: str, work: dict, mode: str | None, output=None) -> None:
    body = work["body"]
    message = {"step_id": body["step_id"], "permit_id": body["permit"]["permit_id"],
               "output": output or {}}
    if mode:
        message["mode"] = mode
    world.agents[name].send("submit", message)


def test_a_task_keeps_the_mode_it_was_created_with(seeded):
    set_mode(seeded, "live")
    task_id = seeded.new_task()
    set_mode(seeded, "replay")
    assert seeded.task(task_id)["mode"] == "live"
    offer = seeded.order(LEAD, "offer")
    assert offer["body"]["mode"] == "live"


def test_only_the_operator_sets_the_mode(seeded):
    for token in [seeded.agents[LEAD].token, seeded.owners["Test owner Asha"].token, "x"]:
        response = seeded.http.post("/control/mode", json={"mode": "replay"},
                                    headers={"Authorization": f"Bearer {token}"})
        assert response.status_code in (401, 403)
    seeded.operator("/control/mode", {"mode": "pretend"}, status=400)


@pytest.mark.parametrize("label", ["replay", "live", None])
def test_a_dishonest_lead_cannot_label_the_task(seeded, label):
    task_id, work = lead_job(seeded)
    before = seeded.profile(LEAD)["overall_score"]
    with pytest.raises(HubRefused) as refused:
        submit(seeded, LEAD, work, label)
    assert refused.value.status == 409
    assert seeded.task(task_id)["mode"] == "scripted"
    assert seeded.profile(LEAD)["overall_score"] == before  # reassigned, not punished
    assert any("refused work labelled" in a["text"] for a in alerts(seeded))
    assert seeded.step(task_id, TRIAGE)["state"] == "declined"


def test_the_honest_worker_loses_nothing(seeded):
    task_id, work = working_finder(seeded)
    before = seeded.profile(FINDER)["overall_score"]
    seeded.submit(FINDER, work, ANSWER)
    assert seeded.step(task_id, ROOT)["state"] == "submitted"
    assert seeded.profile(FINDER)["overall_score"] == before


def test_a_report_in_another_mode_is_refused_and_flagged(seeded):
    task_id = seeded.new_task()
    order = None
    while order is None:
        seeded.work(*[n for n in seeded.agents if n != LEAD])
        for each in seeded.agents[LEAD].orders():
            if each["type"] == "report_needed":
                order = each
            else:
                from vouch.demo.scripted import handle
                handle(seeded.agents[LEAD], each)
    with pytest.raises(HubRefused):
        seeded.agents[LEAD].send(
            "report", {"task_id": task_id, "text": "done", "mode": "replay"}, task_id)
    assert seeded.task(task_id)["state"] == "reporting"
    assert any("refused work labelled replay" in a["text"] for a in alerts(seeded))


def test_repeated_alerts_become_one_with_a_count(world):
    client = world.add_agent("cause-one", ROOT)
    entries = len(world.http.get("/log").json()["entries"])
    for _ in range(3):
        world.clock.now += 1_000
        message = client.make_message("heartbeat", {})
        world.http.post("/messages", json=message,
                        headers={"Authorization": f"Bearer {client.token}"})
    stolen = [a for a in alerts(world) if "may be stolen" in a["text"]]
    assert [(a["count"], a["at_ms"]) for a in stolen] == [(3, world.clock.now)]
    assert len(world.http.get("/log").json()["entries"]) == entries + 1


def test_an_older_database_is_upgraded_without_losing_anything(tmp_path):
    Database(tmp_path).close()
    old = sqlite3.connect(tmp_path / "vouch.db")
    old.execute("ALTER TABLE tasks DROP COLUMN lead_round")
    old.execute("ALTER TABLE alerts DROP COLUMN count")
    old.execute("INSERT INTO alerts (agent_id, text, at_ms) VALUES ('a', 'kept', 5)")
    old.commit()
    old.close()
    database = Database(tmp_path)
    with database.transaction() as conn:
        row = conn.execute("SELECT * FROM alerts").fetchone()
        assert (row["text"], row["at_ms"], row["count"]) == ("kept", 5, 1)
        conn.execute("SELECT lead_round FROM tasks")
    database.close()
