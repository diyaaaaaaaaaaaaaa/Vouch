"""Keys, canonical form and signed messages, including abuse."""

import pytest

from vouch.core.identity.canonical import canonical_json
from vouch.core.identity.keys import (
    generate_keypair,
    is_signed_by,
    public_key_from_agent_id,
    sign,
)
from vouch.core.identity.messages import NonceStore, sign_message, verify_message

NOW = 1_800_000_000_000


def make_fields(sender: str, **changes) -> dict:
    fields = {
        "version": 1,
        "type": "task_offer",
        "sender": sender,
        "recipient": "hub",
        "task_id": "task-1",
        "nonce": "n-1",
        "timestamp": NOW,
        "body": {"answer": "yes"},
    }
    return {**fields, **changes}


def test_key_order_does_not_change_the_bytes():
    assert canonical_json({"b": 1, "a": 2}) == canonical_json({"a": 2, "b": 1})


@pytest.mark.parametrize("data", [1.0, 2**53, {"é": 1}, {1: "x"}, {"a": float("nan")}])
def test_unsignable_data_is_refused(data):
    with pytest.raises(ValueError):
        canonical_json(data)


def test_agent_id_round_trip():
    private_key, agent_id = generate_keypair()
    assert agent_id.startswith("did:key:z")
    found = public_key_from_agent_id(agent_id)
    assert found.public_bytes_raw() == private_key.public_key().public_bytes_raw()


def test_a_second_spelling_of_an_id_is_refused():
    _, agent_id = generate_keypair()
    with pytest.raises(ValueError):
        public_key_from_agent_id(agent_id + " ")


def test_signature_cannot_be_reused_for_another_purpose():
    private_key, agent_id = generate_keypair()
    signature = sign("vouch-message", {"x": 1}, private_key)
    assert is_signed_by("vouch-message", {"x": 1}, signature, agent_id)
    assert not is_signed_by("vouch-registration", {"x": 1}, signature, agent_id)


def test_valid_message_is_accepted():
    private_key, agent_id = generate_keypair()
    message = sign_message(make_fields(agent_id), private_key)
    assert verify_message(message, agent_id, NOW, NonceStore()).ok


@pytest.mark.parametrize(
    "field, value",
    [("body", {"answer": "no"}), ("recipient", "someone"), ("task_id", "task-2"),
     ("type", "other"), ("nonce", "n-2"), ("timestamp", NOW + 1), ("version", 2)],
)
def test_tampered_message_is_refused(field, value):
    private_key, agent_id = generate_keypair()
    message = sign_message(make_fields(agent_id), private_key)
    message[field] = value
    check = verify_message(message, agent_id, NOW, NonceStore())
    assert not check.ok and check.reason == "bad signature"


def test_extra_field_is_refused():
    private_key, agent_id = generate_keypair()
    message = sign_message(make_fields(agent_id), private_key)
    message["note"] = "unsigned extra"
    assert not verify_message(message, agent_id, NOW, NonceStore()).ok


def test_wrong_key_is_refused():
    _, agent_id = generate_keypair()
    other_key, _ = generate_keypair()
    message = sign_message(make_fields(agent_id), other_key)
    check = verify_message(message, agent_id, NOW, NonceStore())
    assert not check.ok and not check.impersonation


def test_own_replayed_message_is_refused_without_penalty():
    private_key, agent_id = generate_keypair()
    message = sign_message(make_fields(agent_id), private_key)
    nonces = NonceStore()
    assert verify_message(message, agent_id, NOW, nonces).ok
    again = verify_message(message, agent_id, NOW + 1000, nonces)
    assert not again.ok and again.reason == "nonce already used"
    assert not again.impersonation


@pytest.mark.parametrize("offset, accepted", [(60_000, True), (-60_000, True),
                                              (60_001, False), (-60_001, False)])
def test_clock_window(offset, accepted):
    private_key, agent_id = generate_keypair()
    message = sign_message(make_fields(agent_id, timestamp=NOW + offset), private_key)
    assert verify_message(message, agent_id, NOW, NonceStore()).ok is accepted


def test_forged_message_does_not_use_up_the_nonce():
    private_key, agent_id = generate_keypair()
    other_key, _ = generate_keypair()
    nonces = NonceStore()
    verify_message(sign_message(make_fields(agent_id), other_key), agent_id, NOW, nonces)
    genuine = sign_message(make_fields(agent_id), private_key)
    assert verify_message(genuine, agent_id, NOW, nonces).ok


@pytest.mark.parametrize("signed_by_victim", [True, False])
def test_claiming_another_id_is_impersonation_with_any_signature(signed_by_victim):
    victim_key, victim_id = generate_keypair()
    attacker_key, attacker_id = generate_keypair()
    signer = victim_key if signed_by_victim else attacker_key
    message = sign_message(make_fields(victim_id), signer)
    check = verify_message(message, attacker_id, NOW, NonceStore())
    assert not check.ok and check.impersonation


def test_impersonation_is_found_even_in_a_malformed_message():
    check = verify_message({"sender": "victim"}, "attacker", NOW, NonceStore())
    assert check.impersonation
