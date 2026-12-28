"""The Hub object every part of the hub receives, and how it refuses requests."""

import secrets
import sqlite3
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from vouch.core.identity.keys import agent_id_from_public_key, sign
from vouch.core.identity.messages import sign_message
from vouch.hub.config import Settings
from vouch.hub.db import Database, write_log, write_log_once
from vouch.task_types import TASK_TYPES

PERMIT_PURPOSE = "vouch-permit"


class Refused(Exception):
    """A request the hub says no to. Raising it undoes the request's changes."""

    def __init__(self, reason: str, status: int = 403) -> None:
        super().__init__(reason)
        self.reason = reason
        self.status = status


@dataclass(frozen=True)
class Reply:
    """Used when a request is refused but its penalty must still be saved."""

    status: int = 200
    body: dict[str, Any] = field(default_factory=dict)


def system_clock() -> int:
    return int(time.time() * 1000)


def new_id(prefix: str) -> str:
    return f"{prefix}-{secrets.token_hex(8)}"


class Hub:
    def __init__(self, settings: Settings, clock: Callable[[], int] = system_clock) -> None:
        self.settings = settings
        self.clock = clock
        self.db = Database(settings.data_dir)
        self.demo_tokens: dict[str, int] = {}  # hash to expiry; forgotten on restart
        self.key = _load_or_create_key(settings)
        self.hub_id = agent_id_from_public_key(self.key.public_key())
        # Public: agents are given this so they can reject forged orders.
        (settings.data_dir / "hub_id.txt").write_text(self.hub_id, encoding="utf-8")
        self.task_type_name, self.task_type = next(iter(TASK_TYPES.items()))

    @property
    def lead_skill(self) -> str:
        return self.task_type["skill_order"][0]

    @property
    def worker_skill(self) -> str:
        return self.task_type["skill_order"][1]

    @property
    def verifier_skill(self) -> str:
        return self.task_type["skill_order"][2]

    def log(
        self,
        conn: sqlite3.Connection,
        actor: str,
        action: str,
        reason: str,
        details: dict[str, Any] | None = None,
    ) -> None:
        write_log(conn, self.clock(), actor, action, reason, details)

    def log_once(
        self,
        conn: sqlite3.Connection,
        actor: str,
        action: str,
        reason: str,
        details: dict[str, Any] | None = None,
    ) -> None:
        """For things anyone can repeat as often as they like."""
        write_log_once(conn, self.clock(), actor, action, reason, details)

    def signed_order(self, recipient: str, kind: str, task_id: str, body: dict) -> dict:
        fields = {
            "version": 1,
            "type": kind,
            "sender": self.hub_id,
            "recipient": recipient,
            "task_id": task_id,
            "nonce": secrets.token_hex(16),
            "timestamp": self.clock(),
            "body": body,
        }
        return sign_message(fields, self.key)

    def sign_permit(self, permit: dict) -> str:
        return sign(PERMIT_PURPOSE, permit, self.key)


def _load_or_create_key(settings: Settings) -> Ed25519PrivateKey:
    path = settings.data_dir / "hub.key"  # *.key is in .gitignore
    if path.exists():
        return Ed25519PrivateKey.from_private_bytes(path.read_bytes())
    key = Ed25519PrivateKey.generate()
    path.write_bytes(key.private_bytes_raw())
    return key
