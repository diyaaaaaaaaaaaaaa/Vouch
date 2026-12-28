"""Do the saved records that make up scores agree with the activity log?

The log is hash-linked; the tables are not. A row added, edited or removed
directly in the database would change a score while the log stayed whole.
"""

import sqlite3
from itertools import zip_longest

from vouch.core.result import Result


def _end_vouch(vouches: list[list], details: dict) -> None:
    for row in vouches:
        if row[1:3] == [details["newcomer_id"], details["skill"]]:
            row[4] = details["state"]


def _logged(entries: list[dict]) -> dict[str, list[list]]:
    records: dict[str, list[list]] = {
        "jobs": [], "identity_violations": [], "reviews": [], "vouches": [],
    }
    for entry in entries:
        details = entry.get("details", {})
        if entry.get("action") == "check" and "job" in details:
            records["jobs"].append(details["job"])
        elif entry.get("action") == "identity_violation":
            records["identity_violations"] += [
                [details["agent_id"], skill] for skill in details.get("skills", [])
            ]
        elif entry.get("action") == "review" and "review" in details:
            records["reviews"].append(details["review"])
        elif entry.get("action") == "vouch" and "vouch" in details:
            records["vouches"].append([*details["vouch"], "open"])
        elif entry.get("action") == "vouch_end":
            _end_vouch(records["vouches"], details)
    return records


QUERIES = {
    "jobs": "SELECT job_id, agent_id, skill, case_id, outcome, counted FROM jobs ORDER BY seq",
    "identity_violations": "SELECT agent_id, skill FROM identity_violations ORDER BY seq",
    "reviews": "SELECT job_id, reviewer_id, reviewee_id, skill, value, reason FROM reviews ORDER BY rowid",
    "vouches": "SELECT voucher_id, newcomer_id, skill, reason, state FROM vouches ORDER BY seq",
}


FLAGS = {"paused_by": None, "quarantined": 0, "revoked_by": None}


def _check_flags(conn: sqlite3.Connection, entries: list[dict]) -> Result:
    """Replays each agent's logged state changes and compares the result."""
    logged: dict[str, dict] = {}
    for entry in entries:
        if entry.get("action") == "agent_state":
            details = entry["details"]
            logged.setdefault(details["agent_id"], {}).update(details["set"])
    for row in conn.execute("SELECT agent_id, name, paused_by, quarantined, revoked_by FROM agents"):
        expected = FLAGS | logged.get(row["agent_id"], {})
        for flag, value in expected.items():
            if row[flag] != value:
                return Result(False, f"agent {row['name']}: {flag} is {row[flag]!r}, "
                                     f"but the log says {value!r}")
    return Result(True)


def check_records(conn: sqlite3.Connection, entries: list[dict]) -> Result:
    """Names the first row that differs, table by table in the order it was written."""
    logged = _logged(entries)
    for table, query in QUERIES.items():
        saved = [list(row) for row in conn.execute(query)]
        for number, (row, entry) in enumerate(zip_longest(saved, logged[table]), start=1):
            if row == entry:
                continue
            if entry is None:
                return Result(False, f"{table} row {number} {row} is not in the activity log")
            if row is None:
                return Result(False, f"{table} row {number} {entry} is logged but missing")
            return Result(False, f"{table} row {number} is {row}, but the log says {entry}")
    return _check_flags(conn, entries)
