"""An agent's side: signs what it sends and trusts only what the hub signed."""

import secrets
import threading
import time
from collections.abc import Callable
from pathlib import Path

import httpx
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from vouch.core.identity.keys import agent_id_from_public_key, is_signed_by
from vouch.core.identity.messages import (
    NonceStore,
    sign_delivery,
    sign_message,
    verify_message,
)
from vouch.core.result import Result

PERMIT_PURPOSE = "vouch-permit"
NO_SESSION = "no open session"


class HubRefused(Exception):
    def __init__(self, status: int, reason: str) -> None:
        super().__init__(f"{status}: {reason}")
        self.status = status
        self.reason = reason


def system_clock() -> int:
    return int(time.time() * 1000)


def read_reply(response: httpx.Response) -> dict:
    if response.status_code != 200:
        body = response.json()
        raise HubRefused(response.status_code, body.get("reason") or str(body))
    return response.json()


class AgentClient:
    def __init__(
        self,
        key: Ed25519PrivateKey,
        hub_id: str,
        http: httpx.Client,
        token_file: Path | None = None,
        clock: Callable[[], int] = system_clock,
    ) -> None:
        """hub_id is given to the agent in advance, never taken from a reply."""
        self.key = key
        self.agent_id = agent_id_from_public_key(key.public_key())
        self.hub_id = hub_id
        self.http = http
        self.token_file = token_file
        self.clock = clock
        self.token = ""
        self._seen = NonceStore()
        self.refused_orders: list[str] = []
        # The heartbeat thread and the main one must not both sign in again.
        self._signing_in = threading.Lock()
        self.locked_out = False  # a revoked key never comes back

    def connect(self) -> None:
        """Reuse the saved session, so a quick restart is not a second session."""
        if self.token_file and self.token_file.exists():
            self.token = self.token_file.read_text(encoding="utf-8").strip()
            if self.http.get("/inbox", headers=self._auth()).status_code == 200:
                return
        self.open_session()

    def open_session(self) -> None:
        message = self.make_message("session_open", {})
        self.token = read_reply(self.http.post("/sessions", json=message))["token"]
        if self.token_file:
            self.token_file.write_text(self.token, encoding="utf-8")

    def close(self) -> None:
        message = self.make_message("session_close", {})
        self.http.request("DELETE", "/sessions", json=message, headers=self._auth())
        if self.token_file:
            self.token_file.unlink(missing_ok=True)

    def _signed_in(self, request: Callable[[], httpx.Response]) -> httpx.Response:
        """If the hub no longer has our session, open a new signed one and try again."""
        used = self.token
        response = request()
        if response.status_code != 401 or response.json().get("reason") != NO_SESSION:
            return response
        with self._signing_in:
            if self.locked_out:
                return response
            if self.token == used:  # otherwise another thread has already signed in
                try:
                    self.open_session()
                except HubRefused as refused:
                    self.locked_out = refused.status == 403
                    raise
        return request()

    def _auth(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}"}

    def make_message(self, kind: str, body: dict, task_id: str = "") -> dict:
        fields = {
            "version": 1,
            "type": kind,
            "sender": self.agent_id,
            "recipient": self.hub_id,
            "task_id": task_id,
            "nonce": secrets.token_hex(16),
            "timestamp": self.clock(),
            "body": body,
        }
        return sign_message(fields, self.key)

    def delivery_headers(self, message: dict) -> dict[str, str]:
        """The session token, and proof that this agent is the one sending."""
        return {**self._auth(), "X-Vouch-Delivery": sign_delivery(message, self.key)}

    def send(self, kind: str, body: dict, task_id: str = "") -> dict:
        message = self.make_message(kind, body, task_id)
        def post() -> httpx.Response:
            headers = self.delivery_headers(message)
            return self.http.post("/messages", json=message, headers=headers)

        return read_reply(self._signed_in(post))

    def discover(self, task_id: str, skill: str) -> list[dict]:
        params = {"task_id": task_id, "skill": skill}
        response = self._signed_in(
            lambda: self.http.get("/discovery", params=params, headers=self._auth())
        )
        return read_reply(response)["candidates"]

    def orders(self) -> list[dict]:
        """Only orders that pass every check are returned."""
        response = self._signed_in(lambda: self.http.get("/inbox", headers=self._auth()))
        accepted = []
        for order in read_reply(response)["orders"]:
            check = self.check_order(order)
            if check.ok:
                accepted.append(order)
            else:
                self.refused_orders.append(check.reason)
        return accepted

    def check_order(self, order: dict) -> Result:
        # The same rules as for any message, with the hub as the only allowed sender.
        message = verify_message(order, self.hub_id, self.clock(), self._seen)
        if not message.ok:
            return Result(False, f"order not from the hub: {message.reason}")
        if order["recipient"] != self.agent_id:
            return Result(False, "order is for another agent")
        if order["type"] != "work":
            return Result(True)
        return self._check_work(order["body"])

    def _check_work(self, body: dict) -> Result:
        permit = body.get("permit")
        signature = body.get("permit_signature")
        if not isinstance(permit, dict) or not isinstance(signature, str):
            return Result(False, "work has no permit")
        if not is_signed_by(PERMIT_PURPOSE, permit, signature, self.hub_id):
            return Result(False, "permit is not signed by the hub")
        if permit["agent_id"] != self.agent_id or permit["step_id"] != body["step_id"]:
            return Result(False, "permit is for someone or something else")
        if permit["expires"] < self.clock():
            return Result(False, "permit has expired")
        if permit["contract_id"] != body["contract"]["contract_id"]:
            return Result(False, "permit does not cover this contract's data")
        if permit["task_id"] != body["contract"]["task_id"]:
            return Result(False, "contract and permit are for different tasks")
        return Result(True)
