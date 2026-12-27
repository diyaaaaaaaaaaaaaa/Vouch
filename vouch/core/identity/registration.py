"""Registration needs the owner's signature AND the agent's signature."""

from typing import Any

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from vouch.core.identity.keys import is_signed_by, sign
from vouch.core.identity.messages import NonceStore, is_fresh
from vouch.core.result import Result

REGISTRATION_PURPOSE = "vouch-registration"

REGISTRATION_FIELDS: dict[str, type] = {
    "agent_id": str,
    "owner_id": str,
    "name": str,
    "description": str,
    "skills": list,
    "permissions": list,
    "nonce": str,
    "timestamp": int,
}


def sign_registration(profile: dict[str, Any], private_key: Ed25519PrivateKey) -> str:
    return sign(REGISTRATION_PURPOSE, profile, private_key)


def verify_registration(
    profile: dict[str, Any],
    owner_signature: str,
    agent_signature: str,
    now_ms: int,
    nonces: NonceStore,
    known_agent_ids: set[str],
) -> Result:
    """known_agent_ids must hold every ID ever registered, including revoked ones."""
    if not _is_well_formed(profile):
        return Result(False, "missing, extra or wrongly typed field")
    if profile["agent_id"] in known_agent_ids:
        return Result(False, "this agent ID was already registered")
    if profile["agent_id"] == profile["owner_id"]:
        return Result(False, "owner and agent need different keys")
    if not is_fresh(profile["timestamp"], now_ms):
        return Result(False, "timestamp is more than 60 seconds off")
    if not is_signed_by(REGISTRATION_PURPOSE, profile, owner_signature, profile["owner_id"]):
        return Result(False, "owner signature is not valid")
    # Stops anyone registering a public key they do not hold.
    if not is_signed_by(REGISTRATION_PURPOSE, profile, agent_signature, profile["agent_id"]):
        return Result(False, "agent signature is not valid")
    if not nonces.use(REGISTRATION_PURPOSE, profile["nonce"]):
        return Result(False, "nonce already used")
    return Result(True)


def _is_well_formed(profile: dict[str, Any]) -> bool:
    if set(profile) != set(REGISTRATION_FIELDS):
        return False
    if any(type(profile[name]) is not kind for name, kind in REGISTRATION_FIELDS.items()):
        return False
    return all(isinstance(item, str) for item in profile["skills"] + profile["permissions"])
