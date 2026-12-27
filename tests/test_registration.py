"""Two-signature registration and username rules."""

import pytest

from vouch.core.identity.keys import generate_keypair
from vouch.core.identity.messages import NonceStore
from vouch.core.identity.registration import sign_registration, verify_registration
from vouch.core.identity.usernames import validate_username

NOW = 1_800_000_000_000
SKILLS = {"log-triage", "root-cause"}
PERMITTED = {"read_incident", "submit_output"}


def make_profile(owner_id: str, agent_id: str, **changes) -> dict:
    profile = {
        "agent_id": agent_id,
        "owner_id": owner_id,
        "name": "triage-one",
        "description": "Reads logs",
        "skills": ["log-triage"],
        "permissions": ["read_incident"],
        "nonce": "r-1",
        "timestamp": NOW,
    }
    return {**profile, **changes}


def register(profile, owner_key, agent_key, nonces=None, known=None):
    return verify_registration(
        profile,
        sign_registration(profile, owner_key),
        sign_registration(profile, agent_key),
        NOW,
        nonces or NonceStore(),
        known or set(),
        SKILLS,
        PERMITTED,
    )


@pytest.fixture
def pair():
    return generate_keypair(), generate_keypair()


def test_valid_registration(pair):
    (owner_key, owner_id), (agent_key, agent_id) = pair
    assert register(make_profile(owner_id, agent_id), owner_key, agent_key).ok


def test_cannot_register_someone_elses_key(pair):
    (owner_key, owner_id), (_, victim_id) = pair
    result = register(make_profile(owner_id, victim_id), owner_key, owner_key)
    assert not result.ok and "agent signature" in result.reason


def test_owner_signature_is_required(pair):
    (_, owner_id), (agent_key, agent_id) = pair
    result = register(make_profile(owner_id, agent_id), agent_key, agent_key)
    assert not result.ok and "owner signature" in result.reason


def test_changed_profile_breaks_the_signatures(pair):
    (owner_key, owner_id), (agent_key, agent_id) = pair
    profile = make_profile(owner_id, agent_id)
    signatures = (sign_registration(profile, owner_key), sign_registration(profile, agent_key))
    profile["permissions"] = ["everything"]
    assert not verify_registration(profile, *signatures, NOW, NonceStore(), set(), SKILLS, PERMITTED).ok


def test_known_id_is_refused_even_if_revoked(pair):
    (owner_key, owner_id), (agent_key, agent_id) = pair
    result = register(make_profile(owner_id, agent_id), owner_key, agent_key, known={agent_id})
    assert not result.ok and "already registered" in result.reason


def test_reused_nonce_is_refused(pair):
    (owner_key, owner_id), (agent_key, agent_id) = pair
    nonces = NonceStore()
    profile = make_profile(owner_id, agent_id)
    assert register(profile, owner_key, agent_key, nonces).ok
    assert register(profile, owner_key, agent_key, nonces).reason == "nonce already used"


def test_old_registration_is_refused(pair):
    (owner_key, owner_id), (agent_key, agent_id) = pair
    profile = make_profile(owner_id, agent_id, timestamp=NOW - 60_001)
    assert not register(profile, owner_key, agent_key).ok


def test_owner_key_cannot_be_the_agent_key(pair):
    (owner_key, owner_id), _ = pair
    assert not register(make_profile(owner_id, owner_id), owner_key, owner_key).ok


@pytest.mark.parametrize(
    "skills", [[], ["log-triage", "log-triage"], ["cooking"], ["log-triage", "cooking"]]
)
def test_empty_repeated_or_unknown_skills_are_refused(pair, skills):
    (owner_key, owner_id), (agent_key, agent_id) = pair
    result = register(make_profile(owner_id, agent_id, skills=skills), owner_key, agent_key)
    assert not result.ok and "skills" in result.reason


@pytest.mark.parametrize("profile", [None, [], "profile", 5])
def test_a_profile_that_is_not_an_object_is_refused(profile):
    assert not verify_registration(profile, "a", "b", NOW, NonceStore(), set(), SKILLS, PERMITTED).ok


@pytest.mark.parametrize("name", ["abc", "a-b", "root-cause-2", "a" * 32])
def test_good_names(name):
    assert validate_username(name, []).ok


@pytest.mark.parametrize(
    "name", ["ab", "a" * 33, "-abc", "abc-", "Abc", "a_b", "a b", "abc\n", "аbc"]
)
def test_bad_names(name):
    assert not validate_username(name, []).ok


@pytest.mark.parametrize(
    "existing, attempt",
    [("bob-1", "bob-l"), ("bob-1", "bob-i"), ("bob-1", "b0b-1"), ("alice", "a1ice"),
     ("alice", "aiice"), ("alice", "alice")],
)
def test_look_alike_names_are_refused(existing, attempt):
    assert not validate_username(attempt, [existing]).ok
