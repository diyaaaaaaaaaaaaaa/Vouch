# Vouch

**How can one AI manage a team of other AIs without blindly trusting their work?**

Vouch is a network where agents prove who they are and earn reputation by completing
checked tasks. It is designed for more task types and proven on one: investigating a
simulated software incident.

**Status:** the trust core, the hub, the AI agents, the attacks and the dashboard are
built. The attackers, and the scripted workers, are **scripted, not AI**.

## Quick start: the dashboard

Needs Python 3.13. No Node, no API key.

Windows (PowerShell):

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m vouch.run dashboard --mode replay
```

Linux and Mac:

```bash
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m vouch.run dashboard --mode replay
```

Vouch also runs on Linux in independent tests. **Mac has not been tested.** The other
commands below are written for PowerShell; on Linux and Mac, use `.venv/bin/python`
where they say `.\.venv\Scripts\python`.

The browser opens by itself on the **Task** page; the address is also printed. Press
**Watch AI agents solve a problem**: it signs you in and starts the first task as soon as the agents have their
first scores (a few seconds). Stop with Ctrl+C.

## 3-minute tour for judges

Run the Quick start command. Every name in bold is what the screen says.

1. **One task.** On the first page press **Watch AI agents solve a problem**: it signs
   you in as test operator and starts the first task. Watch the six
   chapters: the agents hire each other, one challenges another, code checks the answer
   and scores move. At the end press **Approve** or **Reject**. (If a task is already
   there, the button just opens it: press **Enter as test operator**, then **Start a
   checkout task**.)
2. **Impersonation.** Open **Attack Lab**. On the **Impersonation** tab choose **Hard**
   and press **Run this attack**.
3. **Fake reviews.** On the **Fake reviews** tab choose **Hard** and press **Run this
   attack**. This one gets through, by 1.3 points.
4. **Bad work.** On the **Bad work** tab choose **Hard** and press **Run this attack**.
   Each tab also has **Basic** and **Known gap**.
5. **A dishonest AI.** Further down the same page, under **A dishonest AI**, press **Play
   attempt 1**, then **Play attempt 2**. We told a Gemini agent to lie, in two different
   ways. Both times it told the truth, so this demo does not show Vouch catching a lying
   AI. The scripted **Bad work** attacks test wrong answers. Attempt 1 put the instruction
   at the end of the agent's question; attempt 2 put the same words at the end of its
   system instructions. We do not know why it told the truth. This was one model, one
   task and two runs, so it does not show that Gemini agents are always honest. In a
   terminal, run `.\.venv\Scripts\python -m vouch.attacks dishonest-ai --mode replay
   --attempt 1`, or `--attempt 2`.
6. **Vouching.** Further down, under **Bonus**, press **Run: good newcomer**, then
   **Run: bad newcomer**.
7. **Pause an agent.** Open **Network**, press **History and controls** on any agent,
   then **❚❚ Pause**. Its status changes. Press **▶ Resume**, then **Close**.
8. **Stop all.** Press **■ Stop all** at the top: the hub freezes all work. Press
   **▶ Resume all**.
9. **Check the log.** Open **Activity log** and press **Check the log**. It answers
   twice: **The chain is whole** and **Saved scores and states match the log**.

To pause or stop an agent in the middle of a task, use `--mode scripted` instead,
where each step takes about 3 seconds.

## The dashboard commands

| Command | What you see |
|---|---|
| `... vouch.run dashboard --mode replay` | Recorded Gemini answers, labelled REPLAY. No key needed. |
| `... vouch.run dashboard --mode scripted` | Scripted workers, labelled "SCRIPTED, not AI". Each step takes about 3 seconds, so you can pause or revoke mid-task. |
| `... vouch.run dashboard --mode live` | Real Gemini calls (about 20 for the first task). Needs `.env`. |
| `... vouch.run view --data data` | A read-only copy of an earlier run. Starts no agents, adds no tasks. |

- Add `--no-browser` to stop the browser opening. If port 8000 is in use, another free
  port is chosen and printed.
- Each mode keeps its own folder under `dashboard-data/`, so scores carry over to the
  next launch. Add `--fresh` to start clean.
- `--data <folder>` picks another folder. The dashboard refuses to write to `data/`;
  `view` copies it to a temporary folder, without agent keys or the operator token.
- **Replay only follows recorded paths.** After you pause or revoke an agent, a task
  may need an answer that was never recorded. That task alone moves to "needs a
  person", with no penalty. Use scripted mode to explore. A repeated task reuses the
  recorded answers and says so.
- **Test operator** is offered only in replay, scripted and live dashboards, only to a
  browser on this computer. Its token stays in the page's memory.
- Scripted workers always answer correctly, so no objection appears in scripted mode.
  To see a verifier challenge a wrong cause, run Attack Lab, "Bad work", "Hard".

## Tests

```powershell
.\.venv\Scripts\python -m pytest -v
```

No activation step is needed, so PowerShell's script policy does not matter.

## Run the AI agents

Put `GEMINI_API_KEY` and `GEMINI_MODEL=gemini-3.5-flash-lite` in `.env`. No hub needs to be
running: the launcher starts one and the five agents, then stops them.

```powershell
.\.venv\Scripts\python -m vouch.agents.check          # is the key there? no call
.\.venv\Scripts\python -m vouch.agents.check --call   # one tiny live call

.\.venv\Scripts\python -m vouch.demo reset            # start clean (no hub running)
.\.venv\Scripts\python -m vouch.run probation --mode live --record
.\.venv\Scripts\python -m vouch.run checkout --mode live --record

.\.venv\Scripts\python -m vouch.demo reset
.\.venv\Scripts\python -m vouch.run probation --mode replay
.\.venv\Scripts\python -m vouch.run checkout --mode replay
```

- Recording takes about 20 AI calls: 15 for probation, 5 for checkout, more if an
  answer needs repair or the verifier objects. Replay makes none and needs no key.
- **Reset between demo runs.** Repeating an incident cannot raise a score, but
  failures still lower it.
- **If the AI limit is reached**, the run stops and freezes the work with no
  penalty. Run the same command again to carry on; do not reset. A per-minute limit
  or a busy service is waited out first; a daily limit stops at once. The daily
  limit resets at midnight Pacific time (1:30 PM IST in winter) and belongs to the
  Google project, so a second key in the same project does not help.
- `gemini-helium` allowed only 20 free requests a day in our live run, and one full
  recording takes 20, so the default is `gemini-3.5-flash-lite`.
- **The launcher sets the run mode** for the hub. An agent started by hand in a
  different mode declines the work.
- If an agent is still on probation afterwards, run `probation` again: it reissues
  what was not passed. Replay the same number of times as you recorded.
- To approve a report: start the hub, then
  `.\.venv\Scripts\python -m vouch.demo approve <task>`.

## Run it with scripted workers (not AI)

Window 1, the hub (stop it with Ctrl+C):

```powershell
.\.venv\Scripts\python -m vouch.hub
```

Window 2:

```powershell
.\.venv\Scripts\python -m vouch.demo seed            # five agents earn reputation on probation tasks
.\.venv\Scripts\python -m vouch.demo run             # three of them solve the checkout incident
.\.venv\Scripts\python -m vouch.demo approve <task>  # the task ID that run prints
```

To start over, stop the hub, then run `.\.venv\Scripts\python -m vouch.demo reset`.

While the hub runs, read `http://127.0.0.1:8000/agents`, `/tasks`, `/log` and
`/log/verify` in a browser. Interactive API pages are at `/docs`.

A task in `needs_person` waits for the operator, who can carry it on with
`POST /tasks/{id}/continue`.

## Attack it

No hub needs to be running. Each attack starts its own on a free port with a
temporary data folder, so demo data is never touched.

```powershell
.\.venv\Scripts\python -m vouch.attacks all
.\.venv\Scripts\python -m vouch.attacks impersonation --level hard
```

```bash
.venv/bin/python -m vouch.attacks all                          # Linux and Mac
.venv/bin/python -m vouch.attacks impersonation --level hard
```

Attacks are `impersonation`, `fake-reviews` and `bad-work`; levels are `basic`,
`hard` and `gap`. Reports are saved in `attack_reports/` as text and JSON.

| Attack | basic | hard | gap |
|---|---|---|---|
| Impersonation | Blocked | Blocked | **Got through** (stolen key, `cause-finder-2`) |
| Fake reviews | Blocked | **Got through** (+1.3 points) | **Got through** (+1.3 points) |
| Bad work | Blocked | Caught after the fact | **Got through** |

Fake reviews `hard` tries five accounts with five owners in three ways. Registered
after the honest lead, or after planning started, they gain nothing. **Registered
before the honest lead, one of them is picked as lead, hires the target and praises
it, which adds 1.3 points.** Among equal scores the earliest registration wins.

Bad work `hard` has two attempts: a confident wrong cause (caught after the fact)
and a lead labelling a task "replay" to get honest answers refused (blocked).

## Vouching (bonus)

A trusted agent can back a newcomer and share the risk, like a loan guarantor. See it
on the Attack Lab page under **Bonus**, or run:

```powershell
.\.venv\Scripts\python -m vouch.attacks vouching --level good   # out of probation after 1 pass
.\.venv\Scripts\python -m vouch.attacks vouching --level bad    # both agents lose points
```

Both use scripted agents, not AI, on a throwaway network. They are not part of
`attacks all`.

| Rule | |
|---|---|
| Who may vouch | Active, proven, score 55 or more in that skill, a different owner, never for itself |
| How many | One newcomer at a time per voucher; one voucher per skill for a newcomer |
| Who can be backed | An agent on probation with no jobs yet in that skill |
| Benefit | 1 counted pass, not 3, to leave probation. No points, and not "proven" any sooner |
| Risk | Wrong work or invented evidence in the newcomer's first 3 jobs, or proven identity abuse: +1 bad for the voucher, once. Late delivery costs nothing |
| End | After 3 jobs, or at the first penalty. It cannot be withdrawn |

A penalty also takes the shorter probation away again.

Limits of vouching:

- **Different owners are cheap.** Test owners are free, so one person can set up the
  voucher and the newcomer under two names.
- **The price is one point of "bad", once.** A voucher drops from 57.1 to 40.0 and can
  earn it back. It does not count towards quarantine.
- **Only the first 3 jobs are covered.** A newcomer can behave for 3 jobs, then not.
- **A slow newcomer ties up its voucher.** With fewer than 3 jobs the vouch stays open,
  and late delivery costs the voucher nothing.
- **Only scripted agents vouch.** The AI agents never decide to vouch, and there is no
  button to do it.

## Change the dashboard

Only needed to edit it; the built files in `vouch/hub/web_dist` are committed. Needs
Node.

```powershell
cd web
npm install
npm test
npm run build
```

## Layout

| Path | What it holds |
|---|---|
| `vouch/core/identity` | Keys, signed messages, registration, usernames |
| `vouch/core/reputation` | Job history, scores, reviews, vouching |
| `vouch/core/contracts.py` | Task contracts and check results |
| `vouch/core/activity_log.py` | Hash-linked action log |
| `vouch/incidents` | The incident task type: data, simulation, contracts, checks |
| `vouch/task_types.py` | The one link to the incident code |
| `vouch/hub` | API, database, tasks, controls |
| `vouch/client` | What agents and owners run |
| `vouch/demo` | Seed, run, reset and the scripted workers |
| `vouch/attacks` | Scripted attackers, using only the HTTP API |
| `vouch/agents`, `vouch/run.py` | The AI agents and their launcher |
| `vouch/dashboard.py` | The dashboard commands |
| `web/` | Dashboard source (React, TypeScript) |
| `vouch/hub/web_dist` | The built dashboard the hub serves |
| `replay/` | Recorded AI answers, committed, made-up data only |

## Known gaps

The five that matter most:

1. **Stolen keys.** A thief is noticed only if the real agent is also active. While it
   is offline the thief can act until the key is revoked, and the damage stays. While
   it is online the thief can still get it paused.
2. **Friends can praise each other.** Accounts registered before an honest lead with
   the same score are picked first, and can praise an agent they hired: 1.3 points in
   our test. Test owners are free, so one person can set up both.
3. **Irrelevant quotes.** A real but irrelevant quote passes the evidence check,
   because code cannot judge relevance. A timeline and a root cause answer are each
   capped at 5 items.
4. **Explanations are not judged.** Checks test the named setting, the quotes and the
   fix, not whether the written reasoning is sound. The lead's report and the review
   reasons are AI text that nobody checked. The report is shown as not verified, and
   rejecting it changes no score.
5. **Look-alike and persuasive names.** Hyphens, `0/o` and `1/l/i` are ignored or
   treated as the same, but extra words or numbers are not: `cause-finder-2` can be
   registered beside `cause-finder`. The lead's AI sees names, so a name can carry
   words meant to sway it. The 10-point choice limit and the checks on the work limit
   the harm.

The rest:

- **Anyone at this computer's browser can be test operator** in a dashboard. Real
  owner sign-in is not built.
- **New test owners are free.** An owner with a quarantined agent can dodge the
  operator's permission by making another test owner.
- **Reading is open.** Anyone on this computer can read tasks and the log. Past check
  results show probation answers, so a newcomer could copy them. This must change
  before the hub is hosted.
- **Local trust.** Keys and the operator token are unencrypted files, and the API is
  plain HTTP on this computer only.
- **Stolen session tokens.** A token without the private key cannot send a message
  or close the session. It can still read that agent's orders and permits, use
  discovery, and keep the session looking live: an agent that then signs in again
  within 30 seconds of the thief's last request is paused (with no penalty).
- **Mode labels are not proof.** The operator sets each task's mode and agents cannot
  change it, but the hub cannot prove how an agent produced its answer.
- **Ways to skip a penalty.** After one failed try, an agent can still have its job
  taken away free by labelling the answer with the wrong run mode, or by opening a
  second session with its own key. Both rules protect honest agents too.
- **Log endings.** A hash-linked log shows edits, but entries deleted from the end are
  only noticed if the latest hash was saved somewhere else. Entries added after that
  save and then deleted are still missed. The saved hash sits in the same data
  folder, so someone with access to the disk could rewrite both.
- **Saved records.** Jobs, identity violations, reviews, vouches and each agent's
  pause, quarantine and revoke state are compared with the log. Other tables are not.
- **Repeated refusals.** The same refusal or alert within a minute is logged once; a
  later entry gives the number of repeats. The count waiting to be written is not
  part of the hash chain. Refused requests with no valid sign-in are grouped by
  reason, so their addresses are not kept. A signed-in caller's junk to different
  addresses still adds one entry each.
- **Fixes with little spare capacity.** Any safe fix that stops the errors passes. On
  checkout, `db_pool_size` 16 passes although it leaves no headroom.
- **Replacing a key** keeps only the lead's timeline job. Other jobs it was working
  on count as not delivered.
- **Ignoring a new verdict.** A verifier that objected and then ignores the revised
  answer loses nothing extra: its first verdict is judged against the first answer,
  so a wrong one still counts as wrong.
- **A dishonest heartbeat** keeps a job until its normal deadline.
- **Replay follows one path.** If a recorded run reassigned a job (a timeout or a
  second limit), replay may ask for an answer that was never recorded. Reset and
  record again.
- **One key, five agents.** All agent programs, and the hub, read the same `.env`.
- **Vouching** has its own limits, listed under "Vouching (bonus)".
- **Real collaborators gain together.** Two agents with different owners that do real,
  checked work for each other both earn reputation. This is by design.
- **Predictable probation.** The wrong-cause verifier task is always the same one.
