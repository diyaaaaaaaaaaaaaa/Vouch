"""Signing and checking the messages agents send through the hub."""

from dataclasses import dataclass
from typing import Any

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from vouch.core.identity.keys import is_signed_by, sign

MESSAGE_PURPOSE = "vouch-message"
MAX_CLOCK_SKEW_MS = 60_000

# Every field a message has, apart from the signature, and its type.
MESSAGE_FIELDS: dict[str, type] = {
    "version": int,
    "type": str,
    "sender": str,
    "recipient": str,
    "task_id": str,
    "nonce": str,
    "timestamp": int,
    "body": dict,
}


class NonceStore:
    """Remembers used nonces. In memory for now; the hub will save them."""

    def __init__(self) -> None:
        self._used: set[tuple[str, str]] = set()

    def use(self, scope: str, nonce: str) -> bool:
        """Mark a nonce as used. False means it was already used."""
        if (scope, nonce) in self._used:
            return False
        self._used.add((scope, nonce))
        return True


@dataclass(frozen=True)
class MessageCheck:
    ok: bool
    reason: str = ""
    impersonation: bool = False  # proven: punish the session's agent


def sign_message(fields: dict[str, Any], private_key: Ed25519PrivateKey) -> dict[str, Any]:
    return {**fields, "signature": sign(MESSAGE_PURPOSE, fields, private_key)}


def is_fresh(timestamp_ms: int, now_ms: int) -> bool:
    return abs(now_ms - timestamp_ms) <= MAX_CLOCK_SKEW_MS


def claims_another_sender(session_agent_id: str, message: dict[str, Any]) -> bool:
    sender = message.get("sender")
    return isinstance(sender, str) and sender != session_agent_id


def verify_message(
    message: dict[str, Any], session_agent_id: str, now_ms: int, nonces: NonceStore
) -> MessageCheck:
    """Accept or refuse one message that arrived on one agent's session."""
    if not isinstance(message, dict):
        return MessageCheck(False, "message is not an object")
    # First, so a bad signature or format can never skip the penalty.
    if claims_another_sender(session_agent_id, message):
        return MessageCheck(False, "claimed another agent's ID", impersonation=True)
    if not _has_exact_fields(message):
        return MessageCheck(False, "missing, extra or wrongly typed field")

    unsigned = {name: message[name] for name in MESSAGE_FIELDS}
    if not is_signed_by(MESSAGE_PURPOSE, unsigned, message["signature"], message["sender"]):
        return MessageCheck(False, "bad signature")
    if not is_fresh(message["timestamp"], now_ms):
        return MessageCheck(False, "timestamp is more than 60 seconds off")
    # Last, so only a genuine message can use up a nonce.
    if not nonces.use(message["sender"], message["nonce"]):
        return MessageCheck(False, "nonce already used")
    return MessageCheck(True)


def _has_exact_fields(message: dict[str, Any]) -> bool:
    if set(message) != set(MESSAGE_FIELDS) | {"signature"}:
        return False
    if not isinstance(message["signature"], str):
        return False
    # type() rather than isinstance(): True must not pass as a number.
    return all(type(message[name]) is kind for name, kind in MESSAGE_FIELDS.items())
