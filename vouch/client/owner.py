"""An owner's side. The owner's key stays here; only signatures are sent."""

import secrets
from collections.abc import Callable

import httpx
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from vouch.client.agent_client import read_reply, system_clock
from vouch.core.identity.keys import agent_id_from_public_key, sign
from vouch.core.identity.registration import sign_registration, sign_replacement

LOGIN_PURPOSE = "vouch-login"


class OwnerClient:
    def __init__(
        self,
        key: Ed25519PrivateKey,
        http: httpx.Client,
        name: str,
        clock: Callable[[], int] = system_clock,
    ) -> None:
        self.key = key
        self.owner_id = agent_id_from_public_key(key.public_key())
        self.http = http
        self.name = name
        self.clock = clock
        self.token = ""

    def sign_in(self) -> None:
        """Creates the clearly labelled test owner on first use."""
        request = {
            "owner_id": self.owner_id,
            "name": self.name,
            "nonce": secrets.token_hex(16),
            "timestamp": self.clock(),
        }
        body = {"request": request, "signature": sign(LOGIN_PURPOSE, request, self.key)}
        self.token = read_reply(self.http.post("/auth/test-owner", json=body))["token"]

    def post(self, path: str, body: dict | None = None) -> dict:
        headers = {"Authorization": f"Bearer {self.token}"}
        return read_reply(self.http.post(path, json=body, headers=headers))

    def profile(
        self, agent_key: Ed25519PrivateKey, name: str, skills: list[str], permissions: list[str]
    ) -> dict:
        return {
            "agent_id": agent_id_from_public_key(agent_key.public_key()),
            "owner_id": self.owner_id,
            "name": name,
            "description": f"{name} ({', '.join(skills)})",
            "skills": skills,
            "permissions": permissions,
            "nonce": secrets.token_hex(16),
            "timestamp": self.clock(),
        }

    def register(
        self,
        agent_key: Ed25519PrivateKey,
        name: str,
        skills: list[str],
        permissions: list[str],
    ) -> str:
        profile = self.profile(agent_key, name, skills, permissions)
        return self.post("/agents", {
            "profile": profile,
            "owner_signature": sign_registration(profile, self.key),
            "agent_signature": sign_registration(profile, agent_key),
        })["agent_id"]

    def replace(
        self,
        old_id: str,
        new_key: Ed25519PrivateKey,
        name: str,
        skills: list[str],
        permissions: list[str],
    ) -> str:
        profile = {**self.profile(new_key, name, skills, permissions), "replaces": old_id}
        return self.post(f"/agents/{old_id}/replace", {
            "profile": profile,
            "owner_signature": sign_replacement(profile, self.key),
            "agent_signature": sign_replacement(profile, new_key),
        })["agent_id"]
