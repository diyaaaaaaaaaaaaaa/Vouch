"""What the hub adds for the dashboard: test operator, views, attacks and state checks."""

import json
import socket
import time

import pytest
from fastapi.testclient import TestClient

from conftest import OPERATOR, World
from test_hub_control import ANSWER, FINDER, KEEPER, LEAD, working_finder
from vouch import dashboard
from vouch.hub import attack_runner
from vouch.hub.app import create_app
from vouch.hub.config import Settings
from vouch.hub.db import Database
from vouch.hub.state import Hub, Refused

HERE = {"Host": "127.0.0.1:8000", "Origin": "http://127.0.0.1:8000"}
AUTH = {"Authorization": f"Bearer {OPERATOR}"}


def demo_hub(tmp_path, demo=True, client=("127.0.0.1", 5000)) -> TestClient:
    hub = Hub(Settings(data_dir=tmp_path, operator_token=OPERATOR, demo=demo))
    return TestClient(create_app(hub), client=client)


def test_the_test_operator_gets_its_own_token_that_works(tmp_path):
    http = demo_hub(tmp_path)
    token = http.post("/auth/demo-operator", headers=HERE).json()["token"]
    assert token != OPERATOR
    headers = {"Authorization": f"Bearer {token}"}
    assert http.post("/control/stop-all", headers=headers).status_code == 200


@pytest.mark.parametrize("headers", [
    {"Host": "127.0.0.1:8000"},  # no Origin
    {"Host": "127.0.0.1:8000", "Origin": "http://evil.example"},
    {"Host": "evil.example", "Origin": "http://evil.example"},  # DNS rebinding
    {"Host": "127.0.0.1:9999", "Origin": "http://127.0.0.1:9999"},
])
def test_other_pages_cannot_become_operator(tmp_path, headers):
    assert demo_hub(tmp_path).post("/auth/demo-operator", headers=headers).status_code == 403


def test_no_test_operator_from_another_computer_or_outside_demo_mode(tmp_path):
    far = demo_hub(tmp_path / "a", client=("10.0.0.9", 5000))
    assert far.post("/auth/demo-operator", headers=HERE).status_code == 403
    off = demo_hub(tmp_path / "b", demo=False)
    assert off.post("/auth/demo-operator", headers=HERE).status_code == 404


def test_only_the_operator_runs_attacks_one_at_a_time(world, monkeypatch):
    started = []
    monkeypatch.setattr(attack_runner.subprocess, "run",
                        lambda command, **_: started.append(command) or time.sleep(0.3))
    body = {"attack": "bad-work", "level": "basic"}
    assert world.http.post("/attacks", json=body).status_code == 401
    assert world.http.post("/attacks", json=body, headers=AUTH).status_code == 200
    assert world.http.post("/attacks", json=body, headers=AUTH).status_code == 409
    assert world.http.get("/attacks").json()["running"] == body
    time.sleep(0.6)
    assert world.http.get("/attacks").json()["running"] is None
    assert started[0][-4:] == ["vouch.attacks", "bad-work", "--level", "basic"]


def test_a_real_attack_from_the_hub_leaves_its_data_alone(seeded):
    jobs = len(seeded.http.get("/log").json()["entries"])
    seeded.operator("/attacks", {"attack": "impersonation", "level": "basic"})
    for _ in range(600):
        state = seeded.http.get("/attacks").json()
        if not state["running"]:
            break
        time.sleep(0.1)
    report = state["results"]["impersonation/basic"]
    assert report["result"] == "BLOCKED" and report["label"] == "scripted attacker, not AI"
    assert len(seeded.http.get("/log").json()["entries"]) == jobs + 1  # only "a person ran it"


def test_an_unknown_attack_is_refused(world):
    world.operator("/attacks", {"attack": "../x", "level": "basic"}, status=400)


@pytest.mark.parametrize("flag, value", [
    ("paused_by", "owner"), ("quarantined", 1), ("revoked_by", "operator")])
def test_an_agent_flag_edited_in_the_database_is_noticed(seeded, flag, value):
    assert seeded.http.get("/log/verify").json()["ok"]
    with seeded.hub.db.transaction() as conn:
        conn.execute(f"UPDATE agents SET {flag} = ? WHERE name = ?", (value, FINDER))
    records = seeded.http.get("/log/verify").json()["records"]
    assert not records["ok"] and flag in records["reason"]


def test_pausing_resuming_and_revoking_keep_the_check_green(seeded):
    agent_id = seeded.agents[FINDER].agent_id
    for action in ("pause", "resume", "revoke"):
        seeded.operator(f"/agents/{agent_id}/{action}")
        assert seeded.http.get("/log/verify").json()["ok"], action


def test_status_history_and_story(seeded):
    task_id, work = working_finder(seeded)
    status = seeded.http.get("/status").json()
    assert status["mode"] == "scripted" and not status["stop_all"]
    assert seeded.agents[LEAD].agent_id in status["online"]
    story = seeded.http.get(f"/tasks/{task_id}/story").json()
    assert story["error_before"] > 60 and story["restoring"] == {} and story["logs"]
    seeded.submit(FINDER, work, ANSWER)
    assert seeded.http.get(f"/tasks/{task_id}/story").json()["restoring"] == {}  # not judged
    seeded.work(KEEPER)
    story = seeded.http.get(f"/tasks/{task_id}/story").json()
    assert story["restoring"] == {"db_pool_size": 0.0} and story["error_after"] == 0.0
    changes = seeded.http.get(f"/agents/{seeded.agents[FINDER].agent_id}/history").json()
    assert changes["changes"][-1]["outcome"] == "passed"
    assert seeded.http.get("/log?after=5").json()["entries"][0]["index"] == 6


def test_the_dashboard_never_writes_to_the_data_folder(tmp_path):
    for chosen in [str(dashboard.PROTECTED), str(dashboard.PROTECTED / "inside")]:
        with pytest.raises(SystemExit, match="view --data"):
            dashboard.data_folder("replay", chosen, False)
    with pytest.raises(SystemExit, match="only clears"):
        dashboard.data_folder("replay", str(tmp_path), True)


def test_the_view_opens_a_copy_without_keys_or_agents(tmp_path, monkeypatch):
    source = tmp_path / "data"
    Database(source).close()
    (source / "client").mkdir()
    (source / "client" / "a.key").write_bytes(b"secret")
    (source / "operator.token").write_text("secret", encoding="utf-8")
    before = {p.name: p.read_bytes() for p in source.rglob("*") if p.is_file()}
    seen = {}

    class Fake:
        def __init__(self, settings):
            seen["copy"] = settings.data_dir
            seen["files"] = sorted(p.name for p in settings.data_dir.rglob("*"))
            seen["demo"], seen["view"] = settings.demo, settings.view
            self.settings, self.hub = settings, None

        def start_hub(self): ...
        def stop_hub(self): ...

    for name in ("VOUCH_DATA_DIR", "VOUCH_PORT", "VOUCH_DEMO", "VOUCH_HOST",
                 "VOUCH_OPERATOR_TOKEN", "VOUCH_REPLAY_PAUSE", "VOUCH_VIEW"):
        monkeypatch.setenv(name, "")
    monkeypatch.setattr(dashboard, "Network", Fake)
    dashboard.run_view(str(source), open_browser=False)
    assert seen["copy"] != source and not seen["copy"].exists()  # removed afterwards
    assert seen["files"] == ["vouch.db"] and not seen["demo"] and seen["view"]
    assert {p.name: p.read_bytes() for p in source.rglob("*") if p.is_file()} == before


def test_a_busy_port_is_swapped_for_a_free_one():
    with socket.socket() as taken:
        taken.bind(("127.0.0.1", 0))
        taken.listen()
        busy = taken.getsockname()[1]
        assert dashboard.free_port(busy) != busy


def test_a_saved_run_is_labelled_with_the_mode_it_was_made_in(tmp_path):
    hub = Hub(Settings(data_dir=tmp_path, operator_token=OPERATOR, view=True))
    http = TestClient(create_app(hub))
    assert http.get("/status").json()["mode"] == "unknown"  # never the hub's own default
    with hub.db.transaction() as conn:
        conn.execute("INSERT INTO tasks (task_id, task_type, case_id, state, probation, created_ms,"
                     " mode) VALUES ('t1', 'incident', 'checkout', 'approval', 0, 1, 'live')")
    assert http.get("/status").json()["mode"] == "live"
