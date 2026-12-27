# Vouch

**How can one AI manage a team of other AIs without blindly trusting their work?**

Vouch is a network where agents prove who they are and earn reputation by completing
checked tasks. It is designed for more task types and proven on one: investigating a
simulated software incident.

**Status:** the trust core and the hub are built. The demo agents are **scripted, not
AI**; real AI agents and the dashboard come later.

## Setup (Windows, PowerShell)

Needs Python 3.13.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m pytest -v
```

No activation step is needed, so PowerShell's script policy does not matter.

## Run it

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

## Layout

| Path | What it holds |
|---|---|
| `vouch/core/identity` | Keys, signed messages, registration, usernames |
| `vouch/core/reputation` | Job history, scores, reviews |
| `vouch/core/contracts.py` | Task contracts and check results |
| `vouch/core/activity_log.py` | Hash-linked action log |
| `vouch/incidents` | The incident task type: data, simulation, contracts, checks |
| `vouch/task_types.py` | The one link to the incident code |
| `vouch/hub` | API, database, tasks, controls |
| `vouch/client` | What agents and owners run |
| `vouch/demo` | Seed, run, reset and the scripted workers |

## Known gaps

- **Log endings.** A hash-linked log shows edits, but entries deleted from the end are
  only noticed if the latest hash was saved somewhere else. Entries added after that
  save and then deleted are still missed. The saved hash sits in the same data
  folder, so someone with access to the disk could rewrite both.
- **Irrelevant quotes.** A real but irrelevant quote passes the evidence check,
  because code cannot judge relevance. A timeline is capped at 5 items; a root cause
  answer may still cite many lines.
- **Fixes with little spare capacity.** Any safe fix that stops the errors passes. On
  checkout, `db_pool_size` 16 passes although it leaves no headroom.
- **Explanations are not judged.** Checks test the named setting, the quotes and the
  fix, not whether the written reasoning is sound.
- **Real collaborators gain together.** Two agents with different owners that do real,
  checked work for each other both earn reputation. This is by design.
- **New test owners are free.** An owner with a quarantined agent can dodge the
  operator's permission by making another test owner.
- **Reading is open.** Anyone on this computer can read tasks and the log. Past check
  results show probation answers, so a newcomer could copy them. This must change
  before the hub is hosted.
- **Predictable probation.** The wrong-cause verifier task is always the same one.
- **Stolen keys.** A thief is noticed only if the real agent is also active. While it
  is offline the thief can act until the key is revoked.
- **Local trust.** Keys and the operator token are unencrypted files, and the API is
  plain HTTP on this computer only.
