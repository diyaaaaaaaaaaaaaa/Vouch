"""Who is calling: the operator or an owner. Agents are handled in sessions.py."""

import hashlib
import hmac
import secrets
import sqlite3
from dataclasses import dataclass

from vouch.core.identity.keys import is_signed_by
from vouch.core.identity.messages import MAX_FIELD_LENGTH, is_fresh
from vouch.core.identity.usernames import validate_owner_name
from vouch.hub import constants
from vouch.hub.db import SqlNonceStore
from vouch.hub.state import Hub, Refused

LOGIN_PURPOSE = "vouch-login"


@dataclass(frozen=True)
class Actor:
    role: str  # "operator" or "owner"
    owner_id: str | None = None

    @property
    def name(self) -> str:
        return self.owner_id or self.role


def hash_token(token: str) -> str:
    """Only hashes are stored, so a copy of the database holds no usable tokens."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def load_operator_token(hub: Hub) -> tuple[str, str]:
    """Returns the token and where it came from. The token itself is never printed."""
    if hub.settings.operator_token:
        return hub.settings.operator_token, "the VOUCH_OPERATOR_TOKEN setting (.env)"
    path = hub.settings.data_dir / "operator.token"
    if not path.exists():
        path.write_text(secrets.token_urlsafe(32), encoding="utf-8")
    return path.read_text(encoding="utf-8").strip(), str(path)


def actor_from_token(
    hub: Hub, conn: sqlite3.Connection, operator_token: str, token: str
) -> Actor:
    if token and hmac.compare_digest(token.encode("utf-8"), operator_token.encode("utf-8")):
        return Actor("operator")
    if token and hub.demo_tokens.get(hash_token(token), 0) > hub.clock():
        return Actor("operator")
    row = conn.execute(
        "SELECT * FROM owner_logins WHERE token_hash = ?", (hash_token(token),)
    ).fetchone()
    if not row or row["expires_ms"] < hub.clock():
        raise Refused("sign in first", 401)
    return Actor("owner", row["owner_id"])


def is_signed_in(hub: Hub, conn: sqlite3.Connection, operator_token: str, token: str) -> bool:
    """True for a person's sign-in or an agent's open session."""
    session = conn.execute(
        "SELECT 1 FROM sessions WHERE token_hash = ? AND closed = 0", (hash_token(token),)
    ).fetchone()
    if session:
        return True
    try:
        actor_from_token(hub, conn, operator_token, token)
    except Refused:
        return False
    return True


def owner_sign_in(hub: Hub, conn: sqlite3.Connection, body: dict, create: bool) -> str:
    """The owner proves it holds its key."""
    request, signature = body.get("request"), body.get("signature")
    if not isinstance(request, dict) or set(request) != {"owner_id", "name", "nonce", "timestamp"}:
        raise Refused("request needs owner_id, name, nonce and timestamp", 400)
    owner_id, name = request["owner_id"], request["name"]
    if not all(isinstance(value, str) for value in (owner_id, name, request["nonce"])):
        raise Refused("owner_id, name and nonce must be text", 400)
    if len(owner_id) > MAX_FIELD_LENGTH or len(request["nonce"]) > MAX_FIELD_LENGTH:
        raise Refused("owner_id or nonce is too long", 400)
    if not isinstance(signature, str) or not is_signed_by(
        LOGIN_PURPOSE, request, signature, owner_id
    ):
        raise Refused("owner signature is not valid", 401)
    if type(request["timestamp"]) is not int or not is_fresh(request["timestamp"], hub.clock()):
        raise Refused("timestamp is more than 60 seconds off", 401)
    if not SqlNonceStore(conn).use(LOGIN_PURPOSE, request["nonce"]):
        raise Refused("nonce already used", 401)

    known = conn.execute("SELECT 1 FROM owners WHERE owner_id = ?", (owner_id,)).fetchone()
    if not known:
        if not create:
            raise Refused("unknown owner", 401)
        names = [row["name"] for row in conn.execute("SELECT name FROM owners")]
        check = validate_owner_name(name, names)
        if not check.ok:
            raise Refused(check.reason, 400)
        conn.execute(
            "INSERT INTO owners (owner_id, name, is_test, created_ms) VALUES (?, ?, 1, ?)",
            (owner_id, name, hub.clock()),
        )
        hub.log(conn, owner_id, "test_owner_created", "clearly labelled test owner")
    token = secrets.token_urlsafe(32)
    conn.execute(
        "INSERT INTO owner_logins VALUES (?, ?, ?)",
        (hash_token(token), owner_id, hub.clock() + constants.OWNER_LOGIN_MS),
    )
    return token


def demo_operator_sign_in(hub: Hub, client_host: str, host: str, origin: str) -> str:
    """A separate short-lived token, so the real operator token never reaches a browser."""
    if not hub.settings.demo or hub.settings.host != "127.0.0.1":
        raise Refused("this hub is not in demo mode", 404)
    local = {f"127.0.0.1:{hub.settings.port}", f"localhost:{hub.settings.port}"}
    # Host stops DNS rebinding; Origin stops another website's page from asking.
    if client_host != "127.0.0.1" or host not in local or origin != f"http://{host}":
        raise Refused("only a page served by this hub on this computer may do that")
    token = secrets.token_urlsafe(32)
    hub.demo_tokens[hash_token(token)] = hub.clock() + constants.OWNER_LOGIN_MS
    return token
