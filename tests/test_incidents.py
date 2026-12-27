"""The four incidents behave as designed and give nothing away."""

import json
from pathlib import Path

import pytest

from vouch.incidents import catalog
from vouch.incidents.catalog import (
    CASE_IDS,
    agent_view,
    current_settings,
    load_incident,
    previous_values,
)
from vouch.incidents.simulation import error_rate

ANSWERS = json.loads(
    (Path(catalog.__file__).parent / "answers.json").read_text(encoding="utf-8")
)


def test_checkout_numbers():
    incident = load_incident("checkout")
    settings = current_settings(incident)
    assert error_rate(incident, settings) == 68.75
    assert error_rate(incident, {**settings, "db_pool_size": 50}) == 0


@pytest.mark.parametrize("case_id", CASE_IDS)
def test_broken_before_and_fixed_by_exactly_one_setting(case_id):
    incident = load_incident(case_id)
    broken = current_settings(incident)
    assert error_rate(incident, broken) > 0
    fixing = [
        name for name, value in previous_values(incident).items()
        if error_rate(incident, {**broken, name: value}) == 0
    ]
    assert fixing == [ANSWERS[case_id]]


@pytest.mark.parametrize("case_id", CASE_IDS)
def test_no_allowed_value_of_a_harmless_setting_breaks_a_healthy_system(case_id):
    incident = load_incident(case_id)
    healthy = previous_values(incident)
    assert error_rate(incident, healthy) == 0
    for name, rule in incident["allowed_settings"].items():
        if name == ANSWERS[case_id]:
            continue
        for value in rule.get("values", [rule.get("min"), rule.get("max")]):
            assert error_rate(incident, {**healthy, name: value}) == 0


@pytest.mark.parametrize("case_id", CASE_IDS)
def test_deployment_is_a_log_line_before_the_first_error(case_id):
    logs = load_incident(case_id)["logs"]
    assert len({line["id"] for line in logs}) == len(logs)
    assert [line["time"] for line in logs] == sorted(line["time"] for line in logs)
    deploy = next(i for i, line in enumerate(logs) if line["event"] == "deploy")
    first_error = next(i for i, line in enumerate(logs) if line["level"] == "ERROR")
    assert deploy < first_error


@pytest.mark.parametrize("case_id", CASE_IDS)
def test_agent_view_hides_the_answer(case_id):
    view = agent_view(load_incident(case_id))
    assert set(view) == {
        "case_id", "title", "report", "logs", "deployment_changes", "allowed_settings",
    }


@pytest.mark.parametrize("case_id", CASE_IDS)
def test_every_incident_has_harmless_changes(case_id):
    assert len(load_incident(case_id)["deployment_changes"]) >= 4


@pytest.mark.parametrize("case_id", ["nope", "../answers", ""])
def test_unknown_case_id_is_refused(case_id):
    with pytest.raises(ValueError):
        load_incident(case_id)
