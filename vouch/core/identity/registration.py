"""Registration needs the owner's signature AND the agent's signature."""

from typing import Any

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from vouch.core.identity.keys import is_signed_by, sign
from vouch.core.identity.messages import NonceStore, is_fresh
from vouch.core.result import Result

REGISTRATION_PURPOSE = "vouch-registration"
REPLACEMENT_PURPOSE = "vouch-replacement"  # owner approves a new key for an old agent
MAX_DESCRIPTION_LENGTH = 300
MAX_NONCE_LENGTH = 128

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


def sign_replacement(profile: dict[str, Any], private_key: Ed25519PrivateKey) -> str:
    return sign(REPLACEMENT_PURPOSE, profile, private_key)


def verify_registration(
    profile: dict[str, Any],
    owner_signature: str,
    agent_signature: str,
    now_ms: int,
    nonces: NonceStore,
    known_agent_ids: set[str],
    known_skills: set[str],
    known_permissions: set[str],
) -> Result:
    """known_agent_ids must hold every ID ever registered, including revoked ones."""
    return _verify(
        profile, REGISTRATION_FIELDS, REGISTRATION_PURPOSE, owner_signature,
        agent_signature, now_ms, nonces, known_agent_ids, known_skills,
        known_permissions,
    )


def verify_replacement(
    profile: dict[str, Any],
    owner_signature: str,
    agent_signature: str,
    now_ms: int,
    nonces: NonceStore,
    known_agent_ids: set[str],
    known_skills: set[str],
    known_permissions: set[str],
) -> Result:
    """A registration that also names the old ID it takes over ("replaces")."""
    fields = {**REGISTRATION_FIELDS, "replaces": str}
    return _verify(
        profile, fields, REPLACEMENT_PURPOSE, owner_signature,
        agent_signature, now_ms, nonces, known_agent_ids, known_skills,
        known_permissions,
    )


def _verify(
    profile: dict[str, Any],
    fields: dict[str, type],
    purpose: str,
    owner_signature: str,
    agent_signature: str,
    now_ms: int,
    nonces: NonceStore,
    known_agent_ids: set[str],
    known_skills: set[str],
    known_permissions: set[str],
) -> Result:
    if not _is_well_formed(profile, fields):
        return Result(False, "missing, extra or wrongly typed field")
    skills = profile["skills"]
    # Identity penalties are applied per skill, so no skills would mean no penalty.
    if not skills or len(set(skills)) != len(skills) or not set(skills) <= known_skills:
        return Result(False, "skills must be a non-empty list of known skills, no repeats")
    permissions = profile["permissions"]
    if len(set(permissions)) != len(permissions) or not set(permissions) <= known_permissions:
        return Result(False, "permissions must be known to the task type, no repeats")
    if len(profile["description"]) > MAX_DESCRIPTION_LENGTH:
        return Result(False, f"description is over {MAX_DESCRIPTION_LENGTH} characters")
    if len(profile["nonce"]) > MAX_NONCE_LENGTH:
        return Result(False, "nonce is too long")
    if profile["agent_id"] in known_agent_ids:
        return Result(False, "this agent ID was already registered")
    if profile["agent_id"] == profile["owner_id"]:
        return Result(False, "owner and agent need different keys")
    if not is_fresh(profile["timestamp"], now_ms):
        return Result(False, "timestamp is more than 60 seconds off")
    if not is_signed_by(purpose, profile, owner_signature, profile["owner_id"]):
        return Result(False, "owner signature is not valid")
    # Stops anyone registering a public key they do not hold.
    if not is_signed_by(purpose, profile, agent_signature, profile["agent_id"]):
        return Result(False, "agent signature is not valid")
    if not nonces.use(REGISTRATION_PURPOSE, profile["nonce"]):
        return Result(False, "nonce already used")
    return Result(True)


def _is_well_formed(profile: Any, fields: dict[str, type]) -> bool:
    if not isinstance(profile, dict) or set(profile) != set(fields):
        return False
    if any(type(profile[name]) is not kind for name, kind in fields.items()):
        return False
    return all(isinstance(item, str) for item in profile["skills"] + profile["permissions"])
