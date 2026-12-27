"""Do the saved records that make up scores agree with the activity log?

The log is hash-linked; the tables are not. A row added, edited or removed
directly in the database would change a score while the log stayed whole.
"""

import sqlite3
from itertools import zip_longest

from vouch.core.result import Result


def _logged(entries: list[dict]) -> dict[str, list[list]]:
    records: dict[str, list[list]] = {"jobs": [], "identity_violations": [], "reviews": []}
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
    return records


QUERIES = {
    "jobs": "SELECT job_id, agent_id, skill, case_id, outcome, counted FROM jobs ORDER BY seq",
    "identity_violations": "SELECT agent_id, skill FROM identity_violations ORDER BY seq",
    "reviews": "SELECT job_id, reviewer_id, reviewee_id, skill, value, reason FROM reviews ORDER BY rowid",
}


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
    return Result(True)
