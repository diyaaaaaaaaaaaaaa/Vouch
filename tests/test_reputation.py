"""Scores, counted passes, quarantine and reviews, including cheating."""

import itertools

import pytest

from vouch.core.contracts import CheckOutcome
from vouch.core.reputation.reviews import HiredJob, Review, review_adjustment, validate_review
from vouch.core.reputation.scoring import (
    confidence,
    good_and_bad,
    overall_score,
    score_for_skill,
    skill_job_count,
    skill_score,
)
from vouch.core.reputation.standing import (
    AgentStatus,
    History,
    Job,
    JobOutcome,
    apply_identity_violation,
    final_outcome,
    is_proven,
    on_probation,
    record_job,
    status,
)

PASS = JobOutcome.PASSED
WRONG = JobOutcome.WRONG_WORK
INVENTED = JobOutcome.INVENTED_EVIDENCE
MISSING = JobOutcome.NOT_DELIVERED

job_numbers = itertools.count()


def agent(name: str = "worker", owner: str | None = None) -> History:
    return History(agent_id=name, owner_id=owner or f"owner-of-{name}")


def add(history, outcome, skill="root-cause", case=None, issuer=None):
    number = next(job_numbers)
    return record_job(history, f"job-{number}", skill, case or f"case-{number}", outcome, issuer)


def proven(name: str, owner: str | None = None) -> History:
    history = agent(name, owner)
    for _ in range(3):
        add(history, PASS)
    return history


@pytest.mark.parametrize("good, bad, expected", [
    (0, 0, 25.0), (3, 0, 57.1), (3, 1, 40.0), (5, 0, 66.7), (5, 1, 50.0), (5, 2, 40.0),
])
def test_agreed_scores(good, bad, expected):
    assert round(skill_score(good, bad), 1) == expected


def test_new_agent_after_identity_abuse_scores_10():
    history = agent()
    apply_identity_violation(history, ["root-cause", "fix-verification"])
    for skill in ("root-cause", "fix-verification"):
        assert score_for_skill(history, skill, [], {}) == 10
        assert skill_job_count(history, skill) == 0  # no confidence gained
    assert overall_score(history, [], {}) == 10
    assert status(history) is AgentStatus.QUARANTINED


def test_confidence():
    assert confidence(0) == 0 and confidence(5) == 0.5


def test_overall_is_weighted_by_jobs():
    history = agent()
    for _ in range(3):
        add(history, PASS, skill="root-cause")
    add(history, WRONG, skill="log-triage")
    expected = (3 * skill_score(3, 0) + 1 * skill_score(0, 1)) / 4
    assert overall_score(history, [], {}) == pytest.approx(expected)
    assert overall_score(agent("fresh"), [], {}) == 25


@pytest.mark.parametrize("issuer", [agent("unproven"), proven("sibling", owner="shared")])
def test_uncounted_pass_adds_nothing(issuer):
    worker = agent("worker", owner="shared")
    job = add(worker, PASS, issuer=issuer)
    assert not job.counted
    assert good_and_bad(worker, "root-cause") == (0, 0)
    assert skill_job_count(worker, "root-cause") == 0


def test_pass_from_a_proven_agent_of_another_owner_counts():
    assert add(agent(), PASS, issuer=proven("lead")).counted


def test_failures_count_whoever_gave_the_job():
    worker = agent()
    assert add(worker, WRONG, issuer=agent("unproven")).counted


def test_one_counted_pass_per_skill_and_case_but_every_failure():
    worker = agent()
    assert add(worker, PASS, case="checkout").counted
    assert not add(worker, PASS, case="checkout").counted
    assert add(worker, PASS, case="checkout", skill="log-triage").counted
    assert add(worker, WRONG, case="checkout").counted
    assert add(worker, MISSING, case="checkout").counted


def test_the_same_job_cannot_be_recorded_twice():
    worker = agent()
    record_job(worker, "j", "root-cause", "c", PASS)
    with pytest.raises(ValueError):
        record_job(worker, "j", "root-cause", "d", PASS)


def test_proven_counts_passes_across_skills_but_probation_is_per_skill():
    worker = agent()
    for skill in ("log-triage", "root-cause", "fix-verification"):
        add(worker, PASS, skill=skill)
    assert status(worker) is AgentStatus.ACTIVE and is_proven(worker)
    # Active, yet still on probation in every skill.
    assert on_probation(worker, "root-cause")


def test_probation_ends_after_three_passes_in_that_skill():
    worker = proven("w")
    assert not on_probation(worker, "root-cause")
    assert on_probation(worker, "log-triage")


@pytest.mark.parametrize("outcomes, quarantined", [
    ([WRONG], False),
    ([INVENTED], False),
    ([WRONG, WRONG], True),
    ([INVENTED, WRONG], True),
    ([MISSING, MISSING, MISSING], False),
    ([MISSING] * 4, True),
    ([WRONG, PASS, PASS, PASS, PASS, WRONG], False),  # first failure left the window
    ([WRONG, PASS, PASS, PASS, WRONG], True),
])
def test_quarantine(outcomes, quarantined):
    worker = agent()
    for outcome in outcomes:
        add(worker, outcome)
    assert worker.quarantined is quarantined


def test_uncounted_passes_cannot_push_failures_out_of_the_window():
    worker = agent()
    add(worker, WRONG)
    for _ in range(10):
        add(worker, PASS, issuer=agent("friend"))
    add(worker, WRONG)
    assert worker.quarantined


def test_quarantine_spans_skills():
    worker = agent()
    add(worker, WRONG, skill="root-cause")
    add(worker, WRONG, skill="log-triage")
    assert worker.quarantined


@pytest.mark.parametrize("check, attempt, expected", [
    (CheckOutcome.BAD_FORMAT, 1, None),
    (CheckOutcome.BAD_FORMAT, 2, MISSING),
    (None, 1, None),
    (None, 2, MISSING),
    (CheckOutcome.WRONG_WORK, 1, WRONG),
    (CheckOutcome.INVENTED_EVIDENCE, 1, INVENTED),
    (CheckOutcome.PASSED, 2, PASS),
])
def test_one_retry_only_for_missing_or_malformed_work(check, attempt, expected):
    assert final_outcome(check, attempt) == expected


def test_empty_answer_after_retry_scores_18_2():
    worker = agent()
    add(worker, final_outcome(CheckOutcome.BAD_FORMAT, 2))
    assert round(score_for_skill(worker, "root-cause", [], {}), 1) == 18.2


# Reviews

JOB = HiredJob("j1", hirer_id="lead", worker_id="worker", skill="root-cause", completed=True)


def review(reviewer="lead", reviewee="worker", job="j1", value=100) -> Review:
    return Review(reviewer, reviewee, job, "root-cause", value)


def test_valid_review():
    assert validate_review(review(), JOB, []).ok


@pytest.mark.parametrize("bad_review", [
    review(value=101), review(value=-101), review(value=0.5), review(value=True),
    review(reviewer="stranger"), review(reviewee="other"), review(job="j2"),
])
def test_invalid_reviews_are_refused(bad_review):
    check = validate_review(bad_review, JOB, [])
    assert not check.ok and not check.identity_violation


def test_review_without_a_completed_job_is_refused():
    unfinished = HiredJob("j1", "lead", "worker", "root-cause", completed=False)
    assert not validate_review(review(), None, []).ok
    assert not validate_review(review(), unfinished, []).ok


def test_one_review_per_job():
    assert not validate_review(review(), JOB, [review()]).ok


def test_self_review_is_an_identity_violation():
    check = validate_review(review(reviewer="worker"), None, [])
    assert not check.ok and check.identity_violation


def jobs_for(worker, reviews):
    """A counted job behind every review, without touching the worker's passes."""
    worker.jobs += [Job(r.job_id, r.skill, r.job_id, PASS, counted=True) for r in reviews]


def adjustment(worker, reviewers, reviews):
    worker.jobs = []
    jobs_for(worker, reviews)
    histories = {history.agent_id: history for history in [worker, *reviewers]}
    return review_adjustment(worker, "root-cause", reviews, histories)


def test_same_owner_reviews_weigh_nothing():
    worker = agent("worker", owner="shared")
    friend = proven("friend", owner="shared")
    assert adjustment(worker, [friend], [review("friend")]) == 0
    assert not worker.quarantined  # no penalty, just no effect


def test_unproven_and_quarantined_reviewers_weigh_nothing():
    worker, reviewer = agent(), proven("lead")
    assert adjustment(worker, [agent("lead")], [review()]) == 0
    assert adjustment(worker, [reviewer], [review()]) > 0
    reviewer.quarantined = True
    assert adjustment(worker, [reviewer], [review()]) == 0


def test_repeat_reviews_weigh_less():
    worker, lead = agent(), proven("lead")
    two = [review(job="j1"), review(job="j2")]
    assert adjustment(worker, [lead], two) == pytest.approx(5 * 1.5 / 4.5)


@pytest.mark.parametrize("value", [100, -100])
def test_100_fake_reviews_move_a_score_at_most_5(value):
    worker = agent()
    reviewers = [proven(f"fake-{i}") for i in range(100)]
    many = [review(f"fake-{i}", job=f"j{i}", value=value) for i in range(100)]
    assert 4 < abs(adjustment(worker, reviewers, many)) <= 5


def test_100_reviews_from_one_account_move_even_less():
    worker, lead = agent(), proven("lead")
    many = [review(job=f"j{i}") for i in range(100)]
    assert 0 < adjustment(worker, [lead], many) <= 5


def test_reviews_only_change_the_reviewed_skill():
    worker, lead = agent(), proven("lead")
    histories = {"lead": lead}
    jobs_for(worker, [review()])
    for skill in ("log-triage", "root-cause"):
        without = score_for_skill(worker, skill, [], histories)
        change = score_for_skill(worker, skill, [review()], histories) - without
        assert (change > 0) is (skill == "root-cause")


def test_only_a_counted_job_gives_its_review_weight():
    worker, lead = agent(), proven("lead")
    worker.jobs = [
        Job("first", "root-cause", "checkout", PASS, counted=True),
        Job("repeat", "root-cause", "checkout", PASS, counted=False),
        Job("failed", "root-cause", "checkout", WRONG, counted=True),
    ]
    histories = {"worker": worker, "lead": lead}

    def moved(job: str, value: int) -> float:
        given = [review(job=job, value=value)]
        return review_adjustment(worker, "root-cause", given, histories)

    assert moved("first", 100) > 0
    assert moved("repeat", 100) == 0 and moved("no-such-job", 100) == 0
    assert moved("failed", -100) < 0
