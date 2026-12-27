"""Hub limits and ranking weights, in one place."""

# Discovery ranking
RANK_SKILL_SCORE = 0.7
RANK_PASS_RATE = 0.2
RANK_AVAILABILITY = 0.1
PASS_RATE_WINDOW = 5
NO_JOBS_PASS_RATE = 50.0
CHOICE_MARGIN = 10.0  # the lead may pick anyone this close to the top score

# Time limits, in milliseconds
LIVE_SESSION_MS = 30_000  # a session seen this recently is "live"
OFFER_MS = 30_000  # short, so an offline agent holds nothing up
WORK_MS = 300_000
AI_LIMIT_EXTENSION_MS = 300_000
HEARTBEAT_TIMEOUT_MS = 60_000  # a working agent this silent has crashed or hung
LEAD_MS = 300_000  # for the lead to plan or to write the report
OWNER_LOGIN_MS = 12 * 60 * 60 * 1000

TIMER_SECONDS = 1.0
MAX_TEXT = 4000  # the final report
MAX_REASON = 300  # a choice, a decline or a review
MAX_LOGGED_PATH = 200
MAX_BODY_BYTES = 64 * 1024

# How answers are produced. The operator sets it; each task keeps the one it was born with.
MODES = ("live", "replay", "scripted")
DEFAULT_MODE = "scripted"  # until the operator says otherwise
