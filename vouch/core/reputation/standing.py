"""An agent's job history and what it allows: passes, probation, quarantine."""

from dataclasses import dataclass, field
from enum import Enum

from vouch.core.contracts import CheckOutcome
from vouch.core.reputation import constants


class JobOutcome(str, Enum):
    PASSED = "passed"
    WRONG_WORK = "wrong_work"
    INVENTED_EVIDENCE = "invented_evidence"
    NOT_DELIVERED = "not_delivered"


class AgentStatus(str, Enum):
    PROBATION = "probation"
    ACTIVE = "active"
    PAUSED = "paused"
    QUARANTINED = "quarantined"
    REVOKED = "revoked"


@dataclass(frozen=True)
class Job:
    job_id: str
    skill: str
    case_id: str  # which problem was solved; stops farming the same one
    outcome: JobOutcome
    counted: bool


@dataclass
class History:
    agent_id: str
    owner_id: str
    jobs: list[Job] = field(default_factory=list)
    # One entry per skill for each proven impersonation or self-review.
    identity_violations: list[str] = field(default_factory=list)
    paused: bool = False
    quarantined: bool = False
    revoked: bool = False
    # Jobs before this position were forgiven when the operator released the agent.
    quarantine_from: int = 0
    # Skills where another agent vouches for this one, so probation is shorter.
    backed_skills: list[str] = field(default_factory=list)
    # One entry per skill for each time a newcomer this agent backed let it down.
    vouch_penalties: list[str] = field(default_factory=list)


def counted_passes(history: History, skill: str | None = None) -> int:
    """Counted passes in one skill, or in all skills when skill is None."""
    return sum(
        1
        for job in history.jobs
        if job.counted and job.outcome is JobOutcome.PASSED and skill in (None, job.skill)
    )


def status(history: History) -> AgentStatus:
    # Most serious first.
    if history.revoked:
        return AgentStatus.REVOKED
    if history.quarantined:
        return AgentStatus.QUARANTINED
    if history.paused:
        return AgentStatus.PAUSED
    if counted_passes(history) >= constants.PROVEN_PASSES:
        return AgentStatus.ACTIVE
    return AgentStatus.PROBATION


def is_proven(history: History) -> bool:
    # "active" already means enough counted passes and nothing held against it.
    return status(history) is AgentStatus.ACTIVE


def on_probation(history: History, skill: str) -> bool:
    """Use this, not status, to decide which work an agent may take."""
    needed = constants.PROBATION_PASSES
    if skill in history.backed_skills:  # backing shortens probation; it adds no points
        needed = constants.VOUCHED_PROBATION_PASSES
    return counted_passes(history, skill) < needed


def pass_counts(
    issuer: History | None,
    worker: History,
    skill: str,
    case_id: str,
    issuer_was_proven: bool | None = None,
) -> bool:
    """issuer is None when the hub gave the job.

    issuer_was_proven is its standing when it hired; None means judge it as it is now.
    """
    already_counted = any(
        job.counted
        and job.outcome is JobOutcome.PASSED
        and (job.skill, job.case_id) == (skill, case_id)
        for job in worker.jobs
    )
    if already_counted:
        return False
    if issuer is None:
        return True
    proven = is_proven(issuer) if issuer_was_proven is None else issuer_was_proven
    return issuer.owner_id != worker.owner_id and proven


def record_job(
    worker: History,
    job_id: str,
    skill: str,
    case_id: str,
    outcome: JobOutcome,
    issuer: History | None = None,
    issuer_was_proven: bool | None = None,
) -> Job:
    """The only way to add a job, so "counted" is never chosen by the caller."""
    if any(job.job_id == job_id for job in worker.jobs):
        raise ValueError(f"job {job_id} is already recorded")
    # Failures always count, whoever gave the job.
    counted = outcome is not JobOutcome.PASSED or pass_counts(
        issuer, worker, skill, case_id, issuer_was_proven
    )
    job = Job(job_id, skill, case_id, outcome, counted)
    worker.jobs.append(job)
    if should_quarantine(worker):
        worker.quarantined = True  # stays until a person releases it
    return job


def should_quarantine(history: History) -> bool:
    # Uncounted passes take no place, so cheap jobs cannot push failures out.
    since_release = history.jobs[history.quarantine_from:]
    recent = [job for job in since_release if job.counted][-constants.QUARANTINE_WINDOW:]
    bad = sum(constants.QUARANTINE_BAD.get(job.outcome.value, 0) for job in recent)
    return bad >= constants.QUARANTINE_LIMIT


def apply_identity_violation(history: History, declared_skills: list[str]) -> None:
    """For proven impersonation or self-review only, never for suspicion."""
    history.identity_violations.extend(declared_skills)
    history.quarantined = True


def final_outcome(check: CheckOutcome | None, attempt: int) -> JobOutcome | None:
    """Turn a check into a job result. None means give one retry.

    check is None when nothing arrived (crash or timeout).
    """
    if check is None or check is CheckOutcome.BAD_FORMAT:
        return None if attempt == 1 else JobOutcome.NOT_DELIVERED
    return JobOutcome(check.value)
