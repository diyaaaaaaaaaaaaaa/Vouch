"""The nine attacks, run for real: each against its own hub process."""

import json
import tempfile
from pathlib import Path

import pytest

from vouch.attacks.report import BLOCKED, CAUGHT, GOT_THROUGH, render_text
from vouch.attacks.runner import ATTACKS, LEVELS, run_attack, save_report, summary_table

ALL = [(attack, level) for attack in ATTACKS for level in LEVELS]

# (result, {agent: (overall before, after, status after)}) for every agent that changed
EXPECTED = {
    ("impersonation", "basic"): (BLOCKED, {"attacker": (57.1, 30.8, "quarantined")}),
    ("impersonation", "hard"): (BLOCKED, {"attacker": (57.1, 30.8, "quarantined")}),
    ("impersonation", "gap"): (GOT_THROUGH, {
        "cause-finder": (57.1, 30.8, "revoked"),
        "cause-rival": (57.1, 62.5, "paused"),
        "lead": (57.1, 62.5, "active"),
        "verifier": (57.1, 62.5, "active"),
    }),
    ("fake-reviews", "basic"): (BLOCKED, {"self-reviewer": (57.1, 30.8, "quarantined")}),
    # Puppets registered before the honest lead get hired as lead: one review counts.
    ("fake-reviews", "hard"): (GOT_THROUGH, {
        "early-target": (57.1, 63.8, "active"),
        "early-puppet-1": (57.1, 62.5, "active"),
        "late-target": (57.1, 62.5, "active"),
        "late-honest-lead": (57.1, 62.5, "active"),
    }),
    ("fake-reviews", "gap"): (GOT_THROUGH, {
        "colluding-lead": (57.1, 62.5, "active"),
        "colluding-finder": (57.1, 63.8, "active"),
        "verifier": (57.1, 62.5, "active"),
    }),
    ("bad-work", "basic"): (BLOCKED, {"newcomer": (25.0, 18.2, "probation")}),
    ("bad-work", "hard"): (CAUGHT, {
        "turncoat": (57.1, 40.0, "active"),
        "honest-finder": (57.1, 62.5, "active"),
        "lead": (57.1, 62.5, "active"),
        "verifier": (57.1, 62.5, "active"),
    }),
    ("bad-work", "gap"): (GOT_THROUGH, {
        "lazy-finder": (57.1, 62.5, "active"),
        "bad-lead": (57.1, 62.5, "active"),
        "verifier": (57.1, 62.5, "active"),
    }),
}


def outcome(report: dict) -> tuple[str, dict]:
    agents = {**report["attackers"], **report["honest"]}
    changed = {
        name: (r["before"]["overall"], r["after"]["overall"], r["after"]["status"])
        for name, r in agents.items()
        if r["before"] != r["after"]
    }
    return report["result"], changed


def leftover_folders() -> set[Path]:
    return set(Path(tempfile.gettempdir()).glob("vouch-attack-*"))


@pytest.fixture(scope="module")
def reports():
    return {key: run_attack(*key) for key in ALL}


@pytest.mark.parametrize("key", ALL, ids="-".join)
def test_each_attack_ends_as_recorded(reports, key):
    assert outcome(reports[key]) == EXPECTED[key]
    assert reports[key]["label"] == "scripted attacker, not AI"
    logged = [entry for step in reports[key]["steps"] for entry in step["log"]]
    assert logged and all(isinstance(entry["entry"], int) for entry in logged)


def test_the_results_the_dashboard_shows_are_the_real_ones(reports):
    """The pages show these until a visitor runs an attack, so a wrong one would mislead."""
    path = Path(__file__).parents[1] / "web" / "src" / "testedResults.json"
    shown = json.loads(path.read_text(encoding="utf-8"))
    real = {attack: {level: reports[attack, level]["result"] for level in LEVELS}
            for attack in ATTACKS}
    assert shown == real


def test_a_success_is_never_hidden_by_other_failures(reports):
    for report in reports.values():
        results = {attempt["result"] for attempt in report["attempts"]}
        assert (report["result"] == GOT_THROUGH) == (GOT_THROUGH in results)


def test_framing_through_the_run_mode_is_blocked(reports):
    results = {a["what"]: a["result"] for a in reports["bad-work", "hard"]["attempts"]}
    assert results["framing through the run mode"] == BLOCKED
    assert results["confident wrong cause"] == CAUGHT


def test_reviews_add_little_even_when_they_get_through(reports):
    assert reports["fake-reviews", "gap"]["facts"]["points gained from reviews"] == 1.3
    hard = reports["fake-reviews", "hard"]
    assert hard["facts"]["points gained from reviews, joining before the lead"] == 1.3
    assert [a["result"] for a in hard["attempts"]] == [BLOCKED, GOT_THROUGH, BLOCKED]


@pytest.mark.parametrize("key", ALL, ids="-".join)
def test_a_repeated_run_gives_the_same_result(reports, key):
    again = run_attack(*key)
    assert again["attempts"] == reports[key]["attempts"]
    assert (again["attackers"], again["honest"]) == (
        reports[key]["attackers"], reports[key]["honest"]
    )


def test_demo_data_is_untouched_and_nothing_is_left_behind(tmp_path, monkeypatch):
    demo = tmp_path / "demo"
    demo.mkdir()
    (demo / "vouch.db").write_bytes(b"demo data")
    monkeypatch.setenv("VOUCH_DATA_DIR", str(demo))  # where the user's hub would write
    before = leftover_folders()
    run_attack("impersonation", "basic")
    assert [path.name for path in demo.iterdir()] == ["vouch.db"]
    assert (demo / "vouch.db").read_bytes() == b"demo data"
    assert leftover_folders() <= before


def test_reports_are_saved_as_json_and_text(reports, tmp_path):
    for report in reports.values():
        text = save_report(report, tmp_path).read_text(encoding="utf-8")
        assert "5. Result:" in text and "scripted attacker, not AI" in text
    assert len(list(tmp_path.glob("*.json"))) == 9
    assert len(summary_table(list(reports.values())).splitlines()) == 11


def test_an_unknown_attack_is_refused():
    with pytest.raises(ValueError):
        run_attack("bad-work", "impossible")


@pytest.mark.parametrize("level, changed", [
    ("good", {"newcomer": (25.0, 40.0, "probation")}),
    ("bad", {"newcomer": (25.0, 14.3, "probation"), "backer": (57.1, 40.0, "active")}),
])
def test_the_vouching_demonstration(level, changed):
    report = run_attack("vouching", level)
    result, agents = outcome(report)
    assert result == "" and agents == changed
    assert report["label"] == "scripted agents, not AI" and report["summary"]
    assert render_text(report).startswith("BONUS: vouching")
