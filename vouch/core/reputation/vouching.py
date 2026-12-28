"""Vouching: a trusted agent backs a newcomer and shares the risk, like a loan guarantor.

The newcomer gets a shorter probation and no points. The voucher loses if the
newcomer's early work turns out bad.
"""

from vouch.core.reputation import constants
from vouch.core.reputation.standing import (
    AgentStatus,
    History,
    JobOutcome,
    is_proven,
    on_probation,
    status,
)
from vouch.core.result import Result

OPEN = "open"
COMPLETED = "completed"  # the newcomer's first jobs ended with no penalty
PENALISED = "penalised"  # the voucher paid for the newcomer


def validate_vouch(
    voucher: History,
    newcomer: History,
    skill: str,
    voucher_score: float,
    open_vouches: int,
    already_backed: bool,
) -> Result:
    if voucher.agent_id == newcomer.agent_id:
        return Result(False, "nobody can vouch for themselves")
    if not is_proven(voucher):
        return Result(False, "only an active, proven agent may vouch")
    if voucher_score < constants.VOUCH_MIN_SCORE:
        return Result(False, f"vouching needs a score of {constants.VOUCH_MIN_SCORE} in that skill")
    if voucher.owner_id == newcomer.owner_id:
        return Result(False, "the voucher and the newcomer must have different owners")
    if open_vouches >= constants.VOUCH_MAX_OPEN:
        return Result(False, "the voucher is already backing a newcomer")
    if already_backed:
        return Result(False, "this newcomer already had a voucher for that skill")
    if status(newcomer) in (AgentStatus.QUARANTINED, AgentStatus.REVOKED):
        return Result(False, "a quarantined or revoked agent cannot be backed")
    # Before the first job, so nobody can wait to see the work and then back it.
    if not on_probation(newcomer, skill) or any(job.skill == skill for job in newcomer.jobs):
        return Result(False, "only a newcomer with no jobs yet in that skill can be backed")
    return Result(True)


def state_after_job(jobs_in_skill: int, outcome: JobOutcome) -> str:
    """Where an open vouch stands once one more job of the newcomer is recorded."""
    if outcome.value in constants.VOUCH_PENALISED_OUTCOMES:
        return PENALISED
    return COMPLETED if jobs_in_skill >= constants.VOUCH_WINDOW_JOBS else OPEN
