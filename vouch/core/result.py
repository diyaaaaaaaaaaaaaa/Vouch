"""The yes/no-with-a-reason answer that validators return."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Result:
    ok: bool
    reason: str = ""
