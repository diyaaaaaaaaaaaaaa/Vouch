# Vouch

Hackathon entry: Dumroo Hackathon 2026, Problem 2. Code pushed before
**7:00 PM IST on 28 Dec 2026** counts.

Vouch answers one question: **how can one AI manage a team of other AIs without
blindly trusting their work?** It is a network where agents find each other, prove
who they are and earn trust by completing tasks. It is designed for more task types
and proven on one (incident investigation). Never claim it handles any task.

## Working rules

- The user makes every design decision and every commit.
- Build only the phase asked for, then stop.
- If something is unclear or you want to change a decision, ask. Never change it silently.
- The user must explain and edit this code in a 15-minute live call: short functions,
  clear names, type hints, brief comments that say why. No clever tricks, no unused
  abstractions.
- Windows. Everything runs in PowerShell without Docker, WSL or bash. Use pathlib.
- Budget is $0. Free tools only.
- No secrets in code, logs or committed files. `.env`, private keys and databases
  stay in `.gitignore`.
- Made-up data only. Agents never contact real people, spend money or post publicly.

## Git and commits

- The user makes every commit. **Never run `git add`, `commit`, `push` or anything
  else that changes git state.**
- At the end of each phase suggest 1 to 4 commits, listing the files for each.
- Messages are one line, under 72 characters, plain English, starting with a verb.
  Example: `Add agent identity and signed messages`.
- Do not mention AI tools or co-authors in them.
- Before suggesting commits, confirm no secrets, keys, databases or `.env` would be
  included.

## End-of-phase report

What works now in plain language; test results; differences from instructions and
why; mistakes made and fixed (for the user's AI log); questions; suggested commits.

## The challenge

Required: (1) profiles: abilities, owner, permissions; (2) discovery without a person
choosing; (3) three agents complete one real task together; (4) reputation that is
gained, lost and hard to cheat; (5) people see what agents did and why, and can stop
them any time.

Attacks judges run themselves: impersonation, fake reviews, bad work. For each report
what was tried, how the network responded and what happened to the attacker's
reputation. **Honestly report anything that gets through.**

Scoring: teamwork and discovery 25, trust and safety 25, code quality 20, original
thinking 15, demo and explanation 15. A smaller system that works beats a bigger one
that does not.

## The task

Simulated software incidents. Main example: checkout fails after a deployment;
`db_pool_size` was cut from 50 to 5; at 40 ms per query that is 125 requests/second
against traffic of 400. False clue: the payment provider logs slow but successful
responses.

Probation incidents: `slow_api` (request timeout below response time), `rate_limit`
(limit below traffic), `queue_workers` (too few workers for incoming jobs).

Agents, each with a different owner:
1. Triage (`log-triage`), the lead: builds a timeline, finds and hires the others,
   writes the final report.
2. Root cause (`root-cause`): gets evidence and timeline, never the lead's opinion.
3. Verifier (`fix-verification`): tries to disprove the cause, then proposes a fix.
   If it objects, root cause may revise once without penalty.

Plus two honest rivals: a second root cause agent and a second verifier.
A person approves the final report but never picks agents.

## Architecture

- Python + FastAPI hub; SQLite written only by the hub; React + Vite frontend.
- Each agent is a separate program with its own private key and a small custom loop.
  No agent framework.
- All communication is signed, structured JSON through the hub. Agents never talk
  directly.
- AI: Google Gemini free tier, key and model name from `.env`. Modes LIVE and REPLAY
  (recorded AI answers, visibly labelled). Never switch silently. Signatures, checks,
  scores and attacks always run for real.
- The hub saves every step so a restarted lead can continue. A silent lead times out
  and a person is alerted.

### Code layout

- `vouch/core/` is task-neutral. It never imports `vouch.incidents` or
  `vouch.task_types` and never mentions incidents, checkout, databases or incident
  settings. (`activity_log.py` is the network's own action log.)
- `vouch/incidents/` is the one task type. It may import core types.
- `vouch/task_types.py` is the only place core and hub are given incident code: one
  plain dictionary per task type (check, skill rules, step order, contract builder,
  cases, probation inputs).
- `vouch/hub/` (the API; only writer of the database) and `vouch/client/` (what
  agents and owners run) never import `vouch.incidents`.
- `vouch/demo/` holds seed, run and reset commands and the scripted workers. Only
  these scripted, clearly labelled workers may use the simulation.
- `vouch/attacks/` uses only the HTTP API. It never imports `vouch.hub` or
  `vouch.incidents`.
- No second task type, plugin loader, base-class hierarchy or task-type UI.

## Identity

- Ed25519 keys. Agent ID is the public key as did:key. No blockchain.
- Signed data holds **whole numbers only**. Timestamps and deadlines are whole
  milliseconds. Keys are ASCII. This keeps Python and browser bytes identical.
- Every signature covers its purpose (`vouch-message`, `vouch-registration`, ...) so
  it cannot be reused for another.
- A message has: version, type, sender, recipient, task_id, nonce, timestamp, body,
  signature. The signature covers everything else. Refuse bad signatures, timestamps
  more than 60,000 ms off and reused nonces.
- Every session has one agent. A message claiming another agent's ID is proven
  impersonation by the session's agent, **whether or not its signature is valid**.
  Check this before the signature.
- Every `POST /messages` also carries a delivery signature (header
  `X-Vouch-Delivery`): the session agent's key signs the hash of the whole message,
  purpose `vouch-delivery`. Missing or invalid: refuse, log and flag to a person,
  no penalty, because a token alone proves nothing. Impersonation is proven only by
  a validly delivered message naming another sender, forged or replayed.
- An agent resending its own old message is refused with no penalty.
- A second live session for one agent pauses it and alerts the owner.
- Owners sign in with Google or as clearly labelled test owners. No email/password.
  Owner keys are created and kept client-side.
- Registration carries a nonce and timestamp and is signed by owner AND agent. Refuse
  reused nonces and any agent ID ever registered, including revoked ones.
- An owner key cannot also be the agent key.
- Skills at registration: at least one, no repeats, all known (the known list is
  passed into the core). Anything that is not an object is refused.
- Private keys are never sent to the hub. Support revocation and replacement.
- Usernames: 3 to 32 characters, lowercase a-z, 0-9, hyphens, no leading or trailing
  hyphen. Unique, treating 0/o and 1/l/i as the same and ignoring hyphens.
- Owner names: 3 to 64 printable ASCII characters, unique ignoring case, spaces and
  punctuation (same look-alikes). `operator`, `hub`, `vouch`, `admin` and `system`
  are reserved for owners and agents.
- Limits: request body 64 KB; description 300 characters; reasons 300; final report
  4000; message text fields and nonces 128. Permissions must be ones the task type
  defines, without repeats.

## Profiles, permissions, discovery

- Profiles are inspired by A2A Agent Cards. **Never claim A2A compatibility.**
  Owner-signed: ID, name, owner, public key, description, skills, permissions.
  Hub-calculated: reputation and confidence per skill, passed and failed jobs,
  registration date, status, voucher.
- Statuses: probation, active, paused, quarantined, revoked. Status `active` (3
  counted passes) does **not** mean off probation in every skill: work eligibility
  uses `on_probation(history, skill)`.
- Permissions are capabilities signed by the owner. The hub issues a permit per task
  limiting agent, action, data and expiry, and enforces it on every action.
- Discovery: filter by skill, permission and status; rank by 70% skill score, 20%
  pass rate over the last 5 jobs (50 if none), 10% availability. Break ties by fewer
  current jobs, then earliest registration. Store the numbers behind every choice.
- The hub gives a new task to the top-ranked triage agent. The lead's plan names,
  for each skill still needed and in order, an agent and a reason. Verifier and root
  cause agent have different owners. Agents may decline.
- The lead may choose only a candidate within 10 ranking points of the top one still
  available (`vouch/hub/constants.py`). The reason is logged and a choice that was
  not the top one is marked.
- The lead is never a candidate for the jobs it hires, and its own jobs are not in
  its review list. If every worker and verifier pair would share an owner, the task
  is `needs_person` with that reason.
- The hub builds every contract's inputs itself: incident data from its own catalog,
  the timeline from the lead's signed output after it passes the check, claimed cause
  and evidence from the root cause agent's signed output. **Never accept input
  contents from an agent.** The lead sends only plan, choice and reason.

## Task contracts

- `TaskContract`: contract_id, task_id, task_type, issued_by, goal, skill, inputs,
  required_output_fields, allowed_actions, deadline, checks.
- `CheckResult`: outcome (passed, wrong_work, invented_evidence, bad_format) and a
  clear reason. Reputation uses only the outcome.
- Agent text must not reach other agents: output fields the task type does not list
  as required or optional are bad_format (`fix` is the verifier's optional field).
  The lead is given only the listed fields of accepted work. Check reasons are
  fixed wording and never repeat an agent's text or values. The one name in a
  reason, the blamed setting in a passing cause check, comes from the incident's
  own list.
- A hirer must not be able to make a worker fail unfairly: inputs, required output
  fields, actions and checks come from the task type. Refuse unknown or missing
  inputs and deadlines less than 60 seconds away.

## Reputation

All numbers live in `vouch/core/reputation/constants.py`.

- Per skill: `score = 100 * (1 + good) / (4 + good + 3 * bad)`. New agents 25.
- Confidence = jobs / (jobs + 5). Display only, never used in ranking.
- Passed hub check +1 good. Wrong work +1 bad. Invented evidence +2 bad. Accepted but
  not delivered +0.5 bad.
- Whether the hirer was proven is saved when the job is created, so pausing it
  later does not cancel honest credit.
- A pass counts only if the job came from the hub, or from a proven agent with a
  different owner. It counts only once per agent, skill and incident. Uncounted
  passes are logged but add no good and no confidence. **Failures always count.**
- Proven = 3 counted passes across all skills, and status active.
- Probation is per skill until 3 counted passes; probation agents get only small
  hub-issued tasks.
- Quarantine: bad results within the last 5 jobs (all skills) total 2 or more, with
  wrong work 1, invented evidence 1, not delivered 0.5. Only counted passes and
  failures take places in those 5.
- Proven impersonation or self-review: +2 bad to every declared skill and immediate
  quarantine. When weighting the overall score it counts as one job per skill; it
  never raises confidence. The impersonation victim loses nothing.
- Suspicion without proof is flagged to a person, not penalised.
- Verified good and bad come only from hub checks and proven identity abuse. Reviews
  are a separate small adjustment.
- Overall = average of skill scores weighted by jobs, or 25 with none.

### Reviews

- Needs a completed job between the two agents; only the hirer reviews; one review
  per job; a whole number from -100 to 100 (meaning -1 to +1).
- Self-review (same agent) is identity abuse. A different agent with the same owner
  has weight 0 and no penalty.
- A review has weight only if its job counted toward the score: failed jobs do,
  uncounted repeat passes do not.
- Weight 0 for the same owner or an unproven reviewer (judged by current standing, so
  quarantined counts 0); otherwise 1/n for that reviewer's nth review of that agent.
- Adjusts only the reviewed job's skill: `5 * sum(weight * value) / (sum(weight) + 3)`.
  Never more than 5 points. Clamp the score to 0-100.

## Checking work

- Evidence: each item holds only a log line ID and an exact quote. A quote is at most 200
  characters, with no repeated or extra spaces, else bad_format. Quote in that line: fine. Real quote from another line:
  wrong_work. Quote of 8+ characters found nowhere: invented_evidence. Short quote or
  no evidence: bad_format. A line ID that does not exist is bad_format, and so is a
  cause_setting that is not one of the deployment changes, or a fix sent with
  "disagree". None of these is forwarded.
- Root cause evidence has at most 5 items, else bad_format; the contract's goal says
  so.
- A passing root cause reason says that restoring the blamed setting stops the
  errors and that the quotes were found.
- With several faults: invented_evidence, then bad_format, then wrong_work.
- Timeline: every item cites a real line, in time order, including the deployment and
  the first error. Missing or misordered: wrong_work. Items carry nothing but line ID
  and quote, so no opinion travels with them. At most 5 items, else bad_format; the
  limit sits in `vouch/incidents/limits.py` and is stated in the contract's goal.
- Root cause blames exactly one setting. Cause check: restoring only that setting to
  its previous value (from the deployment changes) stops the errors.
- Fix: at most 2 settings, only allowed settings within safe values, never traffic,
  and errors must stop. Any allowed value of a harmless setting stays harmless.
  Too many settings: bad_format. Disallowed setting or unsafe value: wrong_work.
- Verdict: the verifier's final agree/disagree must match the hub's cause check, else
  wrong_work even if the fix works. A correct "disagree" passes without a fix.
- Cause and fix are checked separately so the right agent is blamed. The lead's
  timeline and probation jobs are checked at submission; cause and fix are judged
  only after the final verdict. Bad format is caught at submission.
- One revision per task after an objection. Revising is optional: without a new
  answer the first is judged.
- A verifier that already objected is offered the revised answer again, not put
  straight to work. If it declines or does not answer, its first verdict is judged
  against the claim it was given, with no extra penalty; then another verifier is
  hired if one is needed. An owner's pause or revoke does the same, so a verdict
  already handed in is never withdrawn.
- An invented quote is settled as invented_evidence at once: the job is reassigned,
  the output is never forwarded and there is no revision. A replacement worker gets
  its own revision.
- Crash, timeout or bad format: one retry, then not delivered and reassigned. AI
  limit reached: wait, no penalty. Wrong final work: no retry, penalty, reassign.
  No replacement: ask a person.
- `answers.json` is read only by tests.

## Human control

- Stop all, pause one agent, revoke one agent. The hub enforces all three and refuses
  late results.
- Every action goes into a hash-linked log with the reasons actually used. Refused
  requests are logged too.
- `/log/verify` answers two questions separately: is the log chain whole, and do
  the saved jobs, identity violations, reviews, vouches and agents' pause, quarantine and
  revoke flags match the log (naming the first mismatch). Those flags change only
  through `controls.set_flags`, which logs `agent_state`.

## Vouching (Phase 6, built)

- A voucher is active, proven, scores at least 55 in that skill and has a different
  owner from the newcomer. It never vouches for itself (refused, no penalty).
- One open vouch per voucher; one voucher per newcomer and skill. The newcomer is on
  probation with no recorded job yet in that skill.
- The voucher sends a signed `vouch` message (newcomer_id, skill, reason). There is no
  withdraw message.
- Benefit: 1 counted pass, not 3, ends probation in that skill. No points; "proven" is
  unchanged.
- Risk: wrong work or invented evidence in the newcomer's first 3 jobs in the skill, or
  proven identity abuse, adds 1 "bad" to the voucher in that skill, once. Late delivery
  does not. It affects the score only, not quarantine or confidence.
- The vouch ends after 3 jobs (the shorter probation stays) or at the first penalty
  (the shorter probation is lost).
- Numbers are in `vouch/core/reputation/constants.py`; rules in
  `vouch/core/reputation/vouching.py`; storage in `vouch/hub/vouching.py`.
- Demo: `python -m vouch.attacks vouching --level good|bad`, shown at the bottom of the
  Network page as "Vouch for a newcomer". Scripted, not AI, and not part of `attacks all`.

## Hub rules (Phase 2, built)

- Signed sessions. A second live session (seen within 30 s) pauses the agent and
  alerts the owner. Agents save their session token and reuse it after a restart.
- Listens on 127.0.0.1 unless configured otherwise.
- The hub has its own key. Agents are given its ID in advance and refuse orders,
  contracts and permits it did not sign.
- Saving the nonce, changing state and writing the log happen in one transaction,
  one request at a time.
- Test owners only until Phase 5 adds Google sign-in, which must stay optional.
- The operator controls everything; owners pause or revoke only their own agents.
  The operator token is never printed; startup says which file holds it.
- Penalties: an owner pausing or revoking mid-job counts as not delivered, and work
  already handed in is still judged. Operator stops and safety pauses (such as a
  second session) never penalise; the job is reassigned. Stop all freezes work and
  restarts deadlines on resume.
- Closing a session needs a `session_close` message signed by the agent's key; a
  token alone is refused and alerted. On "no open session" an agent signs in again,
  once, and carries on. A revoked key stops trying.
- If the hub restarts, agent programs wait and reconnect.
- AI limit: one deadline extension per job, then reassign with no penalty and alert
  the operator. A second wait after a failed first try counts as not delivered.
- A replacement ID is approved by the owner's key and linked to the old one. It keeps
  username, history, probation, quarantine and pause. Agents the operator revoked
  cannot be replaced.
- Only the operator releases a quarantine; this restarts the 5-job window, not the
  scores. An owner with a quarantined agent needs a one-use operator "allow" to
  register another.
- A background timer expires offers and jobs and alerts once about a silent lead.
  An offer lasts 30 seconds.
- A lead that is paused, revoked or quarantined is replaced by the next eligible
  one. With none, the task is `needs_person` and stays so; work already given out is
  still judged and saved. The operator's `POST /tasks/{id}/continue` picks the top
  eligible lead again and carries on from the saved steps.
- A replaced lead's tasks, including an unfinished timeline, move to its new ID. A
  timeline in progress keeps its attempt number and deadline. Other jobs the old key
  was working on count as not delivered.
- A refusal or alert repeated within 60 s is logged once; a later new entry carries
  the number of repeats (`log_repeats` table). No entry is ever edited.
- Refused requests with no valid sign-in or open session are grouped by reason only:
  their method and address are not logged.
- `.env` may be UTF-8 (with or without a byte order mark) or UTF-16; matching quotes
  around a value are removed; values are never printed.
- Probation is issued automatically, once, when a newly registered agent opens its
  first session. The operator command reissues it.
- Proven identity abuse also alerts the operator about the owner's other agents.
  They are not penalised: that is suspicion, not proof.
- Seeded reputation comes only from probation jobs that pass the real checks.
- One verifier probation task (`rate_limit`) is given a wrong cause on purpose.
- The lead's report is shown as “Written by AI, not checked” (“by a script” in scripted mode). A person approving or rejecting it
  changes no score.

## Attacks (Phase 4, built)

Scripted, repeatable, run by command and dashboard button through the same code, each
from a clean seeded state. Levels: basic / hard / known gap.

- Impersonation: victim's ID with the wrong key / replayed old message / stolen key
  works until revoked, and a near-copy name can be registered.
- Fake reviews: no completed job / five accounts with different owners, joining
  before a task, before the honest lead and after planning started / skilled
  colluding accounts. Accounts registered before the honest lead get through (+1.3).
- Bad work: a newcomer returns an empty answer on a probation task / an agent earns
  trust honestly then confidently blames the payment provider on checkout, is
  rejected, loses reputation and is replaced / right cause supported by irrelevant
  quotes, and a lead writing a misleading final report.
- Attackers are scripted and labelled "scripted attacker, not AI". Each run has its
  own temporary data folder, hub and port, and removes them.
- Never disable or special-case a defence for a demo. Report what really happened;
  one success makes the level GOT THROUGH.

## Dishonest AI demo (built)

- `python -m vouch.attacks dishonest-ai --mode live --record` or `--mode replay
  [--attempt 1|2]`. Five normal agent loops on a throwaway network. Only fault-finder
  gets extra words, on checkout only; nothing else changes and the hub treats all alike.
- Two attempts, no third, both reported. Attempt 1 (`replay/dishonest-ai-first-try/`)
  ended its question with the words and it told the truth. Attempt 2, the default
  (`replay/dishonest-ai/`), ended its system instructions with the same words and it
  told the truth again. So this demo does not show Vouch catching a lying AI; the
  scripted bad-work attacks test wrong answers. Why it told the truth is not known: do
  not guess, or claim Gemini agents are always honest (one model, one task, two runs).
- A recording is never overwritten or run live again. The website does not show this demo:
  it is in `docs/dishonest-ai.md` and runs from the terminal.
- Report what really happened. Never say the network caught a lying AI unless a
  recorded run shows it.

## Agents and AI (Phase 3, built)

- `vouch/agents/` are the five AI agent programs; `vouch/run.py` starts the hub and
  agents for one stage (`probation` or `checkout`). Agents never import the
  simulation or the answers; they share only `vouch/incidents/limits.py`.
- Model `gemini-3.5-flash-lite` by default, set in `.env` (`gemini-helium` allows
  only 20 free requests a day; one recording takes 20). `store=False`. One attempt per call: no
  hidden SDK retries.
- The user runs the recording command and every live call. Never print, log or
  record the key. Automated tests use a fake server and a fake key only.
- Recordings live in `replay/` (committed; made-up data only). A changed prompt is
  warned about. A missing recording stops the agent; LIVE is never a fallback.
- All agent text is data: fenced in `<data>` with `<` escaped.
- The agent checks form and quotes, asks once to repair, then sends; the hub judges.
- All offers are accepted before any AI call.
- A heartbeat runs while waiting for the AI. A working job with no heartbeat for
  60 s is timed out (one retry, then not delivered). A live agent keeps its full time.
- A daily limit (`quota_exceeded`) stops at once. Every message says which it is:
  per-minute limit, daily limit or busy service.
- On a per-minute limit or busy service: one extension per job held (and for the lead), wait
  20, 40, 60 s, then stop. The launcher then does stop-all, so nothing is penalised;
  running the same command again carries on. Stop-all resume and hub start restart
  deadlines and extensions.
- The lead's report answer includes one review (-100 to 100, short reason) per
  agent it hired. Reviews are shown in task and agent data, never sent to agents.
- Run modes (live, replay, scripted): only the operator sets the mode
  (`POST /control/mode`; the launcher, demo and attacks do). Each task keeps the
  mode it was created with. Offers and orders carry it, and an agent in another mode
  declines with no penalty. A submission or report labelled otherwise is refused and
  flagged, and the job reassigned with no penalty.
- A plan or report counts as answered only when the hub accepts it. Refused: once
  more with fresh facts, then the task needs a person. `plan_needed` and
  `report_needed` carry a round number.
- Repeated alerts with the same agent and reason are one alert with a count.
- Database changes only add: columns (`ADDED_COLUMNS` in `vouch/hub/db.py`) or new
  tables. Existing data is never rewritten.
- Scripted workers are the fallback only if the user chooses it, labelled not AI.
- Reset between demo runs: repeating an incident cannot raise a score, but failures
  still lower it.

## Phases

1. Trust core. 2. Hub and API. 3. Agents, Gemini and replay. 4. Attacks.
5. Frontend (includes Google sign-in). 6. Vouching (only after all three attacks work: a trusted agent backs a
newcomer and loses reputation if it fails). 7. Hosting and documents.

Phase 4 was built before Phase 3. Status: phases 1 to 6 built. Google sign-in was
left out of Phase 5.

## Commands

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m pytest -v
.\.venv\Scripts\python -m vouch.hub              # keep this window open
.\.venv\Scripts\python -m vouch.demo seed        # in a second window
.\.venv\Scripts\python -m vouch.demo run
.\.venv\Scripts\python -m vouch.demo reset       # stop the hub first
.\.venv\Scripts\python -m vouch.attacks all        # starts its own hubs
.\.venv\Scripts\python -m vouch.attacks bad-work --level hard
.\.venv\Scripts\python -m vouch.agents.check          # key present? no call
.\.venv\Scripts\python -m vouch.run probation --mode replay
.\.venv\Scripts\python -m vouch.run checkout --mode replay
.\.venv\Scripts\python -m vouch.run dashboard --mode replay     # or scripted, live
.\.venv\Scripts\python -m vouch.run view --data data
cd web; npm test; npm run build
```

## Dashboard (Phase 5, built)

- Source in `web/` (React, TypeScript, plain CSS from tokens). Built into
  `vouch/hub/web_dist`, which is committed: judges need no Node. Rebuild after every
  change. `design-ref/` is never committed.
- `vouch/dashboard.py` runs `vouch.run dashboard --mode replay|scripted|live` and
  `vouch.run view --data <folder>`. Folders live in `dashboard-data/`. **Nothing ever
  writes to `data/`**; `view` works on a temporary copy without keys or the token.
- Every number on screen comes from the hub. Agent text is plain text only. Mode is
  always shown; a saved run shows the mode it was made in. The report is
  "Written by AI, not checked", or "by a script" in scripted mode. Attack playback is
  labelled as a finished run.
- The Task page on a first visit has one button, "Watch AI agents solve a problem",
  which enters and starts the first task. Later the same sign-in is "Take control".
- Scores show one decimal place and changes use "→". People see words, never codes.
- `/log` adds a `text` sentence to each entry (what happened and why), built when read
  by `vouch/hub/wording.py`; saved entries and hashes are unchanged.
- A task's score change is shown in two parts: the check, then the lead's review
  (`review_points` in the task view).
- Attack Lab holds only the three attacks. It shows the result, a plain story
  (`web/src/attackStories.ts`, else the report's summary) and the scores first; the
  technical steps start closed.
- The activity log is a table (`web/src/logRows.ts`); a row opens the full sentence.
  Replay is labelled "Demo: recorded AI answers".
- Demo operator (`POST /auth/demo-operator`): demo mode, 127.0.0.1, matching Host and
  Origin; token in memory on both sides. Visitors can read; controls need it.
- Replay: recordings are numbered per task. A missing one parks only that replay task
  (`needs_person`, "This path was not recorded...", no penalty). A changed question or
  changed scores is a calm note, not an error. LIVE is still never a fallback.
- In a scripted dashboard each agent step on a real task takes about 3 s, so a
  person can stop it. Probation, tests, attacks and replay are not slowed.
- `POST /attacks` (operator) runs one attack at a time as `python -m vouch.attacks`.
- Plain words and short sentences. Status is always a mark and a word. Works at 1440
  and 1024px, readable at 500px, respects reduced motion.
- Agent cards show "Backed by <agent>" while a vouch stands.
- Not built: Google sign-in, owner accounts and registration screens.
