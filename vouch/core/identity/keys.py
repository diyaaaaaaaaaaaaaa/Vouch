"""Ed25519 keys, did:key IDs and purpose-bound signatures."""

import base64
from typing import Any

import base58
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

from vouch.core.identity.canonical import canonical_json

DID_PREFIX = "did:key:z"  # "z" means the rest is base58
ED25519_MARKER = b"\xed\x01"  # did:key's tag for an Ed25519 public key


def generate_keypair() -> tuple[Ed25519PrivateKey, str]:
    private_key = Ed25519PrivateKey.generate()
    return private_key, agent_id_from_public_key(private_key.public_key())


def agent_id_from_public_key(public_key: Ed25519PublicKey) -> str:
    raw = ED25519_MARKER + public_key.public_bytes_raw()
    return DID_PREFIX + base58.b58encode(raw).decode("ascii")


def public_key_from_agent_id(agent_id: str) -> Ed25519PublicKey:
    """Raises ValueError if the text is not exactly an Ed25519 did:key."""
    if not agent_id.startswith(DID_PREFIX):
        raise ValueError("not a did:key ID")
    raw = base58.b58decode(agent_id[len(DID_PREFIX):])
    if len(raw) != 34 or not raw.startswith(ED25519_MARKER):
        raise ValueError("not an Ed25519 did:key ID")
    public_key = Ed25519PublicKey.from_public_bytes(raw[len(ED25519_MARKER):])
    # The decoder ignores trailing spaces. Without this check one key could
    # register twice under two spellings.
    if agent_id_from_public_key(public_key) != agent_id:
        raise ValueError("ID is not in its standard spelling")
    return public_key


def _signed_bytes(purpose: str, data: Any) -> bytes:
    # The purpose is signed too, so a signature cannot be reused elsewhere.
    return canonical_json({"purpose": purpose, "data": data})


def sign(purpose: str, data: Any, private_key: Ed25519PrivateKey) -> str:
    return base64.b64encode(private_key.sign(_signed_bytes(purpose, data))).decode("ascii")


def is_signed_by(purpose: str, data: Any, signature: str, signer_id: str) -> bool:
    try:
        public_key = public_key_from_agent_id(signer_id)
        raw_signature = base64.b64decode(signature, validate=True)
        public_key.verify(raw_signature, _signed_bytes(purpose, data))
    except (InvalidSignature, ValueError, TypeError, RecursionError):
        return False
    return True
