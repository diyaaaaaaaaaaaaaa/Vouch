"""Turns a log entry into a sentence that says what happened and why.

Built when the log is read, from the saved entry and its names, so the hash-linked
entries are never rewritten and old logs read just as well.
"""

import re
import sqlite3

from vouch.hub import store
from vouch.hub.state import Hub

OUTCOMES = {
    "passed": "passed", "wrong_work": "wrong work", "invented_evidence": "invented evidence",
    "not_delivered": "not delivered", "bad_format": "unusable answer",
}
MODES = {"live": "live AI", "replay": "replay of recorded AI", "scripted": "scripted, not AI"}
# Entries that need no context beyond who did them.
PLAIN = {
    "session_open": "{actor} signed in, proving it holds its own key.",
    "stop_all": "{actor} stopped everything, so no agent can act until work is resumed.",
    "resume_all": "{actor} resumed everything, so work carries on with fresh deadlines.",
    "run_attack": "{actor} ran an attack on a separate, throwaway network.",
    "test_owner_created": "A clearly labelled test owner was created so it can register agents.",
    "allow_owner": "{actor} allowed an owner with a quarantined agent to register one more.",
    "replace_key": "{actor} moved an agent to a new key, approved by its owner.",
    "release": "{actor} released {about} from quarantine, which restarts its recent-jobs window.",
    "pause": "{actor} paused {about}, so it cannot act until resumed.",
    "resume": "{actor} resumed {about}, so it can act again.",
    "revoke": "{actor} revoked {about}'s key, so it can never act again.",
}
TASK_ID = re.compile(r"task task-[0-9a-f]+")


def score(value: float) -> str:
    return f"{value:.1f}"


def quoted(words: str) -> str:
    """An agent's own words, marked as a quote. The sentence adds the only full stop."""
    # Curly quotes are removed, so the words cannot close their own quote early.
    words = words.replace("“", "").replace("”", "")
    return f"“{words.rstrip(' .')}”"


class Words:
    """Names and jobs looked up once for a whole page of entries."""

    def __init__(self, hub: Hub, conn: sqlite3.Connection) -> None:
        self.noun = hub.task_type["noun"]
        self.roles = hub.task_type["roles"]
        self.hub_id = hub.hub_id
        self.names = {r["agent_id"]: r["name"] for r in conn.execute("SELECT * FROM agents")}
        self.tasks = {r["task_id"]: r for r in conn.execute("SELECT * FROM tasks")}
        self.steps = {r["step_id"]: r for r in conn.execute("SELECT * FROM steps")}

    def name(self, actor: str) -> str:
        if actor in self.names:
            return self.names[actor]
        if actor == "hub":
            return "The network"
        if actor == "operator":
            return "A person"
        return "An owner" if actor.startswith("did:key") else actor

    def work(self, task_id: str | None) -> str:
        """ "the checkout incident", or the probation version of it."""
        task = self.tasks.get(task_id)
        if not task:
            return f"an earlier {self.noun}"
        case = task["case_id"].replace("_", " ")
        kind = "probation " if task["probation"] else ""
        return f"the {kind}{case} {self.noun}"

    def job(self, details: dict) -> tuple[str, str, str]:
        """(agent, role, which work) for an entry about one job."""
        step = self.steps.get(details.get("step_id"))
        if not step:
            return "An agent", "agent", self.work(details.get("task_id"))
        return self.name(step["agent_id"]), self.roles[step["skill"]], self.work(step["task_id"])

    def sentence(self, entry: dict) -> str:
        action, details = entry["action"], entry["details"]
        actor = self.name(entry["actor"])
        about = self.names.get(details.get("agent_id"), "an agent")
        if action in PLAIN:
            text = PLAIN[action].format(actor=actor, about=about)
        else:
            write = getattr(self, f"_{action}", None)
            if write:
                text = write(actor, about, entry["reason"], details)
            else:
                text = f"{actor}: {entry['reason']}."
        times = details.get("repeats")
        if times:
            text += f" Repeated {times} more {'time' if times == 1 else 'times'}."
        return text

    # One method per action that needs context, named "_<action>".

    def _register(self, actor, about, reason, details):
        return f"{actor} registered {about}, signed by both the owner's key and the agent's."

    def _offer(self, actor, about, reason, details):
        agent, role, work = self.job(details)
        task = self.tasks.get(details.get("task_id"))
        if "revised" in reason:
            why = "because the cause was revised and needs a new verdict"
        elif task and task["probation"]:
            why = "so it can earn a first record"
        elif role == self.roles.get("log-triage"):
            why = "because it ranked top as lead"
        else:
            why = "because the lead chose it"
        return f"{actor} offered {agent} the {role} job on {work}, {why}."

    def _hire(self, actor, about, reason, details):
        agent, role, work = self.job(details)
        return f"{agent} was hired as {role} on {work}. It waits until there is work to check."

    def _accept(self, actor, about, reason, details):
        _, role, work = self.job(details)
        return f"{actor} accepted the {role} job on {work} and received a permit for it."

    def _decline(self, actor, about, reason, details):
        _, role, work = self.job(details)
        return f"{actor} turned down the {role} job on {work} because: {quoted(reason)}."

    def _submit(self, actor, about, reason, details):
        _, role, work = self.job(details)
        return f"{actor} handed in its work as {role} on {work}, to be checked by code."

    def _check(self, actor, about, reason, details):
        step = self.steps.get(details.get("step_id"))
        work = self.work(step["task_id"] if step else None)
        outcome = OUTCOMES[details["outcome"]]
        before, after = score(details["score_before"]), score(details["score_after"])
        credit = "" if details["counted"] else " It was repeat work, so it earned no credit."
        return (f"{actor} checked {about}'s work on {work}: {outcome}, because {reason}. "
                f"Score {before} → {after}.{credit}")

    def _retry(self, actor, about, reason, details):
        agent, _, work = self.job(details)
        return f"{actor} gave {agent} one more try on {work} because {reason}."

    def _revision(self, actor, about, reason, details):
        agent, _, work = self.job(details)
        return f"The verifier disagreed on {work}, so {agent} may revise its answer once."

    def _job_removed(self, actor, about, reason, details):
        agent, role, work = self.job(details)
        why = ("it did not take or could not finish the job" if reason == "declined"
               else "it can no longer take part")
        return f"{actor} took the {role} job on {work} away from {agent}, with no penalty, " \
               f"because {why}."

    def _choose(self, actor, reason, details, rank):
        chosen = self.name(details["chosen"])
        role = self.roles[details["skill"]]
        work = self.work(details["task_id"])
        return f"{actor} chose {chosen} as {role} on {work}, {rank}, because: {quoted(reason)}."

    def _choose_top_ranked(self, actor, about, reason, details):
        return self._choose(actor, reason, details, "the top-ranked agent")

    def _choose_not_top_ranked(self, actor, about, reason, details):
        return self._choose(actor, reason, details, "a close second")

    def _review(self, actor, about, reason, details):
        _, _, reviewee, _, value, said = details["review"]
        because = f"because: {quoted(said)}" if said else "without giving a reason"
        return f"{actor} gave {self.name(reviewee)} {value:+d} {because}."

    def _vouch(self, actor, about, reason, details):
        role = self.roles[details["skill"]]
        return (f"{actor} vouched for {about} as {role}, and will lose points if its early "
                f"work is rejected, because: {quoted(reason)}.")

    def _vouch_end(self, actor, about, reason, details):
        newcomer = self.name(details["newcomer_id"])
        if details["state"] == "penalised":
            before, after = score(details["score_before"]), score(details["score_after"])
            return (f"{about} lost points for vouching for {newcomer}, because {reason}. "
                    f"Score {before} → {after}.")
        return f"{about}'s vouch for {newcomer} ended at no cost, because {reason}."

    def _report(self, actor, about, reason, details):
        work = self.work(details["task_id"])
        return f"{actor} wrote the final report on {work}, ready for a person to decide."

    def _approved(self, actor, about, reason, details):
        work = self.work(details["task_id"])
        return f"{actor} approved the report on {work}. A decision changes no score."

    def _rejected(self, actor, about, reason, details):
        work = self.work(details["task_id"])
        return f"{actor} rejected the report on {work}. A decision changes no score."

    def _set_mode(self, actor, about, reason, details):
        mode = MODES.get(reason.removeprefix("new tasks are "), "another mode")
        return f"{actor} set new tasks to run as {mode}."

    def _alert(self, actor, about, reason, details):
        found = TASK_ID.search(reason)
        if found:
            reason = reason.replace(found[0], self.work(found[0].removeprefix("task ")))
        who = f" about {about}" if details.get("agent_id") else ""
        return f"Alert for a person{who}: {reason}."

    def _identity_violation(self, actor, about, reason, details):
        return (f"{actor} proved identity abuse by {about}: {reason}. Every skill loses points "
                "and it is quarantined.")

    def _agent_state(self, actor, about, reason, details):
        changes = details["set"]
        said = []
        if "paused_by" in changes:
            said.append("paused" if changes["paused_by"] else "no longer paused")
        if "quarantined" in changes:
            said.append("quarantined" if changes["quarantined"] else "out of quarantine")
        if changes.get("revoked_by"):
            said.append("revoked")
        return f"{about} is now {' and '.join(said) or 'back to normal'}."

    def _refused_request(self, actor, about, reason, details):
        if "path" not in details:
            return f"{actor} refused a request from someone not signed in because {reason}."
        method, path = details["method"], details["path"]
        return f"{actor} refused a {method} request to {path} because {reason}."

    def _refused_message(self, actor, about, reason, details):
        return f"The network refused a message from {actor} because {reason}."

    def _refused_action(self, actor, about, reason, details):
        return f"The network refused a “{details['type']}” from {actor} because {reason}."

    def _ai_limit(self, actor, about, reason, details):
        work = self.job(details)[2]
        return f"{actor} got more time on {work} because it reached its AI limit."

    def _continue_task(self, actor, about, reason, details):
        return f"{actor} asked the network to carry on with {self.work(details['task_id'])}."
