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

# Vouching: a proven agent backs a newcomer and shares the risk.
VOUCH_MIN_SCORE = 55  # the voucher's score in the skill it vouches for
VOUCH_MAX_OPEN = 1  # newcomers one agent may be backing at a time
VOUCHED_PROBATION_PASSES = 1  # instead of PROBATION_PASSES for a backed newcomer
VOUCH_WINDOW_JOBS = 3  # the newcomer's first jobs that the voucher answers for
VOUCH_PENALISED_OUTCOMES = ("wrong_work", "invented_evidence")  # late delivery is not one
VOUCH_BAD = 1.0  # added once to the voucher's "bad" in that skill
