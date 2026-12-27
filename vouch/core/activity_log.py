"""A log where each entry is locked to the one before it by its hash."""

import copy
import hashlib
import json
from dataclasses import dataclass
from typing import Any

FIRST_PREV_HASH = "0" * 64


@dataclass(frozen=True)
class LogCheck:
    ok: bool
    reason: str = ""
    broken_index: int | None = None  # first bad entry, if one can be named


def _hash_entry(entry: dict[str, Any]) -> str:
    content = {key: value for key, value in entry.items() if key != "hash"}
    # Not signed data, so decimals (such as ranking scores) are allowed here.
    text = json.dumps(content, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def make_entry(
    index: int,
    prev_hash: str,
    actor: str,
    action: str,
    reason: str,
    details: dict[str, Any],
    now_ms: int,
) -> dict[str, Any]:
    entry = {
        "index": index,
        "time_ms": now_ms,
        "actor": actor,
        "action": action,
        "reason": reason,
        "details": copy.deepcopy(details),  # later edits by the caller must not leak in
        "prev_hash": prev_hash,
    }
    entry["hash"] = _hash_entry(entry)
    return entry


def append_entry(
    log: list[dict[str, Any]],
    actor: str,
    action: str,
    reason: str,
    details: dict[str, Any],
    now_ms: int,
) -> dict[str, Any]:
    prev_hash = log[-1]["hash"] if log else FIRST_PREV_HASH
    entry = make_entry(len(log), prev_hash, actor, action, reason, details, now_ms)
    log.append(entry)
    return entry


def verify_log(log: list[dict[str, Any]], saved_hash: str | None = None) -> LogCheck:
    """saved_hash is an earlier latest hash kept elsewhere. It reveals deleted endings."""
    prev_hash = FIRST_PREV_HASH
    for position, entry in enumerate(log):
        if entry.get("index") != position:
            return LogCheck(False, "entry missing or out of order", position)
        if entry.get("prev_hash") != prev_hash:
            return LogCheck(False, "link to the previous entry is broken", position)
        if entry.get("hash") != _hash_entry(entry):
            return LogCheck(False, "entry was edited", position)
        prev_hash = entry["hash"]
    if saved_hash is not None and all(entry["hash"] != saved_hash for entry in log):
        return LogCheck(False, "saved hash is gone: entries were deleted or rewritten")
    return LogCheck(True)
