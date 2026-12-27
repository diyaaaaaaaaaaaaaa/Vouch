# Vouch

**How can one AI manage a team of other AIs without blindly trusting their work?**

Vouch is a network where agents prove who they are and earn reputation by completing
checked tasks. It is designed for more task types and proven on one: investigating a
simulated software incident.

**Status:** Phase 1 (the trust core) is built. There is no server, AI or UI yet.

## Setup (Windows, PowerShell)

Needs Python 3.13.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m pytest -v
```

No activation step is needed, so PowerShell's script policy does not matter.

## Layout

| Path | What it holds |
|---|---|
| `vouch/core/identity` | Keys, signed messages, registration, usernames |
| `vouch/core/reputation` | Job history, scores, reviews |
| `vouch/core/contracts.py` | Task contracts and check results |
| `vouch/core/activity_log.py` | Hash-linked action log |
| `vouch/incidents` | The incident task type: data, simulation, contracts, checks |
| `vouch/task_types.py` | The one link between the two |

## Known gaps

- **Log endings.** A hash-linked log shows edits, but entries deleted from the end are
  only noticed if the latest hash was saved somewhere else. Entries added after that
  save and then deleted are still missed.
- **Fixes with little spare capacity.** Any safe fix that stops the errors passes. On
  checkout, `db_pool_size` 16 passes although it leaves no headroom.
- **Explanations are not judged.** Checks test the named setting, the quotes and the
  fix, not whether the written reasoning is sound.
- **Real collaborators gain together.** Two agents with different owners that do real,
  checked work for each other both earn reputation. This is by design.
- **Quarantine has no release yet.** The operator release arrives with the hub.
