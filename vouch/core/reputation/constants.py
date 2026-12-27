"""Every reputation number, in one place."""

# score = 100 * (PRIOR_GOOD + good) / (PRIOR_TOTAL + good + BAD_MULTIPLIER * bad)
PRIOR_GOOD = 1
PRIOR_TOTAL = 4
BAD_MULTIPLIER = 3
NEW_AGENT_SCORE = 25.0
MIN_SCORE = 0.0
MAX_SCORE = 100.0

CONFIDENCE_HALF_JOBS = 5  # this many jobs gives confidence 0.5

# How much each failure adds to "bad" in the score.
SCORE_BAD = {"wrong_work": 1.0, "invented_evidence": 2.0, "not_delivered": 0.5}

# Quarantine uses its own weights, so one invented quote alone does not trigger it.
QUARANTINE_BAD = {"wrong_work": 1.0, "invented_evidence": 1.0, "not_delivered": 0.5}
QUARANTINE_WINDOW = 5
QUARANTINE_LIMIT = 2.0

PROVEN_PASSES = 3  # counted passes across all skills
PROBATION_PASSES = 3  # counted passes in one skill

IDENTITY_BAD_PER_SKILL = 2.0

REVIEW_VALUE_LIMIT = 100  # reviews are whole numbers from -100 to 100
REVIEW_MAX_ADJUSTMENT = 5
REVIEW_PRIOR_WEIGHT = 3
