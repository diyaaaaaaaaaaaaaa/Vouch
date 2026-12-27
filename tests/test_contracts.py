"""A hirer cannot write a contract that makes a worker fail unfairly."""

from dataclasses import replace

import pytest

from vouch.core.contracts import CheckOutcome, check_output_fields, validate_contract
from vouch.incidents.contracts import (
    SKILL_RULES,
    build_fix_contract,
    build_root_cause_contract,
    build_triage_contract,
)
from vouch.task_types import TASK_TYPES

NOW = 1_800_000_000_000
IDS = {"contract_id": "c1", "task_id": "t1", "issued_by": "lead", "deadline": NOW + 120_000}
CONTRACTS = [
    build_triage_contract("checkout", **IDS),
    build_root_cause_contract("checkout", [], **IDS),
    build_fix_contract("checkout", "db_pool_size", [], **IDS),
]


def is_valid(contract) -> bool:
    return validate_contract(contract, SKILL_RULES, NOW).ok


@pytest.mark.parametrize("contract", CONTRACTS)
def test_built_contracts_are_valid(contract):
    assert is_valid(contract)
    assert contract.task_type in TASK_TYPES


def test_unknown_input_is_refused():
    base = CONTRACTS[1]
    assert not is_valid(replace(base, inputs={**base.inputs, "lead_opinion": "payments"}))


def test_missing_input_is_refused():
    assert not is_valid(replace(CONTRACTS[1], inputs={"incident_id": "checkout"}))


@pytest.mark.parametrize("change", [
    {"checks": []},
    {"checks": ["evidence", "cause", "poetry"]},
    {"required_output_fields": ["cause_setting", "evidence", "secret_word"]},
    {"allowed_actions": []},
    {"skill": "cooking"},
])
def test_hirer_cannot_choose_the_rules(change):
    assert not is_valid(replace(CONTRACTS[1], **change))


@pytest.mark.parametrize("ahead, accepted", [(60_000, True), (59_999, False), (-1, False)])
def test_deadline(ahead, accepted):
    assert is_valid(replace(CONTRACTS[0], deadline=NOW + ahead)) is accepted


def test_decimals_are_refused():
    assert not is_valid(replace(CONTRACTS[0], deadline=NOW + 120_000.5))


@pytest.mark.parametrize("change", [
    {"skill": ["root-cause"]},
    {"inputs": None},
    {"checks": 5},
    {"deadline": "soon"},
    {"issued_by": ""},
])
def test_wrongly_typed_fields_are_refused_without_crashing(change):
    assert not is_valid(replace(CONTRACTS[1], **change))


@pytest.mark.parametrize("output",[None, "done", {}, {"evidence": []}])
def test_missing_output_fields_are_bad_format(output):
    assert check_output_fields(CONTRACTS[1], output).outcome is CheckOutcome.BAD_FORMAT


def test_complete_output_passes_the_field_check():
    output = {"cause_setting": "x", "evidence": []}
    assert check_output_fields(CONTRACTS[1], output).outcome is CheckOutcome.PASSED
