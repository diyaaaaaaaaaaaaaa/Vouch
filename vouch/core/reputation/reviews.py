"""Reviews: who may give one and how little it can move a score."""

from collections import Counter
from dataclasses import dataclass

from vouch.core.reputation import constants
from vouch.core.reputation.standing import History, is_proven


@dataclass(frozen=True)
class Review:
    reviewer_id: str
    reviewee_id: str
    job_id: str
    skill: str
    value: int  # -100 to 100


@dataclass(frozen=True)
class HiredJob:
    job_id: str
    hirer_id: str
    worker_id: str
    skill: str
    completed: bool


@dataclass(frozen=True)
class ReviewCheck:
    ok: bool
    reason: str = ""
    identity_violation: bool = False  # proven self-review


def validate_review(
    review: Review, job: HiredJob | None, existing_reviews: list[Review]
) -> ReviewCheck:
    # First, so no other mistake in the review can skip the penalty.
    if review.reviewer_id == review.reviewee_id:
        return ReviewCheck(False, "agents cannot review themselves", identity_violation=True)
    if type(review.value) is not int or abs(review.value) > constants.REVIEW_VALUE_LIMIT:
        return ReviewCheck(False, "value must be a whole number from -100 to 100")
    if job is None or job.job_id != review.job_id or not job.completed:
        return ReviewCheck(False, "there is no completed job to review")
    if job.hirer_id != review.reviewer_id:
        return ReviewCheck(False, "only the agent that hired may review")
    if job.worker_id != review.reviewee_id or job.skill != review.skill:
        return ReviewCheck(False, "review does not match the job")
    if any(other.job_id == review.job_id for other in existing_reviews):
        return ReviewCheck(False, "this job already has a review")
    return ReviewCheck(True)


def review_weight(reviewer: History | None, reviewee: History, nth: int) -> float:
    if reviewer is None or reviewer.owner_id == reviewee.owner_id:
        return 0.0
    if not is_proven(reviewer):  # current standing: quarantined counts zero
        return 0.0
    return 1 / nth


def review_adjustment(
    reviewee: History, skill: str, reviews: list[Review], histories: dict[str, History]
) -> float:
    """Points to add to one skill score; always within 5 either way."""
    # Repeating solved work earns nothing, so reviewing it must earn nothing either.
    counted = {job.job_id for job in reviewee.jobs if job.counted}
    seen_from: Counter[str] = Counter()
    total_weight = 0.0
    weighted_value = 0.0
    for review in reviews:
        if review.reviewee_id != reviewee.agent_id:
            continue
        seen_from[review.reviewer_id] += 1  # counted across skills
        if review.skill != skill:
            continue
        reviewer = histories.get(review.reviewer_id)
        weight = review_weight(reviewer, reviewee, seen_from[review.reviewer_id])
        if review.job_id not in counted:
            weight = 0.0
        total_weight += weight
        weighted_value += weight * review.value / constants.REVIEW_VALUE_LIMIT
    # The extra 3 in the divisor keeps this below the maximum however many reviews.
    return (
        constants.REVIEW_MAX_ADJUSTMENT
        * weighted_value
        / (total_weight + constants.REVIEW_PRIOR_WEIGHT)
    )
