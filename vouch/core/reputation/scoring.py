"""Turning a history into numbers."""

from vouch.core.reputation import constants
from vouch.core.reputation.reviews import Review, review_adjustment
from vouch.core.reputation.standing import History, JobOutcome


def skill_score(good: float, bad: float) -> float:
    return (
        100
        * (constants.PRIOR_GOOD + good)
        / (constants.PRIOR_TOTAL + good + constants.BAD_MULTIPLIER * bad)
    )


def confidence(jobs: int) -> float:
    """For display only; never used to rank agents."""
    return jobs / (jobs + constants.CONFIDENCE_HALF_JOBS)


def skill_job_count(history: History, skill: str) -> int:
    return sum(1 for job in history.jobs if job.counted and job.skill == skill)


def good_and_bad(history: History, skill: str) -> tuple[float, float]:
    counted = [job for job in history.jobs if job.counted and job.skill == skill]
    good = sum(1 for job in counted if job.outcome is JobOutcome.PASSED)
    bad = sum(constants.SCORE_BAD.get(job.outcome.value, 0) for job in counted)
    bad += history.identity_violations.count(skill) * constants.IDENTITY_BAD_PER_SKILL
    bad += history.vouch_penalties.count(skill) * constants.VOUCH_BAD
    return good, bad


def score_for_skill(
    history: History, skill: str, reviews: list[Review], histories: dict[str, History]
) -> float:
    base = skill_score(*good_and_bad(history, skill))
    adjusted = base + review_adjustment(history, skill, reviews, histories)
    return min(constants.MAX_SCORE, max(constants.MIN_SCORE, adjusted))


def overall_score(
    history: History, reviews: list[Review], histories: dict[str, History]
) -> float:
    skills = {job.skill for job in history.jobs if job.counted}
    skills |= set(history.identity_violations)
    # An identity violation weighs like one job, so it shows even with no jobs.
    weights = {
        skill: skill_job_count(history, skill) + history.identity_violations.count(skill)
        for skill in skills
    }
    if not weights:
        return constants.NEW_AGENT_SCORE
    total = sum(
        weight * score_for_skill(history, skill, reviews, histories)
        for skill, weight in weights.items()
    )
    return total / sum(weights.values())
